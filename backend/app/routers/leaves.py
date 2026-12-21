from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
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
from app.core.security import utc_now
from app.models.attendance import Attendance
from app.models.leave import LeaveBalance, LeaveRequest, LeaveType
from app.models.organization import Employee
from app.routers.helpers import ensure_employee_leave_balances, provision_default_leave_types
from app.schemas.operations import LeaveDecisionRequest, LeaveRequestCreate, LeaveTypeCreate
from app.services.notification_service import notify_company_roles, notify_user

router = APIRouter(prefix="/api/leaves", tags=["Leave Management"])


@router.get("/types")
def list_leave_types(
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    provision_default_leave_types(db, ctx.company_id)
    db.commit()
    types = (
        db.query(LeaveType)
        .filter(LeaveType.company_id == ctx.company_id, LeaveType.is_active.is_(True))
        .order_by(LeaveType.name.asc())
        .all()
    )
    return [
        {
            "id": t.id,
            "name": t.name,
            "code": t.code,
            "annual_quota": t.annual_quota,
            "is_paid": t.is_paid,
            "carry_forward_limit": t.carry_forward_limit,
            "description": t.description,
        }
        for t in types
    ]


@router.post("/types", status_code=status.HTTP_201_CREATED)
def create_leave_type(
    payload: LeaveTypeCreate,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    code = payload.code.strip().upper()
    if (
        db.query(LeaveType.id)
        .filter(LeaveType.company_id == ctx.company_id, LeaveType.code == code)
        .first()
    ):
        raise HTTPException(status_code=409, detail="Leave type code already exists.")

    lt = LeaveType(
        company_id=ctx.company_id,
        name=payload.name.strip(),
        code=code,
        annual_quota=payload.annual_quota,
        is_paid=payload.is_paid,
        carry_forward_limit=payload.carry_forward_limit,
        requires_approval=payload.requires_approval,
        description=payload.description,
    )
    db.add(lt)
    db.commit()
    db.refresh(lt)
    return {"id": lt.id, "name": lt.name, "code": lt.code, "annual_quota": lt.annual_quota, "is_paid": lt.is_paid}


@router.get("/balances")
def get_leave_balances(
    employee_id: Optional[int] = None,
    year: Optional[int] = None,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_year = year or utc_now().year
    if employee_id is not None and (not ctx.employee or employee_id != ctx.employee.id):
        if not ctx.has_role(ROLE_ADMIN, ROLE_HR):
            raise HTTPException(status_code=403, detail="Access denied.")
        target_emp_id = employee_id
    else:
        if not ctx.employee:
            return []
        target_emp_id = ctx.employee.id

    provision_default_leave_types(db, ctx.company_id)
    ensure_employee_leave_balances(db, ctx.company_id, target_emp_id, target_year)
    db.commit()

    types = {
        t.id: t
        for t in db.query(LeaveType).filter(LeaveType.company_id == ctx.company_id).all()
    }
    balances = (
        db.query(LeaveBalance)
        .filter(
            LeaveBalance.company_id == ctx.company_id,
            LeaveBalance.employee_id == target_emp_id,
            LeaveBalance.year == target_year,
        )
        .all()
    )
    return [
        {
            "leave_type_id": b.leave_type_id,
            "leave_type_name": types[b.leave_type_id].name if b.leave_type_id in types else "Leave",
            "code": types[b.leave_type_id].code if b.leave_type_id in types else "",
            "is_paid": types[b.leave_type_id].is_paid if b.leave_type_id in types else True,
            "year": b.year,
            "allocated_days": float(b.allocated_days),
            "used_days": float(b.used_days),
            "pending_days": float(b.pending_days),
            "remaining_days": float(b.allocated_days - b.used_days - b.pending_days),
        }
        for b in balances
    ]


@router.get("/requests")
def list_leave_requests(
    status_filter: Optional[str] = Query(None, alias="status"),
    employee_id: Optional[int] = None,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(LeaveRequest).filter(LeaveRequest.company_id == ctx.company_id)
    if not ctx.has_role(ROLE_ADMIN, ROLE_HR, ROLE_PM):
        if not ctx.employee:
            return []
        q = q.filter(LeaveRequest.employee_id == ctx.employee.id)
    elif employee_id is not None:
        q = q.filter(LeaveRequest.employee_id == employee_id)
    if status_filter:
        q = q.filter(LeaveRequest.status == status_filter)

    emp_map = {e.id: e for e in db.query(Employee).filter(Employee.company_id == ctx.company_id).all()}
    lt_map = {t.id: t for t in db.query(LeaveType).filter(LeaveType.company_id == ctx.company_id).all()}
    items = q.order_by(LeaveRequest.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "employee_id": r.employee_id,
            "employee_code": emp_map[r.employee_id].employee_code if r.employee_id in emp_map else None,
            "employee_name": emp_map[r.employee_id].full_name if r.employee_id in emp_map else None,
            "department_name": (
                emp_map[r.employee_id].department.name
                if (r.employee_id in emp_map and emp_map[r.employee_id].department)
                else None
            ),
            "leave_type_id": r.leave_type_id,
            "leave_type_name": lt_map[r.leave_type_id].name if r.leave_type_id in lt_map else None,
            "is_paid": lt_map[r.leave_type_id].is_paid if r.leave_type_id in lt_map else True,
            "start_date": r.start_date.isoformat(),
            "end_date": r.end_date.isoformat(),
            "total_days": float(r.total_days),
            "reason": r.reason,
            "status": r.status,
            "approval_notes": r.approval_notes,
            "decided_at": r.decided_at.isoformat() if r.decided_at else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in items
    ]


@router.post("/requests", status_code=status.HTTP_201_CREATED)
def apply_leave(
    payload: LeaveRequestCreate,
    request: Request,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not ctx.employee:
        raise HTTPException(status_code=404, detail="No employee record linked to your account.")
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="End date cannot be earlier than start date.")
    if payload.start_date.year != payload.end_date.year:
        raise HTTPException(
            status_code=400,
            detail="Please submit separate leave requests when dates span two calendar years.",
        )

    overlap = (
        db.query(LeaveRequest.id)
        .filter(
            LeaveRequest.company_id == ctx.company_id,
            LeaveRequest.employee_id == ctx.employee.id,
            LeaveRequest.status.in_(["pending", "approved"]),
            LeaveRequest.start_date <= payload.end_date,
            LeaveRequest.end_date >= payload.start_date,
        )
        .first()
    )
    if overlap:
        raise HTTPException(
            status_code=409,
            detail="You already have a pending or approved leave request overlapping these dates.",
        )

    lt = (
        db.query(LeaveType)
        .filter(
            LeaveType.id == payload.leave_type_id,
            LeaveType.company_id == ctx.company_id,
            LeaveType.is_active.is_(True),
        )
        .first()
    )
    if not lt:
        raise HTTPException(status_code=404, detail="Leave type not found.")

    total_days = Decimal(str((payload.end_date - payload.start_date).days + 1))
    ensure_employee_leave_balances(db, ctx.company_id, ctx.employee.id, payload.start_date.year)
    bal = (
        db.query(LeaveBalance)
        .filter(
            LeaveBalance.company_id == ctx.company_id,
            LeaveBalance.employee_id == ctx.employee.id,
            LeaveBalance.leave_type_id == lt.id,
            LeaveBalance.year == payload.start_date.year,
        )
        .first()
    )
    if bal and lt.is_paid:
        available = bal.allocated_days - bal.used_days - bal.pending_days
        if total_days > available:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient {lt.name} balance ({float(available)} days available, {float(total_days)} requested).",
            )

    req = LeaveRequest(
        company_id=ctx.company_id,
        employee_id=ctx.employee.id,
        leave_type_id=lt.id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        total_days=total_days,
        reason=payload.reason,
        status="pending",
    )
    db.add(req)
    if bal:
        bal.pending_days += total_days
    db.flush()

    notify_company_roles(
        db,
        company_id=ctx.company_id,
        role_names=[ROLE_HR, ROLE_ADMIN],
        title=f"New Leave Request: {ctx.employee.full_name}",
        message=f"{lt.name} ({float(total_days)} days): {payload.start_date} to {payload.end_date}",
        category="leave",
        link="leaves",
    )
    log_audit(
        db,
        action="leave.requested",
        entity_type="leave_request",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=req.id,
        ip_address=get_client_ip(request),
        details={"days": float(total_days), "type": lt.code},
    )
    db.commit()
    db.refresh(req)
    return {"id": req.id, "status": req.status, "total_days": float(req.total_days), "message": "Leave application submitted."}


@router.post("/requests/{request_id}/decide")
def decide_leave_request(
    request_id: int,
    payload: LeaveDecisionRequest,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    req = (
        db.query(LeaveRequest)
        .filter(LeaveRequest.id == request_id, LeaveRequest.company_id == ctx.company_id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Leave request not found.")
    if req.status != "pending":
        raise HTTPException(status_code=400, detail="Leave request has already been processed.")

    bal = (
        db.query(LeaveBalance)
        .filter(
            LeaveBalance.company_id == ctx.company_id,
            LeaveBalance.employee_id == req.employee_id,
            LeaveBalance.leave_type_id == req.leave_type_id,
            LeaveBalance.year == req.start_date.year,
        )
        .first()
    )
    if bal:
        bal.pending_days = max(Decimal("0.0"), bal.pending_days - req.total_days)
        if payload.decision == "approved":
            bal.used_days += req.total_days

    req.status = payload.decision
    req.approved_by_user_id = ctx.user.id
    req.approval_notes = payload.approval_notes
    req.decided_at = utc_now()

    # Mark attendance days as on_leave when approved
    if payload.decision == "approved":
        cur = req.start_date
        while cur <= req.end_date:
            att = (
                db.query(Attendance)
                .filter(
                    Attendance.company_id == ctx.company_id,
                    Attendance.employee_id == req.employee_id,
                    Attendance.attendance_date == cur,
                )
                .first()
            )
            if not att:
                db.add(
                    Attendance(
                        company_id=ctx.company_id,
                        employee_id=req.employee_id,
                        attendance_date=cur,
                        check_in_method="manual_hr",
                        status="on_leave",
                        remarks=f"Approved leave #{req.id}",
                    )
                )
            cur += timedelta(days=1)

    emp = db.query(Employee).filter(Employee.id == req.employee_id).first()
    if emp and emp.user_id:
        notify_user(
            db,
            company_id=ctx.company_id,
            user_id=emp.user_id,
            title=f"Leave Request {payload.decision.title()}",
            message=f"Your leave ({req.start_date} to {req.end_date}) has been {payload.decision}.",
            category="leave",
            link="leaves",
        )

    log_audit(
        db,
        action=f"leave.{payload.decision}",
        entity_type="leave_request",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=req.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": f"Leave request {payload.decision}.", "status": req.status}


@router.post("/requests/{request_id}/cancel")
def cancel_leave_request(
    request_id: int,
    request: Request,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = (
        db.query(LeaveRequest)
        .filter(LeaveRequest.id == request_id, LeaveRequest.company_id == ctx.company_id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Leave request not found.")
    is_owner = bool(ctx.employee and ctx.employee.id == req.employee_id)
    if not is_owner and not ctx.has_role(ROLE_ADMIN, ROLE_HR):
        raise HTTPException(status_code=403, detail="You can only cancel your own leave requests.")
    if req.status != "pending":
        raise HTTPException(status_code=400, detail="Only pending leave requests can be cancelled.")

    bal = (
        db.query(LeaveBalance)
        .filter(
            LeaveBalance.company_id == ctx.company_id,
            LeaveBalance.employee_id == req.employee_id,
            LeaveBalance.leave_type_id == req.leave_type_id,
            LeaveBalance.year == req.start_date.year,
        )
        .first()
    )
    if bal:
        bal.pending_days = max(Decimal("0.0"), bal.pending_days - req.total_days)

    req.status = "cancelled"
    req.decided_at = utc_now()
    log_audit(
        db,
        action="leave.cancelled",
        entity_type="leave_request",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=req.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Leave request cancelled.", "status": req.status}


@router.get("/calendar")
def leave_calendar(
    month: int = Query(..., ge=1, le=12),
    year: int = Query(..., ge=2020, le=2100),
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from calendar import monthrange

    start = date(year, month, 1)
    end = date(year, month, monthrange(year, month)[1])
    leaves = (
        db.query(LeaveRequest)
        .filter(
            LeaveRequest.company_id == ctx.company_id,
            LeaveRequest.status == "approved",
            LeaveRequest.start_date <= end,
            LeaveRequest.end_date >= start,
        )
        .all()
    )
    emp_map = {e.id: e for e in db.query(Employee).filter(Employee.company_id == ctx.company_id).all()}
    lt_map = {t.id: t for t in db.query(LeaveType).filter(LeaveType.company_id == ctx.company_id).all()}
    return [
        {
            "id": l.id,
            "employee_name": emp_map[l.employee_id].full_name if l.employee_id in emp_map else "",
            "leave_type": lt_map[l.leave_type_id].name if l.leave_type_id in lt_map else "",
            "start_date": l.start_date.isoformat(),
            "end_date": l.end_date.isoformat(),
        }
        for l in leaves
    ]
