from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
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
from app.core.security import (
    create_access_token,
    generate_secure_token,
    hash_password,
    hash_token,
    utc_now,
    verify_password,
)
from app.models.auth import User, UserRole
from app.models.company import Company
from app.models.organization import Department, Designation, Employee
from app.routers.helpers import (
    ensure_employee_leave_balances,
    ensure_roles_and_permissions,
    generate_company_code,
    provision_default_leave_types,
    serialize_user,
)
from app.schemas.auth import (
    ActivateAccountRequest,
    ChangePasswordRequest,
    CompanyRegisterRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ResetPasswordRequest,
    UserCreateRequest,
    UserUpdateRequest,
)
from app.services.email_service import send_email
from app.services.notification_service import notify_company_roles

router = APIRouter(prefix="/api/auth", tags=["Authentication & Users"])


@router.get("/public-config")
def get_public_auth_config():
    """Expose non-sensitive UI flags (hides demo quick-login buttons in production)."""
    return {
        "demo_mode": bool(settings.DEBUG and settings.APP_ENV.lower() != "production"),
    }


@router.post("/register-company", status_code=status.HTTP_201_CREATED)
def register_company(
    payload: CompanyRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip = get_client_ip(request)
    rate_limiter.check(
        f"register_company:{ip}",
        settings.RATE_LIMIT_AUTH_REQUESTS,
        settings.RATE_LIMIT_AUTH_WINDOW_SECONDS,
    )

    admin_email = payload.admin_email.lower().strip()
    if db.query(User.id).filter(User.email == admin_email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    roles = ensure_roles_and_permissions(db)
    company_code = generate_company_code(payload.company_name, db)

    company = Company(
        company_code=company_code,
        name=payload.company_name.strip(),
        industry=payload.industry,
        email=payload.company_email.lower().strip(),
        phone=payload.phone,
        website=payload.website,
        address=payload.address,
        currency=payload.currency.upper(),
        timezone=payload.timezone,
        compreface_base_url=settings.COMPREFACE_BASE_URL,
    )
    db.add(company)
    db.flush()

    user = User(
        company_id=company.id,
        email=admin_email,
        full_name=payload.admin_full_name.strip(),
        password_hash=hash_password(payload.admin_password),
        status="active",
        is_active=True,
        is_activated=True,
    )
    db.add(user)
    db.flush()

    db.add(
        UserRole(user_id=user.id, role_id=roles[ROLE_ADMIN].id, company_id=company.id)
    )

    # Seed starter department, designation, and leave types for immediate onboarding
    dept = Department(company_id=company.id, name="Administration", code="ADMIN")
    db.add(dept)
    db.flush()
    desig = Designation(
        company_id=company.id,
        department_id=dept.id,
        title="Company Administrator",
        level="Executive",
    )
    db.add(desig)
    db.flush()

    emp = Employee(
        company_id=company.id,
        user_id=user.id,
        employee_code="EMP-001",
        full_name=user.full_name,
        email=user.email,
        department_id=dept.id,
        designation_id=desig.id,
        joining_date=utc_now().date(),
        employment_type="full_time",
        employment_status="active",
        employment_history_json=[
            {"event": "Company Created & Admin Onboarded", "date": utc_now().date().isoformat()}
        ],
    )
    db.add(emp)
    db.flush()

    provision_default_leave_types(db, company.id)
    ensure_employee_leave_balances(db, company.id, emp.id, utc_now().year)

    log_audit(
        db,
        action="company.registered",
        entity_type="company",
        company_id=company.id,
        user_id=user.id,
        entity_id=company.id,
        ip_address=ip,
        details={"company_code": company_code, "admin_email": admin_email},
    )
    db.commit()
    db.refresh(company)
    db.refresh(user)

    token = create_access_token(
        user_id=user.id,
        company_id=company.id,
        roles=[ROLE_ADMIN],
        email=user.email,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        "user": serialize_user(user, company, emp),
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = get_client_ip(request)
    rate_limiter.check(
        f"login:{ip}",
        settings.RATE_LIMIT_AUTH_REQUESTS,
        settings.RATE_LIMIT_AUTH_WINDOW_SECONDS,
    )

    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        detail = (
            "No account found with this email address. Please check your email."
            if settings.DEBUG
            else "Invalid email or password."
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
        )

    if not user.is_activated:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is pending activation. Please use your invitation link first.",
        )
    if not verify_password(payload.password, user.password_hash):
        log_audit(
            db,
            action="auth.login_failed",
            entity_type="user",
            company_id=user.company_id,
            user_id=user.id,
            entity_id=user.id,
            ip_address=ip,
            details={"reason": "invalid_password"},
        )
        db.commit()
        detail = (
            "Incorrect password. Please try again or use Forgot password."
            if settings.DEBUG
            else "Invalid email or password."
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Please contact your HR/Admin.",
        )

    company = db.query(Company).filter(Company.id == user.company_id).first()
    if not company or not company.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your company workspace is inactive.",
        )

    user.last_login_at = utc_now()
    employee = (
        db.query(Employee)
        .filter(Employee.user_id == user.id, Employee.company_id == company.id)
        .first()
    )
    user_data = serialize_user(user, company, employee)

    log_audit(
        db,
        action="auth.login",
        entity_type="user",
        company_id=company.id,
        user_id=user.id,
        entity_id=user.id,
        ip_address=ip,
    )
    db.commit()

    token = create_access_token(
        user_id=user.id,
        company_id=company.id,
        roles=user_data["roles"],
        email=user.email,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        "user": user_data,
    }


@router.post("/activate")
def activate_account(
    payload: ActivateAccountRequest, request: Request, db: Session = Depends(get_db)
):
    ip = get_client_ip(request)
    rate_limiter.check(
        f"activate:{ip}",
        settings.RATE_LIMIT_AUTH_REQUESTS,
        settings.RATE_LIMIT_AUTH_WINDOW_SECONDS,
    )

    token_digest = hash_token(payload.token.strip())
    user = db.query(User).filter(User.activation_token_hash == token_digest).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used activation token.",
        )
    if user.activation_expires_at and user.activation_expires_at < utc_now():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Activation token has expired. Please request a new invitation from HR.",
        )

    user.password_hash = hash_password(payload.password)
    user.is_activated = True
    user.is_active = True
    user.status = "active"
    user.activation_token_hash = None
    user.activation_expires_at = None

    notify_company_roles(
        db,
        company_id=user.company_id,
        role_names=[ROLE_HR, ROLE_ADMIN],
        title=f"Account Activated: {user.full_name}",
        message=f"{user.email} has activated their Smart HRMS account and set a password.",
        category="onboarding",
        link="employees",
    )
    log_audit(
        db,
        action="auth.account_activated",
        entity_type="user",
        company_id=user.company_id,
        user_id=user.id,
        entity_id=user.id,
        ip_address=ip,
    )
    db.commit()
    return {"message": "Account activated successfully. You can now log in."}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)
):
    ip = get_client_ip(request)
    rate_limiter.check(
        f"forgot:{ip}",
        settings.RATE_LIMIT_AUTH_REQUESTS,
        settings.RATE_LIMIT_AUTH_WINDOW_SECONDS,
    )

    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email, User.is_active.is_(True)).first()
    dev_token = None
    if user:
        raw_token = generate_secure_token(32)
        user.reset_token_hash = hash_token(raw_token)
        user.reset_expires_at = utc_now() + timedelta(minutes=settings.RESET_TOKEN_EXPIRE_MINUTES)
        reset_link = f"{settings.FRONTEND_BASE_URL}/forgot-password.html?token={raw_token}"
        send_email(
            to_email=user.email,
            subject="Smart HRMS Password Reset Request",
            body_text=(
                f"Hello {user.full_name},\n\n"
                f"Use the link below to reset your password (valid for {settings.RESET_TOKEN_EXPIRE_MINUTES} minutes):\n"
                f"{reset_link}\n\n"
                f"If you did not request this, you can safely ignore this email."
            ),
        )
        log_audit(
            db,
            action="auth.password_reset_requested",
            entity_type="user",
            company_id=user.company_id,
            user_id=user.id,
            entity_id=user.id,
            ip_address=ip,
        )
        db.commit()
        if settings.DEBUG and not settings.SMTP_HOST:
            dev_token = raw_token

    response = {
        "message": "If an active account exists for that email, a password reset link has been sent."
    }
    if dev_token:
        response["dev_reset_token"] = dev_token
    return response


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)
):
    ip = get_client_ip(request)
    token_digest = hash_token(payload.token.strip())
    user = db.query(User).filter(User.reset_token_hash == token_digest).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used password reset token.",
        )
    if user.reset_expires_at and user.reset_expires_at < utc_now():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token has expired.",
        )

    user.password_hash = hash_password(payload.new_password)
    user.reset_token_hash = None
    user.reset_expires_at = None
    log_audit(
        db,
        action="auth.password_reset_completed",
        entity_type="user",
        company_id=user.company_id,
        user_id=user.id,
        entity_id=user.id,
        ip_address=ip,
    )
    db.commit()
    return {"message": "Password updated successfully. You can now sign in."}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, ctx.user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    ctx.user.password_hash = hash_password(payload.new_password)
    log_audit(
        db,
        action="auth.password_changed",
        entity_type="user",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=ctx.user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Password changed successfully."}


@router.get("/me")
def get_me(ctx: CurrentUserContext = Depends(get_current_user)):
    data = serialize_user(ctx.user, ctx.company, ctx.employee)
    data["permissions"] = sorted(ctx.permissions)
    return data


@router.post("/logout")
def logout(
    request: Request,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    log_audit(
        db,
        action="auth.logout",
        entity_type="user",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=ctx.user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Signed out successfully."}


@router.get("/users")
def list_company_users(
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    users = (
        db.query(User)
        .filter(User.company_id == ctx.company_id)
        .order_by(User.created_at.desc())
        .all()
    )
    emp_map = {
        e.user_id: e
        for e in db.query(Employee)
        .filter(Employee.company_id == ctx.company_id, Employee.user_id.isnot(None))
        .all()
    }
    return [serialize_user(u, ctx.company, emp_map.get(u.id)) for u in users]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_company_user(
    payload: UserCreateRequest,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    email = payload.email.lower().strip()
    if db.query(User.id).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email is already registered.")

    roles = ensure_roles_and_permissions(db)
    raw_token = None
    if payload.password:
        pw_hash = hash_password(payload.password)
        is_activated = True
        u_status = "active"
        tok_hash = None
        tok_exp = None
    else:
        pw_hash = None
        is_activated = False
        u_status = "pending_activation"
        raw_token = generate_secure_token(32)
        tok_hash = hash_token(raw_token)
        tok_exp = utc_now() + timedelta(hours=settings.ACTIVATION_TOKEN_EXPIRE_HOURS)

    user = User(
        company_id=ctx.company_id,
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=pw_hash,
        status=u_status,
        is_active=True,
        is_activated=is_activated,
        activation_token_hash=tok_hash,
        activation_expires_at=tok_exp,
    )
    db.add(user)
    db.flush()
    db.add(
        UserRole(
            user_id=user.id,
            role_id=roles[payload.role].id,
            company_id=ctx.company_id,
        )
    )

    if raw_token and payload.send_invitation:
        link = f"{settings.FRONTEND_BASE_URL}/activate.html?token={raw_token}"
        send_email(
            to_email=user.email,
            subject=f"Activate your {ctx.company.name} Smart HRMS account",
            body_text=(
                f"Hello {user.full_name},\n\n"
                f"You have been invited as {payload.role.replace('_', ' ').title()} at {ctx.company.name}.\n"
                f"Activate your account here: {link}\n"
            ),
        )

    log_audit(
        db,
        action="user.created",
        entity_type="user",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=user.id,
        ip_address=get_client_ip(request),
        details={"email": email, "role": payload.role},
    )
    db.commit()
    db.refresh(user)
    result = serialize_user(user, ctx.company, None)
    if raw_token and settings.DEBUG and not settings.SMTP_HOST:
        result["dev_activation_token"] = raw_token
    return result


@router.patch("/users/{user_id}")
def update_company_user(
    user_id: int,
    payload: UserUpdateRequest,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    user = (
        db.query(User)
        .filter(User.id == user_id, User.company_id == ctx.company_id)
        .first()
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found in your company.")

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.is_active is not None:
        if user.id == ctx.user.id and not payload.is_active:
            raise HTTPException(status_code=400, detail="You cannot deactivate your own account.")
        user.is_active = payload.is_active
        user.status = "active" if (payload.is_active and user.is_activated) else (
            "inactive" if not payload.is_active else "pending_activation"
        )
    if payload.role is not None:
        roles = ensure_roles_and_permissions(db)
        db.query(UserRole).filter(
            UserRole.user_id == user.id, UserRole.company_id == ctx.company_id
        ).delete()
        db.add(
            UserRole(
                user_id=user.id,
                role_id=roles[payload.role].id,
                company_id=ctx.company_id,
            )
        )

    log_audit(
        db,
        action="user.updated",
        entity_type="user",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=user.id,
        ip_address=get_client_ip(request),
        details=payload.model_dump(exclude_none=True),
    )
    db.commit()
    db.refresh(user)
    linked_emp = (
        db.query(Employee)
        .filter(Employee.user_id == user.id, Employee.company_id == ctx.company_id)
        .first()
    )
    return serialize_user(user, ctx.company, linked_emp)
