"""Robot, Mission, RobotCommand, and RobotEvent ORM models."""

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Robot(Base):
    __tablename__ = "robots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    farm_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("farms.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    robot_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    connection_status: Mapped[str] = mapped_column(String(20), default="offline", nullable=False)  # online | offline
    operation_mode: Mapped[str] = mapped_column(String(20), default="AUTO", nullable=False)  # AUTO | MANUAL
    operating_state: Mapped[str] = mapped_column(String(30), default="idle", nullable=False)  # idle | inspecting | irrigating | moving | paused | emergency_stopped | error
    hardware_mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)  # demo | real
    current_plant_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("plants.id", ondelete="SET NULL"), nullable=True)
    battery_level: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pump_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    water_tank_level: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    device_token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    device_token_hint: Mapped[str] = mapped_column(String(32), default="sf_dev...demo", nullable=False)
    pin_config: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        default=lambda: {
            "motor_driver": "configurable_unconfirmed",
            "servo_1_purpose": "configurable_unconfirmed",
            "servo_2_purpose": "configurable_unconfirmed",
            "pins": {
                "soil_moisture_adc": 34,
                "water_level_adc": 35,
                "ldr_adc": 32,
                "ultrasonic_1_trig": 5,
                "ultrasonic_1_echo": 18,
                "ultrasonic_2_trig": 19,
                "ultrasonic_2_echo": 21,
                "pump_relay": 23,
                "servo_1_pwm": 13,
                "servo_2_pwm": 14,
            },
        },
        nullable=False,
    )
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="robots")
    farm = relationship("Farm", back_populates="robots")
    sensors = relationship("Sensor", back_populates="robot", cascade="all, delete-orphan")
    sensor_readings = relationship("SensorReading", back_populates="robot", cascade="all, delete-orphan")
    irrigation_events = relationship("IrrigationEvent", back_populates="robot", cascade="all, delete-orphan")
    commands = relationship("RobotCommand", back_populates="robot", cascade="all, delete-orphan")
    events = relationship("RobotEvent", back_populates="robot", cascade="all, delete-orphan")
    missions = relationship("Mission", back_populates="robot", cascade="all, delete-orphan")


class Mission(Base):
    __tablename__ = "missions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    robot_id: Mapped[int] = mapped_column(Integer, ForeignKey("robots.id", ondelete="CASCADE"), nullable=False, index=True)
    farm_id: Mapped[int] = mapped_column(Integer, ForeignKey("farms.id", ondelete="CASCADE"), nullable=False, index=True)
    mission_name: Mapped[str] = mapped_column(String(160), default="Autonomous Inspection & Irrigation", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False, index=True)  # pending | running | paused | completed | stopped | failed
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    total_plants: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    inspected_plants: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    irrigated_plants: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_plant_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    route_plant_ids: Mapped[Optional[list[int]]] = mapped_column(JSON, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    robot = relationship("Robot", back_populates="missions")
    farm = relationship("Farm", back_populates="missions")


class RobotCommand(Base):
    __tablename__ = "robot_commands"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    robot_id: Mapped[int] = mapped_column(Integer, ForeignKey("robots.id", ondelete="CASCADE"), nullable=False, index=True)
    command_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    command: Mapped[str] = mapped_column(String(50), nullable=False)
    command_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    mode: Mapped[str] = mapped_column(String(20), default="MANUAL", nullable=False)
    expires_in_seconds: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False, index=True)  # pending | sent | acknowledged | executed | expired | rejected | failed
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    robot = relationship("Robot", back_populates="commands")


class RobotEvent(Base):
    __tablename__ = "robot_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    robot_id: Mapped[int] = mapped_column(Integer, ForeignKey("robots.id", ondelete="CASCADE"), nullable=False, index=True)
    farm_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("farms.id", ondelete="SET NULL"), nullable=True, index=True)
    plant_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("plants.id", ondelete="SET NULL"), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="info", nullable=False)  # info | warning | critical
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    robot = relationship("Robot", back_populates="events")
