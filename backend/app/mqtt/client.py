"""MQTT IoT communication bridge for ESP32 SmartFarm robots."""

import asyncio
import json
import logging
from typing import Any, Optional

import paho.mqtt.client as mqtt
from pydantic import ValidationError

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.robot import Mission, Robot, RobotCommand
from app.schemas.irrigation import IrrigationIngestPayload
from app.schemas.sensor import CommandAckPayload, TelemetryIngestPayload
from app.services.alert_service import create_notification, create_robot_event
from app.services.telemetry_service import ingest_irrigation_event, ingest_telemetry
from app.websocket.manager import ws_manager

logger = logging.getLogger(__name__)


class SmartFarmMQTTClient:
    """Manages MQTT pub/sub communication with ESP32 rovers."""

    def __init__(self) -> None:
        self._client: Optional[mqtt.Client] = None
        self.connected: bool = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def set_event_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def start(self) -> None:
        settings = get_settings()
        if not settings.MQTT_ENABLED:
            logger.info("MQTT bridge disabled (MQTT_ENABLED=false)")
            return

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="smartfarm-backend-coordinator")
        if settings.MQTT_USERNAME:
            client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)

        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message

        try:
            client.connect_async(settings.MQTT_BROKER_HOST, settings.MQTT_BROKER_PORT, keepalive=60)
            client.loop_start()
            self._client = client
            logger.info("MQTT bridge connecting to %s:%s", settings.MQTT_BROKER_HOST, settings.MQTT_BROKER_PORT)
        except Exception as exc:
            logger.warning("MQTT connection initialization failed: %s", exc)
            self.connected = False

    def stop(self) -> None:
        if self._client is not None:
            try:
                self._client.loop_stop()
                self._client.disconnect()
            except Exception:
                pass
            self._client = None
            self.connected = False

    def publish_command(self, robot_code: str, command_payload: dict[str, Any]) -> bool:
        """Publish a validated command payload to smartfarm/robots/{robot_id}/commands."""
        if not self._client or not self.connected:
            return False
        settings = get_settings()
        topic = f"{settings.MQTT_TOPIC_PREFIX}/robots/{robot_code}/commands"
        try:
            info = self._client.publish(topic, json.dumps(command_payload), qos=1)
            return info.rc == mqtt.MQTT_ERR_SUCCESS
        except Exception as exc:
            logger.warning("Failed to publish MQTT command to %s: %s", topic, exc)
            return False

    def _on_connect(self, client: mqtt.Client, _userdata: Any, _flags: Any, reason_code: Any, _properties: Any = None) -> None:
        settings = get_settings()
        self.connected = not reason_code.is_failure if hasattr(reason_code, "is_failure") else reason_code == 0
        if self.connected:
            prefix = settings.MQTT_TOPIC_PREFIX
            topics = [
                (f"{prefix}/robots/+/telemetry", 1),
                (f"{prefix}/robots/+/sensors", 1),
                (f"{prefix}/robots/+/status", 1),
                (f"{prefix}/robots/+/irrigation", 1),
                (f"{prefix}/robots/+/commands/ack", 1),
            ]
            client.subscribe(topics)
            logger.info("MQTT subscribed to %s/robots/+/...", prefix)

    def _on_disconnect(self, _client: mqtt.Client, _userdata: Any, _flags: Any, _reason_code: Any, _properties: Any = None) -> None:
        self.connected = False
        logger.warning("MQTT broker disconnected")

    def _on_message(self, _client: mqtt.Client, _userdata: Any, msg: mqtt.MQTTMessage) -> None:
        try:
            raw = json.loads(msg.payload.decode("utf-8"))
        except Exception:
            logger.warning("Invalid JSON on MQTT topic %s", msg.topic)
            return

        parts = msg.topic.split("/")
        if len(parts) < 4:
            return
        robot_code = parts[2]
        channel = "/".join(parts[3:])

        db = SessionLocal()
        try:
            robot = db.query(Robot).filter(Robot.robot_code == robot_code).first()
            if not robot:
                logger.warning("MQTT message for unregistered robot %s", robot_code)
                return

            if channel == "status" and raw.get("event") == "OBSTACLE_TIMEOUT":
                robot.operating_state = "paused"
                robot.pump_active = False
                running_missions = db.query(Mission).filter(Mission.robot_id == robot.id, Mission.status == "running").all()
                for m in running_missions:
                    m.status = "paused"
                create_robot_event(
                    db,
                    robot_id=robot.id,
                    farm_id=robot.farm_id,
                    event_type="obstacle_timeout",
                    description=raw.get("description", f"Obstacle persisted beyond timeout on {robot_code}; mission paused."),
                    severity="critical",
                    is_demo=False,
                )
                create_notification(
                    db,
                    user_id=robot.user_id,
                    category="hardware",
                    title="Mission Paused — Persistent Obstacle",
                    message=raw.get("description", f"{robot_code} paused mission due to persistent obstacle."),
                    severity="critical",
                    farm_id=robot.farm_id,
                    robot_id=robot.id,
                    is_demo=False,
                )
                db.commit()
                self._dispatch_ws(robot, "obstacle_timeout", {"robot_code": robot_code, "operating_state": "paused"})
            elif channel in ("telemetry", "sensors", "status"):
                raw.setdefault("robot_id", robot_code)
                payload = TelemetryIngestPayload(**raw)
                result = ingest_telemetry(db, robot, payload, is_demo=False)
                self._dispatch_ws(robot, "telemetry_update", result)
            elif channel == "irrigation":
                raw.setdefault("robot_id", robot_code)
                payload = IrrigationIngestPayload(**raw)
                ev = ingest_irrigation_event(db, robot, payload, is_demo=False)
                self._dispatch_ws(robot, "irrigation_event", {"event_id": ev.id, "status": ev.status})
            elif channel == "commands/ack":
                raw.setdefault("robot_id", robot_code)
                ack = CommandAckPayload(**raw)
                cmd_id = raw.get("command_id")
                if cmd_id:
                    cmd = db.query(RobotCommand).filter(RobotCommand.command_id == cmd_id, RobotCommand.robot_id == robot.id).first()
                    if cmd:
                        cmd.status = ack.status
                        cmd.error_message = ack.error_message
                        cmd.executed_at = ack.executed_at
                        db.commit()
                        self._dispatch_ws(robot, "command_ack", {"command_id": cmd_id, "status": ack.status})
        except ValidationError as exc:
            logger.warning("MQTT payload validation failed on %s: %s", msg.topic, exc)
        except Exception as exc:
            logger.exception("Error processing MQTT message on %s: %s", msg.topic, exc)
        finally:
            db.close()

    def _dispatch_ws(self, robot: Robot, event: str, data: dict[str, Any]) -> None:
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(
                ws_manager.send_to_robot_channel(robot.id, robot.robot_code, robot.user_id, event, data),
                self._loop,
            )


mqtt_client = SmartFarmMQTTClient()
