"""IrrigationEvent ORM model."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class IrrigationEvent(Base):
    __tablename__ = "irrigation_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    plant_id: Mapped[int] = mapped_column(Integer, ForeignKey("plants.id", ondelete="CASCADE"), nullable=False, index=True)
    robot_id: Mapped[int] = mapped_column(Integer, ForeignKey("robots.id", ondelete="CASCADE"), nullable=False, index=True)
    farm_id: Mapped[int] = mapped_column(Integer, ForeignKey("farms.id", ondelete="CASCADE"), nullable=False, index=True)
    event_uid: Mapped[Optional[str]] = mapped_column(String(80), unique=True, nullable=True, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    water_amount_ml: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    water_amount_type: Mapped[str] = mapped_column(String(20), default="estimated", nullable=False)  # measured | estimated | unavailable
    moisture_before: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    moisture_after: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    tank_level_before: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="completed", nullable=False, index=True)  # started | completed | failed | aborted
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    plant = relationship("Plant", back_populates="irrigation_events")
    robot = relationship("Robot", back_populates="irrigation_events")
    farm = relationship("Farm", back_populates="irrigation_events")
