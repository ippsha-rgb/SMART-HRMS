from __future__ import annotations

import secrets
from datetime import timedelta
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.audit import log_audit
from app.core.config import settings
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
from app.core.security import generate_secure_token, hash_token, utc_now
from app.models.auth import User, UserRole
from app.models.biometric import FaceProfile
from app.models.organization import Department, Designation, Employee
from app.models.payroll import SalaryStructure
from app.routers.helpers import (
    ensure_employee_leave_balances,
    ensure_roles_and_permissions,
    serialize_employee,
)
from app.schemas.company import EmployeeCreate, EmployeeUpdate, SelfProfileUpdate
from app.services.compreface import build_subject_id
from app.services.email_service import send_email_detailed
from app.services.notification_service import notify_company_roles, notify_user

router = APIRouter(prefix="/api/employees", tags=["Employees"])

ALLOWED_IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


@router.get("/me")
def get_my_profile(
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not ctx.employee:
        raise HTTPException(status_code=404, detail="No employee profile linked to your account.")
    data = serialize_employee(ctx.employee, include_history=True)
    face = (
        db.query(FaceProfile)
        .filter(
            FaceProfile.employee_id == ctx.employee.id,
            FaceProfile.company_id == ctx.company_id,
        )
        .first()
    )
    data["face_status"] = face.registration_status if face else "not_registered"
    data["consent_given"] = face.consent_given if face else False
    return data


@router.put("/me")
def update_my_profile(
    payload: SelfProfileUpdate,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not ctx.employee:
        raise HTTPException(status_code=404, detail="No employee profile linked to your account.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(ctx.employee, k, v)
    db.commit()
    db.refresh(ctx.employee)
    return serialize_employee(ctx.employee, include_history=True)


@router.get("")
def list_employees(
    search: Optional[str] = None,
    department_id: Optional[int] = None,
    employment_status: Optional[str] = Query(None, alias="status"),
    sort_by: str = Query("created_at", pattern="^(full_name|employee_code|joining_date|created_at)$"),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR, ROLE_PM)),
    db: Session = Depends(get_db),
):
    q = db.query(Employee).filter(Employee.company_id == ctx.company_id)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Employee.full_name.ilike(term),
                Employee.email.ilike(term),
                Employee.employee_code.ilike(term),
            )
        )
    if department_id is not None:
        q = q.filter(Employee.department_id == department_id)
    if employment_status:
        q = q.filter(Employee.employment_status == employment_status)

    col = getattr(Employee, sort_by, Employee.created_at)
    q = q.order_by(col.asc() if sort_dir == "asc" else col.desc())
    employees = q.all()

    face_map = {
        fp.employee_id: fp
        for fp in db.query(FaceProfile).filter(FaceProfile.company_id == ctx.company_id).all()
    }
    user_map = {
        u.id: u
        for u in db.query(User).filter(User.company_id == ctx.company_id).all()
    }
    name_map = {
        eid: fname
        for eid, fname in db.query(Employee.id, Employee.full_name)
        .filter(Employee.company_id == ctx.company_id)
        .all()
    }

    result = []
    for emp in employees:
        d = serialize_employee(emp)
        fp = face_map.get(emp.id)
        usr = user_map.get(emp.user_id) if emp.user_id else None
        d["face_registration_status"] = fp.registration_status if fp else "not_registered"
        d["account_status"] = usr.status if usr else "unlinked"
        d["reporting_manager_name"] = name_map.get(emp.reporting_manager_id)
        user_roles = (
            {ur.role.name for ur in usr.user_roles if ur.company_id == ctx.company_id and ur.role}
            if usr
            else set()
        )
        primary_role = "employee"
        for pref in (ROLE_ADMIN, ROLE_HR, ROLE_PM, "employee"):
            if pref in user_roles:
                primary_role = pref
                break
        d["role"] = primary_role
        result.append(d)
    return result


