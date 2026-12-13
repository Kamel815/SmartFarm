"""Notification and Report schemas."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    farm_id: Optional[int]
    robot_id: Optional[int]
    plant_id: Optional[int]
    category: str
    title: str
    message: str
    severity: str
    is_read: bool
    is_demo: bool
    created_at: datetime


class ReportPlantRow(BaseModel):
    plant_id: int
    plant_code: str
    name: str
    plant_type: str
    status: str
    inspections: int
    irrigations: int
    failed_irrigations: int
    latest_moisture: Optional[float]
    latest_temperature: Optional[float]
    latest_salinity: Optional[float]
    water_consumed_ml: float
    water_amount_type: str


class ReportSummaryResponse(BaseModel):
    report_type: str
    farm_id: int
    farm_name: str
    is_demo: bool
    period_start: datetime
    period_end: datetime
    total_plants: int
    plants_inspected: int
    plants_irrigated: int
    plants_no_irrigation_required: int
    failed_irrigation_operations: int
    total_water_consumed_liters: float
    measured_water_liters: float
    estimated_water_liters: float
    avg_soil_moisture: Optional[float]
    avg_soil_temperature: Optional[float]
    avg_soil_salinity: Optional[float]
    robot_operating_minutes: float
    daily_breakdown: list[dict[str, Any]]
    most_irrigated_plants: list[dict[str, Any]]
    system_errors: list[dict[str, Any]]
    plants_table: list[ReportPlantRow]
