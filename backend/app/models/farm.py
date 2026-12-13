"""Farm, Plant, and FarmSettings ORM models."""

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Farm(Base):
    __tablename__ = "farms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    total_plants: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    plant_type: Mapped[str] = mapped_column(String(120), default="Tomato", nullable=False)
    soil_type: Mapped[str] = mapped_column(String(80), default="loamy", nullable=False)
    farm_area_sqm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="farms")
    plants = relationship("Plant", back_populates="farm", cascade="all, delete-orphan", order_by="Plant.route_order")
    robots = relationship("Robot", back_populates="farm")
    settings = relationship("FarmSettings", back_populates="farm", uselist=False, cascade="all, delete-orphan")
    missions = relationship("Mission", back_populates="farm", cascade="all, delete-orphan")
    irrigation_events = relationship("IrrigationEvent", back_populates="farm", cascade="all, delete-orphan")


class Plant(Base):
    __tablename__ = "plants"
    __table_args__ = (
        UniqueConstraint("farm_id", "plant_code", name="uq_farm_plant_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    farm_id: Mapped[int] = mapped_column(Integer, ForeignKey("farms.id", ondelete="CASCADE"), nullable=False, index=True)
    plant_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    plant_type: Mapped[str] = mapped_column(String(120), default="Tomato", nullable=False)
    row_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    column_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    route_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False, index=True)
    coordinates: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    moisture_threshold: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    target_moisture: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    salinity_warning_threshold: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    temp_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    temp_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    current_status: Mapped[str] = mapped_column(String(30), default="not_inspected", nullable=False, index=True)
    last_inspected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_irrigated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    farm = relationship("Farm", back_populates="plants")
    sensor_readings = relationship("SensorReading", back_populates="plant", cascade="all, delete-orphan")
    irrigation_events = relationship("IrrigationEvent", back_populates="plant", cascade="all, delete-orphan")


class FarmSettings(Base):
    __tablename__ = "farm_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    farm_id: Mapped[int] = mapped_column(Integer, ForeignKey("farms.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    moisture_threshold: Mapped[float] = mapped_column(Float, default=35.0, nullable=False)
    target_moisture: Mapped[float] = mapped_column(Float, default=60.0, nullable=False)
    hysteresis_buffer: Mapped[float] = mapped_column(Float, default=4.0, nullable=False)
    max_pump_runtime: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    max_water_per_operation_ml: Mapped[Optional[float]] = mapped_column(Float, default=500.0, nullable=True)
    delay_between_irrigations_sec: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    safety_timeout_sec: Mapped[int] = mapped_column(Integer, default=45, nullable=False)
    pump_flow_rate_ml_per_sec: Mapped[float] = mapped_column(Float, default=8.33, nullable=False)
    flow_sensor_installed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    salinity_warning_threshold: Mapped[Optional[float]] = mapped_column(Float, default=2.5, nullable=True)
    temp_min_threshold: Mapped[Optional[float]] = mapped_column(Float, default=12.0, nullable=True)
    temp_max_threshold: Mapped[Optional[float]] = mapped_column(Float, default=35.0, nullable=True)
    tank_low_threshold: Mapped[float] = mapped_column(Float, default=20.0, nullable=False)
    tank_empty_threshold: Mapped[float] = mapped_column(Float, default=8.0, nullable=False)
    obstacle_stop_distance_cm: Mapped[float] = mapped_column(Float, default=20.0, nullable=False)
    irrigation_safety_settings: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        default=lambda: {
            "require_tank_above_empty": True,
            "stop_on_comm_loss": True,
            "local_esp32_safety_override": True,
            "settling_period_sec": 10,
        },
        nullable=False,
    )
    route_config: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    farm = relationship("Farm", back_populates="settings")
