"""Robot registration, status, safety-enforced commands, mode switching, and emergency stop."""

from datetime import datetime, timedelta, timezone
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.rate_limit import command_rate_limiter
from app.core.security import generate_device_token
from app.db.session import get_db
from app.models.farm import Farm, FarmSettings, Plant
from app.models.robot import Mission, Robot, RobotCommand, RobotEvent
from app.models.user import User
from app.mqtt.client import mqtt_client
from app.schemas.robot import (
    RobotCommandOut,
    RobotCommandRequest,
    RobotCreate,
    RobotCreatedOut,
    RobotEventOut,
    RobotHardwareModeRequest,
    RobotModeRequest,
    RobotOut,
    RobotPinConfigRequest,
    RobotResetEstopRequest,
)
from app.services.alert_service import create_notification, create_robot_event
from app.services.telemetry_service import ensure_robot_sensors
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/robots", tags=["Robots"])

MOVEMENT_COMMANDS = {"FORWARD", "BACKWARD", "LEFT", "RIGHT"}


def _get_user_robot(db: Session, robot_id: int, user_id: int) -> Robot:
    robot = db.query(Robot).filter(Robot.id == robot_id, Robot.user_id == user_id).first()
    if not robot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Robot not found.")
    return robot


def _sync_robot_timeout(db: Session, robot: Robot) -> None:
    """Detect offline robots based on heartbeat timeout and expire stale commands."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    if robot.hardware_mode == "real" and robot.connection_status == "online" and robot.last_seen:
        last_seen = robot.last_seen if robot.last_seen.tzinfo else robot.last_seen.replace(tzinfo=timezone.utc)
        if (now - last_seen).total_seconds() > settings.ROBOT_HEARTBEAT_TIMEOUT_SECONDS:
            robot.connection_status = "offline"
            robot.pump_active = False
            robot.operating_state = "paused"
            create_robot_event(
                db,
                robot_id=robot.id,
                farm_id=robot.farm_id,
                event_type="communication_lost",
                description=f"Heartbeat timeout ({settings.ROBOT_HEARTBEAT_TIMEOUT_SECONDS}s) exceeded for {robot.robot_code}.",
                severity="critical",
                is_demo=False,
            )
            create_notification(
                db,
                user_id=robot.user_id,
                category="hardware",
                title="ESP32 Offline — Communication Lost",
                message=f"Robot {robot.robot_code} missed heartbeat. Local ESP32 safety stops movement and pump.",
                severity="critical",
                farm_id=robot.farm_id,
                robot_id=robot.id,
                is_demo=False,
            )

    # Expire old pending/sent commands
    pending_cmds = (
        db.query(RobotCommand)
        .filter(RobotCommand.robot_id == robot.id, RobotCommand.status.in_(["pending", "sent"]))
        .all()
    )
    for cmd in pending_cmds:
        exp = cmd.expires_at if cmd.expires_at.tzinfo else cmd.expires_at.replace(tzinfo=timezone.utc)
        if now > exp:
            cmd.status = "expired"
            cmd.error_message = "Command expired before execution acknowledgment."
    db.commit()


def _serialize_robot(db: Session, robot: Robot) -> RobotOut:
    dto = RobotOut.model_validate(robot)
    if robot.current_plant_id:
        p = db.query(Plant).filter(Plant.id == robot.current_plant_id).first()
        dto.current_plant_code = p.plant_code if p else None
    return dto


@router.get("", response_model=list[RobotOut])
def list_robots(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RobotOut]:
    robots = db.query(Robot).filter(Robot.user_id == current_user.id).order_by(Robot.id.asc()).all()
    for r in robots:
        _sync_robot_timeout(db, r)
    return [_serialize_robot(db, r) for r in robots]


@router.post("", response_model=RobotCreatedOut, status_code=status.HTTP_201_CREATED)
def register_robot(
    payload: RobotCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RobotCreatedOut:
    existing = db.query(Robot).filter(Robot.robot_code == payload.robot_code.strip()).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Robot code already exists.")

    if payload.farm_id is not None:
        farm = db.query(Farm).filter(Farm.id == payload.farm_id, Farm.user_id == current_user.id).first()
        if not farm:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assigned farm not found.")

    raw_token, tok_hash, tok_hint = generate_device_token()
    robot = Robot(
        farm_id=payload.farm_id,
        user_id=current_user.id,
        robot_code=payload.robot_code.strip(),
        name=payload.name.strip(),
        connection_status="online" if payload.hardware_mode == "demo" else "offline",
        operation_mode=payload.operation_mode,
        operating_state="idle",
        hardware_mode=payload.hardware_mode,
        device_token_hash=tok_hash,
        device_token_hint=tok_hint,
        is_demo=(payload.hardware_mode == "demo"),
    )
    if payload.pin_config:
        robot.pin_config = payload.pin_config
    db.add(robot)
    db.flush()
    ensure_robot_sensors(db, robot, enable_optional_demo=False)
    db.commit()
    db.refresh(robot)

    out = RobotCreatedOut.model_validate(_serialize_robot(db, robot).model_dump() | {"device_token": raw_token})
    return out


@router.get("/{robot_id}/status")
def get_robot_status(
    robot_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    robot = _get_user_robot(db, robot_id, current_user.id)
    _sync_robot_timeout(db, robot)
    commands = (
        db.query(RobotCommand)
        .filter(RobotCommand.robot_id == robot.id)
        .order_by(RobotCommand.issued_at.desc())
        .limit(25)
        .all()
    )
    events = (
        db.query(RobotEvent)
        .filter(RobotEvent.robot_id == robot.id)
        .order_by(RobotEvent.created_at.desc())
        .limit(30)
        .all()
    )
    active_mission = (
        db.query(Mission)
        .filter(Mission.robot_id == robot.id, Mission.status.in_(["running", "paused"]))
        .order_by(Mission.started_at.desc())
        .first()
    )
    return {
        "robot": _serialize_robot(db, robot),
        "mqtt_connected": mqtt_client.connected,
        "last_command": RobotCommandOut.model_validate(commands[0]) if commands else None,
        "recent_commands": [RobotCommandOut.model_validate(c) for c in commands],
        "recent_events": [RobotEventOut.model_validate(e) for e in events],
        "active_mission_id": active_mission.id if active_mission else None,
        "active_mission_status": active_mission.status if active_mission else None,
        "active_mission_progress": (
            round((active_mission.inspected_plants / max(1, active_mission.total_plants)) * 100, 1)
            if active_mission
            else None
        ),
    }


@router.post("/{robot_id}/mode", response_model=RobotOut)
async def switch_robot_mode(
    robot_id: int,
    payload: RobotModeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RobotOut:
    robot = _get_user_robot(db, robot_id, current_user.id)
    if payload.mode == "MANUAL" and not payload.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit user confirmation is required before entering MANUAL control mode.",
        )

    robot.operation_mode = payload.mode
    if payload.mode == "MANUAL":
        # Pause any running autonomous mission to prevent auto/manual conflict
        running = db.query(Mission).filter(Mission.robot_id == robot.id, Mission.status == "running").all()
        for m in running:
            m.status = "paused"
        robot.operating_state = "idle"
        robot.pump_active = False

    cmd_id = f"CMD_{secrets.token_hex(4).upper()}"
    now = datetime.now(timezone.utc)
    cmd = RobotCommand(
        robot_id=robot.id,
        command_id=cmd_id,
        command="SET_MODE",
        command_payload={"mode": payload.mode},
        mode=payload.mode,
        expires_in_seconds=5,
        issued_at=now,
        expires_at=now + timedelta(seconds=5),
        status="executed" if robot.hardware_mode == "demo" else ("sent" if mqtt_client.connected else "pending"),
        executed_at=now if robot.hardware_mode == "demo" else None,
        is_demo=(robot.hardware_mode == "demo"),
    )
    db.add(cmd)

    if robot.hardware_mode == "real":
        mqtt_client.publish_command(
            robot.robot_code,
            {"command_id": cmd_id, "robot_id": robot.robot_code, "command": "SET_MODE", "mode": payload.mode, "issued_at": now.isoformat(), "expires_in_seconds": 5},
        )

    ev_type = "manual_mode_activated" if payload.mode == "MANUAL" else "auto_mode_activated"
    create_robot_event(
        db,
        robot_id=robot.id,
        farm_id=robot.farm_id,
        event_type=ev_type,
        description=f"Operation mode switched to {payload.mode}.",
        severity="warning" if payload.mode == "MANUAL" else "info",
        is_demo=(robot.hardware_mode == "demo"),
    )
    create_notification(
        db,
        user_id=current_user.id,
        category="system",
        title=f"{payload.mode} Mode Activated",
        message=f"Robot {robot.robot_code} switched to {payload.mode} mode.",
        severity="warning" if payload.mode == "MANUAL" else "info",
        farm_id=robot.farm_id,
        robot_id=robot.id,
        is_demo=(robot.hardware_mode == "demo"),
        dedup_minutes=0,
    )
    db.commit()
    db.refresh(robot)
    await ws_manager.send_to_robot_channel(robot.id, robot.robot_code, current_user.id, "robot_status", {"operation_mode": robot.operation_mode, "operating_state": robot.operating_state})
    return _serialize_robot(db, robot)


@router.put("/{robot_id}/hardware-mode", response_model=RobotOut)
def switch_hardware_mode(
    robot_id: int,
    payload: RobotHardwareModeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RobotOut:
    robot = _get_user_robot(db, robot_id, current_user.id)
    robot.hardware_mode = payload.hardware_mode
    robot.is_demo = payload.hardware_mode == "demo"
    if payload.hardware_mode == "real":
        # Do not claim online until ESP32 sends a real heartbeat
        now = datetime.now(timezone.utc)
        last_seen = robot.last_seen if (robot.last_seen and robot.last_seen.tzinfo) else (robot.last_seen.replace(tzinfo=timezone.utc) if robot.last_seen else None)
        if not last_seen or (now - last_seen).total_seconds() > get_settings().ROBOT_HEARTBEAT_TIMEOUT_SECONDS:
            robot.connection_status = "offline"
    else:
        robot.connection_status = "online"
        robot.last_seen = datetime.now(timezone.utc)
    db.commit()
    db.refresh(robot)
    return _serialize_robot(db, robot)


@router.post("/{robot_id}/commands", response_model=RobotCommandOut)
async def send_robot_command(
    robot_id: int,
    payload: RobotCommandRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RobotCommandOut:
    command_rate_limiter.check(request, f"robot_cmd:{current_user.id}")
    robot = _get_user_robot(db, robot_id, current_user.id)
    _sync_robot_timeout(db, robot)

    now = datetime.now(timezone.utc)
    cmd_name = payload.command

    # Emergency stop bypasses mode/connection locks
    if cmd_name == "EMERGENCY_STOP":
        return await emergency_stop_robot(robot_id=robot_id, current_user=current_user, db=db)

    # Check real hardware connection — NEVER simulate hardware success when ESP32 is offline
    if robot.hardware_mode == "real" and robot.connection_status != "online":
        failed_cmd = RobotCommand(
            robot_id=robot.id,
            command_id=f"CMD_{secrets.token_hex(4).upper()}",
            command=cmd_name,
            command_payload=payload.payload,
            mode=robot.operation_mode,
            expires_in_seconds=payload.expires_in_seconds,
            issued_at=now,
            expires_at=now + timedelta(seconds=payload.expires_in_seconds),
            status="failed",
            error_message="ESP32 is offline. Command rejected to prevent unverified actuation.",
            is_demo=False,
        )
        db.add(failed_cmd)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ESP32 is offline. Cannot execute command without active hardware connection.",
        )

    if robot.operating_state == "emergency_stopped" and cmd_name != "STOP":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Robot is in EMERGENCY STOP state. Clear or switch mode safely before moving.",
        )

    manual_only = MOVEMENT_COMMANDS | {"START_PUMP", "STOP_PUMP"}
    if cmd_name in manual_only and robot.operation_mode != "MANUAL":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Manual movement and pump commands require MANUAL mode to prevent conflict with autonomous operation.",
        )

    # Water tank safety check before START_PUMP
    if cmd_name == "START_PUMP":
        settings = db.query(FarmSettings).filter(FarmSettings.farm_id == robot.farm_id).first() if robot.farm_id else None
        empty_t = settings.tank_empty_threshold if settings else 8.0
        if robot.water_tank_level is None or robot.water_tank_level <= empty_t:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsafe pump activation blocked: water tank level ({robot.water_tank_level}%) is empty or unavailable.",
            )

    # Prevent conflicting movement commands: supersede any pending/sent movement commands
    if cmd_name in MOVEMENT_COMMANDS or cmd_name == "STOP":
        active_moves = (
            db.query(RobotCommand)
            .filter(
                RobotCommand.robot_id == robot.id,
                RobotCommand.command.in_(list(MOVEMENT_COMMANDS)),
                RobotCommand.status.in_(["pending", "sent"]),
            )
            .all()
        )
        for m in active_moves:
            m.status = "expired"
            m.error_message = f"Superseded by {cmd_name}."

    cmd_id = f"CMD_{secrets.token_hex(4).upper()}"
    expires_at = now + timedelta(seconds=payload.expires_in_seconds)

    if robot.hardware_mode == "demo":
        cmd_status = "executed"
        exec_at = now
        if cmd_name in MOVEMENT_COMMANDS:
            robot.operating_state = "moving"
        elif cmd_name == "STOP":
            robot.operating_state = "idle"
        elif cmd_name == "START_PUMP":
            robot.pump_active = True
            robot.operating_state = "irrigating"
        elif cmd_name == "STOP_PUMP":
            robot.pump_active = False
            robot.operating_state = "idle"
    else:
        # In real mode, publish via MQTT or queue for HTTP polling; status stays pending/sent until ESP32 acks!
        published = mqtt_client.publish_command(
            robot.robot_code,
            {
                "command_id": cmd_id,
                "robot_id": robot.robot_code,
                "command": cmd_name,
                "mode": robot.operation_mode,
                "payload": payload.payload or {},
                "issued_at": now.isoformat(),
                "expires_in_seconds": payload.expires_in_seconds,
            },
        )
        cmd_status = "sent" if published else "pending"
        exec_at = None

    cmd = RobotCommand(
        robot_id=robot.id,
        command_id=cmd_id,
        command=cmd_name,
        command_payload=payload.payload,
        mode=robot.operation_mode,
        expires_in_seconds=payload.expires_in_seconds,
        issued_at=now,
        expires_at=expires_at,
        executed_at=exec_at,
        status=cmd_status,
        is_demo=(robot.hardware_mode == "demo"),
    )
    db.add(cmd)
    create_robot_event(
        db,
        robot_id=robot.id,
        farm_id=robot.farm_id,
        event_type="robot_stopped" if cmd_name == "STOP" else "robot_command",
        description=f"Command {cmd_name} ({cmd_status}) in {robot.operation_mode} mode.",
        severity="info",
        is_demo=(robot.hardware_mode == "demo"),
    )
    db.commit()
    db.refresh(cmd)

    await ws_manager.send_to_robot_channel(
        robot.id,
        robot.robot_code,
        current_user.id,
        "command_update",
        {"command_id": cmd.command_id, "command": cmd.command, "status": cmd.status, "pump_active": robot.pump_active, "operating_state": robot.operating_state},
    )
    return RobotCommandOut.model_validate(cmd)


@router.post("/{robot_id}/emergency-stop", response_model=RobotCommandOut)
async def emergency_stop_robot(
    robot_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RobotCommandOut:
    """Immediate priority Emergency Stop — halts motors, closes pump, pauses mission."""
    robot = _get_user_robot(db, robot_id, current_user.id)
    now = datetime.now(timezone.utc)

    # Expire all pending commands immediately
    pending = db.query(RobotCommand).filter(RobotCommand.robot_id == robot.id, RobotCommand.status.in_(["pending", "sent"])).all()
    for p in pending:
        p.status = "expired"
        p.error_message = "Aborted due to EMERGENCY_STOP."

    # Pause any running missions
    missions = db.query(Mission).filter(Mission.robot_id == robot.id, Mission.status == "running").all()
    for m in missions:
        m.status = "stopped"
        m.completed_at = now

    robot.pump_active = False
    robot.operating_state = "emergency_stopped"

    cmd_id = f"CMD_ESTOP_{secrets.token_hex(3).upper()}"
    if robot.hardware_mode == "real":
        published = mqtt_client.publish_command(
            robot.robot_code,
            {"command_id": cmd_id, "robot_id": robot.robot_code, "command": "EMERGENCY_STOP", "mode": robot.operation_mode, "issued_at": now.isoformat(), "expires_in_seconds": 10},
        )
        cmd_status = "sent" if published else "pending"
    else:
        cmd_status = "executed"

    cmd = RobotCommand(
        robot_id=robot.id,
        command_id=cmd_id,
        command="EMERGENCY_STOP",
        mode=robot.operation_mode,
        expires_in_seconds=10,
        issued_at=now,
        expires_at=now + timedelta(seconds=10),
        executed_at=now if cmd_status == "executed" else None,
        status=cmd_status,
        is_demo=(robot.hardware_mode == "demo"),
    )
    db.add(cmd)
    create_robot_event(
        db,
        robot_id=robot.id,
        farm_id=robot.farm_id,
        event_type="emergency_stop",
        description=f"EMERGENCY STOP activated on {robot.robot_code}. All motors and pump halted.",
        severity="critical",
        is_demo=(robot.hardware_mode == "demo"),
    )
    create_notification(
        db,
        user_id=current_user.id,
        category="system",
        title="Emergency Stop Activated",
        message=f"Emergency stop triggered for {robot.robot_code}.",
        severity="critical",
        farm_id=robot.farm_id,
        robot_id=robot.id,
        is_demo=(robot.hardware_mode == "demo"),
        dedup_minutes=0,
    )
    db.commit()
    db.refresh(cmd)

    await ws_manager.send_to_robot_channel(
        robot.id,
        robot.robot_code,
        current_user.id,
        "emergency_stop",
        {"robot_code": robot.robot_code, "operating_state": robot.operating_state, "pump_active": False},
    )
    return RobotCommandOut.model_validate(cmd)


@router.post("/{robot_id}/reset-emergency-stop", response_model=RobotOut)
async def reset_emergency_stop(
    robot_id: int,
    payload: RobotResetEstopRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RobotOut:
    """Explicitly clear EMERGENCY STOP lock once the operator confirms the rover is safe."""
    if not payload.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation is required to clear Emergency Stop.",
        )
    robot = _get_user_robot(db, robot_id, current_user.id)
    now = datetime.now(timezone.utc)
    if robot.operating_state == "emergency_stopped":
        robot.operating_state = "idle"
        robot.pump_active = False
        cmd_id = f"CMD_RST_{secrets.token_hex(3).upper()}"
        cmd_status = "executed"
        if robot.hardware_mode == "real":
            published = mqtt_client.publish_command(
                robot.robot_code,
                {
                    "command_id": cmd_id,
                    "robot_id": robot.robot_code,
                    "command": "RESET_ESTOP",
                    "confirmed": True,
                    "issued_at": now.isoformat(),
                    "expires_in_seconds": 10,
                },
            )
            cmd_status = "sent" if published else "pending"

        db.add(
            RobotCommand(
                robot_id=robot.id,
                command_id=cmd_id,
                command="RESET_ESTOP",
                command_payload={"confirmed": True},
                mode=robot.operation_mode,
                expires_in_seconds=10,
                issued_at=now,
                expires_at=now + timedelta(seconds=10),
                executed_at=now if cmd_status == "executed" else None,
                status=cmd_status,
                is_demo=(robot.hardware_mode == "demo"),
            )
        )
        create_robot_event(
            db,
            robot_id=robot.id,
            farm_id=robot.farm_id,
            event_type="emergency_stop_cleared",
            description=f"Emergency stop safety lock cleared on {robot.robot_code} by operator.",
            severity="warning",
            is_demo=(robot.hardware_mode == "demo"),
        )
        db.commit()
        db.refresh(robot)
        await ws_manager.send_to_robot_channel(
            robot.id,
            robot.robot_code,
            current_user.id,
            "robot_status",
            {"operating_state": robot.operating_state},
        )
    return _serialize_robot(db, robot)


@router.put("/{robot_id}/pin-config", response_model=RobotOut)
def update_robot_pin_config(
    robot_id: int,
    payload: RobotPinConfigRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RobotOut:
    """Update configurable ESP32 pin mappings, motor driver model, and servo purposes."""
    robot = _get_user_robot(db, robot_id, current_user.id)
    robot.pin_config = payload.pin_config
    create_robot_event(
        db,
        robot_id=robot.id,
        farm_id=robot.farm_id,
        event_type="hardware_config_updated",
        description=f"Updated hardware pin/servo configuration for {robot.robot_code}.",
        severity="info",
        is_demo=(robot.hardware_mode == "demo"),
    )
    db.commit()
    db.refresh(robot)
    return _serialize_robot(db, robot)
