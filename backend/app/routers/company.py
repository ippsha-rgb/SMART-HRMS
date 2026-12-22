from __future__ import annotations

from datetime import time
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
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
from app.core.security import decrypt_secret, encrypt_secret, mask_secret
from app.models.company import Company
from app.schemas.company import CompanySettingsUpdate
from app.services.email_service import get_email_diagnostics, send_email_detailed

router = APIRouter(prefix="/api/company", tags=["Company Settings"])


def _serialize_company(company: Company, include_sensitive_meta: bool = False) -> dict:
    raw_key = decrypt_secret(company.compreface_api_key_encrypted)
    data = {
        "id": company.id,
        "company_code": company.company_code,
        "name": company.name,
        "industry": company.industry,
        "email": company.email,
        "phone": company.phone,
        "website": company.website,
        "address": company.address,
        "timezone": company.timezone,
        "currency": company.currency,
        "work_start_time": company.work_start_time.strftime("%H:%M") if company.work_start_time else "09:00",
        "work_end_time": company.work_end_time.strftime("%H:%M") if company.work_end_time else "18:00",
        "grace_period_minutes": company.grace_period_minutes,
        "overtime_after_minutes": company.overtime_after_minutes,
        "working_days_json": company.working_days_json or [0, 1, 2, 3, 4],
        "holidays_json": company.holidays_json or [],
        "payroll_settings_json": company.payroll_settings_json or {},
        "face_similarity_threshold": float(company.face_similarity_threshold),
        "face_require_liveness": company.face_require_liveness,
        "allow_manual_attendance_fallback": company.allow_manual_attendance_fallback,
        "compreface_configured": bool(raw_key),
        "created_at": company.created_at.isoformat() if company.created_at else None,
    }
    if include_sensitive_meta:
        data["compreface_base_url"] = company.compreface_base_url
        data["compreface_api_key_masked"] = mask_secret(raw_key)
    return data


def _parse_time_str(val: str) -> time:
    parts = [int(p) for p in val.split(":")]
    return time(hour=parts[0], minute=parts[1], second=parts[2] if len(parts) > 2 else 0)


@router.get("/settings")
def get_company_settings(ctx: CurrentUserContext = Depends(get_current_user)):
    include_meta = ctx.has_role(ROLE_ADMIN, ROLE_HR)
    return _serialize_company(ctx.company, include_sensitive_meta=include_meta)


@router.put("/settings")
def update_company_settings(
    payload: CompanySettingsUpdate,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    company = db.query(Company).filter(Company.id == ctx.company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company workspace not found.")

    update_data = payload.model_dump(exclude_unset=True)
    # Only Admins may alter CompreFace API key or base URL credentials
    if ("compreface_api_key" in update_data or "compreface_base_url" in update_data) and not ctx.has_role(ROLE_ADMIN):
        raise HTTPException(
            status_code=403,
            detail="Only Company Admin can modify CompreFace API credentials.",
        )

    audit_details: dict = {}
    for field, value in update_data.items():
        if field == "compreface_api_key":
            if value is not None and value.strip() != "":
                company.compreface_api_key_encrypted = encrypt_secret(value.strip())
                audit_details["compreface_api_key"] = "updated"
        elif field == "work_start_time" and value:
            company.work_start_time = _parse_time_str(value)
            audit_details[field] = value
        elif field == "work_end_time" and value:
            company.work_end_time = _parse_time_str(value)
            audit_details[field] = value
        elif field == "face_similarity_threshold" and value is not None:
            company.face_similarity_threshold = Decimal(str(round(value, 3)))
            audit_details[field] = value
        else:
            setattr(company, field, value)
            if field != "holidays_json":
                audit_details[field] = value

    log_audit(
        db,
        action="company.settings_updated",
        entity_type="company",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=company.id,
        ip_address=get_client_ip(request),
        details=audit_details,
    )
    db.commit()
    db.refresh(company)
    return _serialize_company(company, include_sensitive_meta=True)


@router.post("/test-email")
def test_smtp_email(
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN)),
):
    """Send a diagnostic test email to the signed-in Admin to verify SMTP configuration."""
    sent, err = send_email_detailed(
        to_email=ctx.user.email,
        subject=f"Smart HRMS SMTP Test — {ctx.company.name}",
        body_text=(
            f"Hello {ctx.user.full_name},\n\n"
            f"Your Gmail/SMTP email configuration for {ctx.company.name} is working correctly!\n"
        ),
    )
    return {
        "sent": sent,
        "recipient": ctx.user.email,
        "error": err,
        "diagnostics": get_email_diagnostics(),
    }
