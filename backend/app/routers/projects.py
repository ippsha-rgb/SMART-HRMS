from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.dependencies import (
    CurrentUserContext,
    ROLE_ADMIN,
    ROLE_HR,
    ROLE_PM,
    get_current_user,
    require_roles,
)
from app.core.rate_limit import get_client_ip
from app.models.organization import Employee
from app.models.project import Project, ProjectMember, Task
from app.schemas.operations import ProjectCreate, ProjectMemberAdd, ProjectUpdate
from app.services.notification_service import notify_user

router = APIRouter(prefix="/api/projects", tags=["Project Management"])


def recalc_project_progress(db: Session, project_id: int) -> int:
    tasks = db.query(Task).filter(Task.project_id == project_id).all()
    if not tasks:
        return 0
    avg = round(sum(t.progress_percent for t in tasks) / len(tasks))
    proj = db.query(Project).filter(Project.id == project_id).first()
    if proj:
        proj.progress_percent = avg
    return avg


def _serialize_project(p: Project, emp_map: dict[int, Employee], members_map: dict[int, list], task_stats: dict[int, dict]) -> dict:
    pm = emp_map.get(p.project_manager_id) if p.project_manager_id else None
    ts = task_stats.get(p.id, {"total": 0, "completed": 0, "overdue": 0})
    return {
        "id": p.id,
        "name": p.name,
        "code": p.code,
        "description": p.description,
        "project_manager_id": p.project_manager_id,
        "project_manager_name": pm.full_name if pm else None,
        "start_date": p.start_date.isoformat(),
        "end_date": p.end_date.isoformat() if p.end_date else None,
        "status": p.status,
        "priority": p.priority,
        "progress_percent": p.progress_percent,
        "members": members_map.get(p.id, []),
        "task_stats": ts,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


@router.get("")
def list_projects(
    status_filter: Optional[str] = Query(None, alias="status"),
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from datetime import date

    q = db.query(Project).filter(Project.company_id == ctx.company_id)
    if status_filter:
        q = q.filter(Project.status == status_filter)

    if not ctx.has_role(ROLE_ADMIN, ROLE_HR, ROLE_PM):
        if not ctx.employee:
            return []
        member_proj_ids = [
            pm.project_id
            for pm in db.query(ProjectMember)
            .filter(
                ProjectMember.company_id == ctx.company_id,
                ProjectMember.employee_id == ctx.employee.id,
            )
            .all()
        ]
        assigned_proj_ids = [
            t.project_id
            for t in db.query(Task.project_id)
            .filter(Task.company_id == ctx.company_id, Task.assignee_id == ctx.employee.id)
            .distinct()
            .all()
        ]
        allowed_ids = list(set(member_proj_ids + assigned_proj_ids))
        q = q.filter(Project.id.in_(allowed_ids or [-1]))

    projects = q.order_by(Project.created_at.desc()).all()
    emp_map = {e.id: e for e in db.query(Employee).filter(Employee.company_id == ctx.company_id).all()}

    members_map: dict[int, list] = {}
    for m in db.query(ProjectMember).filter(ProjectMember.company_id == ctx.company_id).all():
        emp = emp_map.get(m.employee_id)
        if emp:
            members_map.setdefault(m.project_id, []).append(
                {
                    "id": m.id,
                    "employee_id": emp.id,
                    "employee_code": emp.employee_code,
                    "full_name": emp.full_name,
                    "role_in_project": m.role_in_project,
                }
            )

    from app.core.security import utc_now
    today = utc_now().date()
    task_stats: dict[int, dict] = {}
    for t in db.query(Task).filter(Task.company_id == ctx.company_id).all():
        s = task_stats.setdefault(t.project_id, {"total": 0, "completed": 0, "overdue": 0})
        s["total"] += 1
        if t.status == "completed":
            s["completed"] += 1
        elif t.due_date and t.due_date < today:
            s["overdue"] += 1

    return [_serialize_project(p, emp_map, members_map, task_stats) for p in projects]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_PM, ROLE_HR)),
    db: Session = Depends(get_db),
):
    pm_id = payload.project_manager_id
    if pm_id is not None:
        if not db.query(Employee.id).filter(
            Employee.id == pm_id, Employee.company_id == ctx.company_id
        ).first():
            raise HTTPException(status_code=404, detail="Project manager not found in your company.")
    elif ctx.has_role(ROLE_PM) and ctx.employee:
        pm_id = ctx.employee.id

    proj = Project(
        company_id=ctx.company_id,
        name=payload.name.strip(),
        code=payload.code.strip().upper() if payload.code else None,
        description=payload.description,
        project_manager_id=pm_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        status=payload.status,
        priority=payload.priority,
        progress_percent=payload.progress_percent,
        created_by_user_id=ctx.user.id,
    )
    db.add(proj)
    db.flush()

    if pm_id:
        db.add(
            ProjectMember(
                company_id=ctx.company_id,
                project_id=proj.id,
                employee_id=pm_id,
                role_in_project="Project Manager",
            )
        )

    log_audit(
        db,
        action="project.created",
        entity_type="project",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=proj.id,
        ip_address=get_client_ip(request),
        details={"name": proj.name},
    )
    db.commit()
    db.refresh(proj)
    return {"id": proj.id, "name": proj.name, "status": proj.status}


@router.put("/{project_id}")
def update_project(
    project_id: int,
    payload: ProjectUpdate,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_PM, ROLE_HR)),
    db: Session = Depends(get_db),
):
    proj = (
        db.query(Project)
        .filter(Project.id == project_id, Project.company_id == ctx.company_id)
        .first()
    )
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(proj, k, v)
    db.commit()
    db.refresh(proj)
    return {"id": proj.id, "name": proj.name, "status": proj.status, "progress_percent": proj.progress_percent}


@router.post("/{project_id}/members", status_code=status.HTTP_201_CREATED)
def add_project_member(
    project_id: int,
    payload: ProjectMemberAdd,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_PM, ROLE_HR)),
    db: Session = Depends(get_db),
):
    proj = (
        db.query(Project)
        .filter(Project.id == project_id, Project.company_id == ctx.company_id)
        .first()
    )
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")

    emp = (
        db.query(Employee)
        .filter(Employee.id == payload.employee_id, Employee.company_id == ctx.company_id)
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found in your company.")

    existing = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == proj.id, ProjectMember.employee_id == emp.id)
        .first()
    )
    if existing:
        existing.role_in_project = payload.role_in_project
    else:
        db.add(
            ProjectMember(
                company_id=ctx.company_id,
                project_id=proj.id,
                employee_id=emp.id,
                role_in_project=payload.role_in_project,
            )
        )

    if emp.user_id:
        notify_user(
            db,
            company_id=ctx.company_id,
            user_id=emp.user_id,
            title=f"Added to Project: {proj.name}",
            message=f"You have been assigned to {proj.name} as {payload.role_in_project}.",
            category="project",
            link="projects",
        )
    db.commit()
    return {"message": f"{emp.full_name} assigned to {proj.name}."}


@router.delete("/{project_id}/members/{employee_id}")
def remove_project_member(
    project_id: int,
    employee_id: int,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_PM, ROLE_HR)),
    db: Session = Depends(get_db),
):
    db.query(ProjectMember).filter(
        ProjectMember.company_id == ctx.company_id,
        ProjectMember.project_id == project_id,
        ProjectMember.employee_id == employee_id,
    ).delete()
    db.commit()
    return {"message": "Member removed from project."}
