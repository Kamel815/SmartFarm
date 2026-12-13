"""Telemetry and IoT event ingestion service (MQTT & HTTP)."""

from datetime import datetime, timezone
import logging
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.farm import FarmSettings, Plant
from app.models.irrigation import IrrigationEvent
from app.models.robot import Robot
from app.models.sensor import Sensor, SensorReading
from app.schemas.irrigation import IrrigationIngestPayload
from app.schemas.sensor import TelemetryIngestPayload
from app.services.alert_service import create_notification, create_robot_event

logger = logging.getLogger(__name__)


DEFAULT_SENSOR_SPECS = [
    ("SOIL_MOISTURE_01", "soil_moisture", "Soil Moisture Sensor", "Capacitive Soil Moisture v1.2", "%", True, False),
    ("SOIL_EC_01", "soil_salinity", "Soil EC / Salinity Sensor", "Optional Agricultural EC Probe", "mS/cm", False, True),
    ("SOIL_TEMP_01", "soil_temperature", "Soil Temperature Sensor", "Optional DS18B20 Probe", "°C", False, True),
    ("WATER_TANK_01", "water_level", "Water Level Detector", "Tank Float / Ultrasonic Level", "%", True, False),
    ("ULTRASONIC_01", "ultrasonic_1", "Ultrasonic Sensor 1 (Left)", "HC-SR04", "cm", True, False),
    ("ULTRASONIC_02", "ultrasonic_2", "Ultrasonic Sensor 2 (Right)", "HC-SR04", "cm", True, False),
    ("LDR_01", "ldr_light", "LDR Light Sensor", "Photoresistor Module", "lux", True, False),
]


def ensure_robot_sensors(db: Session, robot: Robot, *, enable_optional_demo: bool = False) -> list[Sensor]:
    """Ensure the 7 standard SmartFarm sensors exist for a robot."""
    existing = {s.sensor_type: s for s in db.query(Sensor).filter(Sensor.robot_id == robot.id).all()}
    created_or_existing: list[Sensor] = []
    for code, stype, name, model, unit, avail, is_opt in DEFAULT_SENSOR_SPECS:
        if stype in existing:
            created_or_existing.append(existing[stype])
            continue
        is_available = avail or (is_opt and enable_optional_demo)
        conn_status = "connected" if (is_available and robot.connection_status == "online") else "not_connected"
        s = Sensor(
            robot_id=robot.id,
            sensor_code=f"{robot.robot_code}_{code}",
            sensor_type=stype,
            sensor_name=name,
            hardware_model=model,
            unit=unit,
            is_available=is_available,
            is_optional=is_opt,
            connection_status=conn_status,
        )
        db.add(s)
        created_or_existing.append(s)
    db.flush()
    return created_or_existing


def classify_reading(
    sensor_type: str,
    value: float,
    settings: Optional[FarmSettings],
    plant: Optional[Plant] = None,
) -> str:
    """Classify reading using configurable farm/plant thresholds."""
    if sensor_type == "soil_moisture":
        min_t = plant.moisture_threshold if (plant and plant.moisture_threshold is not None) else (settings.moisture_threshold if settings else 35.0)
        max_t = plant.target_moisture if (plant and plant.target_moisture is not None) else (settings.target_moisture if settings else 60.0)
        if value < min_t * 0.65:
            return "critical"
        if value < min_t:
            return "low"
        if value > max_t + 18.0:
            return "high"
        return "normal"

    if sensor_type == "soil_salinity":
        warn = (plant.salinity_warning_threshold if (plant and plant.salinity_warning_threshold is not None) else (settings.salinity_warning_threshold if settings else 2.5)) or 2.5
        if value >= warn * 1.35:
            return "high"
        if value >= warn:
            return "warning"
        return "normal"

    if sensor_type == "soil_temperature":
        tmin = (plant.temp_min if (plant and plant.temp_min is not None) else (settings.temp_min_threshold if settings else 12.0)) or 12.0
        tmax = (plant.temp_max if (plant and plant.temp_max is not None) else (settings.temp_max_threshold if settings else 35.0)) or 35.0
        if value < tmin - 4 or value > tmax + 5:
            return "critical"
        if value < tmin or value > tmax:
            return "warning"
        return "normal"

    if sensor_type == "water_level":
        empty_t = settings.tank_empty_threshold if settings else 8.0
        low_t = settings.tank_low_threshold if settings else 20.0
        if value <= empty_t:
            return "empty"
        if value <= low_t:
            return "low"
        if value >= 85.0:
            return "full"
        return "normal"

    if sensor_type in ("ultrasonic_1", "ultrasonic_2"):
        obs_cm = settings.obstacle_stop_distance_cm if settings else 20.0
        return "warning" if value <= obs_cm else "normal"

    return "normal"


