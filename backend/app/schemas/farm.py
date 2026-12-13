"""Farm, Plant, and FarmSettings Pydantic schemas."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class FarmSettingsInput(BaseModel):
    moisture_threshold: float = Field(default=35.0, ge=0.0, le=100.0)
    target_moisture: float = Field(default=60.0, ge=0.0, le=100.0)
    hysteresis_buffer: float = Field(default=4.0, ge=0.0, le=25.0)
    max_pump_runtime: int = Field(default=30, ge=1, le=600)
    max_water_per_operation_ml: Optional[float] = Field(default=500.0, ge=0.0, le=50000.0)
    delay_between_irrigations_sec: int = Field(default=15, ge=0, le=3600)
    safety_timeout_sec: int = Field(default=45, ge=5, le=900)
    pump_flow_rate_ml_per_sec: float = Field(default=8.33, gt=0.0, le=1000.0)
    flow_sensor_installed: bool = False
    salinity_warning_threshold: Optional[float] = Field(default=2.5, ge=0.0, le=20.0)
    temp_min_threshold: Optional[float] = Field(default=12.0, ge=-20.0, le=60.0)
    temp_max_threshold: Optional[float] = Field(default=35.0, ge=-10.0, le=80.0)
    tank_low_threshold: float = Field(default=20.0, ge=0.0, le=100.0)
    tank_empty_threshold: float = Field(default=8.0, ge=0.0, le=100.0)
    obstacle_stop_distance_cm: float = Field(default=20.0, ge=2.0, le=400.0)
    irrigation_safety_settings: dict[str, Any] = Field(
        default_factory=lambda: {
            "require_tank_above_empty": True,
            "stop_on_comm_loss": True,
            "local_esp32_safety_override": True,
            "settling_period_sec": 10,
        }
    )
    route_config: Optional[dict[str, Any]] = None


class FarmSettingsOut(FarmSettingsInput):
    model_config = ConfigDict(from_attributes=True)

    id: int
    farm_id: int
    created_at: datetime
    updated_at: datetime


class FarmCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    total_plants: int = Field(default=20, ge=1, le=2000)
    plant_type: str = Field(default="Tomato", min_length=1, max_length=120)
    soil_type: str = Field(default="loamy", min_length=1, max_length=80)
    farm_area_sqm: Optional[float] = Field(default=None, gt=0.0)
    rows: Optional[int] = Field(default=None, ge=1, le=500)
    columns: Optional[int] = Field(default=None, ge=1, le=500)
    settings: Optional[FarmSettingsInput] = None
    robot_code: Optional[str] = Field(default=None, max_length=64)
    robot_name: Optional[str] = Field(default=None, max_length=120)
    robot_mode: str = Field(default="AUTO")
    route_mode: str = Field(default="sequential")


class FarmUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    plant_type: Optional[str] = Field(default=None, min_length=1, max_length=120)
    soil_type: Optional[str] = Field(default=None, min_length=1, max_length=80)
    farm_area_sqm: Optional[float] = Field(default=None, gt=0.0)


class FarmOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    description: Optional[str]
    total_plants: int
    plant_type: str
    soil_type: str
    farm_area_sqm: Optional[float]
    is_demo: bool
    created_at: datetime
    settings: Optional[FarmSettingsOut] = None


class PlantCreate(BaseModel):
    plant_code: Optional[str] = Field(default=None, max_length=40)
    name: str = Field(..., min_length=1, max_length=120)
    plant_type: str = Field(default="Tomato", min_length=1, max_length=120)
    row_number: Optional[int] = Field(default=None, ge=1)
    column_number: Optional[int] = Field(default=None, ge=1)
    route_order: Optional[int] = Field(default=None, ge=1)
    coordinates: Optional[dict[str, Any]] = None
    moisture_threshold: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    target_moisture: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    salinity_warning_threshold: Optional[float] = Field(default=None, ge=0.0, le=20.0)
    temp_min: Optional[float] = Field(default=None, ge=-20.0, le=60.0)
    temp_max: Optional[float] = Field(default=None, ge=-10.0, le=80.0)
    notes: Optional[str] = None


class PlantUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    plant_type: Optional[str] = Field(default=None, min_length=1, max_length=120)
    row_number: Optional[int] = Field(default=None, ge=1)
    column_number: Optional[int] = Field(default=None, ge=1)
    route_order: Optional[int] = Field(default=None, ge=1)
    coordinates: Optional[dict[str, Any]] = None
    moisture_threshold: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    target_moisture: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    salinity_warning_threshold: Optional[float] = Field(default=None, ge=0.0, le=20.0)
    temp_min: Optional[float] = Field(default=None, ge=-20.0, le=60.0)
    temp_max: Optional[float] = Field(default=None, ge=-10.0, le=80.0)
    notes: Optional[str] = None


class PlantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    farm_id: int
    plant_code: str
    name: str
    plant_type: str
    row_number: Optional[int]
    column_number: Optional[int]
    route_order: int
    coordinates: Optional[dict[str, Any]]
    moisture_threshold: Optional[float]
    target_moisture: Optional[float]
    salinity_warning_threshold: Optional[float]
    temp_min: Optional[float]
    temp_max: Optional[float]
    current_status: str
    last_inspected_at: Optional[datetime]
    last_irrigated_at: Optional[datetime]
    notes: Optional[str]
    created_at: datetime
    latest_moisture: Optional[float] = None
    latest_temperature: Optional[float] = None
    latest_salinity: Optional[float] = None
