from __future__ import annotations

from datetime import datetime, time
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    JSON,
    Numeric,
    String,
    Text,
    Time,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.security import utc_now


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    industry: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    email: Mapped[str] = mapped_column(String(180), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    website: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)

    # Attendance / Shift / HR Policies
    work_start_time: Mapped[time] = mapped_column(Time, default=time(9, 0), nullable=False)
    work_end_time: Mapped[time] = mapped_column(Time, default=time(18, 0), nullable=False)
    grace_period_minutes: Mapped[int] = mapped_column(default=15, nullable=False)
    overtime_after_minutes: Mapped[int] = mapped_column(default=480, nullable=False)
    working_days_json: Mapped[Optional[list[int]]] = mapped_column(
        JSON, default=lambda: [0, 1, 2, 3, 4], nullable=True
    )
    holidays_json: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(
        JSON, default=list, nullable=True
    )
    payroll_settings_json: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSON,
        default=lambda: {
            "pay_day": 1,
            "lop_deduction_enabled": True,
            "overtime_enabled": True,
            "working_days_per_month": 22,
        },
        nullable=True,
    )

    # Company-isolated Exadel CompreFace configuration (API key encrypted at rest)
    compreface_base_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    compreface_api_key_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    face_similarity_threshold: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), default=Decimal("0.800"), nullable=False
    )
    face_require_liveness: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    allow_manual_attendance_fallback: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now, onupdate=utc_now, nullable=False
    )
