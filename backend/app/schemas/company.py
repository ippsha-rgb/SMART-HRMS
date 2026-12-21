from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, EmailStr, Field


class CompanySettingsUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=180)
    industry: Optional[str] = Field(None, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=40)
    website: Optional[str] = Field(None, max_length=255)
    address: Optional[str] = None
    timezone: Optional[str] = Field(None, max_length=64)
    currency: Optional[str] = Field(None, max_length=10)
    work_start_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    work_end_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    grace_period_minutes: Optional[int] = Field(None, ge=0, le=180)
    overtime_after_minutes: Optional[int] = Field(None, ge=60, le=960)
    working_days_json: Optional[list[int]] = None
    holidays_json: Optional[list[dict[str, Any]]] = None
    payroll_settings_json: Optional[dict[str, Any]] = None
    compreface_base_url: Optional[str] = Field(None, max_length=255)
    # Write-only: never returned in plaintext
    compreface_api_key: Optional[str] = Field(None, max_length=255)
    face_similarity_threshold: Optional[float] = Field(None, ge=0.5, le=0.999)
    face_require_liveness: Optional[bool] = None
    allow_manual_attendance_fallback: Optional[bool] = None


class CompanySettingsResponse(BaseModel):
    id: int
    company_code: str
    name: str
    industry: Optional[str]
    email: str
    phone: Optional[str]
    website: Optional[str]
    address: Optional[str]
    timezone: str
    currency: str
    work_start_time: str
    work_end_time: str
    grace_period_minutes: int
    overtime_after_minutes: int
    working_days_json: list[int]
    holidays_json: list[dict[str, Any]]
    payroll_settings_json: dict[str, Any]
    compreface_base_url: Optional[str]
    compreface_configured: bool
    compreface_api_key_masked: Optional[str]
    face_similarity_threshold: float
    face_require_liveness: bool
    allow_manual_attendance_fallback: bool
    created_at: datetime


class DepartmentCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    code: Optional[str] = Field(None, max_length=30)
    description: Optional[str] = None


class DepartmentUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    code: Optional[str] = Field(None, max_length=30)
    description: Optional[str] = None
    is_active: Optional[bool] = None


class DesignationCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    department_id: Optional[int] = None
    level: Optional[str] = Field(None, max_length=50)
    description: Optional[str] = None


class DesignationUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=120)
    department_id: Optional[int] = None
    level: Optional[str] = Field(None, max_length=50)
    description: Optional[str] = None
    is_active: Optional[bool] = None


class EmployeeCreate(BaseModel):
    employee_code: str = Field(..., min_length=2, max_length=50)
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    phone: Optional[str] = Field(None, max_length=40)
    date_of_birth: Optional[date] = None
    gender: Optional[str] = Field(None, max_length=30)
    address: Optional[str] = None
    department_id: Optional[int] = None
    designation_id: Optional[int] = None
    joining_date: date
    employment_type: str = Field("full_time", pattern="^(full_time|part_time|contract|intern)$")
    employment_status: str = Field(
        "active", pattern="^(active|probation|on_leave|resigned|terminated|inactive)$"
    )
    reporting_manager_id: Optional[int] = None
    emergency_contact: Optional[str] = Field(None, max_length=150)
    role: str = Field("employee", pattern="^(employee|project_manager|hr_manager|admin)$")
    send_invitation: bool = True
    # Optional initial salary structure (authorized HR/Admin only)
    basic_salary: Optional[Decimal] = Field(None, ge=0)
    hra_allowance: Optional[Decimal] = Field(Decimal("0.00"), ge=0)
    transport_allowance: Optional[Decimal] = Field(Decimal("0.00"), ge=0)
    other_allowances: Optional[Decimal] = Field(Decimal("0.00"), ge=0)
    tax_deduction: Optional[Decimal] = Field(Decimal("0.00"), ge=0)
    pf_deduction: Optional[Decimal] = Field(Decimal("0.00"), ge=0)
    other_deductions: Optional[Decimal] = Field(Decimal("0.00"), ge=0)
    overtime_hourly_rate: Optional[Decimal] = Field(Decimal("0.00"), ge=0)


class EmployeeUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    phone: Optional[str] = Field(None, max_length=40)
    date_of_birth: Optional[date] = None
    gender: Optional[str] = Field(None, max_length=30)
    address: Optional[str] = None
    department_id: Optional[int] = None
    designation_id: Optional[int] = None
    employment_type: Optional[str] = Field(None, pattern="^(full_time|part_time|contract|intern)$")
    employment_status: Optional[str] = Field(
        None, pattern="^(active|probation|on_leave|resigned|terminated|inactive)$"
    )
    reporting_manager_id: Optional[int] = None
    emergency_contact: Optional[str] = Field(None, max_length=150)


class SelfProfileUpdate(BaseModel):
    phone: Optional[str] = Field(None, max_length=40)
    address: Optional[str] = None
    emergency_contact: Optional[str] = Field(None, max_length=150)
