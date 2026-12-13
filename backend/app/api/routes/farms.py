"""Farms and Plants management endpoints (including Setup Wizard auto-generation)."""

import math
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import generate_device_token
from app.db.session import get_db
from app.models.farm import Farm, FarmSettings, Plant
from app.models.irrigation import IrrigationEvent
from app.models.robot import Robot
from app.models.sensor import SensorReading
from app.models.user import User
from app.schemas.farm import (
    FarmCreate,
    FarmOut,
    FarmUpdate,
    PlantCreate,
    PlantOut,
    PlantUpdate,
)
from app.services.telemetry_service import ensure_robot_sensors

router = APIRouter(tags=["Farms & Plants"])


def _get_user_farm(db: Session, farm_id: int, user_id: int) -> Farm:
    farm = db.query(Farm).filter(Farm.id == farm_id, Farm.user_id == user_id).first()
    if not farm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Farm not found.")
    return farm


def _enrich_plants(db: Session, plants: list[Plant]) -> list[PlantOut]:
    if not plants:
        return []
    plant_ids = [p.id for p in plants]
    readings = (
        db.query(SensorReading)
        .filter(SensorReading.plant_id.in_(plant_ids))
        .order_by(SensorReading.recorded_at.asc())
        .all()
    )
    latest_map: dict[int, dict[str, float]] = {}
    for r in readings:
        if r.plant_id is not None:
            latest_map.setdefault(r.plant_id, {})[r.sensor_type] = r.value

    out: list[PlantOut] = []
    for p in plants:
        dto = PlantOut.model_validate(p)
        m = latest_map.get(p.id, {})
        dto.latest_moisture = m.get("soil_moisture")
        dto.latest_temperature = m.get("soil_temperature")
        dto.latest_salinity = m.get("soil_salinity")
        out.append(dto)
    return out


