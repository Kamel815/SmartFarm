"""Irrigation history, summary, and rule evaluation endpoints."""

from dataclasses import asdict
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.farm import Farm, FarmSettings, Plant
from app.models.irrigation import IrrigationEvent
from app.models.robot import Robot
from app.models.user import User
from app.schemas.irrigation import (
    IrrigationEvaluateRequest,
    IrrigationEventOut,
    IrrigationSummaryOut,
)
from app.services.irrigation_service import evaluate_irrigation_rules, get_irrigation_summary

router = APIRouter(prefix="/irrigation", tags=["Irrigation"])


@router.get("/history", response_model=list[IrrigationEventOut])
def irrigation_history(
    farm_id: Optional[int] = Query(default=None),
    plant_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=150, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[IrrigationEventOut]:
    query = (
        db.query(IrrigationEvent, Plant.plant_code)
        .join(Farm, IrrigationEvent.farm_id == Farm.id)
        .join(Plant, IrrigationEvent.plant_id == Plant.id)
        .filter(Farm.user_id == current_user.id)
    )
    if farm_id is not None:
        query = query.filter(IrrigationEvent.farm_id == farm_id)
    if plant_id is not None:
        query = query.filter(IrrigationEvent.plant_id == plant_id)
    if status_filter and status_filter != "all":
        query = query.filter(IrrigationEvent.status == status_filter)

    rows = query.order_by(IrrigationEvent.started_at.desc()).limit(limit).all()
    out: list[IrrigationEventOut] = []
    for ev, p_code in rows:
        dto = IrrigationEventOut.model_validate(ev)
        dto.plant_code = p_code
        out.append(dto)
    return out


@router.get("/summary", response_model=IrrigationSummaryOut)
def irrigation_summary(
    farm_id: Optional[int] = Query(default=None),
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IrrigationSummaryOut:
    if farm_id is not None:
        farm = db.query(Farm).filter(Farm.id == farm_id, Farm.user_id == current_user.id).first()
        if not farm:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Farm not found.")
    else:
        farm = db.query(Farm).filter(Farm.user_id == current_user.id).first()
        farm_id = farm.id if farm else None

    if farm_id is None:
        return IrrigationSummaryOut(
            total_operations=0,
            completed_operations=0,
            failed_operations=0,
            total_water_ml=0.0,
            measured_water_ml=0.0,
            estimated_water_ml=0.0,
            avg_duration_seconds=0.0,
            avg_moisture_gain=None,
            is_demo_included=False,
        )

    return IrrigationSummaryOut(**get_irrigation_summary(db, farm_id=farm_id, days=days))


@router.get("/{event_id}", response_model=IrrigationEventOut)
def get_irrigation_event(
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IrrigationEventOut:
    row = (
        db.query(IrrigationEvent, Plant.plant_code)
        .join(Farm, IrrigationEvent.farm_id == Farm.id)
        .join(Plant, IrrigationEvent.plant_id == Plant.id)
        .filter(IrrigationEvent.id == event_id, Farm.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Irrigation event not found.")
    ev, p_code = row
    dto = IrrigationEventOut.model_validate(ev)
    dto.plant_code = p_code
    return dto


@router.post("/evaluate")
def evaluate_irrigation(
    payload: IrrigationEvaluateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    plant = db.query(Plant).join(Farm).filter(Plant.id == payload.plant_id, Farm.user_id == current_user.id).first()
    if not plant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plant not found.")
    robot = db.query(Robot).filter(Robot.id == payload.robot_id, Robot.user_id == current_user.id).first()
    if not robot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Robot not found.")
    settings = db.query(FarmSettings).filter(FarmSettings.farm_id == plant.farm_id).first()
    if not settings:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Farm settings not found.")

    decision = evaluate_irrigation_rules(
        db,
        plant=plant,
        robot=robot,
        settings=settings,
        soil_moisture=payload.soil_moisture,
        water_tank_level=payload.water_tank_level,
    )
    return asdict(decision)
