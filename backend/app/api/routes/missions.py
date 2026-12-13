"""Autonomous robot missions endpoints."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.farm import Farm, Plant
from app.models.robot import Mission, Robot
from app.models.user import User
from app.mqtt.client import mqtt_client
from app.schemas.robot import MissionOut, MissionStartRequest
from app.services.alert_service import create_notification, create_robot_event

router = APIRouter(prefix="/missions", tags=["Missions"])


@router.post("/start", response_model=MissionOut, status_code=status.HTTP_201_CREATED)
def start_mission(
    payload: MissionStartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MissionOut:
    robot = db.query(Robot).filter(Robot.id == payload.robot_id, Robot.user_id == current_user.id).first()
    if not robot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Robot not found.")
    farm = db.query(Farm).filter(Farm.id == payload.farm_id, Farm.user_id == current_user.id).first()
    if not farm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Farm not found.")

    if robot.hardware_mode == "real" and robot.connection_status != "online":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cannot start real hardware mission while ESP32 is offline.",
        )

    plants = db.query(Plant).filter(Plant.farm_id == farm.id).order_by(Plant.route_order).all()
    plant_by_id = {p.id: p for p in plants}
    if payload.route_plant_ids:
        route_ids = [pid for pid in payload.route_plant_ids if pid in plant_by_id]
        if not route_ids:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provided route_plant_ids contains no valid plants in this farm.")
    else:
        route_ids = [p.id for p in plants]
        if not route_ids:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Farm has no plants configured for mission.")

    route_codes = [plant_by_id[pid].plant_code for pid in route_ids]

    robot.operation_mode = "AUTO"
    robot.operating_state = "inspecting"
    robot.farm_id = farm.id

    mission = Mission(
        robot_id=robot.id,
        farm_id=farm.id,
        mission_name=payload.mission_name,
        status="running",
        total_plants=len(route_ids),
        route_plant_ids=route_ids,
        is_demo=(robot.hardware_mode == "demo"),
    )
    db.add(mission)
    create_robot_event(
        db,
        robot_id=robot.id,
        farm_id=farm.id,
        event_type="robot_started",
        description=f"Mission '{payload.mission_name}' started for {len(route_ids)} plants.",
        severity="info",
        is_demo=(robot.hardware_mode == "demo"),
    )
    if robot.hardware_mode == "real":
        mqtt_client.publish_command(
            robot.robot_code,
            {
                "command": "START_MISSION",
                "mode": "AUTO",
                "total_plants": len(route_codes),
                "route": route_codes,
            },
        )
    db.commit()
    db.refresh(mission)
    return MissionOut.model_validate(mission)


@router.post("/{mission_id}/pause", response_model=MissionOut)
def pause_mission(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MissionOut:
    mission = db.query(Mission).join(Farm).filter(Mission.id == mission_id, Farm.user_id == current_user.id).first()
    if not mission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mission not found.")
    mission.status = "paused"
    robot = db.query(Robot).filter(Robot.id == mission.robot_id).first()
    if robot:
        robot.operating_state = "paused"
        robot.pump_active = False
        create_robot_event(
            db,
            robot_id=robot.id,
            farm_id=mission.farm_id,
            event_type="mission_paused",
            description=f"Mission '{mission.mission_name}' paused.",
            severity="warning",
            is_demo=mission.is_demo,
        )
        if robot.hardware_mode == "real":
            mqtt_client.publish_command(robot.robot_code, {"command": "PAUSE_MISSION", "mode": "AUTO"})
    create_notification(
        db,
        user_id=current_user.id,
        category="system",
        title="Mission Paused",
        message=f"Mission '{mission.mission_name}' has been paused.",
        severity="warning",
        farm_id=mission.farm_id,
        robot_id=mission.robot_id,
        is_demo=mission.is_demo,
        dedup_minutes=0,
    )
    db.commit()
    db.refresh(mission)
    return MissionOut.model_validate(mission)


@router.post("/{mission_id}/resume", response_model=MissionOut)
def resume_mission(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MissionOut:
    mission = db.query(Mission).join(Farm).filter(Mission.id == mission_id, Farm.user_id == current_user.id).first()
    if not mission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mission not found.")
    mission.status = "running"
    robot = db.query(Robot).filter(Robot.id == mission.robot_id).first()
    if robot:
        robot.operation_mode = "AUTO"
        robot.operating_state = "inspecting"
        if robot.hardware_mode == "real":
            mqtt_client.publish_command(robot.robot_code, {"command": "RESUME_MISSION", "mode": "AUTO"})
    db.commit()
    db.refresh(mission)
    return MissionOut.model_validate(mission)


@router.post("/{mission_id}/complete", response_model=MissionOut)
def complete_mission(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MissionOut:
    mission = db.query(Mission).join(Farm).filter(Mission.id == mission_id, Farm.user_id == current_user.id).first()
    if not mission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mission not found.")
    mission.status = "completed"
    mission.completed_at = datetime.now(timezone.utc)
    robot = db.query(Robot).filter(Robot.id == mission.robot_id).first()
    if robot:
        robot.operating_state = "idle"
        robot.pump_active = False
        create_robot_event(
            db,
            robot_id=robot.id,
            farm_id=mission.farm_id,
            event_type="mission_completed",
            description=f"Mission '{mission.mission_name}' completed ({mission.inspected_plants} inspected, {mission.irrigated_plants} irrigated).",
            severity="info",
            is_demo=mission.is_demo,
        )
    create_notification(
        db,
        user_id=current_user.id,
        category="system",
        title="Mission Completed",
        message=f"Mission '{mission.mission_name}' completed successfully.",
        severity="info",
        farm_id=mission.farm_id,
        robot_id=mission.robot_id,
        is_demo=mission.is_demo,
        dedup_minutes=0,
    )
    db.commit()
    db.refresh(mission)
    return MissionOut.model_validate(mission)


@router.get("/history", response_model=list[MissionOut])
def mission_history(
    farm_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MissionOut]:
    query = db.query(Mission).join(Farm).filter(Farm.user_id == current_user.id)
    if farm_id is not None:
        query = query.filter(Mission.farm_id == farm_id)
    missions = query.order_by(Mission.started_at.desc()).limit(50).all()
    return [MissionOut.model_validate(m) for m in missions]
