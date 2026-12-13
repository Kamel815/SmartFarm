"""Sensor and IoT ingestion Pydantic schemas."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class SensorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    robot_id: int
    sensor_code: str
    sensor_type: str
    sensor_name: str
    hardware_model: str
    unit: str
    is_available: bool
    is_optional: bool
    connection_status: str
    last_reading_value: Optional[float]
    last_reading_at: Optional[datetime]
    configuration: Optional[dict[str, Any]]
    status_classification: Optional[str] = None


class SensorConfigUpdate(BaseModel):
    is_available: Optional[bool] = None
    hardware_model: Optional[str] = Field(default=None, max_length=120)
    configuration: Optional[dict[str, Any]] = None


class SensorReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plant_id: Optional[int]
    plant_code: Optional[str] = None
    robot_id: int
    sensor_id: Optional[int]
    sensor_type: str
    value: float
    unit: str
    status_classification: str
    is_demo: bool
    message_id: Optional[str]
    recorded_at: datetime


class TelemetryIngestPayload(BaseModel):
    """Schema matching Section 8 ESP32 telemetry payload."""

    message_id: Optional[str] = Field(default=None, max_length=96)
    robot_id: str = Field(..., min_length=1, max_length=64)
    plant_id: Optional[str] = Field(default=None, max_length=40)
    soil_moisture: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    soil_temperature: Optional[float] = Field(default=None, ge=-30.0, le=85.0)
    soil_salinity: Optional[float] = Field(default=None, ge=0.0, le=30.0)
    water_level: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    left_distance: Optional[float] = Field(default=None, ge=0.0, le=500.0)
    right_distance: Optional[float] = Field(default=None, ge=0.0, le=500.0)
    light_intensity: Optional[float] = Field(default=None, ge=0.0, le=100000.0)
    battery_level: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    pump_status: Optional[bool] = None
    robot_mode: Optional[str] = None
    timestamp: Optional[datetime] = None


class CommandAckPayload(BaseModel):
    robot_id: str
    status: str = Field(..., pattern="^(acknowledged|executed|rejected|failed)$")
    error_message: Optional[str] = None
    executed_at: Optional[datetime] = None
