from __future__ import annotations

from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from app.core.audit import log_audit
from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import (
    CurrentUserContext,
    ROLE_ADMIN,
    ROLE_HR,
    get_current_user,
    require_roles,
)
from app.core.rate_limit import get_client_ip, rate_limiter
from app.core.security import utc_now
from app.models.attendance import Attendance
from app.models.biometric import FaceProfile
from app.models.organization import Employee
from app.routers.helpers import compute_attendance_metrics
from app.schemas.operations import (
    BiometricConsentRequest,
    FaceAuthorizationRequest,
    FaceRevokeRequest,
)
from app.services.compreface import CompreFaceClient, CompreFaceError, build_subject_id
from app.services.notification_service import notify_user

router = APIRouter(prefix="/api/face", tags=["AI Face Recognition (CompreFace)"])

MAX_FACE_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}


def _validate_face_upload(file: UploadFile, content: bytes) -> None:
    if (file.content_type or "") not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=400, detail="Only JPEG, PNG, or WebP live camera captures are accepted."
        )
    if not content or len(content) < 512:
        raise HTTPException(status_code=400, detail="Captured image is empty or invalid.")
    if len(content) > MAX_FACE_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="Captured image exceeds maximum allowed size (5 MB).")


def _get_or_init_profile(db: Session, company_id: int, employee: Employee) -> FaceProfile:
    fp = (
        db.query(FaceProfile)
        .filter(
            FaceProfile.employee_id == employee.id,
            FaceProfile.company_id == company_id,
        )
        .first()
    )
    if not fp:
        fp = FaceProfile(
            company_id=company_id,
            employee_id=employee.id,
            compreface_subject_id=build_subject_id(company_id, employee.employee_code),
            registration_status="not_registered",
            hr_authorized=True,
            consent_given=False,
        )
        db.add(fp)
        db.flush()
    return fp


def _serialize_face_profile(fp: FaceProfile, emp: Employee) -> dict:
    return {
        "id": fp.id,
        "employee_id": emp.id,
        "employee_code": emp.employee_code,
        "employee_name": emp.full_name,
        "department_name": emp.department.name if emp.department else None,
        "compreface_subject_id": fp.compreface_subject_id,
        "registration_status": fp.registration_status,
        "hr_authorized": fp.hr_authorized,
        "consent_given": fp.consent_given,
        "consent_version": fp.consent_version,
        "consent_given_at": fp.consent_given_at.isoformat() if fp.consent_given_at else None,
        "registered_at": fp.registered_at.isoformat() if fp.registered_at else None,
        "last_verification_at": fp.last_verification_at.isoformat() if fp.last_verification_at else None,
        "last_verification_status": fp.last_verification_status,
        "last_similarity_score": float(fp.last_similarity_score) if fp.last_similarity_score is not None else None,
        "failed_attempts": fp.failed_attempts,
        "revoked_at": fp.revoked_at.isoformat() if fp.revoked_at else None,
        "revoked_reason": fp.revoked_reason,
    }


@router.get("/health")
def check_compreface_health(
    ctx: CurrentUserContext = Depends(get_current_user),
):
    try:
        client = CompreFaceClient.for_company(ctx.company)
        return client.check_health()
    except CompreFaceError as exc:
        return {
            "status": "unavailable",
            "detail": exc.message,
            "manual_fallback_allowed": ctx.company.allow_manual_attendance_fallback,
        }


@router.get("/my-status")
def get_my_face_status(
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not ctx.employee:
        raise HTTPException(status_code=404, detail="No employee record linked to this account.")
    fp = _get_or_init_profile(db, ctx.company_id, ctx.employee)
    db.commit()
    return _serialize_face_profile(fp, ctx.employee)


@router.post("/consent")
def submit_biometric_consent(
    payload: BiometricConsentRequest,
    request: Request,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not ctx.employee:
        raise HTTPException(status_code=404, detail="No employee record linked to this account.")
    fp = _get_or_init_profile(db, ctx.company_id, ctx.employee)
    ip = get_client_ip(request)

    if payload.consent_given:
        fp.consent_given = True
        fp.consent_version = payload.consent_version
        fp.consent_given_at = utc_now()
        fp.consent_ip = ip
        if fp.registration_status in ("not_registered", "revoked"):
            fp.registration_status = "pending"
    else:
        fp.consent_given = False

    log_audit(
        db,
        action="biometric.consent_updated",
        entity_type="face_profile",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=fp.id,
        ip_address=ip,
        details={"consent_given": payload.consent_given, "version": payload.consent_version},
    )
    db.commit()
    return _serialize_face_profile(fp, ctx.employee)


@router.post("/enroll")
async def enroll_face(
    request: Request,
    file: UploadFile = File(...),
    employee_id: Optional[int] = None,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    One-time biometric face enrollment via Exadel CompreFace.
    Raw image bytes are forwarded directly in memory and NEVER stored on disk or DB.
    """
    ip = get_client_ip(request)
    rate_limiter.check(
        f"face_enroll:{ctx.user.id}:{ip}",
        settings.RATE_LIMIT_FACE_REQUESTS,
        settings.RATE_LIMIT_FACE_WINDOW_SECONDS,
    )

    # Determine target employee (HR/Admin may enroll on behalf of employee with consent)
    if employee_id is not None and (not ctx.employee or employee_id != ctx.employee.id):
        if not ctx.has_role(ROLE_ADMIN, ROLE_HR):
            raise HTTPException(
                status_code=403,
                detail="You are not authorized to register another employee's face profile.",
            )
        target_emp = (
            db.query(Employee)
            .filter(Employee.id == employee_id, Employee.company_id == ctx.company_id)
            .first()
        )
        if not target_emp:
            raise HTTPException(status_code=404, detail="Employee not found in your company.")
    else:
        if not ctx.employee:
            raise HTTPException(status_code=404, detail="No employee record linked to your account.")
        target_emp = ctx.employee

    if target_emp.employment_status in ("inactive", "resigned", "terminated"):
        raise HTTPException(
            status_code=400,
            detail="Cannot enroll face profile for an inactive employee.",
        )

    fp = _get_or_init_profile(db, ctx.company_id, target_emp)
    if not fp.hr_authorized:
        raise HTTPException(
            status_code=403,
            detail="Face registration has not been authorized by HR for this employee.",
        )
    if not fp.consent_given:
        raise HTTPException(
            status_code=400,
            detail="Informed biometric consent must be accepted before enrolling your face.",
        )

    image_bytes = await file.read()
    _validate_face_upload(file, image_bytes)

    try:
        client = CompreFaceClient.for_company(ctx.company)
        enroll_res = client.register_face(
            subject=fp.compreface_subject_id,
            image_bytes=image_bytes,
            filename=file.filename or "enroll.jpg",
            content_type=file.content_type or "image/jpeg",
        )
    except CompreFaceError as exc:
        fp.last_verification_status = "enrollment_failed"
        log_audit(
            db,
            action="biometric.enroll_failed",
            entity_type="face_profile",
            company_id=ctx.company_id,
            user_id=ctx.user.id,
            entity_id=fp.id,
            ip_address=ip,
            details={"reason": exc.message},
        )
        db.commit()
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    fp.compreface_image_id = enroll_res.image_id
    fp.registration_status = "registered"
    fp.registered_at = utc_now()
    fp.revoked_at = None
    fp.revoked_reason = None
    fp.failed_attempts = 0
    fp.last_verification_status = "enrolled"

    log_audit(
        db,
        action="biometric.enrolled",
        entity_type="face_profile",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=fp.id,
        ip_address=ip,
        details={"subject_id": fp.compreface_subject_id},
    )
    db.commit()
    return {
        "message": "Face registered successfully. You can now mark daily attendance via live camera.",
        "profile": _serialize_face_profile(fp, target_emp),
    }


async def _perform_face_attendance(
    action: str,  # "check_in" | "check_out"
    request: Request,
    file: UploadFile,
    ctx: CurrentUserContext,
    db: Session,
):
    ip = get_client_ip(request)
    rate_limiter.check(
        f"face_att:{ctx.user.id}:{ip}",
        settings.RATE_LIMIT_FACE_REQUESTS,
        settings.RATE_LIMIT_FACE_WINDOW_SECONDS,
    )

    if not ctx.employee:
        raise HTTPException(status_code=404, detail="No employee record linked to this account.")

    fp = _get_or_init_profile(db, ctx.company_id, ctx.employee)
    if fp.registration_status == "revoked":
        raise HTTPException(
            status_code=403,
            detail="Your biometric face registration has been revoked. Please contact HR.",
        )
    if fp.registration_status not in ("registered", "verification_failed") or not fp.registered_at:
        raise HTTPException(
            status_code=400,
            detail="Face is not registered yet. Please complete one-time face registration first.",
        )

    image_bytes = await file.read()
    _validate_face_upload(file, image_bytes)

    now = utc_now()
    today = now.date()

    # Check duplicate check-in / invalid check-out BEFORE calling external API
    existing = (
        db.query(Attendance)
        .filter(
            Attendance.company_id == ctx.company_id,
            Attendance.employee_id == ctx.employee.id,
            Attendance.attendance_date == today,
        )
        .first()
    )
    if action == "check_in" and existing and existing.check_in_time:
        raise HTTPException(
            status_code=409,
            detail="You have already checked in today. Duplicate check-in is prevented.",
        )
    if action == "check_out" and (not existing or not existing.check_in_time):
        raise HTTPException(
            status_code=400,
            detail="Cannot check out before checking in today.",
        )
    if action == "check_out" and existing and existing.check_out_time:
        raise HTTPException(
            status_code=409,
            detail="You have already checked out today.",
        )

    try:
        client = CompreFaceClient.for_company(ctx.company)
        rec = client.recognize_face(
            image_bytes=image_bytes,
            filename=file.filename or "attendance.jpg",
            content_type=file.content_type or "image/jpeg",
            require_liveness=ctx.company.face_require_liveness,
        )
    except CompreFaceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    fp.last_verification_at = now
    fp.last_similarity_score = Decimal(f"{rec.similarity:.4f}") if rec.similarity else None

    if not rec.matched or not rec.subject:
        fp.failed_attempts += 1
        fp.last_verification_status = "failed"
        if fp.failed_attempts >= 5:
            fp.registration_status = "verification_failed"
        log_audit(
            db,
            action=f"attendance.face_{action}_failed",
            entity_type="face_profile",
            company_id=ctx.company_id,
            user_id=ctx.user.id,
            entity_id=fp.id,
            ip_address=ip,
            details={"reason": rec.message, "similarity": rec.similarity},
        )
        db.commit()
        raise HTTPException(status_code=401, detail=rec.message)

    # STRICT company + employee identity cross-check!
    expected_prefix = f"cmp_{ctx.company_id}_emp_"
    if not rec.subject.startswith(expected_prefix) or rec.subject != fp.compreface_subject_id:
        fp.failed_attempts += 1
        fp.last_verification_status = "identity_mismatch"
        log_audit(
            db,
            action="security.face_identity_mismatch",
            entity_type="face_profile",
            company_id=ctx.company_id,
            user_id=ctx.user.id,
            entity_id=fp.id,
            ip_address=ip,
            details={
                "expected_subject": fp.compreface_subject_id,
                "matched_subject": rec.subject,
                "similarity": rec.similarity,
            },
        )
        db.commit()
        raise HTTPException(
            status_code=403,
            detail="Face matched a different employee identity or company namespace. Attendance was not recorded.",
        )

    # Identity verified! Update face profile health
    fp.registration_status = "registered"
    fp.last_verification_status = "verified"
    fp.failed_attempts = 0

    if action == "check_in":
        att_status, late_min, early_min, work_min, ot_min = compute_attendance_metrics(
            ctx.company, now, None
        )
        if existing:
            existing.check_in_time = now
            existing.check_in_method = "face"
            existing.check_in_similarity = Decimal(f"{rec.similarity:.4f}")
            existing.liveness_verified = bool(rec.liveness_passed)
            existing.status = att_status
            existing.late_minutes = late_min
            record = existing
        else:
            record = Attendance(
                company_id=ctx.company_id,
                employee_id=ctx.employee.id,
                attendance_date=today,
                check_in_time=now,
                check_in_method="face",
                check_in_similarity=Decimal(f"{rec.similarity:.4f}"),
                liveness_verified=bool(rec.liveness_passed),
                status=att_status,
                late_minutes=late_min,
                early_departure_minutes=early_min,
                work_minutes=work_min,
                overtime_minutes=ot_min,
            )
            db.add(record)
        db.flush()
    else:
        assert existing is not None
        att_status, late_min, early_min, work_min, ot_min = compute_attendance_metrics(
            ctx.company, existing.check_in_time, now
        )
        existing.check_out_time = now
        existing.check_out_method = "face"
        existing.check_out_similarity = Decimal(f"{rec.similarity:.4f}")
        existing.status = att_status
        existing.late_minutes = late_min
        existing.early_departure_minutes = early_min
        existing.work_minutes = work_min
        existing.overtime_minutes = ot_min
        record = existing

    log_audit(
        db,
        action=f"attendance.face_{action}",
        entity_type="attendance",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=record.id,
        ip_address=ip,
        details={
            "employee_code": ctx.employee.employee_code,
            "similarity": round(rec.similarity, 4),
            "liveness_verified": rec.liveness_passed,
        },
    )
    db.commit()
    db.refresh(record)

    return {
        "message": f"Face verified! {'Check-in' if action == 'check_in' else 'Check-out'} recorded successfully.",
        "similarity": round(rec.similarity, 4),
        "liveness_verified": rec.liveness_passed,
        "attendance": {
            "id": record.id,
            "attendance_date": record.attendance_date.isoformat(),
            "check_in_time": record.check_in_time.isoformat() if record.check_in_time else None,
            "check_out_time": record.check_out_time.isoformat() if record.check_out_time else None,
            "status": record.status,
            "late_minutes": record.late_minutes,
            "work_minutes": record.work_minutes,
            "overtime_minutes": record.overtime_minutes,
        },
    }


@router.post("/verify-checkin")
async def verify_and_checkin(
    request: Request,
    file: UploadFile = File(...),
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await _perform_face_attendance("check_in", request, file, ctx, db)


@router.post("/verify-checkout")
async def verify_and_checkout(
    request: Request,
    file: UploadFile = File(...),
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await _perform_face_attendance("check_out", request, file, ctx, db)


@router.get("/status")
def list_face_registration_status(
    status_filter: Optional[str] = None,
    department_id: Optional[int] = None,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    q = db.query(Employee).filter(
        Employee.company_id == ctx.company_id, Employee.employment_status != "inactive"
    )
    if department_id is not None:
        q = q.filter(Employee.department_id == department_id)
    employees = q.order_by(Employee.employee_code.asc()).all()

    profiles = {
        fp.employee_id: fp
        for fp in db.query(FaceProfile).filter(FaceProfile.company_id == ctx.company_id).all()
    }
    rows = []
    for emp in employees:
        fp = profiles.get(emp.id)
        if not fp:
            fp = _get_or_init_profile(db, ctx.company_id, emp)
        if status_filter and fp.registration_status != status_filter:
            continue
        rows.append(_serialize_face_profile(fp, emp))
    db.commit()
    return rows


@router.patch("/{employee_id}/authorization")
def toggle_face_authorization(
    employee_id: int,
    payload: FaceAuthorizationRequest,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    emp = (
        db.query(Employee)
        .filter(Employee.id == employee_id, Employee.company_id == ctx.company_id)
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")
    fp = _get_or_init_profile(db, ctx.company_id, emp)
    fp.hr_authorized = payload.hr_authorized
    log_audit(
        db,
        action="biometric.authorization_updated",
        entity_type="face_profile",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=fp.id,
        ip_address=get_client_ip(request),
        details={"hr_authorized": payload.hr_authorized},
    )
    db.commit()
    return _serialize_face_profile(fp, emp)


@router.post("/{employee_id}/revoke")
def revoke_face_profile(
    employee_id: int,
    payload: FaceRevokeRequest,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    """Revoke consent and delete biometric embeddings from CompreFace."""
    emp = (
        db.query(Employee)
        .filter(Employee.id == employee_id, Employee.company_id == ctx.company_id)
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    fp = _get_or_init_profile(db, ctx.company_id, emp)
    compreface_deleted = False
    try:
        client = CompreFaceClient.for_company(ctx.company)
        client.delete_subject(fp.compreface_subject_id)
        compreface_deleted = True
    except CompreFaceError:
        compreface_deleted = False

    fp.registration_status = "revoked"
    fp.consent_given = False
    fp.compreface_image_id = None
    fp.revoked_at = utc_now()
    fp.revoked_reason = payload.reason

    if emp.user_id:
        notify_user(
            db,
            company_id=ctx.company_id,
            user_id=emp.user_id,
            title="Face Registration Revoked",
            message=f"Your face registration has been revoked/reset. Reason: {payload.reason}",
            category="biometric",
            link="face-registration",
        )

    log_audit(
        db,
        action="biometric.revoked",
        entity_type="face_profile",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=fp.id,
        ip_address=get_client_ip(request),
        details={"reason": payload.reason, "compreface_deleted": compreface_deleted},
    )
    db.commit()
    return {
        "message": "Face profile revoked and reset.",
        "compreface_deleted": compreface_deleted,
        "profile": _serialize_face_profile(fp, emp),
    }


@router.post("/{employee_id}/reset")
def reset_face_profile_for_reenrollment(
    employee_id: int,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    """Allow employee to re-enroll after HR clears the prior registration."""
    emp = (
        db.query(Employee)
        .filter(Employee.id == employee_id, Employee.company_id == ctx.company_id)
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")
    fp = _get_or_init_profile(db, ctx.company_id, emp)
    compreface_deleted = False
    try:
        client = CompreFaceClient.for_company(ctx.company)
        client.delete_subject(fp.compreface_subject_id)
        compreface_deleted = True
    except CompreFaceError:
        pass
    fp.registration_status = "pending" if fp.consent_given else "not_registered"
    fp.hr_authorized = True
    fp.failed_attempts = 0
    fp.compreface_image_id = None
    fp.registered_at = None
    fp.revoked_at = None
    log_audit(
        db,
        action="biometric.reset",
        entity_type="face_profile",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=fp.id,
        ip_address=get_client_ip(request),
        details={"compreface_deleted": compreface_deleted},
    )
    db.commit()
    return {"message": "Face registration reset. Employee may re-enroll.", "profile": _serialize_face_profile(fp, emp)}
