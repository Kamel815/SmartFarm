"""Alert, Notification, and RobotEvent helper service."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.models.robot import RobotEvent


def create_robot_event(
    db: Session,
    *,
    robot_id: int,
    event_type: str,
    description: str,
    severity: str = "info",
    farm_id: Optional[int] = None,
    plant_id: Optional[int] = None,
    is_demo: bool = False,
) -> RobotEvent:
    ev = RobotEvent(
        robot_id=robot_id,
        farm_id=farm_id,
        plant_id=plant_id,
        event_type=event_type,
        description=description,
        severity=severity,
        is_demo=is_demo,
    )
    db.add(ev)
    return ev


def create_notification(
    db: Session,
    *,
    user_id: int,
    category: str,
    title: str,
    message: str,
    severity: str = "info",
    farm_id: Optional[int] = None,
    robot_id: Optional[int] = None,
    plant_id: Optional[int] = None,
    is_demo: bool = False,
    dedup_minutes: int = 10,
) -> Optional[Notification]:
    """Create a notification while avoiding duplicate identical alerts within dedup_minutes."""
    if dedup_minutes > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=dedup_minutes)
        existing = (
            db.query(Notification)
            .filter(
                Notification.user_id == user_id,
                Notification.title == title,
                Notification.plant_id == plant_id,
                Notification.robot_id == robot_id,
                Notification.created_at >= cutoff,
            )
            .first()
        )
        if existing:
            return None

    notif = Notification(
        user_id=user_id,
        farm_id=farm_id,
        robot_id=robot_id,
        plant_id=plant_id,
        category=category,
        title=title,
        message=message,
        severity=severity,
        is_demo=is_demo,
    )
    db.add(notif)
    return notif
