from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.security import utc_now


class FaceProfile(Base):
    """Stores ONLY biometric consent & CompreFace subject reference — never raw face images."""

    __tablename__ = "face_profiles"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    compreface_subject_id: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    compreface_image_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    registration_status: Mapped[str] = mapped_column(
        String(40), default="not_registered", index=True, nullable=False
    )
    hr_authorized: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    consent_given: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consent_version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    consent_given_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    consent_ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    registered_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_verification_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_verification_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    last_similarity_score: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    failed_attempts: Mapped[int] = mapped_column(default=0, nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    revoked_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now, onupdate=utc_now, nullable=False
    )
