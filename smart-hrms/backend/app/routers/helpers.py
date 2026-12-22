from __future__ import annotations

import secrets
import string
from datetime import datetime, time
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.core.dependencies import ROLE_ADMIN, ROLE_EMPLOYEE, ROLE_HR, ROLE_PM
from app.models.auth import Permission, Role, User
from app.models.company import Company
from app.models.leave import LeaveBalance, LeaveType
from app.models.organization import Employee

ROLE_DEFINITIONS = [
    (ROLE_ADMIN, "Admin", "Complete administrative access within assigned company workspace"),
    (ROLE_HR, "HR Manager", "Manage employees, attendance, biometrics, leaves, payroll, and HR reports"),
    (ROLE_PM, "Project Manager", "Manage projects, teams, tasks, deadlines, and team availability"),
    (ROLE_EMPLOYEE, "Employee", "Personal dashboard, face attendance, leaves, payslips, and assigned tasks"),
]

PERMISSION_DEFINITIONS = [
    ("company.manage", "company", "Manage company settings and users"),
    ("departments.manage", "organization", "Manage departments and designations"),
    ("employees.view", "employees", "View employee directory"),
    ("employees.manage", "employees", "Create, edit, and deactivate employees"),
    ("face.status.view", "biometric", "View face registration status"),
    ("face.manage", "biometric", "Manage/revoke employee face registrations"),
    ("attendance.view", "attendance", "View attendance records"),
    ("attendance.manage", "attendance", "Manage attendance corrections and manual entries"),
    ("leaves.manage", "leaves", "Manage leave types and approve/reject leaves"),
    ("payroll.view", "payroll", "View payroll and salary information"),
    ("payroll.manage", "payroll", "Process and approve payroll"),
    ("projects.view", "projects", "View projects and tasks"),
    ("projects.manage", "projects", "Create and manage projects and tasks"),
    ("reports.view", "reports", "View and export reports"),
    ("announcements.manage", "notifications", "Post company announcements"),
    ("audit.view", "security", "View company audit logs"),
]

ROLE_PERMISSIONS_MAP = {
    ROLE_ADMIN: [code for code, _, _ in PERMISSION_DEFINITIONS],
    ROLE_HR: [
        "departments.manage",
        "employees.view",
        "employees.manage",
        "face.status.view",
        "face.manage",
        "attendance.view",
        "attendance.manage",
        "leaves.manage",
        "payroll.view",
        "payroll.manage",
        "projects.view",
        "reports.view",
        "announcements.manage",
    ],
    ROLE_PM: [
        "employees.view",
        "attendance.view",
        "projects.view",
        "projects.manage",
        "reports.view",
    ],
    ROLE_EMPLOYEE: [],
}

DEFAULT_LEAVE_TYPES = [
    ("Casual Leave", "CL", 12, True, 2, "General casual time off"),
    ("Sick Leave", "SL", 10, True, 0, "Medical and health recovery leave"),
    ("Earned Leave", "EL", 15, True, 5, "Annual earned vacation leave"),
    ("Unpaid Leave", "UL", 30, False, 0, "Loss-of-pay leave when balance is exhausted"),
]


def ensure_roles_and_permissions(db: Session) -> dict[str, Role]:
    existing_perms = {p.code: p for p in db.query(Permission).all()}
    for code, module, desc in PERMISSION_DEFINITIONS:
        if code not in existing_perms:
            perm = Permission(code=code, module=module, description=desc)
            db.add(perm)
            db.flush()
            existing_perms[code] = perm

    existing_roles = {r.name: r for r in db.query(Role).all()}
    for name, display_name, desc in ROLE_DEFINITIONS:
        role = existing_roles.get(name)
        if not role:
            role = Role(name=name, display_name=display_name, description=desc)
            db.add(role)
            db.flush()
            existing_roles[name] = role
        target_codes = set(ROLE_PERMISSIONS_MAP.get(name, []))
        current_codes = {p.code for p in role.permissions}
        for code in target_codes - current_codes:
            role.permissions.append(existing_perms[code])

    db.flush()
    return existing_roles


def generate_company_code(name: str, db: Session) -> str:
    prefix = "".join(ch for ch in name.upper() if ch.isalnum())[:4] or "CMP"
    for _ in range(20):
        suffix = "".join(secrets.choice(string.digits) for _ in range(4))
        code = f"{prefix}-{suffix}"
        if not db.query(Company.id).filter(Company.company_code == code).first():
            return code
    return f"CMP-{secrets.token_hex(4).upper()}"