def ingest_telemetry(
    db: Session,
    robot: Robot,
    payload: TelemetryIngestPayload,
    *,
    is_demo: bool = False,
) -> dict[str, Any]:
    """Validate, deduplicate, store sensor readings, update robot/plant status, and raise alerts."""
    now = payload.timestamp or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    # Deduplicate by message_id if provided
    if payload.message_id:
        dup = (
            db.query(SensorReading)
            .filter(
                (SensorReading.message_id == payload.message_id)
                | (SensorReading.message_id.like(f"{payload.message_id}:%"))
            )
            .first()
        )
        if dup:
            return {"status": "duplicate_ignored", "message_id": payload.message_id}

    was_offline = robot.connection_status == "offline"
    robot.connection_status = "online"
    robot.last_seen = now
    if payload.pump_status is not None:
        robot.pump_active = payload.pump_status
    if payload.robot_mode in ("AUTO", "MANUAL"):
        robot.operation_mode = payload.robot_mode
    if payload.battery_level is not None:
        robot.battery_level = payload.battery_level
    if payload.water_level is not None:
        robot.water_tank_level = payload.water_level

    plant: Optional[Plant] = None
    if payload.plant_id and robot.farm_id:
        plant = (
            db.query(Plant)
            .filter(Plant.farm_id == robot.farm_id, Plant.plant_code == payload.plant_id)
            .first()
        )
        if plant:
            robot.current_plant_id = plant.id
            plant.last_inspected_at = now

    settings: Optional[FarmSettings] = None
    if robot.farm_id:
        settings = db.query(FarmSettings).filter(FarmSettings.farm_id == robot.farm_id).first()

    sensors = ensure_robot_sensors(db, robot, enable_optional_demo=is_demo)
    sensor_by_type = {s.sensor_type: s for s in sensors}

    if was_offline:
        create_robot_event(
            db,
            robot_id=robot.id,
            farm_id=robot.farm_id,
            event_type="communication_restored",
            description=f"Communication restored with {robot.robot_code}.",
            severity="info",
            is_demo=is_demo,
        )
        create_notification(
            db,
            user_id=robot.user_id,
            category="system",
            title="Communication Restored",
            message=f"Robot {robot.robot_code} is back online.",
            severity="info",
            farm_id=robot.farm_id,
            robot_id=robot.id,
            is_demo=is_demo,
        )

    reading_map: list[tuple[str, Optional[float], str]] = [
        ("soil_moisture", payload.soil_moisture, "%"),
        ("soil_temperature", payload.soil_temperature, "°C"),
        ("soil_salinity", payload.soil_salinity, "mS/cm"),
        ("water_level", payload.water_level, "%"),
        ("ultrasonic_1", payload.left_distance, "cm"),
        ("ultrasonic_2", payload.right_distance, "cm"),
        ("ldr_light", payload.light_intensity, "lux"),
    ]

    stored_count = 0
    classifications: dict[str, str] = {}

    for stype, val, unit in reading_map:
        sensor = sensor_by_type.get(stype)
        if val is None:
            continue
        if sensor and not sensor.is_available and not is_demo:
            # Optional sensor reported data -> mark available & connected
            sensor.is_available = True

        status_cls = classify_reading(stype, val, settings, plant)
        classifications[stype] = status_cls
        msg_id = f"{payload.message_id}:{stype}" if payload.message_id else None

        reading = SensorReading(
            plant_id=plant.id if plant and stype in ("soil_moisture", "soil_temperature", "soil_salinity") else None,
            robot_id=robot.id,
            sensor_id=sensor.id if sensor else None,
            sensor_type=stype,
            value=round(float(val), 2),
            unit=unit,
            status_classification=status_cls,
            is_demo=is_demo,
            message_id=msg_id,
            recorded_at=now,
        )
        db.add(reading)
        stored_count += 1

        if sensor:
            sensor.connection_status = "connected"
            sensor.last_reading_value = round(float(val), 2)
            sensor.last_reading_at = now

    # Update plant health status from moisture/temp/salinity
    if plant:
        m_cls = classifications.get("soil_moisture")
        t_cls = classifications.get("soil_temperature")
        s_cls = classifications.get("soil_salinity")
        if m_cls == "critical" or t_cls == "critical":
            plant.current_status = "critical"
        elif m_cls == "low":
            plant.current_status = "needs_water"
        elif s_cls in ("warning", "high") or t_cls == "warning":
            plant.current_status = "needs_water"
        elif m_cls == "normal":
            if plant.current_status != "irrigated":
                plant.current_status = "healthy"

        create_robot_event(
            db,
            robot_id=robot.id,
            farm_id=robot.farm_id,
            plant_id=plant.id,
            event_type="plant_inspected",
            description=f"Inspected {plant.plant_code} (Moisture: {payload.soil_moisture}%)." if payload.soil_moisture is not None else f"Inspected {plant.plant_code}.",
            severity="info",
            is_demo=is_demo,
        )

    # Trigger alerts on thresholds
    if payload.soil_moisture is not None and classifications.get("soil_moisture") in ("low", "critical"):
        sev = "critical" if classifications["soil_moisture"] == "critical" else "warning"
        create_robot_event(
            db,
            robot_id=robot.id,
            farm_id=robot.farm_id,
            plant_id=plant.id if plant else None,
            event_type="moisture_low",
            description=f"Low soil moisture ({payload.soil_moisture:.1f}%) detected at {plant.plant_code if plant else 'rover position'}.",
            severity=sev,
            is_demo=is_demo,
        )
        create_notification(
            db,
            user_id=robot.user_id,
            category="agricultural",
            title="Soil Moisture Too Low",
            message=f"{plant.plant_code if plant else robot.robot_code} recorded {payload.soil_moisture:.1f}% soil moisture.",
            severity=sev,
            farm_id=robot.farm_id,
            robot_id=robot.id,
            plant_id=plant.id if plant else None,
            is_demo=is_demo,
        )

    if payload.soil_salinity is not None and classifications.get("soil_salinity") in ("warning", "high"):
        create_notification(
            db,
            user_id=robot.user_id,
            category="agricultural",
            title="Soil Salinity Elevated",
            message=f"{plant.plant_code if plant else robot.robot_code} recorded {payload.soil_salinity:.2f} mS/cm EC.",
            severity="warning" if classifications["soil_salinity"] == "warning" else "critical",
            farm_id=robot.farm_id,
            robot_id=robot.id,
            plant_id=plant.id if plant else None,
            is_demo=is_demo,
        )

    if payload.water_level is not None and classifications.get("water_level") in ("low", "empty"):
        is_empty = classifications["water_level"] == "empty"
        create_robot_event(
            db,
            robot_id=robot.id,
            farm_id=robot.farm_id,
            event_type="water_tank_empty" if is_empty else "water_tank_low",
            description=f"Water tank {'EMPTY' if is_empty else 'LOW'} ({payload.water_level:.1f}%).",
            severity="critical" if is_empty else "warning",
            is_demo=is_demo,
        )
        create_notification(
            db,
            user_id=robot.user_id,
            category="hardware",
            title="Water Tank Empty" if is_empty else "Water Tank Low",
            message=f"Robot {robot.robot_code} water tank is at {payload.water_level:.1f}%.",
            severity="critical" if is_empty else "warning",
            farm_id=robot.farm_id,
            robot_id=robot.id,
            is_demo=is_demo,
        )

    obs_cm = settings.obstacle_stop_distance_cm if settings else 20.0
    if (payload.left_distance is not None and payload.left_distance <= obs_cm) or (
        payload.right_distance is not None and payload.right_distance <= obs_cm
    ):
        create_robot_event(
            db,
            robot_id=robot.id,
            farm_id=robot.farm_id,
            event_type="obstacle_detected",
            description=f"Obstacle detected (L={payload.left_distance}cm, R={payload.right_distance}cm).",
            severity="warning",
            is_demo=is_demo,
        )
        create_notification(
            db,
            user_id=robot.user_id,
            category="hardware",
            title="Robot Obstacle Detected",
            message=f"{robot.robot_code} detected an obstacle within {obs_cm:.0f} cm.",
            severity="warning",
            farm_id=robot.farm_id,
            robot_id=robot.id,
            is_demo=is_demo,
        )

    db.commit()
    return {
        "status": "ingested",
        "readings_stored": stored_count,
        "plant_code": plant.plant_code if plant else None,
        "classifications": classifications,
    }


