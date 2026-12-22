from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable, Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.auth import User
from app.models.company import Company
from app.models.organization import Employee

bearer_scheme = HTTPBearer(auto_error=False)

ROLE_ADMIN = "admin"
ROLE_HR = "hr_manager"
ROLE_PM = "project_manager"
ROLE_EMPLOYEE = "employee"

ALL_ROLES = {ROLE_ADMIN, ROLE_HR, ROLE_PM, ROLE_EMPLOYEE}


@dataclass
class CurrentUserContext:
    user: User
    company: Company
    company_id: int
    roles: list[str]
    permissions: set[str]
    employee: Optional[Employee]

    def has_role(self, *role_names: str) -> bool:
        return any(r in self.roles for r in role_names)

    def has_permission(self, permission_code: str) -> bool:
        return ROLE_ADMIN in self.roles or permission_code in self.permissions

    @property
    def primary_role(self) -> str:
        for preferred in (ROLE_ADMIN, ROLE_HR, ROLE_PM, ROLE_EMPLOYEE):
            if preferred in self.roles:
                return preferred
        return ROLE_EMPLOYEE


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> CurrentUserContext:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = int(payload.get("sub"))
        token_company_id = int(payload.get("company_id"))
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token claims",
        )

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active or not user.is_activated:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or not activated",
        )

    # Strict multi-company isolation check: token company must match DB company
    if user.company_id != token_company_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-company access denied",
        )

    company = db.query(Company).filter(Company.id == user.company_id).first()
    if not company or not company.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Company workspace is inactive",
        )

    roles: list[str] = []
    permissions: set[str] = set()
    for ur in user.user_roles:
        if ur.company_id == user.company_id and ur.role:
            roles.append(ur.role.name)
            for perm in ur.role.permissions:
                permissions.add(perm.code)

    if not roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No role assigned to user in this company",
        )

    employee = (
        db.query(Employee)
        .filter(Employee.user_id == user.id, Employee.company_id == user.company_id)
        .first()
    )

    return CurrentUserContext(
        user=user,
        company=company,
        company_id=user.company_id,
        roles=sorted(set(roles)),
        permissions=permissions,
        employee=employee,
    )


def require_roles(*allowed_roles: str) -> Callable:
    def dependency(ctx: CurrentUserContext = Depends(get_current_user)) -> CurrentUserContext:
        if not ctx.has_role(*allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return ctx

    return dependency


def require_permissions(*required_permissions: Iterable[str]) -> Callable:
    flat = [p for p in required_permissions]

    def dependency(ctx: CurrentUserContext = Depends(get_current_user)) -> CurrentUserContext:
        if ROLE_ADMIN in ctx.roles:
            return ctx
        if not all(ctx.has_permission(str(p)) for p in flat):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Missing required permission for this resource",
            )
        return ctx

    return dependency
