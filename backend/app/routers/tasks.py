from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import (
    CurrentUserContext,
    ROLE_ADMIN,
    ROLE_HR,
    ROLE_PM,
    get_current_user,
    require_roles,
)
from app.core.security import utc_now
from app.models.auth import User
from app.models.organization import Employee
from app.models.project import Project, ProjectMember, Task, TaskComment
from app.routers.projects import recalc_project_progress
from app.schemas.operations import TaskCommentCreate, TaskCreate, TaskUpdate
from app.services.notification_service import notify_user

router = APIRouter(prefix="/api/tasks", tags=["Task Management"])


def _ensure_task_access(db: Session, ctx: CurrentUserContext, task: Task) -> None:
    if ctx.has_role(ROLE_ADMIN, ROLE_PM, ROLE_HR):
        return
    if not ctx.employee:
        raise HTTPException(status_code=403, detail="Access denied.")
    if task.assignee_id == ctx.employee.id:
        return
    is_member = (
        db.query(ProjectMember.id)
        .filter(
            ProjectMember.company_id == ctx.company_id,
            ProjectMember.project_id == task.project_id,
            ProjectMember.employee_id == ctx.employee.id,
        )
        .first()
    )
    if not is_member:
        raise HTTPException(status_code=403, detail="You do not have access to this task.")


@router.get("")
def list_tasks(
    project_id: Optional[int] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    priority: Optional[str] = None,
    assignee_id: Optional[int] = None,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Task).filter(Task.company_id == ctx.company_id)
    if project_id is not None:
        q = q.filter(Task.project_id == project_id)
    if status_filter:
        q = q.filter(Task.status == status_filter)
    if priority:
        q = q.filter(Task.priority == priority)

    if not ctx.has_role(ROLE_ADMIN, ROLE_HR, ROLE_PM):
        if not ctx.employee:
            return []
        q = q.filter(Task.assignee_id == ctx.employee.id)
    elif assignee_id is not None:
        q = q.filter(Task.assignee_id == assignee_id)

    proj_map = {p.id: p for p in db.query(Project).filter(Project.company_id == ctx.company_id).all()}
    emp_map = {e.id: e for e in db.query(Employee).filter(Employee.company_id == ctx.company_id).all()}
    today = utc_now().date()

    tasks = q.order_by(Task.created_at.desc()).all()
    return [
        {
            "id": t.id,
            "project_id": t.project_id,
            "project_name": proj_map[t.project_id].name if t.project_id in proj_map else None,
            "title": t.title,
            "description": t.description,
            "assignee_id": t.assignee_id,
            "assignee_name": emp_map[t.assignee_id].full_name if t.assignee_id in emp_map else None,
            "priority": t.priority,
            "status": t.status,
            "progress_percent": t.progress_percent,
            "start_date": t.start_date.isoformat() if t.start_date else None,
            "due_date": t.due_date.isoformat() if t.due_date else None,
            "is_overdue": bool(t.due_date and t.due_date < today and t.status != "completed"),
            "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t in tasks
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_PM, ROLE_HR)),
    db: Session = Depends(get_db),
):
    proj = (
        db.query(Project)
        .filter(Project.id == payload.project_id, Project.company_id == ctx.company_id)
        .first()
    )
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found in your company.")

    assignee = None
    if payload.assignee_id:
        assignee = (
            db.query(Employee)
            .filter(Employee.id == payload.assignee_id, Employee.company_id == ctx.company_id)
            .first()
        )
        if not assignee:
            raise HTTPException(status_code=404, detail="Assignee not found in your company.")
        if not db.query(ProjectMember.id).filter(
            ProjectMember.project_id == proj.id, ProjectMember.employee_id == assignee.id
        ).first():
            db.add(
                ProjectMember(
                    company_id=ctx.company_id,
                    project_id=proj.id,
                    employee_id=assignee.id,
                    role_in_project="Member",
                )
            )

    progress = 100 if payload.status == "completed" else payload.progress_percent
    task = Task(
        company_id=ctx.company_id,
        project_id=proj.id,
        title=payload.title.strip(),
        description=payload.description,
        assignee_id=payload.assignee_id,
        created_by_user_id=ctx.user.id,
        priority=payload.priority,
        status=payload.status,
        progress_percent=progress,
        start_date=payload.start_date,
        due_date=payload.due_date,
        completed_at=utc_now() if payload.status == "completed" else None,
    )
    db.add(task)
    db.flush()
    recalc_project_progress(db, proj.id)

    if assignee and assignee.user_id:
        notify_user(
            db,
            company_id=ctx.company_id,
            user_id=assignee.user_id,
            title=f"New Task Assigned: {task.title}",
            message=f"Project: {proj.name} • Priority: {task.priority.upper()}",
            category="task",
            link="tasks",
        )

    db.commit()
    db.refresh(task)
    return {"id": task.id, "title": task.title, "status": task.status, "progress_percent": task.progress_percent}


@router.put("/{task_id}")
def update_task(
    task_id: int,
    payload: TaskUpdate,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = (
        db.query(Task)
        .filter(Task.id == task_id, Task.company_id == ctx.company_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")

    is_manager = ctx.has_role(ROLE_ADMIN, ROLE_PM, ROLE_HR)
    if not is_manager:
        if not ctx.employee or task.assignee_id != ctx.employee.id:
            raise HTTPException(status_code=403, detail="You can only update your own assigned tasks.")
        updates = payload.model_dump(exclude_unset=True)
        allowed_emp_fields = {"status", "progress_percent"}
        if any(k not in allowed_emp_fields for k in updates):
            raise HTTPException(
                status_code=403, detail="Employees can only update task status and progress."
            )
    else:
        updates = payload.model_dump(exclude_unset=True)

    for k, v in updates.items():
        setattr(task, k, v)

    if task.status == "completed":
        task.progress_percent = 100
        if not task.completed_at:
            task.completed_at = utc_now()
    else:
        task.completed_at = None
        if task.status == "todo" and "progress_percent" not in updates:
            task.progress_percent = 0

    recalc_project_progress(db, task.project_id)
    db.commit()
    db.refresh(task)
    return {
        "id": task.id,
        "status": task.status,
        "progress_percent": task.progress_percent,
        "message": "Task updated successfully.",
    }


@router.get("/{task_id}/comments")
def list_task_comments(
    task_id: int,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = (
        db.query(Task)
        .filter(Task.id == task_id, Task.company_id == ctx.company_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    _ensure_task_access(db, ctx, task)

    comments = (
        db.query(TaskComment)
        .filter(TaskComment.task_id == task_id, TaskComment.company_id == ctx.company_id)
        .order_by(TaskComment.created_at.asc())
        .all()
    )
    user_map = {u.id: u.full_name for u in db.query(User).filter(User.company_id == ctx.company_id).all()}
    return [
        {
            "id": c.id,
            "user_id": c.user_id,
            "author_name": user_map.get(c.user_id, "User"),
            "comment": c.comment,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in comments
    ]


@router.post("/{task_id}/comments", status_code=status.HTTP_201_CREATED)
def add_task_comment(
    task_id: int,
    payload: TaskCommentCreate,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = (
        db.query(Task)
        .filter(Task.id == task_id, Task.company_id == ctx.company_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    _ensure_task_access(db, ctx, task)

    comment = TaskComment(
        company_id=ctx.company_id,
        task_id=task_id,
        user_id=ctx.user.id,
        comment=payload.comment.strip(),
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return {
        "id": comment.id,
        "author_name": ctx.user.full_name,
        "comment": comment.comment,
        "created_at": comment.created_at.isoformat(),
    }