def provision_default_leave_types(db: Session, company_id: int) -> list[LeaveType]:
    existing = {
        lt.code: lt
        for lt in db.query(LeaveType).filter(LeaveType.company_id == company_id).all()
    }
    result: list[LeaveType] = list(existing.values())
    for name, code, quota, is_paid, carry, desc in DEFAULT_LEAVE_TYPES:
        if code not in existing:
            lt = LeaveType(
                company_id=company_id,
                name=name,
                code=code,
                annual_quota=quota,
                is_paid=is_paid,
                carry_forward_limit=carry,
                description=desc,
            )
            db.add(lt)
            db.flush()
            result.append(lt)
    return result


def ensure_employee_leave_balances(
    db: Session, company_id: int, employee_id: int, year: int
) -> None:
    leave_types = (
        db.query(LeaveType)
        .filter(LeaveType.company_id == company_id, LeaveType.is_active.is_(True))
        .all()
    )
    existing = {
        lb.leave_type_id
        for lb in db.query(LeaveBalance)
        .filter(
            LeaveBalance.company_id == company_id,
            LeaveBalance.employee_id == employee_id,
            LeaveBalance.year == year,
        )
        .all()
    }
    for lt in leave_types:
        if lt.id not in existing:
            db.add(
                LeaveBalance(
                    company_id=company_id,
                    employee_id=employee_id,
                    leave_type_id=lt.id,
                    year=year,
                    allocated_days=Decimal(str(lt.annual_quota)),
                    used_days=Decimal("0.0"),
                    pending_days=Decimal("0.0"),
                )
            )
    db.flush()


def serialize_user(user: User, company: Company, employee: Optional[Employee] = None) -> dict:
    roles = sorted(
        {
            ur.role.name
            for ur in user.user_roles
            if ur.company_id == user.company_id and ur.role is not None
        }
    )
    primary = ROLE_EMPLOYEE
    for pref in (ROLE_ADMIN, ROLE_HR, ROLE_PM, ROLE_EMPLOYEE):
        if pref in roles:
            primary = pref
            break
    return {
        "id": user.id,
        "company_id": user.company_id,
        "company_code": company.company_code,
        "company_name": company.name,
        "email": user.email,
        "full_name": user.full_name,
        "status": user.status,
        "is_active": user.is_active,
        "is_activated": user.is_activated,
        "roles": roles,
        "primary_role": primary,
        "employee_id": employee.id if employee else None,
        "employee_code": employee.employee_code if employee else None,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
    }


def serialize_employee(emp: Employee, include_history: bool = False) -> dict:
    data = {
        "id": emp.id,
        "company_id": emp.company_id,
        "user_id": emp.user_id,
        "employee_code": emp.employee_code,
        "full_name": emp.full_name,
        "email": emp.email,
        "phone": emp.phone,
        "date_of_birth": emp.date_of_birth.isoformat() if emp.date_of_birth else None,
        "gender": emp.gender,
        "address": emp.address,
        "department_id": emp.department_id,
        "department_name": emp.department.name if emp.department else None,
        "designation_id": emp.designation_id,
        "designation_title": emp.designation.title if emp.designation else None,
        "joining_date": emp.joining_date.isoformat() if emp.joining_date else None,
        "employment_type": emp.employment_type,
        "employment_status": emp.employment_status,
        "reporting_manager_id": emp.reporting_manager_id,
        "profile_photo_url": f"/{emp.profile_photo_path.lstrip('/')}" if emp.profile_photo_path else None,
        "emergency_contact": emp.emergency_contact,
        "created_at": emp.created_at.isoformat() if emp.created_at else None,
    }
    if include_history:
        data["employment_history"] = emp.employment_history_json or []
    return data


def compute_attendance_metrics(
    company: Company,
    check_in_time: Optional[datetime],
    check_out_time: Optional[datetime],
) -> tuple[str, int, int, int, int]:
    """Return (status, late_minutes, early_departure_minutes, work_minutes, overtime_minutes)."""
    if not check_in_time:
        return ("absent", 0, 0, 0, 0)

    ws: time = company.work_start_time
    we: time = company.work_end_time
    grace = int(company.grace_period_minutes or 0)
    ot_after = int(company.overtime_after_minutes or 480)

    sched_start = check_in_time.replace(hour=ws.hour, minute=ws.minute, second=0, microsecond=0)
    sched_end = check_in_time.replace(hour=we.hour, minute=we.minute, second=0, microsecond=0)

    late_minutes = max(0, int((check_in_time - sched_start).total_seconds() // 60) - grace)
    status = "late" if late_minutes > 0 else "present"

    work_minutes = 0
    overtime_minutes = 0
    early_departure_minutes = 0

    if check_out_time and check_out_time > check_in_time:
        work_minutes = int((check_out_time - check_in_time).total_seconds() // 60)
        overtime_minutes = max(0, work_minutes - ot_after)
        if check_out_time < sched_end:
            early_departure_minutes = int((sched_end - check_out_time).total_seconds() // 60)
        if work_minutes < 240:
            status = "half_day"

    return (status, late_minutes, early_departure_minutes, work_minutes, overtime_minutes)
