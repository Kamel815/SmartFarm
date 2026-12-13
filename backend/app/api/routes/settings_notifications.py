"""Settings, Notifications, Dashboard Overview, Analytics, IoT Ingestion, and Demo Step endpoints."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_authenticated_robot, get_current_user
from app.db.session import get_db
from app.models.farm import Farm, FarmSettings, Plant
from app.models.irrigation import IrrigationEvent
from app.models.notification import Notification
from app.models.robot import Robot, RobotCommand, RobotEvent
from app.models.sensor import Sensor, SensorReading
from app.models.user import User
from app.mqtt.client import mqtt_client
from app.schemas.farm import FarmSettingsInput, FarmSettingsOut
from app.schemas.irrigation import IrrigationIngestPayload
from app.schemas.report import NotificationOut
from app.schemas.sensor import CommandAckPayload, TelemetryIngestPayload
from app.services.analytics_service import compute_farm_analytics
from app.services.seed_service import advance_demo_simulation
from app.services.telemetry_service import classify_reading, ingest_irrigation_event, ingest_telemetry
from app.websocket.manager import ws_manager

router = APIRouter(tags=["Dashboard, Settings, Notifications & IoT"])


# --- Settings ---

@router.get("/settings", response_model=FarmSettingsOut)
def get_settings_endpoint(
    farm_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FarmSettingsOut:
    query = db.query(Farm).filter(Farm.user_id == current_user.id)
    farm = query.filter(Farm.id == farm_id).first() if farm_id is not None else query.order_by(Farm.id.asc()).first()
    if not farm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No farm configured.")
    fs = db.query(FarmSettings).filter(FarmSettings.farm_id == farm.id).first()
    if not fs:
        fs = FarmSettings(farm_id=farm.id)
        db.add(fs)
        db.commit()
        db.refresh(fs)
    return FarmSettingsOut.model_validate(fs)


@router.put("/settings", response_model=FarmSettingsOut)
def update_settings_endpoint(
    payload: FarmSettingsInput,
    farm_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FarmSettingsOut:
    query = db.query(Farm).filter(Farm.user_id == current_user.id)
    farm = query.filter(Farm.id == farm_id).first() if farm_id is not None else query.order_by(Farm.id.asc()).first()
    if not farm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No farm configured.")
    fs = db.query(FarmSettings).filter(FarmSettings.farm_id == farm.id).first()
    if not fs:
        fs = FarmSettings(farm_id=farm.id)
        db.add(fs)
    for k, v in payload.model_dump().items():
        setattr(fs, k, v)
    db.commit()
    db.refresh(fs)

    # Sync validated irrigation & safety thresholds to any real ESP32 robots assigned to this farm
    real_robots = db.query(Robot).filter(Robot.farm_id == farm.id, Robot.hardware_mode == "real").all()
    for r in real_robots:
        mqtt_client.publish_command(
            r.robot_code,
            {
                "command": "SYNC_SETTINGS",
                "moisture_threshold": fs.moisture_threshold,
                "target_moisture": fs.target_moisture,
                "hysteresis_buffer": fs.hysteresis_buffer,
                "max_pump_runtime": fs.max_pump_runtime,
                "tank_empty_threshold": fs.tank_empty_threshold,
                "obstacle_stop_distance_cm": fs.obstacle_stop_distance_cm,
            },
        )

    return FarmSettingsOut.model_validate(fs)


# --- Notifications ---

@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(
    unread_only: bool = Query(default=False),
    category: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationOut]:
    query = db.query(Notification).filter(Notification.user_id == current_user.id)
    if unread_only:
        query = query.filter(Notification.is_read.is_(False))
    if category and category != "all":
        query = query.filter(Notification.category == category)
    items = query.order_by(Notification.created_at.desc()).limit(100).all()
    return [NotificationOut.model_validate(n) for n in items]


@router.patch("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationOut:
    notif = db.query(Notification).filter(Notification.id == notification_id, Notification.user_id == current_user.id).first()
    if not notif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return NotificationOut.model_validate(notif)


@router.patch("/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    updated = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id, Notification.is_read.is_(False))
        .update({"is_read": True})
    )
    db.commit()
    return {"updated": updated}


# --- Dashboard Overview ---

@router.get("/dashboard/overview")
def dashboard_overview(
    farm_id: Optional[int] = Query(default=None),
    range_key: str = Query(default="7d", alias="range", pattern="^(24h|7d|30d)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    farms = db.query(Farm).filter(Farm.user_id == current_user.id).order_by(Farm.id.asc()).all()
    if not farms:
        return {
            "has_farm": False,
            "farms": [],
            "active_farm": None,
            "stats": {},
            "live_sensors": {},
            "robot": None,
            "recent_activity": [],
            "charts": {},
            "unread_notifications": 0,
        }

    active_farm = next((f for f in farms if f.id == farm_id), farms[0]) if farm_id else farms[0]
    settings = db.query(FarmSettings).filter(FarmSettings.farm_id == active_farm.id).first()
    plants = db.query(Plant).filter(Plant.farm_id == active_farm.id).all()
    robot = db.query(Robot).filter(Robot.farm_id == active_farm.id, Robot.user_id == current_user.id).first()
    if not robot:
        robot = db.query(Robot).filter(Robot.user_id == current_user.id).first()

    hours_map = {"24h": 24, "7d": 24 * 7, "30d": 24 * 30}
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours_map[range_key])

    plant_ids = [p.id for p in plants]
    readings: list[SensorReading] = []
    if robot:
        readings = (
            db.query(SensorReading)
            .filter(SensorReading.robot_id == robot.id, SensorReading.recorded_at >= cutoff)
            .order_by(SensorReading.recorded_at.asc())
            .all()
        )
    elif plant_ids:
        readings = (
            db.query(SensorReading)
            .filter(SensorReading.plant_id.in_(plant_ids), SensorReading.recorded_at >= cutoff)
            .order_by(SensorReading.recorded_at.asc())
            .all()
        )

    irrigations = (
        db.query(IrrigationEvent)
        .filter(IrrigationEvent.farm_id == active_farm.id, IrrigationEvent.started_at >= cutoff)
        .all()
    )
    completed_irr = [i for i in irrigations if i.status == "completed"]
    total_water_ml = sum((i.water_amount_ml or 0.0) for i in completed_irr)
    measured_ml = sum((i.water_amount_ml or 0.0) for i in completed_irr if i.water_amount_type == "measured")
    estimated_ml = sum((i.water_amount_ml or 0.0) for i in completed_irr if i.water_amount_type == "estimated")

    inspected_count = sum(1 for p in plants if p.last_inspected_at is not None or p.current_status != "not_inspected")
    irrigated_count = sum(1 for p in plants if p.current_status == "irrigated")
    needs_water_count = sum(1 for p in plants if p.current_status in ("needs_water", "critical"))

    # Live sensor averages — strictly return None / not_connected if unavailable
    sensor_meta: dict[str, Sensor] = {}
    if robot:
        for s in db.query(Sensor).filter(Sensor.robot_id == robot.id).all():
            sensor_meta[s.sensor_type] = s

    def build_sensor_card(stype: str, unit: str) -> dict[str, Any]:
        meta = sensor_meta.get(stype)
        vals = [r.value for r in readings if r.sensor_type == stype]
        if not meta or not meta.is_available or meta.connection_status != "connected":
            return {
                "value": None,
                "unit": unit,
                "status": "not_connected",
                "health": "unavailable",
                "last_updated": None,
                "available": False,
            }
        latest_val = meta.last_reading_value if meta.last_reading_value is not None else (vals[-1] if vals else None)
        avg_val = round(mean(vals), 2) if vals else latest_val
        if avg_val is None:
            return {
                "value": None,
                "unit": unit,
                "status": "data_unavailable",
                "health": "unavailable",
                "last_updated": None,
                "available": True,
            }
        cls_val = classify_reading(stype, avg_val, settings)
        health = "healthy" if cls_val in ("normal", "full") else ("warning" if cls_val in ("low", "warning", "high") else "critical")
        return {
            "value": avg_val,
            "latest_value": latest_val,
            "unit": unit,
            "status": cls_val,
            "health": health,
            "last_updated": meta.last_reading_at.isoformat() if meta.last_reading_at else None,
            "available": True,
        }

    # Battery card: only if robot.battery_level is not None
    battery_card = (
        {
            "value": robot.battery_level,
            "unit": "%",
            "status": "normal" if robot.battery_level >= 25 else "low",
            "health": "healthy" if robot.battery_level >= 25 else "critical",
            "last_updated": robot.last_seen.isoformat() if robot.last_seen else None,
            "available": True,
        }
        if (robot and robot.battery_level is not None)
        else {
            "value": None,
            "unit": "%",
            "status": "not_connected",
            "health": "unavailable",
            "last_updated": None,
            "available": False,
        }
    )

    # Time-series chart buckets
    bucket_fmt = "%m-%d %H:00" if range_key == "24h" else "%Y-%m-%d"
    series_buckets: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in readings:
        b = r.recorded_at.strftime(bucket_fmt)
        series_buckets[b][r.sensor_type].append(r.value)

    irr_buckets: dict[str, dict[str, Any]] = defaultdict(lambda: {"operations": 0, "water_liters": 0.0})
    for ev in completed_irr:
        b = ev.started_at.strftime(bucket_fmt)
        irr_buckets[b]["operations"] += 1
        irr_buckets[b]["water_liters"] = round(irr_buckets[b]["water_liters"] + (ev.water_amount_ml or 0.0) / 1000.0, 3)

    all_keys = sorted(set(series_buckets.keys()) | set(irr_buckets.keys()))
    chart_series = []
    for k in all_keys:
        sb = series_buckets.get(k, {})
        ib = irr_buckets.get(k, {"operations": 0, "water_liters": 0.0})
        chart_series.append(
            {
                "label": k,
                "moisture": round(mean(sb["soil_moisture"]), 1) if sb.get("soil_moisture") else None,
                "temperature": round(mean(sb["soil_temperature"]), 1) if sb.get("soil_temperature") else None,
                "salinity": round(mean(sb["soil_salinity"]), 2) if sb.get("soil_salinity") else None,
                "water_liters": ib["water_liters"],
                "irrigations": ib["operations"],
            }
        )

    events = []
    if robot:
        events = (
            db.query(RobotEvent)
            .filter(RobotEvent.robot_id == robot.id)
            .order_by(RobotEvent.created_at.desc())
            .limit(12)
            .all()
        )

    current_plant_code = None
    if robot and robot.current_plant_id:
        cp = db.query(Plant).filter(Plant.id == robot.current_plant_id).first()
        current_plant_code = cp.plant_code if cp else None

    unread_count = db.query(Notification).filter(Notification.user_id == current_user.id, Notification.is_read.is_(False)).count()

    return {
        "has_farm": True,
        "farms": [{"id": f.id, "name": f.name, "is_demo": f.is_demo, "total_plants": f.total_plants} for f in farms],
        "active_farm": {
            "id": active_farm.id,
            "name": active_farm.name,
            "plant_type": active_farm.plant_type,
            "soil_type": active_farm.soil_type,
            "is_demo": active_farm.is_demo,
            "total_plants": len(plants),
        },
        "stats": {
            "total_plants": len(plants),
            "plants_inspected": inspected_count,
            "plants_irrigated": irrigated_count,
            "plants_needing_water": needs_water_count,
            "total_water_liters": round(total_water_ml / 1000.0, 2),
            "measured_water_liters": round(measured_ml / 1000.0, 2),
            "estimated_water_liters": round(estimated_ml / 1000.0, 2),
            "robot_status": robot.operating_state if robot else "not_assigned",
            "robot_connection": robot.connection_status if robot else "offline",
        },
        "live_sensors": {
            "soil_moisture": build_sensor_card("soil_moisture", "%"),
            "soil_salinity": build_sensor_card("soil_salinity", "mS/cm"),
            "soil_temperature": build_sensor_card("soil_temperature", "°C"),
            "water_tank": build_sensor_card("water_level", "%"),
            "light_intensity": build_sensor_card("ldr_light", "lux"),
            "battery": battery_card,
        },
        "robot": (
            {
                "id": robot.id,
                "robot_code": robot.robot_code,
                "name": robot.name,
                "connection_status": robot.connection_status,
                "operation_mode": robot.operation_mode,
                "operating_state": robot.operating_state,
                "hardware_mode": robot.hardware_mode,
                "current_plant_code": current_plant_code,
                "battery_level": robot.battery_level,
                "pump_active": robot.pump_active,
                "water_tank_level": robot.water_tank_level,
                "last_seen": robot.last_seen.isoformat() if robot.last_seen else None,
                "is_demo": robot.is_demo,
            }
            if robot
            else None
        ),
        "recent_activity": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "description": e.description,
                "severity": e.severity,
                "is_demo": e.is_demo,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
        "charts": {"range": range_key, "series": chart_series},
        "unread_notifications": unread_count,
    }


@router.get("/analytics/overview")
def analytics_overview(
    farm_id: Optional[int] = Query(default=None),
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = db.query(Farm).filter(Farm.user_id == current_user.id)
    farm = query.filter(Farm.id == farm_id).first() if farm_id is not None else query.order_by(Farm.id.asc()).first()
    if not farm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No farm found for analytics.")
    return compute_farm_analytics(db, farm, days=days)


# --- ESP32 HTTP Ingestion Fallback & Demo Step ---

@router.post("/iot/telemetry")
async def http_ingest_telemetry(
    payload: TelemetryIngestPayload,
    robot: Robot = Depends(get_authenticated_robot),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.robot_id != robot.robot_code:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Robot ID does not match authenticated device token.")
    if robot.hardware_mode == "demo":
        robot.hardware_mode = "real"
        robot.is_demo = False
    result = ingest_telemetry(db, robot, payload, is_demo=False)
    await ws_manager.send_to_robot_channel(robot.id, robot.robot_code, robot.user_id, "telemetry_update", result)
    return result


@router.post("/iot/irrigation")
async def http_ingest_irrigation(
    payload: IrrigationIngestPayload,
    robot: Robot = Depends(get_authenticated_robot),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.robot_id != robot.robot_code:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Robot ID does not match authenticated device token.")
    try:
        ev = ingest_irrigation_event(db, robot, payload, is_demo=False)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await ws_manager.send_to_robot_channel(
        robot.id,
        robot.robot_code,
        robot.user_id,
        "irrigation_event",
        {"event_id": ev.id, "status": ev.status, "plant_id": payload.plant_id},
    )
    return {"status": "recorded", "irrigation_event_id": ev.id}


@router.get("/iot/commands/pending")
def poll_pending_commands(
    robot: Robot = Depends(get_authenticated_robot),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Optional HTTP polling fallback for ESP32 when MQTT is unavailable."""
    now = datetime.now(timezone.utc)
    robot.connection_status = "online"
    robot.last_seen = now
    cmds = (
        db.query(RobotCommand)
        .filter(RobotCommand.robot_id == robot.id, RobotCommand.status.in_(["pending", "sent"]))
        .order_by(RobotCommand.issued_at.asc())
        .all()
    )
    valid = []
    for c in cmds:
        exp = c.expires_at if c.expires_at.tzinfo else c.expires_at.replace(tzinfo=timezone.utc)
        if now > exp:
            c.status = "expired"
        else:
            valid.append(
                {
                    "command_id": c.command_id,
                    "command": c.command,
                    "mode": c.mode,
                    "payload": c.command_payload,
                    "issued_at": c.issued_at.isoformat(),
                    "expires_in_seconds": c.expires_in_seconds,
                }
            )
    db.commit()
    return valid


