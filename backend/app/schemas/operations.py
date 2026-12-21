from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


class BiometricConsentRequest(BaseModel):
    consent_given: bool = True
    consent_version: str = Field("1.0", max_length=32)


class FaceRevokeRequest(BaseModel):
    reason: str = Field("Revoked by authorized administrator/HR", max_length=255)


class FaceAuthorizationRequest(BaseModel):
    hr_authorized: bool


class ManualAttendanceCreate(BaseModel):
    employee_id: int
    attendance_date: date
    check_in_time: Optional[datetime] = None
    check_out_time: Optional[datetime] = None
    status: str = Field("present", pattern="^(present|late|absent|half_day|on_leave)$")
    remarks: Optional[str] = None


class AttendanceCorrectionCreate(BaseModel):
    attendance_date: date
    requested_check_in: Optional[datetime] = None
    requested_check_out: Optional[datetime] = None
    reason: str = Field(..., min_length=5, max_length=1000)
    request_type: str = Field("correction", pattern="^(correction|face_fallback)$")


class AttendanceCorrectionReview(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected)$")
    review_notes: Optional[str] = None


class LeaveTypeCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    code: str = Field(..., min_length=1, max_length=20)
    annual_quota: int = Field(12, ge=0, le=365)
    is_paid: bool = True
    carry_forward_limit: int = Field(0, ge=0, le=100)
    requires_approval: bool = True
    description: Optional[str] = None


class LeaveRequestCreate(BaseModel):
    leave_type_id: int
    start_date: date
    end_date: date
    reason: str = Field(..., min_length=3, max_length=1000)


class LeaveDecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected)$")
    approval_notes: Optional[str] = None


class SalaryStructureUpsert(BaseModel):
    employee_id: int
    basic_salary: Decimal = Field(..., ge=0)
    hra_allowance: Decimal = Field(Decimal("0.00"), ge=0)
    transport_allowance: Decimal = Field(Decimal("0.00"), ge=0)
    other_allowances: Decimal = Field(Decimal("0.00"), ge=0)
    tax_deduction: Decimal = Field(Decimal("0.00"), ge=0)
    pf_deduction: Decimal = Field(Decimal("0.00"), ge=0)
    other_deductions: Decimal = Field(Decimal("0.00"), ge=0)
    overtime_hourly_rate: Decimal = Field(Decimal("0.00"), ge=0)
    effective_from: date
    bank_name: Optional[str] = Field(None, max_length=120)
    bank_account_last4: Optional[str] = Field(None, max_length=10)


class PayrollGenerateRequest(BaseModel):
    pay_month: int = Field(..., ge=1, le=12)
    pay_year: int = Field(..., ge=2020, le=2100)
    employee_ids: Optional[list[int]] = None
    working_days_override: Optional[int] = Field(None, ge=1, le=31)


class PayrollActionRequest(BaseModel):
    notes: Optional[str] = None


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    code: Optional[str] = Field(None, max_length=40)
    description: Optional[str] = None
    project_manager_id: Optional[int] = None
    start_date: date
    end_date: Optional[date] = None
    status: str = Field("planning", pattern="^(planning|active|on_hold|completed|cancelled)$")
    priority: str = Field("medium", pattern="^(low|medium|high|critical)$")
    progress_percent: int = Field(0, ge=0, le=100)


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=180)
    code: Optional[str] = Field(None, max_length=40)
    description: Optional[str] = None
    project_manager_id: Optional[int] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    status: Optional[str] = Field(None, pattern="^(planning|active|on_hold|completed|cancelled)$")
    priority: Optional[str] = Field(None, pattern="^(low|medium|high|critical)$")
    progress_percent: Optional[int] = Field(None, ge=0, le=100)


class ProjectMemberAdd(BaseModel):
    employee_id: int
    role_in_project: str = Field("Member", max_length=80)


class TaskCreate(BaseModel):
    project_id: int
    title: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = None
    assignee_id: Optional[int] = None
    priority: str = Field("medium", pattern="^(low|medium|high|critical)$")
    status: str = Field("todo", pattern="^(todo|in_progress|in_review|completed)$")
    progress_percent: int = Field(0, ge=0, le=100)
    start_date: Optional[date] = None
    due_date: Optional[date] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=200)
    description: Optional[str] = None
    assignee_id: Optional[int] = None
    priority: Optional[str] = Field(None, pattern="^(low|medium|high|critical)$")
    status: Optional[str] = Field(None, pattern="^(todo|in_progress|in_review|completed)$")
    progress_percent: Optional[int] = Field(None, ge=0, le=100)
    start_date: Optional[date] = None
    due_date: Optional[date] = None


class TaskCommentCreate(BaseModel):
    comment: str = Field(..., min_length=1, max_length=2000)


class AnnouncementCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    body: str = Field(..., min_length=2)
    priority: str = Field("normal", pattern="^(low|normal|high|urgent)$")
    target_role: Optional[str] = Field(None, pattern="^(admin|hr_manager|project_manager|employee)$")
    expires_at: Optional[datetime] = None
