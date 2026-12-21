from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import (
    CurrentUserContext,
    ROLE_ADMIN,
    ROLE_HR,
    ROLE_PM,
    require_roles,
)
from app.models.attendance import Attendance
from app.models.leave import LeaveRequest, LeaveType
from app.models.organization import Employee
from app.models.payroll import Payroll
from app.models.project import Project, Task
from app.models.system import AuditLog
from app.services.export_service import build_csv_bytes, build_excel_bytes

router = APIRouter(prefix="/api/reports", tags=["Reports & Exports"])


def _build_report_dataset(
    db: Session,
    company_id: int,
    report_type: str,
    start_date: Optional[date],
    end_date: Optional[date],
    department_id: Optional[int],
) -> tuple[str, list[str], list[list]]:
    emp_q = db.query(Employee).filter(Employee.company_id == company_id)
    if department_id is not None:
        emp_q = emp_q.filter(Employee.department_id == department_id)
    emps = emp_q.all()
    emp_map = {e.id: e for e in emps}
    emp_ids = list(emp_map.keys())

    if report_type == "employees":
        headers = ["Employee ID", "Full Name", "Email", "Phone", "Department", "Designation", "Joining Date", "Type", "Status"]
        rows = [
            [
                e.employee_code,
                e.full_name,
                e.email,
                e.phone or "",
                e.department.name if e.department else "",
                e.designation.title if e.designation else "",
                e.joining_date.isoformat() if e.joining_date else "",
                e.employment_type,
                e.employment_status,
            ]
            for e in emps
        ]
        return ("Employees Report", headers, rows)

    if report_type in ("attendance", "late_absent"):
        q = db.query(Attendance).filter(Attendance.company_id == company_id)
        if department_id is not None:
            q = q.filter(Attendance.employee_id.in_(emp_ids or [-1]))
        if start_date:
            q = q.filter(Attendance.attendance_date >= start_date)
        if end_date:
            q = q.filter(Attendance.attendance_date <= end_date)
        if report_type == "late_absent":
            q = q.filter(Attendance.status.in_(["late", "absent", "half_day"]))
        recs = q.order_by(Attendance.attendance_date.desc()).all()
        headers = ["Date", "Employee ID", "Employee Name", "Check In", "Check Out", "Method", "Status", "Late (min)", "Work (hrs)", "OT (min)"]
        rows = [
            [
                r.attendance_date.isoformat(),
                emp_map[r.employee_id].employee_code if r.employee_id in emp_map else "",
                emp_map[r.employee_id].full_name if r.employee_id in emp_map else "",
                r.check_in_time.strftime("%Y-%m-%d %H:%M") if r.check_in_time else "",
                r.check_out_time.strftime("%Y-%m-%d %H:%M") if r.check_out_time else "",
                r.check_in_method,
                r.status,
                r.late_minutes,
                round((r.work_minutes or 0) / 60.0, 2),
                r.overtime_minutes,
            ]
            for r in recs
        ]
        return ("Attendance Report", headers, rows)

    if report_type == "leaves":
        q = db.query(LeaveRequest).filter(LeaveRequest.company_id == company_id)
        if department_id is not None:
            q = q.filter(LeaveRequest.employee_id.in_(emp_ids or [-1]))
        if start_date:
            q = q.filter(LeaveRequest.start_date >= start_date)
        if end_date:
            q = q.filter(LeaveRequest.end_date <= end_date)
        lt_map = {t.id: t.name for t in db.query(LeaveType).filter(LeaveType.company_id == company_id).all()}
        recs = q.order_by(LeaveRequest.start_date.desc()).all()
        headers = ["Employee ID", "Employee Name", "Leave Type", "Start Date", "End Date", "Days", "Status", "Reason"]
        rows = [
            [
                emp_map[r.employee_id].employee_code if r.employee_id in emp_map else "",
                emp_map[r.employee_id].full_name if r.employee_id in emp_map else "",
                lt_map.get(r.leave_type_id, ""),
                r.start_date.isoformat(),
                r.end_date.isoformat(),
                float(r.total_days),
                r.status,
                r.reason,
            ]
            for r in recs
        ]
        return ("Leaves Report", headers, rows)

    if report_type == "payroll":
        q = db.query(Payroll).filter(Payroll.company_id == company_id)
        if department_id is not None:
            q = q.filter(Payroll.employee_id.in_(emp_ids or [-1]))
        recs = q.order_by(Payroll.pay_year.desc(), Payroll.pay_month.desc()).all()
        headers = ["Year", "Month", "Employee ID", "Employee Name", "Basic", "Allowances", "OT Pay", "Gross", "Deductions", "Net Salary", "Status"]
        rows = [
            [
                r.pay_year,
                r.pay_month,
                emp_map[r.employee_id].employee_code if r.employee_id in emp_map else "",
                emp_map[r.employee_id].full_name if r.employee_id in emp_map else "",
                float(r.basic_salary),
                float(r.total_allowances),
                float(r.overtime_pay),
                float(r.gross_salary),
                float(r.total_deductions),
                float(r.net_salary),
                r.status,
            ]
            for r in recs
        ]
        return ("Payroll Report", headers, rows)

    if report_type == "projects":
        projs = db.query(Project).filter(Project.company_id == company_id).all()
        headers = ["Project Code", "Name", "Status", "Priority", "Start Date", "End Date", "Progress %"]
        rows = [
            [
                p.code or "",
                p.name,
                p.status,
                p.priority,
                p.start_date.isoformat(),
                p.end_date.isoformat() if p.end_date else "",
                p.progress_percent,
            ]
            for p in projs
        ]
        return ("Projects Report", headers, rows)

    if report_type == "tasks":
        proj_map = {p.id: p.name for p in db.query(Project).filter(Project.company_id == company_id).all()}
        tq = db.query(Task).filter(Task.company_id == company_id)
        if department_id is not None:
            tq = tq.filter(Task.assignee_id.in_(emp_ids or [-1]))
        tasks = tq.all()
        headers = ["Project", "Task Title", "Assignee", "Priority", "Status", "Progress %", "Due Date"]
        rows = [
            [
                proj_map.get(t.project_id, ""),
                t.title,
                emp_map[t.assignee_id].full_name if t.assignee_id in emp_map else "",
                t.priority,
                t.status,
                t.progress_percent,
                t.due_date.isoformat() if t.due_date else "",
            ]
            for t in tasks
        ]
        return ("Tasks Report", headers, rows)

    raise HTTPException(status_code=400, detail=f"Unsupported report type: {report_type}")


