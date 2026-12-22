from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import (
    CurrentUserContext,
    ROLE_ADMIN,
    ROLE_HR,
    get_current_user,
    require_roles,
)
from app.core.security import utc_now
from app.models.auth import Role, User, UserRole
from app.models.system import Announcement, Notification
from app.schemas.operations import AnnouncementCreate
from app.services.notification_service import notify_user

router = APIRouter(prefix="/api", tags=["Notifications & Announcements"])


@router.get("/notifications")
def list_notifications(
    unread_only: bool = False,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Notification).filter(
        Notification.company_id == ctx.company_id,
        Notification.user_id == ctx.user.id,
    )
    if unread_only:
        q = q.filter(Notification.is_read.is_(False))
    items = q.order_by(Notification.created_at.desc()).limit(100).all()
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "category": n.category,
            "link": n.link,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in items
    ]


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = (
        db.query(Notification)
        .filter(
            Notification.id == notif_id,
            Notification.company_id == ctx.company_id,
            Notification.user_id == ctx.user.id,
        )
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    notif.read_at = utc_now()
    db.commit()
    return {"message": "Marked as read."}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.company_id == ctx.company_id,
        Notification.user_id == ctx.user.id,
        Notification.is_read.is_(False),
    ).update({"is_read": True, "read_at": utc_now()})
    db.commit()
    return {"message": "All notifications marked as read."}


@router.get("/announcements")
def list_announcements(
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Announcement).filter(Announcement.company_id == ctx.company_id)
    if not ctx.has_role(ROLE_ADMIN, ROLE_HR):
        q = q.filter(
            or_(Announcement.target_role.is_(None), Announcement.target_role.in_(ctx.roles))
        )
    items = q.order_by(Announcement.created_at.desc()).limit(50).all()
    return [
        {
            "id": a.id,
            "title": a.title,
            "body": a.body,
            "priority": a.priority,
            "target_role": a.target_role,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in items
    ]


@router.post("/announcements", status_code=status.HTTP_201_CREATED)
def create_announcement(
    payload: AnnouncementCreate,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    ann = Announcement(
        company_id=ctx.company_id,
        title=payload.title.strip(),
        body=payload.body.strip(),
        priority=payload.priority,
        target_role=payload.target_role,
        created_by_user_id=ctx.user.id,
        expires_at=payload.expires_at,
    )
    db.add(ann)
    db.flush()

    uq = db.query(User.id).filter(
        User.company_id == ctx.company_id, User.is_active.is_(True)
    )
    if payload.target_role:
        uq = (
            uq.join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .filter(Role.name == payload.target_role)
        )
    for (uid,) in uq.distinct().all():
        notify_user(
            db,
            company_id=ctx.company_id,
            user_id=uid,
            title=f"Announcement: {ann.title}",
            message=ann.body[:240],
            category="announcement",
            link="notifications",
        )

    db.commit()
    db.refresh(ann)
    return {"id": ann.id, "title": ann.title, "message": "Announcement published."}
