from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class CompanyRegisterRequest(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=180)
    industry: Optional[str] = Field(None, max_length=100)
    company_email: EmailStr
    phone: Optional[str] = Field(None, max_length=40)
    website: Optional[str] = Field(None, max_length=255)
    address: Optional[str] = None
    currency: str = Field("USD", max_length=10)
    timezone: str = Field("UTC", max_length=64)
    admin_full_name: str = Field(..., min_length=2, max_length=150)
    admin_email: EmailStr
    admin_password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class ActivateAccountRequest(BaseModel):
    token: str = Field(..., min_length=10)
    password: str = Field(..., min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=128)


class UserCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    role: str = Field(..., pattern="^(hr_manager|project_manager|employee|admin)$")
    password: Optional[str] = Field(None, min_length=8, max_length=128)
    send_invitation: bool = True


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    role: Optional[str] = Field(None, pattern="^(hr_manager|project_manager|employee|admin)$")
    is_active: Optional[bool] = None


class UserResponse(BaseModel):
    id: int
    company_id: int
    company_code: str
    company_name: str
    email: str
    full_name: str
    status: str
    is_active: bool
    is_activated: bool
    roles: list[str]
    primary_role: str
    employee_id: Optional[int] = None
    employee_code: Optional[str] = None
    last_login_at: Optional[datetime] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse
