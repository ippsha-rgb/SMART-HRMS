from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends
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
from app.models.attendance import Attendance, AttendanceCorrection
from app.models.auth import User
from app.models.biometric import FaceProfile
from app.models.leave import LeaveBalance, LeaveRequest, LeaveType
from app.models.organization import Department, Employee
from app.models.payroll import Payroll
from app.models.project import Project, ProjectMember, Task
from app.models.system import AuditLog, Notification

router = APIRouter(prefix="/api/dashboards", tags=["Dashboards & Analytics"])


def _dept_distribution(db: Session, company_id: int) -> list[dict]:
    depts = db.query(Department).filter(Department.company_id == company_id).all()
    counts: dict[int, int] = {}
    for (did,) in (
        db.query(Employee.department_id)
        .filter(Employee.company_id == company_id, Employee.employment_status != "inactive")
        .all()
    ):
        if did:
            counts[did] = counts.get(did, 0) + 1
    return [{"name": d.name, "count": counts.get(d.id, 0)} for d in depts]


def _attendance_trend(db: Session, company_id: int, days: int = 14) -> list[dict]:
    today = utc_now().date()
    start = today - timedelta(days=days - 1)
    records = (
        db.query(Attendance)
        .filter(
            Attendance.company_id == company_id,
            Attendance.attendance_date >= start,
            Attendance.attendance_date <= today,
        )
        .all()
    )
    by_day: dict[str, dict] = {}
    for i in range(days):
        d = start + timedelta(days=i)
        by_day[d.isoformat()] = {"date": d.isoformat(), "label": d.strftime("%b %d"), "present": 0, "late": 0, "on_leave": 0}
    for r in records:
        key = r.attendance_date.isoformat()
        if key not in by_day:
            continue
        if r.status == "present":
            by_day[key]["present"] += 1
        elif r.status == "late":
            by_day[key]["late"] += 1
        elif r.status == "on_leave":
            by_day[key]["on_leave"] += 1
    return list(by_day.values())


