from __future__ import annotations

from calendar import month_name, monthrange
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.dependencies import (
    CurrentUserContext,
    ROLE_ADMIN,
    ROLE_HR,
    get_current_user,
    require_roles,
)
from app.core.rate_limit import get_client_ip
from app.core.security import utc_now
from app.models.attendance import Attendance
from app.models.leave import LeaveRequest, LeaveType
from app.models.organization import Employee
from app.models.payroll import Payroll, Payslip, SalaryStructure
from app.schemas.operations import (
    PayrollActionRequest,
    PayrollGenerateRequest,
    SalaryStructureUpsert,
)
from app.services.notification_service import notify_user
from app.services.pdf_service import generate_payslip_pdf

router = APIRouter(prefix="/api/payroll", tags=["Payroll & Payslips"])


def _money(val: Decimal | float | int) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@router.get("/structures")
def list_salary_structures(
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    emp_map = {e.id: e for e in db.query(Employee).filter(Employee.company_id == ctx.company_id).all()}
    items = (
        db.query(SalaryStructure)
        .filter(SalaryStructure.company_id == ctx.company_id)
        .all()
    )
    return [
        {
            "id": s.id,
            "employee_id": s.employee_id,
            "employee_code": emp_map[s.employee_id].employee_code if s.employee_id in emp_map else None,
            "employee_name": emp_map[s.employee_id].full_name if s.employee_id in emp_map else None,
            "basic_salary": float(s.basic_salary),
            "hra_allowance": float(s.hra_allowance),
            "transport_allowance": float(s.transport_allowance),
            "other_allowances": float(s.other_allowances),
            "tax_deduction": float(s.tax_deduction),
            "pf_deduction": float(s.pf_deduction),
            "other_deductions": float(s.other_deductions),
            "overtime_hourly_rate": float(s.overtime_hourly_rate),
            "currency": s.currency,
            "effective_from": s.effective_from.isoformat(),
            "bank_name": s.bank_name,
            "bank_account_last4": s.bank_account_last4,
        }
        for s in items
    ]


@router.post("/structures")
def upsert_salary_structure(
    payload: SalaryStructureUpsert,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    emp = (
        db.query(Employee)
        .filter(Employee.id == payload.employee_id, Employee.company_id == ctx.company_id)
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found in your company.")

    s = (
        db.query(SalaryStructure)
        .filter(
            SalaryStructure.employee_id == emp.id,
            SalaryStructure.company_id == ctx.company_id,
        )
        .first()
    )
    if s:
        for k, v in payload.model_dump(exclude={"employee_id"}).items():
            setattr(s, k, v)
        s.currency = ctx.company.currency
    else:
        s = SalaryStructure(
            company_id=ctx.company_id,
            currency=ctx.company.currency,
            **payload.model_dump(),
        )
        db.add(s)

    log_audit(
        db,
        action="payroll.salary_structure_saved",
        entity_type="salary_structure",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=emp.id,
        ip_address=get_client_ip(request),
        details={"basic_salary": float(payload.basic_salary)},
    )
    db.commit()
    db.refresh(s)
    return {"id": s.id, "employee_id": s.employee_id, "message": "Salary structure saved."}


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_monthly_payroll(
    payload: PayrollGenerateRequest,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    ps = ctx.company.payroll_settings_json or {}
    working_days = payload.working_days_override or int(ps.get("working_days_per_month", 22))
    if working_days <= 0:
        raise HTTPException(status_code=400, detail="Working days must be greater than zero.")
    lop_enabled = bool(ps.get("lop_deduction_enabled", True))
    ot_enabled = bool(ps.get("overtime_enabled", True))

    start_d = date(payload.pay_year, payload.pay_month, 1)
    end_d = date(payload.pay_year, payload.pay_month, monthrange(payload.pay_year, payload.pay_month)[1])

    emp_q = db.query(Employee).filter(
        Employee.company_id == ctx.company_id, Employee.employment_status != "inactive"
    )
    if payload.employee_ids:
        emp_q = emp_q.filter(Employee.id.in_(payload.employee_ids))
    employees = emp_q.all()

    sal_map = {
        s.employee_id: s
        for s in db.query(SalaryStructure).filter(SalaryStructure.company_id == ctx.company_id).all()
    }
    paid_leave_type_ids = {
        lt.id
        for lt in db.query(LeaveType)
        .filter(LeaveType.company_id == ctx.company_id, LeaveType.is_paid.is_(True))
        .all()
    }

    generated = []
    skipped = []
    for emp in employees:
        sal = sal_map.get(emp.id)
        if not sal:
            skipped.append({"employee_id": emp.id, "reason": "No salary structure configured"})
            continue

        existing = (
            db.query(Payroll)
            .filter(
                Payroll.company_id == ctx.company_id,
                Payroll.employee_id == emp.id,
                Payroll.pay_month == payload.pay_month,
                Payroll.pay_year == payload.pay_year,
            )
            .first()
        )
        if existing and existing.status in ("approved", "paid"):
            skipped.append({"employee_id": emp.id, "reason": f"Already {existing.status}"})
            continue

        att_rows = (
            db.query(Attendance)
            .filter(
                Attendance.company_id == ctx.company_id,
                Attendance.employee_id == emp.id,
                Attendance.attendance_date >= start_d,
                Attendance.attendance_date <= end_d,
            )
            .all()
        )
        present_days = Decimal("0.0")
        ot_minutes = 0
        for a in att_rows:
            if a.status in ("present", "late"):
                present_days += Decimal("1.0")
            elif a.status == "half_day":
                present_days += Decimal("0.5")
            ot_minutes += int(a.overtime_minutes or 0)

        # Approved paid leave days overlapping this month
        leaves = (
            db.query(LeaveRequest)
            .filter(
                LeaveRequest.company_id == ctx.company_id,
                LeaveRequest.employee_id == emp.id,
                LeaveRequest.status == "approved",
                LeaveRequest.start_date <= end_d,
                LeaveRequest.end_date >= start_d,
            )
            .all()
        )
        paid_leave_days = Decimal("0.0")
        for lr in leaves:
            if lr.leave_type_id in paid_leave_type_ids:
                ov_start = max(lr.start_date, start_d)
                ov_end = min(lr.end_date, end_d)
                paid_leave_days += Decimal(str((ov_end - ov_start).days + 1))

        # Only apply LOP when attendance records exist in the period (avoids zeroing first-day demo payrolls)
        covered_days = present_days + paid_leave_days
        if att_rows:
            unpaid_absent = max(Decimal("0.0"), Decimal(str(working_days)) - covered_days)
        else:
            unpaid_absent = Decimal("0.0")

        basic = _money(sal.basic_salary)
        allowances = _money(sal.hra_allowance + sal.transport_allowance + sal.other_allowances)
        fixed_ded = _money(sal.tax_deduction + sal.pf_deduction + sal.other_deductions)
        ot_hours = (Decimal(str(ot_minutes)) / Decimal("60")).quantize(Decimal("0.01"))
        ot_pay = _money(ot_hours * sal.overtime_hourly_rate) if ot_enabled else Decimal("0.00")

        gross = _money(basic + allowances + ot_pay)
        per_day_rate = (basic + allowances) / Decimal(str(working_days)) if working_days else Decimal("0")
        lop_ded = _money(per_day_rate * unpaid_absent) if lop_enabled else Decimal("0.00")
        total_ded = _money(fixed_ded + lop_ded)
        net = _money(max(Decimal("0.00"), gross - total_ded))

        if existing:
            pr = existing
        else:
            pr = Payroll(
                company_id=ctx.company_id,
                employee_id=emp.id,
                pay_month=payload.pay_month,
                pay_year=payload.pay_year,
            )
            db.add(pr)

        pr.working_days = working_days
        pr.present_days = present_days
        pr.paid_leave_days = paid_leave_days
        pr.unpaid_absent_days = unpaid_absent
        pr.overtime_hours = ot_hours
        pr.basic_salary = basic
        pr.total_allowances = allowances
        pr.overtime_pay = ot_pay
        pr.gross_salary = gross
        pr.loss_of_pay_deduction = lop_ded
        pr.total_deductions = total_ded
        pr.net_salary = net
        pr.status = "pending_approval"
        db.flush()
        generated.append({"payroll_id": pr.id, "employee_id": emp.id, "net_salary": float(net)})

    log_audit(
        db,
        action="payroll.generated",
        entity_type="payroll",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        ip_address=get_client_ip(request),
        details={"month": payload.pay_month, "year": payload.pay_year, "count": len(generated)},
    )
    db.commit()
    return {
        "month": payload.pay_month,
        "year": payload.pay_year,
        "generated_count": len(generated),
        "generated": generated,
        "skipped": skipped,
    }


@router.get("")
def list_payroll(
    month: Optional[int] = Query(None, ge=1, le=12),
    year: Optional[int] = Query(None, ge=2020, le=2100),
    status_filter: Optional[str] = Query(None, alias="status"),
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Payroll).filter(Payroll.company_id == ctx.company_id)
    if not ctx.has_role(ROLE_ADMIN, ROLE_HR):
        if not ctx.employee:
            return []
        q = q.filter(Payroll.employee_id == ctx.employee.id, Payroll.status.in_(["approved", "paid"]))
    if month is not None:
        q = q.filter(Payroll.pay_month == month)
    if year is not None:
        q = q.filter(Payroll.pay_year == year)
    if status_filter:
        q = q.filter(Payroll.status == status_filter)

    emp_map = {e.id: e for e in db.query(Employee).filter(Employee.company_id == ctx.company_id).all()}
    payslip_map = {
        p.payroll_id: p
        for p in db.query(Payslip).filter(Payslip.company_id == ctx.company_id).all()
    }
    rows = q.order_by(Payroll.pay_year.desc(), Payroll.pay_month.desc(), Payroll.id.desc()).all()
    return [
        {
            "id": pr.id,
            "employee_id": pr.employee_id,
            "employee_code": emp_map[pr.employee_id].employee_code if pr.employee_id in emp_map else None,
            "employee_name": emp_map[pr.employee_id].full_name if pr.employee_id in emp_map else None,
            "pay_month": pr.pay_month,
            "pay_year": pr.pay_year,
            "period_label": f"{month_name[pr.pay_month]} {pr.pay_year}",
            "working_days": pr.working_days,
            "present_days": float(pr.present_days),
            "paid_leave_days": float(pr.paid_leave_days),
            "unpaid_absent_days": float(pr.unpaid_absent_days),
            "overtime_hours": float(pr.overtime_hours),
            "basic_salary": float(pr.basic_salary),
            "total_allowances": float(pr.total_allowances),
            "overtime_pay": float(pr.overtime_pay),
            "gross_salary": float(pr.gross_salary),
            "loss_of_pay_deduction": float(pr.loss_of_pay_deduction),
            "total_deductions": float(pr.total_deductions),
            "net_salary": float(pr.net_salary),
            "currency": ctx.company.currency,
            "status": pr.status,
            "payslip_id": payslip_map[pr.id].id if pr.id in payslip_map else None,
            "payslip_number": payslip_map[pr.id].payslip_number if pr.id in payslip_map else None,
        }
        for pr in rows
    ]


@router.post("/{payroll_id}/approve")
def approve_payroll(
    payroll_id: int,
    payload: PayrollActionRequest,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    pr = (
        db.query(Payroll)
        .filter(Payroll.id == payroll_id, Payroll.company_id == ctx.company_id)
        .first()
    )
    if not pr:
        raise HTTPException(status_code=404, detail="Payroll record not found.")
    if pr.status != "pending_approval":
        raise HTTPException(status_code=400, detail=f"Cannot approve payroll with status '{pr.status}'.")

    pr.status = "approved"
    pr.approved_by_user_id = ctx.user.id
    pr.approved_at = utc_now()
    if payload.notes:
        pr.notes = payload.notes

    emp = db.query(Employee).filter(Employee.id == pr.employee_id).first()
    ps = (
        db.query(Payslip)
        .filter(Payslip.payroll_id == pr.id, Payslip.company_id == ctx.company_id)
        .first()
    )
    if not ps:
        ps_number = f"PS-{ctx.company.company_code}-{pr.pay_year}{pr.pay_month:02d}-{pr.id:04d}"
        ps = Payslip(
            company_id=ctx.company_id,
            payroll_id=pr.id,
            employee_id=pr.employee_id,
            payslip_number=ps_number,
            pay_month=pr.pay_month,
            pay_year=pr.pay_year,
            summary_json={
                "gross_salary": float(pr.gross_salary),
                "total_deductions": float(pr.total_deductions),
                "net_salary": float(pr.net_salary),
            },
        )
        db.add(ps)

    if emp and emp.user_id:
        notify_user(
            db,
            company_id=ctx.company_id,
            user_id=emp.user_id,
            title="Payslip Available",
            message=f"Your payslip for {month_name[pr.pay_month]} {pr.pay_year} is now ready to download.",
            category="payroll",
            link="payroll",
        )

    log_audit(
        db,
        action="payroll.approved",
        entity_type="payroll",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=pr.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Payroll approved and payslip generated.", "status": pr.status}


@router.post("/{payroll_id}/mark-paid")
def mark_payroll_paid(
    payroll_id: int,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    pr = (
        db.query(Payroll)
        .filter(Payroll.id == payroll_id, Payroll.company_id == ctx.company_id)
        .first()
    )
    if not pr:
        raise HTTPException(status_code=404, detail="Payroll record not found.")
    if pr.status != "approved":
        raise HTTPException(status_code=400, detail="Payroll must be approved before marking as paid.")
    pr.status = "paid"
    pr.paid_at = utc_now()
    emp = db.query(Employee).filter(Employee.id == pr.employee_id).first()
    if emp and emp.user_id:
        notify_user(
            db,
            company_id=ctx.company_id,
            user_id=emp.user_id,
            title="Salary Disbursed",
            message=f"Your salary for {month_name[pr.pay_month]} {pr.pay_year} has been marked as paid.",
            category="payroll",
            link="payroll",
        )
    log_audit(
        db,
        action="payroll.marked_paid",
        entity_type="payroll",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=pr.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Payroll marked as paid.", "status": pr.status}


@router.get("/payslips/{payroll_id}/pdf")
def download_payslip_pdf(
    payroll_id: int,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pr = (
        db.query(Payroll)
        .filter(Payroll.id == payroll_id, Payroll.company_id == ctx.company_id)
        .first()
    )
    if not pr:
        raise HTTPException(status_code=404, detail="Payroll record not found.")

    if not ctx.has_role(ROLE_ADMIN, ROLE_HR):
        if not ctx.employee or ctx.employee.id != pr.employee_id:
            raise HTTPException(status_code=403, detail="You are not authorized to download this payslip.")
        if pr.status not in ("approved", "paid"):
            raise HTTPException(status_code=403, detail="Payslip is not finalized yet.")

    emp = db.query(Employee).filter(Employee.id == pr.employee_id).first()
    ps = db.query(Payslip).filter(Payslip.payroll_id == pr.id).first()
    fixed_ded = float(pr.total_deductions - pr.loss_of_pay_deduction)

    pdf_bytes = generate_payslip_pdf(
        {
            "company_name": ctx.company.name,
            "period_label": f"{month_name[pr.pay_month]} {pr.pay_year}",
            "payslip_number": ps.payslip_number if ps else f"DRAFT-{pr.id}",
            "employee_name": emp.full_name if emp else "",
            "employee_code": emp.employee_code if emp else "",
            "department": emp.department.name if (emp and emp.department) else "-",
            "designation": emp.designation.title if (emp and emp.designation) else "-",
            "working_days": pr.working_days,
            "present_days": float(pr.present_days),
            "paid_leave_days": float(pr.paid_leave_days),
            "unpaid_absent_days": float(pr.unpaid_absent_days),
            "overtime_hours": float(pr.overtime_hours),
            "basic_salary": float(pr.basic_salary),
            "total_allowances": float(pr.total_allowances),
            "overtime_pay": float(pr.overtime_pay),
            "gross_salary": float(pr.gross_salary),
            "loss_of_pay_deduction": float(pr.loss_of_pay_deduction),
            "fixed_deductions": max(0.0, fixed_ded),
            "total_deductions": float(pr.total_deductions),
            "net_salary": float(pr.net_salary),
            "currency": ctx.company.currency,
            "status": pr.status,
        }
    )
    filename = f"payslip_{emp.employee_code if emp else pr.id}_{pr.pay_year}_{pr.pay_month:02d}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