def ingest_irrigation_event(
    db: Session,
    robot: Robot,
    payload: IrrigationIngestPayload,
    *,
    is_demo: bool = False,
) -> IrrigationEvent:
    """Store an irrigation event reported by the ESP32 or demo simulator."""
    if payload.event_id:
        existing = db.query(IrrigationEvent).filter(IrrigationEvent.event_uid == payload.event_id).first()
        if existing:
            return existing

    if not robot.farm_id:
        raise ValueError("Robot must be assigned to a farm before recording irrigation events.")

    plant = (
        db.query(Plant)
        .filter(Plant.farm_id == robot.farm_id, Plant.plant_code == payload.plant_id)
        .first()
    )
    if not plant:
        raise ValueError(f"Plant {payload.plant_id} not found in farm {robot.farm_id}.")

    now = payload.timestamp or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    status_map = {
        "IRRIGATION_STARTED": "started",
        "IRRIGATION_COMPLETED": "completed",
        "IRRIGATION_FAILED": "failed",
        "IRRIGATION_ABORTED": "aborted",
    }
    status_val = status_map[payload.event]

    ev = IrrigationEvent(
        plant_id=plant.id,
        robot_id=robot.id,
        farm_id=robot.farm_id,
        event_uid=payload.event_id,
        started_at=now,
        completed_at=now if status_val in ("completed", "failed", "aborted") else None,
        duration_seconds=payload.duration_seconds,
        water_amount_ml=payload.water_used_ml,
        water_amount_type=payload.water_measurement,
        moisture_before=payload.moisture_before,
        moisture_after=payload.moisture_after,
        tank_level_before=payload.tank_level_before,
        status=status_val,
        failure_reason=payload.failure_reason,
        is_demo=is_demo,
    )
    db.add(ev)

    if status_val == "completed":
        plant.last_irrigated_at = now
        plant.current_status = "irrigated"
        create_robot_event(
            db,
            robot_id=robot.id,
            farm_id=robot.farm_id,
            plant_id=plant.id,
            event_type="irrigation_completed",
            description=f"Irrigated {plant.plant_code} for {payload.duration_seconds}s ({payload.water_used_ml or 0:.0f} ml, {payload.water_measurement}).",
            severity="info",
            is_demo=is_demo,
        )
    elif status_val in ("failed", "aborted"):
        create_robot_event(
            db,
            robot_id=robot.id,
            farm_id=robot.farm_id,
            plant_id=plant.id,
            event_type="irrigation_failed",
            description=f"Irrigation failed at {plant.plant_code}: {payload.failure_reason or 'Safety limit or hardware error'}.",
            severity="critical",
            is_demo=is_demo,
        )
        create_notification(
            db,
            user_id=robot.user_id,
            category="hardware",
            title="Irrigation Operation Failed",
            message=f"{plant.plant_code}: {payload.failure_reason or 'Pump safety failure'}",
            severity="critical",
            farm_id=robot.farm_id,
            robot_id=robot.id,
            plant_id=plant.id,
            is_demo=is_demo,
        )

    db.commit()
    db.refresh(ev)
    return ev
