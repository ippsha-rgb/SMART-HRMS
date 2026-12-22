from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.models.auth import User, UserRole, Role
from app.models.system import Notification


def notify_user(
    db: Session,
    *,
    company_id: int,
    user_id: int,
    title: str,
    message: str,
    category: str = "general",
    link: Optional[str] = None,
) -> Notification:
    notif = Notification(
        company_id=company_id,
        user_id=user_id,
        title=title[:180],
        message=message,
        category=category,
        link=link,
    )
    db.add(notif)
    return notif


def notify_company_roles(
    db: Session,
    *,
    company_id: int,
    role_names: list[str],
    title: str,
    message: str,
    category: str = "general",
    link: Optional[str] = None,
) -> int:
    user_ids = (
        db.query(User.id)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .filter(
            User.company_id == company_id,
            User.is_active.is_(True),
            UserRole.company_id == company_id,
            Role.name.in_(role_names),
        )
        .distinct()
        .all()
    )
    count = 0
    for (uid,) in user_ids:
        notify_user(
            db,
            company_id=company_id,
            user_id=uid,
            title=title,
            message=message,
            category=category,
            link=link,
        )
        count += 1
    return count