@router.get("/{employee_id}")
def get_employee(
    employee_id: int,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    emp = (
        db.query(Employee)
        .filter(Employee.id == employee_id, Employee.company_id == ctx.company_id)
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found in your company.")

    # Employees can only view their own full record
    if not ctx.has_role(ROLE_ADMIN, ROLE_HR, ROLE_PM):
        if not ctx.employee or ctx.employee.id != emp.id:
            raise HTTPException(status_code=403, detail="Access denied.")

    data = serialize_employee(emp, include_history=True)
    fp = (
        db.query(FaceProfile)
        .filter(FaceProfile.employee_id == emp.id, FaceProfile.company_id == ctx.company_id)
        .first()
    )
    data["face_registration_status"] = fp.registration_status if fp else "not_registered"
    data["face_consent_given"] = fp.consent_given if fp else False

    if ctx.has_role(ROLE_ADMIN, ROLE_HR) or (ctx.employee and ctx.employee.id == emp.id):
        sal = (
            db.query(SalaryStructure)
            .filter(
                SalaryStructure.employee_id == emp.id,
                SalaryStructure.company_id == ctx.company_id,
            )
            .first()
        )
        if sal:
            data["salary_structure"] = {
                "basic_salary": float(sal.basic_salary),
                "hra_allowance": float(sal.hra_allowance),
                "transport_allowance": float(sal.transport_allowance),
                "other_allowances": float(sal.other_allowances),
                "tax_deduction": float(sal.tax_deduction),
                "pf_deduction": float(sal.pf_deduction),
                "other_deductions": float(sal.other_deductions),
                "overtime_hourly_rate": float(sal.overtime_hourly_rate),
                "currency": sal.currency,
            }
    return data


@router.post("", status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    # Enforce role privilege guard: HR cannot create Admin accounts
    if payload.role == ROLE_ADMIN and not ctx.has_role(ROLE_ADMIN):
        raise HTTPException(
            status_code=403, detail="Only Company Admin can assign the Admin role."
        )

    code = payload.employee_code.strip().upper()
    email = payload.email.lower().strip()

    if (
        db.query(Employee.id)
        .filter(Employee.company_id == ctx.company_id, Employee.employee_code == code)
        .first()
    ):
        raise HTTPException(status_code=409, detail="Employee ID already exists in your company.")

    if db.query(User.id).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    if payload.department_id:
        if not db.query(Department.id).filter(
            Department.id == payload.department_id, Department.company_id == ctx.company_id
        ).first():
            raise HTTPException(status_code=404, detail="Department not found in your company.")

    if payload.designation_id:
        if not db.query(Designation.id).filter(
            Designation.id == payload.designation_id, Designation.company_id == ctx.company_id
        ).first():
            raise HTTPException(status_code=404, detail="Designation not found in your company.")

    if payload.reporting_manager_id:
        if not db.query(Employee.id).filter(
            Employee.id == payload.reporting_manager_id, Employee.company_id == ctx.company_id
        ).first():
            raise HTTPException(status_code=404, detail="Reporting manager not found in your company.")

    roles = ensure_roles_and_permissions(db)
    raw_token = generate_secure_token(32)

    user = User(
        company_id=ctx.company_id,
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=None,
        status="pending_activation",
        is_active=True,
        is_activated=False,
        activation_token_hash=hash_token(raw_token),
        activation_expires_at=utc_now() + timedelta(hours=settings.ACTIVATION_TOKEN_EXPIRE_HOURS),
    )
    db.add(user)
    db.flush()
    db.add(
        UserRole(user_id=user.id, role_id=roles[payload.role].id, company_id=ctx.company_id)
    )

    emp = Employee(
        company_id=ctx.company_id,
        user_id=user.id,
        employee_code=code,
        full_name=payload.full_name.strip(),
        email=email,
        phone=payload.phone,
        date_of_birth=payload.date_of_birth,
        gender=payload.gender,
        address=payload.address,
        department_id=payload.department_id,
        designation_id=payload.designation_id,
        joining_date=payload.joining_date,
        employment_type=payload.employment_type,
        employment_status=payload.employment_status,
        reporting_manager_id=payload.reporting_manager_id,
        emergency_contact=payload.emergency_contact,
        employment_history_json=[
            {
                "event": "Employee onboarded by HR/Admin",
                "date": payload.joining_date.isoformat(),
                "role": payload.role,
            }
        ],
    )
    db.add(emp)
    db.flush()

    # Initialize isolated face profile row (status: not_registered, no biometric image stored)
    subject_id = build_subject_id(ctx.company_id, code)
    db.add(
        FaceProfile(
            company_id=ctx.company_id,
            employee_id=emp.id,
            compreface_subject_id=subject_id,
            registration_status="not_registered",
            hr_authorized=True,
            consent_given=False,
        )
    )

    # Optional initial salary structure
    if payload.basic_salary is not None:
        db.add(
            SalaryStructure(
                company_id=ctx.company_id,
                employee_id=emp.id,
                basic_salary=payload.basic_salary,
                hra_allowance=payload.hra_allowance or 0,
                transport_allowance=payload.transport_allowance or 0,
                other_allowances=payload.other_allowances or 0,
                tax_deduction=payload.tax_deduction or 0,
                pf_deduction=payload.pf_deduction or 0,
                other_deductions=payload.other_deductions or 0,
                overtime_hourly_rate=payload.overtime_hourly_rate or 0,
                currency=ctx.company.currency,
                effective_from=payload.joining_date,
            )
        )

    ensure_employee_leave_balances(db, ctx.company_id, emp.id, utc_now().year)

    activation_link = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/activate.html?token={raw_token}"
    email_sent = False
    email_error = None
    if payload.send_invitation:
        email_sent, email_error = send_email_detailed(
            to_email=email,
            subject=f"Welcome to {ctx.company.name} — Activate Your Smart HRMS Account",
            body_text=(
                f"Hello {emp.full_name},\n\n"
                f"Your employee record ({code}) has been created at {ctx.company.name}.\n"
                f"Please activate your account and create your password using the link below:\n"
                f"{activation_link}\n\n"
                f"After logging in, you can complete one-time biometric face enrollment with your consent.\n"
            ),
        )
        notify_user(
            db,
            company_id=ctx.company_id,
            user_id=user.id,
            title="Welcome to Smart HRMS",
            message="Please review biometric consent and complete your one-time face registration.",
            category="invitation",
            link="face-registration",
        )
        notify_company_roles(
            db,
            company_id=ctx.company_id,
            role_names=[ROLE_HR, ROLE_ADMIN],
            title=f"Employee Added: {emp.full_name} ({code})",
            message=(
                f"Activation email sent to {email}."
                if email_sent
                else f"Employee added, but activation email could not be sent to {email}. Use 'Copy Link' or Resend Invite."
            ),
            category="onboarding",
            link="employees",
        )
    else:
        notify_company_roles(
            db,
            company_id=ctx.company_id,
            role_names=[ROLE_HR, ROLE_ADMIN],
            title=f"Employee Added: {emp.full_name} ({code})",
            message=f"{emp.full_name} was added without sending an invitation email.",
            category="onboarding",
            link="employees",
        )

    log_audit(
        db,
        action="employee.created",
        entity_type="employee",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=emp.id,
        ip_address=get_client_ip(request),
        details={
            "employee_code": code,
            "email": email,
            "role": payload.role,
            "email_sent": email_sent,
        },
    )
    db.commit()
    db.refresh(emp)

    resp = serialize_employee(emp, include_history=True)
    # Return the activation link to the authenticated HR/Admin whenever email delivery did not succeed
    # so onboarding never gets silently stuck.
    expose_link = bool(payload.send_invitation and not email_sent) or (settings.DEBUG and not settings.SMTP_HOST)
    resp["email_sent"] = email_sent
    resp["email_error"] = email_error
    resp["activation_link"] = activation_link if expose_link else None
    resp["dev_activation_token"] = raw_token if (settings.DEBUG and not settings.SMTP_HOST) else None
    resp["face_registration_status"] = "not_registered"
    return resp


@router.put("/{employee_id}")
def update_employee(
    employee_id: int,
    payload: EmployeeUpdate,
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
        raise HTTPException(status_code=404, detail="Employee not found in your company.")

    updates = payload.model_dump(exclude_unset=True)
    if "department_id" in updates and updates["department_id"] is not None:
        if not db.query(Department.id).filter(
            Department.id == updates["department_id"], Department.company_id == ctx.company_id
        ).first():
            raise HTTPException(status_code=404, detail="Department not found in your company.")
    if "designation_id" in updates and updates["designation_id"] is not None:
        if not db.query(Designation.id).filter(
            Designation.id == updates["designation_id"], Designation.company_id == ctx.company_id
        ).first():
            raise HTTPException(status_code=404, detail="Designation not found in your company.")
    if "reporting_manager_id" in updates and updates["reporting_manager_id"] is not None:
        if updates["reporting_manager_id"] == emp.id:
            raise HTTPException(status_code=400, detail="An employee cannot be their own reporting manager.")
        if not db.query(Employee.id).filter(
            Employee.id == updates["reporting_manager_id"], Employee.company_id == ctx.company_id
        ).first():
            raise HTTPException(status_code=404, detail="Reporting manager not found in your company.")

    for k, v in updates.items():
        setattr(emp, k, v)

    history = list(emp.employment_history_json or [])
    history.append(
        {
            "event": "Employee details updated",
            "date": utc_now().date().isoformat(),
            "fields": sorted(updates.keys()),
        }
    )
    emp.employment_history_json = history

    if updates.get("employment_status") in ("resigned", "terminated", "inactive") and emp.user_id:
        usr = db.query(User).filter(User.id == emp.user_id, User.company_id == ctx.company_id).first()
        if usr:
            usr.is_active = False
            usr.status = "inactive"
    elif updates.get("employment_status") in ("active", "probation") and emp.user_id:
        usr = db.query(User).filter(User.id == emp.user_id, User.company_id == ctx.company_id).first()
        if usr and not usr.is_active:
            usr.is_active = True
            usr.status = "active" if usr.is_activated else "pending_activation"

    log_audit(
        db,
        action="employee.updated",
        entity_type="employee",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=emp.id,
        ip_address=get_client_ip(request),
        details={"fields": sorted(updates.keys())},
    )
    db.commit()
    db.refresh(emp)
    return serialize_employee(emp, include_history=True)


@router.post("/{employee_id}/deactivate")
def deactivate_employee(
    employee_id: int,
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
        raise HTTPException(status_code=404, detail="Employee not found in your company.")
    if ctx.employee and ctx.employee.id == emp.id:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own employee record.")

    emp.employment_status = "inactive"
    if emp.user_id:
        usr = db.query(User).filter(User.id == emp.user_id, User.company_id == ctx.company_id).first()
        if usr:
            usr.is_active = False
            usr.status = "inactive"

    history = list(emp.employment_history_json or [])
    history.append({"event": "Employee deactivated", "date": utc_now().date().isoformat()})
    emp.employment_history_json = history

    log_audit(
        db,
        action="employee.deactivated",
        entity_type="employee",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=emp.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Employee deactivated successfully. Historical records preserved."}


@router.post("/{employee_id}/resend-invitation")
def resend_invitation(
    employee_id: int,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    emp = (
        db.query(Employee)
        .filter(Employee.id == employee_id, Employee.company_id == ctx.company_id)
        .first()
    )
    if not emp or not emp.user_id:
        raise HTTPException(status_code=404, detail="Employee or linked user account not found.")
    user = db.query(User).filter(User.id == emp.user_id, User.company_id == ctx.company_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Linked user not found.")
    if user.is_activated:
        raise HTTPException(status_code=400, detail="This employee account is already activated.")

    raw_token = generate_secure_token(32)
    user.activation_token_hash = hash_token(raw_token)
    user.activation_expires_at = utc_now() + timedelta(hours=settings.ACTIVATION_TOKEN_EXPIRE_HOURS)
    activation_link = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/activate.html?token={raw_token}"
    email_sent, email_error = send_email_detailed(
        to_email=user.email,
        subject=f"Reminder: Activate your {ctx.company.name} Smart HRMS account",
        body_text=f"Hello {emp.full_name},\n\nActivate your account here: {activation_link}\n",
    )
    notify_company_roles(
        db,
        company_id=ctx.company_id,
        role_names=[ROLE_HR, ROLE_ADMIN],
        title=f"Invitation Resent: {emp.full_name}",
        message=(
            f"Reminder email sent to {user.email}."
            if email_sent
            else f"Could not email {user.email} — copy the activation link to share manually."
        ),
        category="onboarding",
        link="employees",
    )
    log_audit(
        db,
        action="employee.invitation_resent",
        entity_type="employee",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=emp.id,
        ip_address=get_client_ip(request),
        details={"email_sent": email_sent},
    )
    db.commit()
    return {
        "message": (
            f"Invitation email sent to {user.email}."
            if email_sent
            else "Email could not be delivered. Copy the activation link below to share manually."
        ),
        "email_sent": email_sent,
        "email_error": email_error,
        "dev_activation_token": raw_token if (settings.DEBUG and not settings.SMTP_HOST) else None,
        "activation_link": activation_link if not email_sent else None,
    }


@router.post("/{employee_id}/profile-photo")
async def upload_profile_photo(
    employee_id: int,
    file: UploadFile = File(...),
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Profile photo is strictly separate from biometric face enrollment."""
    from io import BytesIO
    from PIL import Image, UnidentifiedImageError

    emp = (
        db.query(Employee)
        .filter(Employee.id == employee_id, Employee.company_id == ctx.company_id)
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")
    if not ctx.has_role(ROLE_ADMIN, ROLE_HR) and (not ctx.employee or ctx.employee.id != emp.id):
        raise HTTPException(status_code=403, detail="Not permitted to update this profile photo.")

    ext = ALLOWED_IMAGE_TYPES.get(file.content_type or "")
    if not ext:
        raise HTTPException(status_code=400, detail="Only JPEG, PNG, or WebP images are allowed.")

    contents = await file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(contents) > max_bytes:
        raise HTTPException(
            status_code=400, detail=f"Image exceeds max size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    try:
        with Image.open(BytesIO(contents)) as img:
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid image.")

    upload_dir = Path(settings.UPLOAD_DIR) / f"company_{ctx.company_id}"
    upload_dir.mkdir(parents=True, exist_ok=True)
    filename = f"emp_{emp.id}_{secrets.token_hex(6)}{ext}"
    dest = upload_dir / filename
    dest.write_bytes(contents)

    emp.profile_photo_path = f"uploads/profiles/company_{ctx.company_id}/{filename}"
    db.commit()
    return {"profile_photo_url": f"/{emp.profile_photo_path}"}
