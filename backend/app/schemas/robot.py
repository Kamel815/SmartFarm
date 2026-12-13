"""Robot, Mission, Command, and Event Pydantic schemas."""

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class RobotCreate(BaseModel):
    robot_code: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=120)
    farm_id: Optional[int] = None
    hardware_mode: Literal["demo", "real"] = "real"
    operation_mode: Literal["AUTO", "MANUAL"] = "AUTO"
    pin_config: Optional[dict[str, Any]] = None


class RobotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    farm_id: Optional[int]
    user_id: int
    robot_code: str
    name: str
    connection_status: str
    operation_mode: str
    operating_state: str
    hardware_mode: str
    current_plant_id: Optional[int]
    current_plant_code: Optional[str] = None
    battery_level: Optional[float]
    pump_active: bool
    water_tank_level: Optional[float]
    device_token_hint: str
    pin_config: dict[str, Any]
    last_seen: Optional[datetime]
    is_demo: bool
    created_at: datetime


class RobotCreatedOut(RobotOut):
    device_token: str


class RobotModeRequest(BaseModel):
    mode: Literal["AUTO", "MANUAL"]
    confirmed: bool = False


class RobotHardwareModeRequest(BaseModel):
    hardware_mode: Literal["demo", "real"]


class RobotPinConfigRequest(BaseModel):
    pin_config: dict[str, Any]


class RobotResetEstopRequest(BaseModel):
    confirmed: bool = False


class RobotCommandRequest(BaseModel):
    command: Literal[
        "FORWARD",
        "BACKWARD",
        "LEFT",
        "RIGHT",
        "STOP",
        "START_PUMP",
        "STOP_PUMP",
        "START_MISSION",
        "PAUSE_MISSION",
        "RESUME_MISSION",
        "EMERGENCY_STOP",
    ]
    expires_in_seconds: int = Field(default=3, ge=1, le=60)
    payload: Optional[dict[str, Any]] = None


class RobotCommandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    robot_id: int
    command_id: str
    command: str
    command_payload: Optional[dict[str, Any]]
    mode: str
    expires_in_seconds: int
    issued_at: datetime
    expires_at: datetime
    executed_at: Optional[datetime]
    status: str
    error_message: Optional[str]
    is_demo: bool


class RobotEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    robot_id: int
    farm_id: Optional[int]
    plant_id: Optional[int]
    event_type: str
    description: str
    severity: str
    is_demo: bool
    created_at: datetime


class MissionStartRequest(BaseModel):
    robot_id: int
    farm_id: int
    mission_name: str = Field(default="Autonomous Inspection & Irrigation", max_length=160)
    route_plant_ids: Optional[list[int]] = None


class MissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    robot_id: int
    farm_id: int
    mission_name: str
    status: str
    started_at: datetime
    completed_at: Optional[datetime]
    total_plants: int
    inspected_plants: int
    irrigated_plants: int
    current_plant_index: int
    route_plant_ids: Optional[list[int]]
    is_demo: bool
