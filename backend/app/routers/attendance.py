from __future__ import annotations

from datetime import date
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
from app.models.attendance import Attendance, AttendanceCorrection
from app.models.organization import Employee
from app.routers.helpers import compute_attendance_metrics
from app.schemas.operations import (
    AttendanceCorrectionCreate,
    AttendanceCorrectionReview,
    ManualAttendanceCreate,
)
from app.services.notification_service import notify_company_roles, notify_user

router = APIRouter(prefix="/api/attendance", tags=["Attendance"])


def _serialize_att(att: Attendance, emp: Optional[Employee] = None) -> dict:
    return {
        "id": att.id,
        "employee_id": att.employee_id,
        "employee_code": emp.employee_code if emp else None,
        "employee_name": emp.full_name if emp else None,
        "department_name": emp.department.name if (emp and emp.department) else None,
        "attendance_date": att.attendance_date.isoformat(),
        "check_in_time": att.check_in_time.isoformat() if att.check_in_time else None,
        "check_out_time": att.check_out_time.isoformat() if att.check_out_time else None,
        "check_in_method": att.check_in_method,
        "check_out_method": att.check_out_method,
        "check_in_similarity": float(att.check_in_similarity) if att.check_in_similarity is not None else None,
        "check_out_similarity": float(att.check_out_similarity) if att.check_out_similarity is not None else None,
        "liveness_verified": att.liveness_verified,
        "status": att.status,
        "late_minutes": att.late_minutes,
        "early_departure_minutes": att.early_departure_minutes,
        "work_minutes": att.work_minutes,
        "overtime_minutes": att.overtime_minutes,
        "remarks": att.remarks,
    }


@router.get("/today")
def get_my_today_attendance(
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not ctx.employee:
        return {"attendance": None, "manual_fallback_allowed": ctx.company.allow_manual_attendance_fallback}
    today = utc_now().date()
    att = (
        db.query(Attendance)
        .filter(
            Attendance.company_id == ctx.company_id,
            Attendance.employee_id == ctx.employee.id,
            Attendance.attendance_date == today,
        )
        .first()
    )
    return {
        "date": today.isoformat(),
        "attendance": _serialize_att(att, ctx.employee) if att else None,
        "manual_fallback_allowed": ctx.company.allow_manual_attendance_fallback,
    }


@router.get("")
def list_attendance(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    employee_id: Optional[int] = None,
    department_id: Optional[int] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Attendance).filter(Attendance.company_id == ctx.company_id)

    # Regular employees only ever see their own attendance
    if not ctx.has_role(ROLE_ADMIN, ROLE_HR, ROLE_PM):
        if not ctx.employee:
            return []
        q = q.filter(Attendance.employee_id == ctx.employee.id)
    elif employee_id is not None:
        q = q.filter(Attendance.employee_id == employee_id)

    if start_date:
        q = q.filter(Attendance.attendance_date >= start_date)
    if end_date:
        q = q.filter(Attendance.attendance_date <= end_date)
    if status_filter:
        q = q.filter(Attendance.status == status_filter)

    emp_q = db.query(Employee).filter(Employee.company_id == ctx.company_id)
    if department_id is not None:
        emp_q = emp_q.filter(Employee.department_id == department_id)
        dept_emp_ids = [e.id for e in emp_q.all()]
        q = q.filter(Attendance.employee_id.in_(dept_emp_ids or [-1]))
    emp_map = {e.id: e for e in db.query(Employee).filter(Employee.company_id == ctx.company_id).all()}

    items = q.order_by(Attendance.attendance_date.desc(), Attendance.id.desc()).limit(500).all()
    return [_serialize_att(a, emp_map.get(a.employee_id)) for a in items]


@router.get("/summary")
def attendance_monthly_summary(
    month: int = Query(..., ge=1, le=12),
    year: int = Query(..., ge=2020, le=2100),
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR, ROLE_PM)),
    db: Session = Depends(get_db),
):
    from calendar import monthrange

    last_day = monthrange(year, month)[1]
    start = date(year, month, 1)
    end = date(year, month, last_day)

    records = (
        db.query(Attendance)
        .filter(
            Attendance.company_id == ctx.company_id,
            Attendance.attendance_date >= start,
            Attendance.attendance_date <= end,
        )
        .all()
    )
    employees = {
        e.id: e
        for e in db.query(Employee)
        .filter(Employee.company_id == ctx.company_id, Employee.employment_status != "inactive")
        .all()
    }

    per_emp: dict[int, dict] = {
        eid: {
            "employee_id": eid,
            "employee_code": e.employee_code,
            "employee_name": e.full_name,
            "department_name": e.department.name if e.department else None,
            "present": 0,
            "late": 0,
            "half_day": 0,
            "absent": 0,
            "on_leave": 0,
            "total_work_hours": 0.0,
            "total_overtime_hours": 0.0,
        }
        for eid, e in employees.items()
    }

    for r in records:
        if r.employee_id not in per_emp:
            continue
        bucket = per_emp[r.employee_id]
        if r.status in bucket:
            bucket[r.status] += 1
        bucket["total_work_hours"] = round(bucket["total_work_hours"] + (r.work_minutes or 0) / 60.0, 2)
        bucket["total_overtime_hours"] = round(
            bucket["total_overtime_hours"] + (r.overtime_minutes or 0) / 60.0, 2
        )

    return {"month": month, "year": year, "employees": list(per_emp.values())}


