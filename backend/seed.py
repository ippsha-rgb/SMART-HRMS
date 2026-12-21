"""
Idempotent seed script for Smart HRMS.
Creates RBAC roles/permissions and two isolated demo company workspaces
(Acme Corp & NovaTech Ltd) with Admin, HR Manager, Project Manager, and Employee accounts.

Usage:
    python backend/seed.py
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.core.database import Base, SessionLocal, engine
from app.core.dependencies import ROLE_ADMIN, ROLE_EMPLOYEE, ROLE_HR, ROLE_PM
from app.core.security import hash_password, utc_now
from app.models import *  # noqa: F401,F403
from app.routers.helpers import (
    ensure_employee_leave_balances,
    ensure_roles_and_permissions,
    provision_default_leave_types,
)
from app.services.compreface import build_subject_id


def _seed_company(db, roles, *, code: str, name: str, domain: str, currency: str, demo_pw: str):
    company = db.query(Company).filter(Company.company_code == code).first()
    if company:
        print(f"[SKIP] Company {code} already exists.")
        return company

    company = Company(
        company_code=code,
        name=name,
        industry="Technology",
        email=f"info@{domain}",
        phone="+1-555-0100",
        currency=currency,
        timezone="UTC",
        compreface_base_url="http://localhost:8001",
    )
    db.add(company)
    db.flush()

    dept_eng = Department(company_id=company.id, name="Engineering", code="ENG")
    dept_hr = Department(company_id=company.id, name="Human Resources", code="HR")
    dept_ops = Department(company_id=company.id, name="Operations", code="OPS")
    db.add_all([dept_eng, dept_hr, dept_ops])
    db.flush()

    d_admin = Designation(company_id=company.id, department_id=dept_ops.id, title="Company Admin", level="Executive")
    d_hr = Designation(company_id=company.id, department_id=dept_hr.id, title="HR Manager", level="Manager")
    d_pm = Designation(company_id=company.id, department_id=dept_eng.id, title="Project Manager", level="Manager")
    d_swe = Designation(company_id=company.id, department_id=dept_eng.id, title="Software Engineer", level="Mid")
    db.add_all([d_admin, d_hr, d_pm, d_swe])
    db.flush()

    provision_default_leave_types(db, company.id)

    people = [
        ("EMP-001", f"Admin User ({name})", f"admin@{domain}", ROLE_ADMIN, dept_ops, d_admin, Decimal("8500")),
        ("EMP-002", f"Maya HR ({name})", f"hr@{domain}", ROLE_HR, dept_hr, d_hr, Decimal("6500")),
        ("EMP-003", f"Liam PM ({name})", f"pm@{domain}", ROLE_PM, dept_eng, d_pm, Decimal("7200")),
        ("EMP-004", f"Arjun Patel ({name})", f"employee@{domain}", ROLE_EMPLOYEE, dept_eng, d_swe, Decimal("5400")),
    ]
    created_emps = []
    today = utc_now().date()
    for emp_code, full_name, email, role_name, dept, desig, basic in people:
        user = User(
            company_id=company.id,
            email=email,
            full_name=full_name,
            password_hash=hash_password(demo_pw),
            status="active",
            is_active=True,
            is_activated=True,
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=roles[role_name].id, company_id=company.id))

        emp = Employee(
            company_id=company.id,
            user_id=user.id,
            employee_code=emp_code,
            full_name=full_name,
            email=email,
            phone="+1-555-0199",
            department_id=dept.id,
            designation_id=desig.id,
            joining_date=today - timedelta(days=120),
            employment_type="full_time",
            employment_status="active",
            employment_history_json=[{"event": "Onboarded", "date": (today - timedelta(days=120)).isoformat()}],
        )
        db.add(emp)
        db.flush()
        db.add(
            FaceProfile(
                company_id=company.id,
                employee_id=emp.id,
                compreface_subject_id=build_subject_id(company.id, emp_code),
                registration_status="not_registered",
                hr_authorized=True,
                consent_given=False,
            )
        )
        db.add(
            SalaryStructure(
                company_id=company.id,
                employee_id=emp.id,
                basic_salary=basic,
                hra_allowance=Decimal("1000"),
                transport_allowance=Decimal("300"),
                other_allowances=Decimal("200"),
                tax_deduction=Decimal("500"),
                pf_deduction=Decimal("300"),
                other_deductions=Decimal("0"),
                overtime_hourly_rate=Decimal("35"),
                currency=currency,
                effective_from=today - timedelta(days=120),
            )
        )
        ensure_employee_leave_balances(db, company.id, emp.id, today.year)
        created_emps.append(emp)

    # Seed one starter project and tasks
    proj = Project(
        company_id=company.id,
        name="AI Attendance Rollout",
        code="PROJ-01",
        description="Deploy CompreFace camera kiosks across headquarters.",
        project_manager_id=created_emps[2].id,
        start_date=today - timedelta(days=20),
        end_date=today + timedelta(days=40),
        status="active",
        priority="high",
        progress_percent=50,
    )
    db.add(proj)
    db.flush()
    db.add(ProjectMember(company_id=company.id, project_id=proj.id, employee_id=created_emps[2].id, role_in_project="Project Manager"))
    db.add(ProjectMember(company_id=company.id, project_id=proj.id, employee_id=created_emps[3].id, role_in_project="Developer"))

    db.add_all(
        [
            Task(
                company_id=company.id,
                project_id=proj.id,
                title="Configure Docker CompreFace service",
                assignee_id=created_emps[3].id,
                priority="high",
                status="completed",
                progress_percent=100,
                start_date=today - timedelta(days=15),
                due_date=today - timedelta(days=5),
                completed_at=utc_now(),
            ),
            Task(
                company_id=company.id,
                project_id=proj.id,
                title="Test lighting thresholds for face check-in",
                assignee_id=created_emps[3].id,
                priority="medium",
                status="in_progress",
                progress_percent=40,
                start_date=today - timedelta(days=3),
                due_date=today + timedelta(days=7),
            ),
        ]
    )

    db.add(
        Announcement(
            company_id=company.id,
            title="Welcome to Smart HRMS",
            body="Please review biometric consent and complete your one-time face registration to enable daily attendance check-in.",
            priority="normal",
        )
    )
    db.commit()
    print(f"[OK] Seeded company {name} ({code}) -> admin@{domain} / hr@{domain} / pm@{domain} / employee@{domain}")
    return company


def run_seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        roles = ensure_roles_and_permissions(db)
        _seed_company(db, roles, code="ACME-1001", name="Acme Corp", domain="acme-hrms.com", currency="USD", demo_pw="Password@123")
        _seed_company(db, roles, code="NOVA-2002", name="NovaTech Ltd", domain="novatech-hrms.com", currency="EUR", demo_pw="Password@123")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
