"""Sensor and SensorReading ORM models."""

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Sensor(Base):
    __tablename__ = "sensors"
    __table_args__ = (
        UniqueConstraint("robot_id", "sensor_code", name="uq_robot_sensor_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    robot_id: Mapped[int] = mapped_column(Integer, ForeignKey("robots.id", ondelete="CASCADE"), nullable=False, index=True)
    sensor_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sensor_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    sensor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    hardware_model: Mapped[str] = mapped_column(String(120), default="Generic", nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    connection_status: Mapped[str] = mapped_column(String(20), default="not_connected", nullable=False)  # connected | not_connected | error
    last_reading_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    last_reading_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    configuration: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    robot = relationship("Robot", back_populates="sensors")
    readings = relationship("SensorReading", back_populates="sensor", cascade="all, delete-orphan")


class SensorReading(Base):
    __tablename__ = "sensor_readings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    plant_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("plants.id", ondelete="SET NULL"), nullable=True, index=True)
    robot_id: Mapped[int] = mapped_column(Integer, ForeignKey("robots.id", ondelete="CASCADE"), nullable=False, index=True)
    sensor_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("sensors.id", ondelete="SET NULL"), nullable=True, index=True)
    sensor_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    status_classification: Mapped[str] = mapped_column(String(24), default="normal", nullable=False, index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    message_id: Mapped[Optional[str]] = mapped_column(String(96), unique=True, nullable=True, index=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    plant = relationship("Plant", back_populates="sensor_readings")
    robot = relationship("Robot", back_populates="sensor_readings")
    sensor = relationship("Sensor", back_populates="readings")