@router.get("/admin")
def admin_dashboard(
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    today = utc_now().date()
    active_emps = (
        db.query(Employee)
        .filter(Employee.company_id == ctx.company_id, Employee.employment_status != "inactive")
        .count()
    )
    total_depts = (
        db.query(Department)
        .filter(Department.company_id == ctx.company_id, Department.is_active.is_(True))
        .count()
    )
    today_att = (
        db.query(Attendance)
        .filter(Attendance.company_id == ctx.company_id, Attendance.attendance_date == today)
        .all()
    )
    present_today = sum(1 for a in today_att if a.status in ("present", "late", "half_day"))
    on_leave_today = sum(1 for a in today_att if a.status == "on_leave")
    absent_today = max(0, active_emps - present_today - on_leave_today)
    pending_leaves = (
        db.query(LeaveRequest)
        .filter(LeaveRequest.company_id == ctx.company_id, LeaveRequest.status == "pending")
        .count()
    )
    pending_corrections = (
        db.query(AttendanceCorrection)
        .filter(AttendanceCorrection.company_id == ctx.company_id, AttendanceCorrection.status == "pending")
        .count()
    )
    pending_activations = (
        db.query(User)
        .filter(User.company_id == ctx.company_id, User.is_activated.is_(False), User.is_active.is_(True))
        .count()
    )
    face_registered_count = (
        db.query(FaceProfile)
        .filter(FaceProfile.company_id == ctx.company_id, FaceProfile.registration_status == "registered")
        .count()
    )
    face_rate = round((face_registered_count / active_emps) * 100) if active_emps else 0
    projects = db.query(Project).filter(Project.company_id == ctx.company_id).all()
    active_projects = sum(1 for p in projects if p.status in ("planning", "active"))
    avg_progress = round(sum(p.progress_percent for p in projects) / len(projects)) if projects else 0

    payroll_rows = (
        db.query(Payroll)
        .filter(
            Payroll.company_id == ctx.company_id,
            Payroll.pay_month == today.month,
            Payroll.pay_year == today.year,
        )
        .all()
    )
    payroll_total = float(sum(p.net_salary for p in payroll_rows))
    recent_audits = (
        db.query(AuditLog)
        .filter(AuditLog.company_id == ctx.company_id)
        .order_by(AuditLog.created_at.desc())
        .limit(8)
        .all()
    )

    return {
        "kpis": {
            "total_employees": active_emps,
            "total_departments": total_depts,
            "present_today": present_today,
            "absent_today": absent_today,
            "pending_leaves": pending_leaves,
            "pending_corrections": pending_corrections,
            "pending_activations": pending_activations,
            "face_enrollment_rate_pct": face_rate,
            "active_projects": active_projects,
            "project_completion_avg": avg_progress,
            "payroll_this_month": payroll_total,
            "currency": ctx.company.currency,
        },
        "department_distribution": _dept_distribution(db, ctx.company_id),
        "attendance_trend": _attendance_trend(db, ctx.company_id, 14),
        "project_statuses": {
            "planning": sum(1 for p in projects if p.status == "planning"),
            "active": sum(1 for p in projects if p.status == "active"),
            "on_hold": sum(1 for p in projects if p.status == "on_hold"),
            "completed": sum(1 for p in projects if p.status == "completed"),
        },
        "recent_activity": [
            {
                "action": a.action,
                "entity_type": a.entity_type,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in recent_audits
        ],
    }


@router.get("/hr")
def hr_dashboard(
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    today = utc_now().date()
    active_emps = (
        db.query(Employee)
        .filter(Employee.company_id == ctx.company_id, Employee.employment_status != "inactive")
        .count()
    )
    today_att = (
        db.query(Attendance)
        .filter(Attendance.company_id == ctx.company_id, Attendance.attendance_date == today)
        .all()
    )
    present = sum(1 for a in today_att if a.status in ("present", "half_day"))
    late = sum(1 for a in today_att if a.status == "late")
    on_leave = sum(1 for a in today_att if a.status == "on_leave")
    absent = max(0, active_emps - present - late - on_leave)

    pending_leaves = (
        db.query(LeaveRequest)
        .filter(LeaveRequest.company_id == ctx.company_id, LeaveRequest.status == "pending")
        .count()
    )
    pending_corrections = (
        db.query(AttendanceCorrection)
        .filter(AttendanceCorrection.company_id == ctx.company_id, AttendanceCorrection.status == "pending")
        .count()
    )
    pending_activations = (
        db.query(User)
        .filter(User.company_id == ctx.company_id, User.is_activated.is_(False), User.is_active.is_(True))
        .count()
    )
    probation_count = (
        db.query(Employee)
        .filter(Employee.company_id == ctx.company_id, Employee.employment_status == "probation")
        .count()
    )
    face_profiles = db.query(FaceProfile).filter(FaceProfile.company_id == ctx.company_id).all()
    face_summary = {
        "registered": sum(1 for f in face_profiles if f.registration_status == "registered"),
        "pending": sum(1 for f in face_profiles if f.registration_status == "pending"),
        "not_registered": sum(1 for f in face_profiles if f.registration_status == "not_registered"),
        "verification_failed": sum(1 for f in face_profiles if f.registration_status == "verification_failed"),
        "revoked": sum(1 for f in face_profiles if f.registration_status == "revoked"),
    }
    attendance_rate = round(((present + late) / active_emps) * 100) if active_emps else 0
    face_rate = round((face_summary["registered"] / active_emps) * 100) if active_emps else 0

    week_ahead = today + timedelta(days=7)
    upcoming_leave_rows = (
        db.query(LeaveRequest)
        .filter(
            LeaveRequest.company_id == ctx.company_id,
            LeaveRequest.status == "approved",
            LeaveRequest.start_date <= week_ahead,
            LeaveRequest.end_date >= today,
        )
        .order_by(LeaveRequest.start_date.asc())
        .limit(8)
        .all()
    )
    emp_name_map = {
        eid: fname
        for eid, fname in db.query(Employee.id, Employee.full_name)
        .filter(Employee.company_id == ctx.company_id)
        .all()
    }
    lt_name_map = {
        tid: tname
        for tid, tname in db.query(LeaveType.id, LeaveType.name)
        .filter(LeaveType.company_id == ctx.company_id)
        .all()
    }

    recent_emps = (
        db.query(Employee)
        .filter(Employee.company_id == ctx.company_id)
        .order_by(Employee.created_at.desc())
        .limit(6)
        .all()
    )
    return {
        "kpis": {
            "total_employees": active_emps,
            "present_today": present + late,
            "late_today": late,
            "absent_today": absent,
            "on_leave_today": on_leave,
            "pending_leaves": pending_leaves,
            "pending_corrections": pending_corrections,
            "pending_activations": pending_activations,
            "probation_count": probation_count,
            "attendance_rate_pct": attendance_rate,
            "face_enrollment_rate_pct": face_rate,
            "face_registered": face_summary["registered"],
        },
        "face_summary": face_summary,
        "upcoming_leaves": [
            {
                "employee_name": emp_name_map.get(lr.employee_id, "Employee"),
                "leave_type": lt_name_map.get(lr.leave_type_id, "Leave"),
                "start_date": lr.start_date.isoformat(),
                "end_date": lr.end_date.isoformat(),
                "total_days": float(lr.total_days),
            }
            for lr in upcoming_leave_rows
        ],
        "department_distribution": _dept_distribution(db, ctx.company_id),
        "attendance_trend": _attendance_trend(db, ctx.company_id, 14),
        "recent_employees": [
            {
                "employee_code": e.employee_code,
                "full_name": e.full_name,
                "department_name": e.department.name if e.department else "-",
                "joining_date": e.joining_date.isoformat() if e.joining_date else None,
                "employment_status": e.employment_status,
            }
            for e in recent_emps
        ],
    }


@router.get("/pm")
def pm_dashboard(
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_PM, ROLE_HR)),
    db: Session = Depends(get_db),
):
    today = utc_now().date()
    projects = db.query(Project).filter(Project.company_id == ctx.company_id).all()
    tasks = db.query(Task).filter(Task.company_id == ctx.company_id).all()
    assigned_members = (
        db.query(ProjectMember.employee_id)
        .filter(ProjectMember.company_id == ctx.company_id)
        .distinct()
        .count()
    )
    overdue_tasks = sum(
        1 for t in tasks if t.due_date and t.due_date < today and t.status != "completed"
    )
    return {
        "kpis": {
            "active_projects": sum(1 for p in projects if p.status in ("planning", "active")),
            "assigned_employees": assigned_members,
            "total_tasks": len(tasks),
            "completed_tasks": sum(1 for t in tasks if t.status == "completed"),
            "pending_tasks": sum(1 for t in tasks if t.status != "completed"),
            "overdue_tasks": overdue_tasks,
        },
        "task_status_breakdown": {
            "todo": sum(1 for t in tasks if t.status == "todo"),
            "in_progress": sum(1 for t in tasks if t.status == "in_progress"),
            "in_review": sum(1 for t in tasks if t.status == "in_review"),
            "completed": sum(1 for t in tasks if t.status == "completed"),
        },
        "projects_progress": [
            {"name": p.name, "progress": p.progress_percent, "status": p.status}
            for p in projects[:10]
        ],
    }


@router.get("/employee")
def employee_dashboard(
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = utc_now().date()
    emp = ctx.employee
    if not emp:
        return {"kpis": {}, "today_attendance": None, "leave_balances": [], "my_tasks": [], "notifications": []}

    today_att = (
        db.query(Attendance)
        .filter(
            Attendance.company_id == ctx.company_id,
            Attendance.employee_id == emp.id,
            Attendance.attendance_date == today,
        )
        .first()
    )
    month_start = date(today.year, today.month, 1)
    month_att = (
        db.query(Attendance)
        .filter(
            Attendance.company_id == ctx.company_id,
            Attendance.employee_id == emp.id,
            Attendance.attendance_date >= month_start,
        )
        .all()
    )
    fp = (
        db.query(FaceProfile)
        .filter(FaceProfile.company_id == ctx.company_id, FaceProfile.employee_id == emp.id)
        .first()
    )
    lt_map = {t.id: t for t in db.query(LeaveType).filter(LeaveType.company_id == ctx.company_id).all()}
    balances = (
        db.query(LeaveBalance)
        .filter(
            LeaveBalance.company_id == ctx.company_id,
            LeaveBalance.employee_id == emp.id,
            LeaveBalance.year == today.year,
        )
        .all()
    )
    total_leave_remaining = sum(float(b.allocated_days - b.used_days - b.pending_days) for b in balances)

    my_tasks = (
        db.query(Task)
        .filter(Task.company_id == ctx.company_id, Task.assignee_id == emp.id)
        .order_by(Task.due_date.asc())
        .all()
    )
    pending_tasks = sum(1 for t in my_tasks if t.status != "completed")
    my_projects_count = (
        db.query(ProjectMember.project_id)
        .filter(ProjectMember.company_id == ctx.company_id, ProjectMember.employee_id == emp.id)
        .distinct()
        .count()
    )
    unread_notifs = (
        db.query(Notification)
        .filter(
            Notification.company_id == ctx.company_id,
            Notification.user_id == ctx.user.id,
            Notification.is_read.is_(False),
        )
        .count()
    )
    recent_notifs = (
        db.query(Notification)
        .filter(Notification.company_id == ctx.company_id, Notification.user_id == ctx.user.id)
        .order_by(Notification.created_at.desc())
        .limit(5)
        .all()
    )
    return {
        "kpis": {
            "present_this_month": sum(1 for a in month_att if a.status in ("present", "late", "half_day")),
            "leave_balance_total": round(total_leave_remaining, 1),
            "assigned_projects": my_projects_count,
            "pending_tasks": pending_tasks,
            "unread_notifications": unread_notifs,
            "face_status": fp.registration_status if fp else "not_registered",
        },
        "today_attendance": {
            "check_in_time": today_att.check_in_time.isoformat() if (today_att and today_att.check_in_time) else None,
            "check_out_time": today_att.check_out_time.isoformat() if (today_att and today_att.check_out_time) else None,
            "status": today_att.status if today_att else "not_marked",
        },
        "leave_balances": [
            {
                "name": lt_map[b.leave_type_id].name if b.leave_type_id in lt_map else "Leave",
                "remaining": float(b.allocated_days - b.used_days - b.pending_days),
                "allocated": float(b.allocated_days),
            }
            for b in balances
        ],
        "my_tasks": [
            {
                "id": t.id,
                "title": t.title,
                "status": t.status,
                "priority": t.priority,
                "due_date": t.due_date.isoformat() if t.due_date else None,
                "progress_percent": t.progress_percent,
            }
            for t in my_tasks[:8]
        ],
        "notifications": [
            {"id": n.id, "title": n.title, "message": n.message, "is_read": n.is_read, "created_at": n.created_at.isoformat()}
            for n in recent_notifs
        ],
    }
