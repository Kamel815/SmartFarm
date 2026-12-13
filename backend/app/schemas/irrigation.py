"""Irrigation event and rule evaluation schemas."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class IrrigationEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plant_id: int
    plant_code: Optional[str] = None
    robot_id: int
    farm_id: int
    event_uid: Optional[str]
    started_at: datetime
    completed_at: Optional[datetime]
    duration_seconds: int
    water_amount_ml: Optional[float]
    water_amount_type: str
    moisture_before: Optional[float]
    moisture_after: Optional[float]
    tank_level_before: Optional[float]
    status: str
    failure_reason: Optional[str]
    is_demo: bool


class IrrigationIngestPayload(BaseModel):
    """Schema matching Section 8 ESP32 irrigation event payload."""

    event_id: Optional[str] = Field(default=None, max_length=80)
    robot_id: str
    plant_id: str
    event: Literal["IRRIGATION_STARTED", "IRRIGATION_COMPLETED", "IRRIGATION_FAILED", "IRRIGATION_ABORTED"]
    duration_seconds: int = Field(default=0, ge=0, le=3600)
    water_used_ml: Optional[float] = Field(default=None, ge=0.0)
    water_measurement: Literal["measured", "estimated", "unavailable"] = "estimated"
    moisture_before: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    moisture_after: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    tank_level_before: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    failure_reason: Optional[str] = None
    timestamp: Optional[datetime] = None


class IrrigationSummaryOut(BaseModel):
    total_operations: int
    completed_operations: int
    failed_operations: int
    total_water_ml: float
    measured_water_ml: float
    estimated_water_ml: float
    avg_duration_seconds: float
    avg_moisture_gain: Optional[float]
    is_demo_included: bool


class IrrigationEvaluateRequest(BaseModel):
    plant_id: int
    robot_id: int
    soil_moisture: float = Field(..., ge=0.0, le=100.0)
    water_tank_level: float = Field(..., ge=0.0, le=100.0)
    soil_temperature: Optional[float] = None
    soil_salinity: Optional[float] = None