@router.get("/{report_type}")
def preview_report(
    report_type: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    department_id: Optional[int] = None,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR, ROLE_PM)),
    db: Session = Depends(get_db),
):
    if report_type == "payroll" and not ctx.has_role(ROLE_ADMIN, ROLE_HR):
        raise HTTPException(status_code=403, detail="Only HR or Admin can access payroll reports.")

    title, headers, rows = _build_report_dataset(
        db, ctx.company_id, report_type, start_date, end_date, department_id
    )
    return {"title": title, "headers": headers, "rows": rows, "count": len(rows)}


@router.get("/{report_type}/export")
def export_report(
    report_type: str,
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    department_id: Optional[int] = None,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR, ROLE_PM)),
    db: Session = Depends(get_db),
):
    if report_type == "payroll" and not ctx.has_role(ROLE_ADMIN, ROLE_HR):
        raise HTTPException(status_code=403, detail="Only HR or Admin can export payroll reports.")

    title, headers, rows = _build_report_dataset(
        db, ctx.company_id, report_type, start_date, end_date, department_id
    )
    if format == "xlsx":
        content = build_excel_bytes(title, headers, rows)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ext = "xlsx"
    else:
        content = build_csv_bytes(headers, rows)
        media = "text/csv; charset=utf-8"
        ext = "csv"

    filename = f"{report_type}_report.{ext}"
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/audit/logs")
def list_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.company_id == ctx.company_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": l.id,
            "user_id": l.user_id,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "ip_address": l.ip_address,
            "details": l.details_json or {},
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]
