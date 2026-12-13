"""Demo Mode seeder and safe simulation runner (strictly separated from real hardware telemetry)."""

from datetime import datetime, timedelta, timezone
import math
import random
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_device_token, hash_password
from app.models.farm import Farm, FarmSettings, Plant
from app.models.irrigation import IrrigationEvent
from app.models.notification import Notification
from app.models.robot import Mission, Robot, RobotEvent
from app.models.sensor import Sensor, SensorReading
from app.models.user import User
from app.services.irrigation_service import evaluate_irrigation_rules
from app.services.telemetry_service import DEFAULT_SENSOR_SPECS, classify_reading

DEMO_EMAIL = "farmer@smartfarm.demo"
DEMO_PASSWORD = "SmartFarm2026!"


def ensure_demo_environment(db: Session) -> None:
    """Seed SmartFarm Demo Farm (120 plants) when DEMO_MODE=true and not yet seeded."""
    settings = get_settings()
    if not settings.DEMO_MODE:
        return

    existing_user = db.query(User).filter(User.email == DEMO_EMAIL).first()
    if existing_user:
        return

    now = datetime.now(timezone.utc)
    user = User(
        name="SmartFarm Demo Farmer",
        email=DEMO_EMAIL,
        password_hash=hash_password(DEMO_PASSWORD),
        role="farmer",
        preferred_language="en",
    )
    db.add(user)
    db.flush()

    farm = Farm(
        user_id=user.id,
        name="SmartFarm Demo Farm",
        description="120-plant greenhouse & row-crop demonstration farm (clearly labeled simulated data).",
        total_plants=120,
        plant_type="Tomato",
        soil_type="loamy",
        farm_area_sqm=480.0,
        is_demo=True,
    )
    db.add(farm)
    db.flush()

    farm_settings = FarmSettings(
        farm_id=farm.id,
        moisture_threshold=35.0,
        target_moisture=60.0,
        hysteresis_buffer=4.0,
        max_pump_runtime=30,
        max_water_per_operation_ml=500.0,
        delay_between_irrigations_sec=15,
        safety_timeout_sec=45,
        pump_flow_rate_ml_per_sec=8.33,
        flow_sensor_installed=False,
        salinity_warning_threshold=2.5,
        temp_min_threshold=12.0,
        temp_max_threshold=35.0,
        tank_low_threshold=20.0,
        tank_empty_threshold=8.0,
        obstacle_stop_distance_cm=20.0,
        route_config={"pattern": "serpentine_rows", "rows": 10, "columns": 12},
    )
    db.add(farm_settings)

    # Create 120 plants: PLANT_001 .. PLANT_120 (10 rows x 12 columns)
    plants: list[Plant] = []
    for idx in range(1, 121):
        row = (idx - 1) // 12 + 1
        col = (idx - 1) % 12 + 1
        code = f"PLANT_{idx:03d}"
        if idx <= 85:
            status = "irrigated"
        elif idx == 86:
            status = "critical"
        elif idx <= 95:
            status = "needs_water"
        else:
            status = "healthy"

        p = Plant(
            farm_id=farm.id,
            plant_code=code,
            name=f"Tomato {code}",
            plant_type="Tomato",
            row_number=row,
            column_number=col,
            route_order=idx,
            coordinates={"row": row, "col": col, "x_m": round(col * 1.2, 2), "y_m": round(row * 1.5, 2)},
            current_status=status,
            last_inspected_at=now - timedelta(minutes=120 - idx),
            last_irrigated_at=(now - timedelta(minutes=120 - idx)) if idx <= 85 else None,
        )
        db.add(p)
        plants.append(p)
    db.flush()

    robot = Robot(
        farm_id=farm.id,
        user_id=user.id,
        robot_code="ROBOT_01",
        name="SmartFarm Rover 01 (Demo)",
        connection_status="online",
        operation_mode="AUTO",
        operating_state="idle",
        hardware_mode="demo",
        current_plant_id=plants[119].id,
        battery_level=None,  # Battery monitor hardware not confirmed in base inventory
        pump_active=False,
        water_tank_level=72.0,
        device_token_hash=hash_device_token(settings.ESP32_DEFAULT_DEVICE_TOKEN),
        device_token_hint=f"{settings.ESP32_DEFAULT_DEVICE_TOKEN[:8]}...demo",
        last_seen=now,
        is_demo=True,
    )
    db.add(robot)
    db.flush()

    # Create the 7 hardware sensors: 5 confirmed connected, 2 optional NOT connected (per hardware inventory rule)
    sensors_by_type: dict[str, Sensor] = {}
    for code, stype, name, model, unit, avail, is_opt in DEFAULT_SENSOR_SPECS:
        default_val = None
        if avail:
            default_val = {
                "soil_moisture": 54.2,
                "water_level": 72.0,
                "ultrasonic_1": 65.0,
                "ultrasonic_2": 78.0,
                "ldr_light": 420.0,
            }.get(stype)
        sensor = Sensor(
            robot_id=robot.id,
            sensor_code=f"ROBOT_01_{code}",
            sensor_type=stype,
            sensor_name=name,
            hardware_model=model,
            unit=unit,
            is_available=avail,
            is_optional=is_opt,
            connection_status="connected" if avail else "not_connected",
            last_reading_value=default_val,
            last_reading_at=now if avail else None,
        )
        db.add(sensor)
        sensors_by_type[stype] = sensor
    db.flush()

    # Today's demo mission matching the prompt's Example Report:
    # 120 inspected, 85 irrigated, 35 no irrigation needed, 1 failed, 21.25 Liters total
    mission = Mission(
        robot_id=robot.id,
        farm_id=farm.id,
        mission_name="Daily Autonomous Irrigation Patrol (Demo)",
        status="completed",
        started_at=now - timedelta(hours=3),
        completed_at=now - timedelta(minutes=25),
        total_plants=120,
        inspected_plants=120,
        irrigated_plants=85,
        current_plant_index=120,
        route_plant_ids=[p.id for p in plants],
        is_demo=True,
    )
    db.add(mission)

    rng = random.Random(42)

    # Seed today's 120 plant moisture readings + 85 completed irrigations (250 mL each = 21.25 L) + 1 failed
    for idx, p in enumerate(plants, start=1):
        ts = now - timedelta(minutes=160 - idx)
        if idx <= 85:
            m_before = round(rng.uniform(24.0, 33.5), 1)
            m_after = round(min(64.0, m_before + rng.uniform(22.0, 29.0)), 1)
            db.add(
                SensorReading(
                    plant_id=p.id,
                    robot_id=robot.id,
                    sensor_id=sensors_by_type["soil_moisture"].id,
                    sensor_type="soil_moisture",
                    value=m_after,
                    unit="%",
                    status_classification="normal",
                    is_demo=True,
                    recorded_at=ts,
                )
            )
            db.add(
                IrrigationEvent(
                    plant_id=p.id,
                    robot_id=robot.id,
                    farm_id=farm.id,
                    event_uid=f"DEMO_IRR_{idx:03d}",
                    started_at=ts - timedelta(seconds=35),
                    completed_at=ts - timedelta(seconds=5),
                    duration_seconds=30,
                    water_amount_ml=250.0,
                    water_amount_type="estimated",
                    moisture_before=m_before,
                    moisture_after=m_after,
                    tank_level_before=round(95.0 - (idx * 0.25), 1),
                    status="completed",
                    is_demo=True,
                )
            )
        elif idx == 86:
            # 1 failed operation
            db.add(
                SensorReading(
                    plant_id=p.id,
                    robot_id=robot.id,
                    sensor_id=sensors_by_type["soil_moisture"].id,
                    sensor_type="soil_moisture",
                    value=19.5,
                    unit="%",
                    status_classification="critical",
                    is_demo=True,
                    recorded_at=ts,
                )
            )
            db.add(
                IrrigationEvent(
                    plant_id=p.id,
                    robot_id=robot.id,
                    farm_id=farm.id,
                    event_uid="DEMO_IRR_FAIL_086",
                    started_at=ts,
                    completed_at=ts + timedelta(seconds=2),
                    duration_seconds=0,
                    water_amount_ml=0.0,
                    water_amount_type="estimated",
                    moisture_before=19.5,
                    moisture_after=19.5,
                    tank_level_before=16.0,
                    status="failed",
                    failure_reason="Simulated pump safety interlock triggered (low pressure check before refill).",
                    is_demo=True,
                )
            )
        else:
            val = round(rng.uniform(44.0, 62.0), 1) if idx > 95 else round(rng.uniform(35.2, 41.0), 1)
            db.add(
                SensorReading(
                    plant_id=p.id,
                    robot_id=robot.id,
                    sensor_id=sensors_by_type["soil_moisture"].id,
                    sensor_type="soil_moisture",
                    value=val,
                    unit="%",
                    status_classification=classify_reading("soil_moisture", val, farm_settings, p),
                    is_demo=True,
                    recorded_at=ts,
                )
            )

    # Seed historical 14-day moisture, water level, LDR & ultrasonic trends (NOT salinity/temp since those probes aren't connected!)
    for day_offset in range(1, 15):
        for hour_step in (8, 16):
            hist_ts = now - timedelta(days=day_offset, hours=hour_step)
            sample_plant = plants[(day_offset * 7 + hour_step) % len(plants)]
            hist_moisture = round(46.0 + 9.0 * math.sin(day_offset * 0.7) + rng.uniform(-3.0, 3.0), 1)
            db.add(
                SensorReading(
                    plant_id=sample_plant.id,
                    robot_id=robot.id,
                    sensor_id=sensors_by_type["soil_moisture"].id,
                    sensor_type="soil_moisture",
                    value=hist_moisture,
                    unit="%",
                    status_classification=classify_reading("soil_moisture", hist_moisture, farm_settings, sample_plant),
                    is_demo=True,
                    recorded_at=hist_ts,
                )
            )
            db.add(
                SensorReading(
                    robot_id=robot.id,
                    sensor_id=sensors_by_type["water_level"].id,
                    sensor_type="water_level",
                    value=round(max(25.0, 92.0 - day_offset * 3.5), 1),
                    unit="%",
                    status_classification="normal",
                    is_demo=True,
                    recorded_at=hist_ts,
                )
            )
            db.add(
                SensorReading(
                    robot_id=robot.id,
                    sensor_id=sensors_by_type["ldr_light"].id,
                    sensor_type="ldr_light",
                    value=round(350.0 + (220.0 if hour_step == 8 else 80.0) + rng.uniform(-30, 30), 1),
                    unit="lux",
                    status_classification="normal",
                    is_demo=True,
                    recorded_at=hist_ts,
                )
            )

    # Seed robot activity events & notifications
    demo_events = [
        ("robot_started", "ROBOT_01 started daily autonomous patrol (Demo Mode).", "info", 180),
        ("plant_inspected", "Inspected PLANT_001 — Soil moisture 29.4% (below 35% threshold).", "info", 160),
        ("moisture_low", "Low soil moisture detected at PLANT_086 (19.5%).", "critical", 75),
        ("irrigation_failed", "Irrigation aborted at PLANT_086: Simulated safety interlock check.", "critical", 74),
        ("water_tank_low", "Water tank dropped to 18% during demo cycle; tank refilled to 72%.", "warning", 60),
        ("obstacle_detected", "Ultrasonic Sensor 1 detected path obstacle at 16 cm; rover paused.", "warning", 45),
        ("mission_completed", "Completed daily patrol: 120 inspected, 85 irrigated, 21.25 L estimated.", "info", 25),
    ]
    for ev_type, desc, sev, mins_ago in demo_events:
        db.add(
            RobotEvent(
                robot_id=robot.id,
                farm_id=farm.id,
                event_type=ev_type,
                description=desc,
                severity=sev,
                is_demo=True,
                created_at=now - timedelta(minutes=mins_ago),
            )
        )

    demo_notifs = [
        ("agricultural", "Critical Low Moisture — PLANT_086", "PLANT_086 measured 19.5% soil moisture (critical).", "critical", False, 75),
        ("hardware", "Irrigation Failed — PLANT_086", "Pump safety interlock prevented irrigation at PLANT_086.", "critical", False, 74),
        ("hardware", "Optional Soil EC & Temp Probes Not Connected", "Soil Salinity (EC) and Soil Temperature probes are marked Not Connected per confirmed hardware inventory.", "info", False, 50),
        ("system", "Daily Mission Completed (Demo)", "120 plants inspected, 85 irrigated (21.25 L estimated water).", "info", True, 25),
    ]
    for cat, title, msg, sev, is_read, mins_ago in demo_notifs:
        db.add(
            Notification(
                user_id=user.id,
                farm_id=farm.id,
                robot_id=robot.id,
                category=cat,
                title=title,
                message=msg,
                severity=sev,
                is_read=is_read,
                is_demo=True,
                created_at=now - timedelta(minutes=mins_ago),
            )
        )

    db.commit()