@router.post("/iot/commands/{command_id}/ack")
async def ack_command(
    command_id: str,
    payload: CommandAckPayload,
    robot: Robot = Depends(get_authenticated_robot),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cmd = db.query(RobotCommand).filter(RobotCommand.command_id == command_id, RobotCommand.robot_id == robot.id).first()
    if not cmd:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Command not found.")
    cmd.status = payload.status
    cmd.error_message = payload.error_message
    cmd.executed_at = payload.executed_at or datetime.now(timezone.utc)
    if payload.status == "executed":
        if cmd.command == "START_PUMP":
            robot.pump_active = True
        elif cmd.command in ("STOP_PUMP", "EMERGENCY_STOP"):
            robot.pump_active = False
    db.commit()
    await ws_manager.send_to_robot_channel(
        robot.id,
        robot.robot_code,
        robot.user_id,
        "command_ack",
        {"command_id": cmd.command_id, "status": cmd.status, "pump_active": robot.pump_active},
    )
    return {"status": "acknowledged", "command_id": cmd.command_id}


@router.post("/demo/step")
async def demo_simulation_step(
    robot_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = db.query(Robot).filter(Robot.user_id == current_user.id, Robot.hardware_mode == "demo")
    robot = query.filter(Robot.id == robot_id).first() if robot_id else query.first()
    if not robot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No robot in Demo Mode found.")
    result = advance_demo_simulation(db, robot)
    await ws_manager.send_to_robot_channel(robot.id, robot.robot_code, current_user.id, "demo_step", result)
    return result