@router.post("/farms", response_model=FarmOut, status_code=status.HTTP_201_CREATED)
def create_farm(
    payload: FarmCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FarmOut:
    """Create a farm from the Setup Wizard, generate PLANT_001..PLANT_N, FarmSettings, and optionally register a robot."""
    farm = Farm(
        user_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description,
        total_plants=payload.total_plants,
        plant_type=payload.plant_type.strip(),
        soil_type=payload.soil_type.strip(),
        farm_area_sqm=payload.farm_area_sqm,
        is_demo=False,
    )
    db.add(farm)
    db.flush()

    s_in = payload.settings
    cols = payload.columns or max(1, math.ceil(math.sqrt(payload.total_plants)))
    settings = FarmSettings(
        farm_id=farm.id,
        moisture_threshold=s_in.moisture_threshold if s_in else 35.0,
        target_moisture=s_in.target_moisture if s_in else 60.0,
        hysteresis_buffer=s_in.hysteresis_buffer if s_in else 4.0,
        max_pump_runtime=s_in.max_pump_runtime if s_in else 30,
        max_water_per_operation_ml=s_in.max_water_per_operation_ml if s_in else 500.0,
        delay_between_irrigations_sec=s_in.delay_between_irrigations_sec if s_in else 15,
        safety_timeout_sec=s_in.safety_timeout_sec if s_in else 45,
        pump_flow_rate_ml_per_sec=s_in.pump_flow_rate_ml_per_sec if s_in else 8.33,
        flow_sensor_installed=s_in.flow_sensor_installed if s_in else False,
        salinity_warning_threshold=s_in.salinity_warning_threshold if s_in else 2.5,
        temp_min_threshold=s_in.temp_min_threshold if s_in else 12.0,
        temp_max_threshold=s_in.temp_max_threshold if s_in else 35.0,
        tank_low_threshold=s_in.tank_low_threshold if s_in else 20.0,
        tank_empty_threshold=s_in.tank_empty_threshold if s_in else 8.0,
        obstacle_stop_distance_cm=s_in.obstacle_stop_distance_cm if s_in else 20.0,
        route_config={"pattern": payload.route_mode, "columns": cols},
    )
    if s_in and s_in.irrigation_safety_settings:
        settings.irrigation_safety_settings = s_in.irrigation_safety_settings
    db.add(settings)

    # Auto-generate PLANT_001 .. PLANT_N
    for idx in range(1, payload.total_plants + 1):
        row = (idx - 1) // cols + 1
        col = (idx - 1) % cols + 1
        code = f"PLANT_{idx:03d}"
        db.add(
            Plant(
                farm_id=farm.id,
                plant_code=code,
                name=f"{farm.plant_type} {code}",
                plant_type=farm.plant_type,
                row_number=row,
                column_number=col,
                route_order=idx,
                coordinates={"row": row, "col": col},
                current_status="not_inspected",
            )
        )

    # Optional robot setup from Step 3 of Wizard
    if payload.robot_code:
        existing_robot = db.query(Robot).filter(Robot.robot_code == payload.robot_code.strip()).first()
        if existing_robot:
            if existing_robot.user_id != current_user.id:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Robot code is already claimed.")
            existing_robot.farm_id = farm.id
            if payload.robot_name:
                existing_robot.name = payload.robot_name.strip()
        else:
            _raw, tok_hash, tok_hint = generate_device_token()
            robot = Robot(
                farm_id=farm.id,
                user_id=current_user.id,
                robot_code=payload.robot_code.strip(),
                name=(payload.robot_name or f"{farm.name} Rover").strip(),
                connection_status="offline",
                operation_mode=payload.robot_mode if payload.robot_mode in ("AUTO", "MANUAL") else "AUTO",
                operating_state="idle",
                hardware_mode="real",
                device_token_hash=tok_hash,
                device_token_hint=tok_hint,
                is_demo=False,
            )
            db.add(robot)
            db.flush()
            ensure_robot_sensors(db, robot, enable_optional_demo=False)

    db.commit()
    db.refresh(farm)
    return FarmOut.model_validate(farm)


@router.get("/farms", response_model=list[FarmOut])
def list_farms(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FarmOut]:
    farms = db.query(Farm).filter(Farm.user_id == current_user.id).order_by(Farm.created_at.desc()).all()
    return [FarmOut.model_validate(f) for f in farms]


@router.get("/farms/{farm_id}", response_model=FarmOut)
def get_farm(
    farm_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FarmOut:
    farm = _get_user_farm(db, farm_id, current_user.id)
    return FarmOut.model_validate(farm)


@router.put("/farms/{farm_id}", response_model=FarmOut)
def update_farm(
    farm_id: int,
    payload: FarmUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FarmOut:
    farm = _get_user_farm(db, farm_id, current_user.id)
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(farm, field, val)
    db.commit()
    db.refresh(farm)
    return FarmOut.model_validate(farm)


@router.delete("/farms/{farm_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_farm(
    farm_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    farm = _get_user_farm(db, farm_id, current_user.id)
    db.delete(farm)
    db.commit()


@router.post("/farms/{farm_id}/plants", response_model=PlantOut, status_code=status.HTTP_201_CREATED)
def add_plant(
    farm_id: int,
    payload: PlantCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlantOut:
    farm = _get_user_farm(db, farm_id, current_user.id)
    count = db.query(Plant).filter(Plant.farm_id == farm.id).count()
    next_idx = count + 1
    code = payload.plant_code.strip() if payload.plant_code else f"PLANT_{next_idx:03d}"
    dup = db.query(Plant).filter(Plant.farm_id == farm.id, Plant.plant_code == code).first()
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Plant code {code} already exists in farm.")

    plant = Plant(
        farm_id=farm.id,
        plant_code=code,
        name=payload.name.strip(),
        plant_type=payload.plant_type.strip(),
        row_number=payload.row_number,
        column_number=payload.column_number,
        route_order=payload.route_order or next_idx,
        coordinates=payload.coordinates,
        moisture_threshold=payload.moisture_threshold,
        target_moisture=payload.target_moisture,
        salinity_warning_threshold=payload.salinity_warning_threshold,
        temp_min=payload.temp_min,
        temp_max=payload.temp_max,
        notes=payload.notes,
        current_status="not_inspected",
    )
    db.add(plant)
    farm.total_plants = count + 1
    db.commit()
    db.refresh(plant)
    return _enrich_plants(db, [plant])[0]


@router.get("/farms/{farm_id}/plants", response_model=list[PlantOut])
def list_farm_plants(
    farm_id: int,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PlantOut]:
    _get_user_farm(db, farm_id, current_user.id)
    query = db.query(Plant).filter(Plant.farm_id == farm_id)
    if status_filter and status_filter != "all":
        query = query.filter(Plant.current_status == status_filter)
    if search:
        like = f"%{search.strip()}%"
        query = query.filter((Plant.plant_code.ilike(like)) | (Plant.name.ilike(like)) | (Plant.plant_type.ilike(like)))
    plants = query.order_by(Plant.route_order.asc()).all()
    return _enrich_plants(db, plants)


@router.put("/farms/{farm_id}/route-order")
def update_farm_route_order(
    farm_id: int,
    plant_ids: list[int],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update custom plant inspection route ordering for a farm."""
    _get_user_farm(db, farm_id, current_user.id)
    plants = {p.id: p for p in db.query(Plant).filter(Plant.farm_id == farm_id).all()}
    order = 1
    for pid in plant_ids:
        if pid in plants:
            plants[pid].route_order = order
            order += 1
    for pid, p in plants.items():
        if pid not in plant_ids:
            p.route_order = order
            order += 1
    db.commit()
    return {"status": "updated", "total_plants": len(plants)}


@router.get("/plants/{plant_id}", response_model=PlantOut)
def get_plant(
    plant_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlantOut:
    plant = db.query(Plant).join(Farm).filter(Plant.id == plant_id, Farm.user_id == current_user.id).first()
    if not plant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plant not found.")
    return _enrich_plants(db, [plant])[0]


@router.put("/plants/{plant_id}", response_model=PlantOut)
def update_plant(
    plant_id: int,
    payload: PlantUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlantOut:
    plant = db.query(Plant).join(Farm).filter(Plant.id == plant_id, Farm.user_id == current_user.id).first()
    if not plant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plant not found.")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(plant, field, val)
    db.commit()
    db.refresh(plant)
    return _enrich_plants(db, [plant])[0]


@router.get("/plants/{plant_id}/history")
def get_plant_history(
    plant_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    plant = db.query(Plant).join(Farm).filter(Plant.id == plant_id, Farm.user_id == current_user.id).first()
    if not plant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plant not found.")

    readings = (
        db.query(SensorReading)
        .filter(SensorReading.plant_id == plant.id)
        .order_by(SensorReading.recorded_at.asc())
        .all()
    )
    irrigations = (
        db.query(IrrigationEvent)
        .filter(IrrigationEvent.plant_id == plant.id)
        .order_by(IrrigationEvent.started_at.desc())
        .all()
    )

    measured_ml = sum((i.water_amount_ml or 0.0) for i in irrigations if i.status == "completed" and i.water_amount_type == "measured")
    estimated_ml = sum((i.water_amount_ml or 0.0) for i in irrigations if i.status == "completed" and i.water_amount_type == "estimated")

    return {
        "plant": _enrich_plants(db, [plant])[0],
        "moisture_history": [
            {"recorded_at": r.recorded_at.isoformat(), "value": r.value, "status": r.status_classification, "is_demo": r.is_demo}
            for r in readings
            if r.sensor_type == "soil_moisture"
        ],
        "temperature_history": [
            {"recorded_at": r.recorded_at.isoformat(), "value": r.value, "status": r.status_classification, "is_demo": r.is_demo}
            for r in readings
            if r.sensor_type == "soil_temperature"
        ],
        "salinity_history": [
            {"recorded_at": r.recorded_at.isoformat(), "value": r.value, "status": r.status_classification, "is_demo": r.is_demo}
            for r in readings
            if r.sensor_type == "soil_salinity"
        ],
        "irrigation_history": [
            {
                "id": i.id,
                "started_at": i.started_at.isoformat(),
                "completed_at": i.completed_at.isoformat() if i.completed_at else None,
                "duration_seconds": i.duration_seconds,
                "water_amount_ml": i.water_amount_ml,
                "water_amount_type": i.water_amount_type,
                "moisture_before": i.moisture_before,
                "moisture_after": i.moisture_after,
                "status": i.status,
                "failure_reason": i.failure_reason,
                "is_demo": i.is_demo,
            }
            for i in irrigations
        ],
        "water_totals": {
            "measured_ml": round(measured_ml, 2),
            "estimated_ml": round(estimated_ml, 2),
            "total_ml": round(measured_ml + estimated_ml, 2),
        },
    }