def advance_demo_simulation(db: Session, robot: Robot) -> dict[str, Any]:
    """Simulate one realistic plant inspection + rule-based irrigation step in Demo Mode."""
    if robot.hardware_mode != "demo":
        raise ValueError("Simulation step is only permitted when robot hardware_mode is 'demo'.")
    if not robot.farm_id:
        raise ValueError("Robot is not assigned to a farm.")

    now = datetime.now(timezone.utc)
    plants = db.query(Plant).filter(Plant.farm_id == robot.farm_id).order_by(Plant.route_order).all()
    if not plants:
        raise ValueError("Farm has no plants configured.")

    settings = db.query(FarmSettings).filter(FarmSettings.farm_id == robot.farm_id).first()
    if not settings:
        raise ValueError("Farm settings missing.")

    # Pick next plant after current_plant_id
    next_idx = 0
    if robot.current_plant_id:
        for i, p in enumerate(plants):
            if p.id == robot.current_plant_id:
                next_idx = (i + 1) % len(plants)
                break
    plant = plants[next_idx]
    robot.current_plant_id = plant.id
    robot.connection_status = "online"
    robot.last_seen = now
    robot.operating_state = "inspecting"

    sensors = {s.sensor_type: s for s in db.query(Sensor).filter(Sensor.robot_id == robot.id).all()}
    moisture_val = round(random.uniform(24.0, 58.0), 1)
    tank_val = round(max(12.0, (robot.water_tank_level or 75.0) - random.uniform(0.2, 0.8)), 1)
    robot.water_tank_level = tank_val
    u1 = round(random.uniform(25.0, 110.0), 1)
    u2 = round(random.uniform(25.0, 110.0), 1)
    ldr = round(random.uniform(320.0, 680.0), 1)

    for stype, val, unit in [
        ("soil_moisture", moisture_val, "%"),
        ("water_level", tank_val, "%"),
        ("ultrasonic_1", u1, "cm"),
        ("ultrasonic_2", u2, "cm"),
        ("ldr_light", ldr, "lux"),
    ]:
        s = sensors.get(stype)
        cls_val = classify_reading(stype, val, settings, plant)
        db.add(
            SensorReading(
                plant_id=plant.id if stype == "soil_moisture" else None,
                robot_id=robot.id,
                sensor_id=s.id if s else None,
                sensor_type=stype,
                value=val,
                unit=unit,
                status_classification=cls_val,
                is_demo=True,
                recorded_at=now,
            )
        )
        if s:
            s.connection_status = "connected"
            s.last_reading_value = val
            s.last_reading_at = now

    plant.last_inspected_at = now
    decision = evaluate_irrigation_rules(
        db,
        plant=plant,
        robot=robot,
        settings=settings,
        soil_moisture=moisture_val,
        water_tank_level=tank_val,
    )

    irrigated = False
    if decision.should_irrigate:
        irrigated = True
        m_after = round(min(settings.target_moisture + 3.0, moisture_val + 22.0), 1)
        db.add(
            IrrigationEvent(
                plant_id=plant.id,
                robot_id=robot.id,
                farm_id=robot.farm_id,
                started_at=now,
                completed_at=now + timedelta(seconds=decision.recommended_duration_sec),
                duration_seconds=decision.recommended_duration_sec,
                water_amount_ml=decision.estimated_water_ml,
                water_amount_type="measured" if settings.flow_sensor_installed else "estimated",
                moisture_before=moisture_val,
                moisture_after=m_after,
                tank_level_before=tank_val,
                status="completed",
                is_demo=True,
            )
        )
        plant.current_status = "irrigated"
        plant.last_irrigated_at = now
        db.add(
            RobotEvent(
                robot_id=robot.id,
                farm_id=robot.farm_id,
                plant_id=plant.id,
                event_type="irrigation_completed",
                description=f"[DEMO] Irrigated {plant.plant_code}: {moisture_val}% -> {m_after}% ({decision.estimated_water_ml:.0f} mL).",
                severity="info",
                is_demo=True,
            )
        )
    else:
        plant.current_status = "healthy" if moisture_val >= settings.moisture_threshold else "needs_water"
        db.add(
            RobotEvent(
                robot_id=robot.id,
                farm_id=robot.farm_id,
                plant_id=plant.id,
                event_type="plant_inspected",
                description=f"[DEMO] Inspected {plant.plant_code}: Moisture {moisture_val}% ({decision.reason}).",
                severity="info",
                is_demo=True,
            )
        )

    robot.operating_state = "idle"
    db.commit()
    return {
        "plant_code": plant.plant_code,
        "soil_moisture": moisture_val,
        "water_tank_level": tank_val,
        "irrigated": irrigated,
        "decision_reason": decision.reason,
        "is_demo": True,
    }
