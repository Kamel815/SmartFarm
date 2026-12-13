"""Sensor inventory, live status, and readings endpoints."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.farm import Farm, FarmSettings, Plant
from app.models.robot import Robot
from app.models.sensor import Sensor, SensorReading
from app.models.user import User
from app.schemas.sensor import SensorConfigUpdate, SensorOut, SensorReadingOut
from app.services.telemetry_service import classify_reading, ensure_robot_sensors

router = APIRouter(tags=["Sensors"])


@router.get("/sensors", response_model=list[SensorOut])
def list_sensors(
    robot_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SensorOut]:
    query = db.query(Robot).filter(Robot.user_id == current_user.id)
    if robot_id is not None:
        query = query.filter(Robot.id == robot_id)
    robots = query.all()

    out: list[SensorOut] = []
    for r in robots:
        sensors = ensure_robot_sensors(db, r, enable_optional_demo=False)
        settings = db.query(FarmSettings).filter(FarmSettings.farm_id == r.farm_id).first() if r.farm_id else None
        for s in sensors:
            dto = SensorOut.model_validate(s)
            if s.is_available and s.last_reading_value is not None:
                dto.status_classification = classify_reading(s.sensor_type, s.last_reading_value, settings)
            else:
                dto.status_classification = "not_connected"
            out.append(dto)
    db.commit()
    return out


@router.get("/sensors/status")
def get_sensors_status(
    robot_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    sensors = list_sensors(robot_id=robot_id, current_user=current_user, db=db)
    connected = sum(1 for s in sensors if s.is_available and s.connection_status == "connected")
    not_connected = sum(1 for s in sensors if not s.is_available or s.connection_status != "connected")
    return {
        "total_sensors": len(sensors),
        "connected_count": connected,
        "not_connected_count": not_connected,
        "sensors": sensors,
    }


@router.put("/sensors/{sensor_id}/config", response_model=SensorOut)
def update_sensor_config(
    sensor_id: int,
    payload: SensorConfigUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SensorOut:
    sensor = db.query(Sensor).join(Robot).filter(Sensor.id == sensor_id, Robot.user_id == current_user.id).first()
    if not sensor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sensor not found.")
    if payload.is_available is not None:
        sensor.is_available = payload.is_available
        if not payload.is_available:
            sensor.connection_status = "not_connected"
    if payload.hardware_model is not None:
        sensor.hardware_model = payload.hardware_model
    if payload.configuration is not None:
        sensor.configuration = payload.configuration
    db.commit()
    db.refresh(sensor)
    return SensorOut.model_validate(sensor)


@router.get("/sensors/readings", response_model=list[SensorReadingOut])
def list_sensor_readings(
    robot_id: Optional[int] = Query(default=None),
    sensor_type: Optional[str] = Query(default=None),
    hours: int = Query(default=24, ge=1, le=720),
    limit: int = Query(default=200, ge=1, le=1000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SensorReadingOut]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    query = (
        db.query(SensorReading, Plant.plant_code)
        .join(Robot, SensorReading.robot_id == Robot.id)
        .outerjoin(Plant, SensorReading.plant_id == Plant.id)
        .filter(Robot.user_id == current_user.id, SensorReading.recorded_at >= cutoff)
    )
    if robot_id is not None:
        query = query.filter(SensorReading.robot_id == robot_id)
    if sensor_type:
        query = query.filter(SensorReading.sensor_type == sensor_type)
    rows = query.order_by(SensorReading.recorded_at.desc()).limit(limit).all()

    out: list[SensorReadingOut] = []
    for reading, p_code in rows:
        dto = SensorReadingOut.model_validate(reading)
        dto.plant_code = p_code
        out.append(dto)
    return out


@router.get("/plants/{plant_id}/readings", response_model=list[SensorReadingOut])
def get_plant_readings(
    plant_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SensorReadingOut]:
    plant = db.query(Plant).join(Farm).filter(Plant.id == plant_id, Farm.user_id == current_user.id).first()
    if not plant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plant not found.")
    rows = (
        db.query(SensorReading)
        .filter(SensorReading.plant_id == plant_id)
        .order_by(SensorReading.recorded_at.desc())
        .limit(limit)
        .all()
    )
    out = []
    for r in rows:
        dto = SensorReadingOut.model_validate(r)
        dto.plant_code = plant.plant_code
        out.append(dto)
    return out