@router.post("/manual", status_code=status.HTTP_201_CREATED)
def manual_attendance_entry(
    payload: ManualAttendanceCreate,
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
    if payload.check_in_time and payload.check_out_time and payload.check_out_time <= payload.check_in_time:
        raise HTTPException(status_code=400, detail="Check-out time must be later than check-in time.")

    att_status, late_min, early_min, work_min, ot_min = compute_attendance_metrics(
        ctx.company, payload.check_in_time, payload.check_out_time
    )
    final_status = payload.status or att_status

    record = (
        db.query(Attendance)
        .filter(
            Attendance.company_id == ctx.company_id,
            Attendance.employee_id == emp.id,
            Attendance.attendance_date == payload.attendance_date,
        )
        .first()
    )
    if record:
        record.check_in_time = payload.check_in_time
        record.check_out_time = payload.check_out_time
        record.check_in_method = "manual_hr"
        record.check_out_method = "manual_hr" if payload.check_out_time else None
        record.status = final_status
        record.late_minutes = late_min
        record.early_departure_minutes = early_min
        record.work_minutes = work_min
        record.overtime_minutes = ot_min
        record.remarks = payload.remarks
    else:
        record = Attendance(
            company_id=ctx.company_id,
            employee_id=emp.id,
            attendance_date=payload.attendance_date,
            check_in_time=payload.check_in_time,
            check_out_time=payload.check_out_time,
            check_in_method="manual_hr",
            check_out_method="manual_hr" if payload.check_out_time else None,
            status=final_status,
            late_minutes=late_min,
            early_departure_minutes=early_min,
            work_minutes=work_min,
            overtime_minutes=ot_min,
            remarks=payload.remarks,
        )
        db.add(record)

    db.flush()
    log_audit(
        db,
        action="attendance.manual_entry",
        entity_type="attendance",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=record.id,
        ip_address=get_client_ip(request),
        details={"employee_id": emp.id, "date": payload.attendance_date.isoformat(), "status": final_status},
    )
    db.commit()
    db.refresh(record)
    return _serialize_att(record, emp)


@router.get("/corrections")
def list_corrections(
    status_filter: Optional[str] = Query(None, alias="status"),
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(AttendanceCorrection).filter(
        AttendanceCorrection.company_id == ctx.company_id
    )
    if not ctx.has_role(ROLE_ADMIN, ROLE_HR):
        if not ctx.employee:
            return []
        q = q.filter(AttendanceCorrection.employee_id == ctx.employee.id)
    if status_filter:
        q = q.filter(AttendanceCorrection.status == status_filter)

    emp_map = {e.id: e for e in db.query(Employee).filter(Employee.company_id == ctx.company_id).all()}
    items = q.order_by(AttendanceCorrection.created_at.desc()).all()
    return [
        {
            "id": c.id,
            "employee_id": c.employee_id,
            "employee_code": emp_map[c.employee_id].employee_code if c.employee_id in emp_map else None,
            "employee_name": emp_map[c.employee_id].full_name if c.employee_id in emp_map else None,
            "attendance_date": c.attendance_date.isoformat(),
            "requested_check_in": c.requested_check_in.isoformat() if c.requested_check_in else None,
            "requested_check_out": c.requested_check_out.isoformat() if c.requested_check_out else None,
            "reason": c.reason,
            "request_type": c.request_type,
            "status": c.status,
            "review_notes": c.review_notes,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in items
    ]


@router.post("/corrections", status_code=status.HTTP_201_CREATED)
def request_attendance_correction(
    payload: AttendanceCorrectionCreate,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not ctx.employee:
        raise HTTPException(status_code=404, detail="No employee profile linked to your account.")
    if payload.request_type == "face_fallback" and not ctx.company.allow_manual_attendance_fallback:
        raise HTTPException(
            status_code=403, detail="Manual attendance fallback is disabled by company policy."
        )
    if (
        payload.requested_check_in
        and payload.requested_check_out
        and payload.requested_check_out <= payload.requested_check_in
    ):
        raise HTTPException(
            status_code=400,
            detail="Requested check-out time must be later than check-in time.",
        )

    existing_att = (
        db.query(Attendance)
        .filter(
            Attendance.company_id == ctx.company_id,
            Attendance.employee_id == ctx.employee.id,
            Attendance.attendance_date == payload.attendance_date,
        )
        .first()
    )
    corr = AttendanceCorrection(
        company_id=ctx.company_id,
        employee_id=ctx.employee.id,
        attendance_id=existing_att.id if existing_att else None,
        attendance_date=payload.attendance_date,
        requested_check_in=payload.requested_check_in,
        requested_check_out=payload.requested_check_out,
        reason=payload.reason,
        request_type=payload.request_type,
        status="pending",
    )
    db.add(corr)
    db.flush()
    notify_company_roles(
        db,
        company_id=ctx.company_id,
        role_names=[ROLE_HR, ROLE_ADMIN],
        title=f"Attendance Request: {ctx.employee.full_name}",
        message=f"{payload.request_type.replace('_', ' ').title()} for {payload.attendance_date.isoformat()}.",
        category="attendance",
        link="attendance",
    )
    db.commit()
    db.refresh(corr)
    return {"id": corr.id, "status": corr.status, "message": "Attendance request submitted for HR review."}


@router.post("/corrections/{correction_id}/review")
def review_attendance_correction(
    correction_id: int,
    payload: AttendanceCorrectionReview,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    corr = (
        db.query(AttendanceCorrection)
        .filter(
            AttendanceCorrection.id == correction_id,
            AttendanceCorrection.company_id == ctx.company_id,
        )
        .first()
    )
    if not corr:
        raise HTTPException(status_code=404, detail="Correction request not found.")
    if corr.status != "pending":
        raise HTTPException(status_code=400, detail="Request has already been reviewed.")

    corr.status = payload.decision
    corr.review_notes = payload.review_notes
    corr.reviewed_by_user_id = ctx.user.id
    corr.reviewed_at = utc_now()

    emp = db.query(Employee).filter(Employee.id == corr.employee_id).first()

    if payload.decision == "approved":
        att = (
            db.query(Attendance)
            .filter(
                Attendance.company_id == ctx.company_id,
                Attendance.employee_id == corr.employee_id,
                Attendance.attendance_date == corr.attendance_date,
            )
            .first()
        )
        ci = corr.requested_check_in or (att.check_in_time if att else None)
        co = corr.requested_check_out or (att.check_out_time if att else None)
        att_status, late_min, early_min, work_min, ot_min = compute_attendance_metrics(
            ctx.company, ci, co
        )
        if att:
            att.check_in_time = ci
            att.check_out_time = co
            att.check_in_method = "correction"
            att.check_out_method = "correction" if co else att.check_out_method
            att.status = att_status
            att.late_minutes = late_min
            att.early_departure_minutes = early_min
            att.work_minutes = work_min
            att.overtime_minutes = ot_min
            att.remarks = f"Correction approved: {corr.reason}"
        else:
            att = Attendance(
                company_id=ctx.company_id,
                employee_id=corr.employee_id,
                attendance_date=corr.attendance_date,
                check_in_time=ci,
                check_out_time=co,
                check_in_method="correction",
                check_out_method="correction" if co else None,
                status=att_status,
                late_minutes=late_min,
                early_departure_minutes=early_min,
                work_minutes=work_min,
                overtime_minutes=ot_min,
                remarks=f"Correction approved: {corr.reason}",
            )
            db.add(att)
            db.flush()
        corr.attendance_id = att.id

    if emp and emp.user_id:
        notify_user(
            db,
            company_id=ctx.company_id,
            user_id=emp.user_id,
            title=f"Attendance Request {payload.decision.title()}",
            message=f"Your request for {corr.attendance_date.isoformat()} was {payload.decision}.",
            category="attendance",
            link="attendance",
        )

    log_audit(
        db,
        action=f"attendance.correction_{payload.decision}",
        entity_type="attendance_correction",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=corr.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": f"Correction request {payload.decision}."}
