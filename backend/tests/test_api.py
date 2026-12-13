"""Comprehensive backend API and safety tests for SmartFarm."""

import os
from pathlib import Path
import sys
import tempfile

TMP_DB = Path(tempfile.gettempdir()) / "smartfarm_pytest.db"
if TMP_DB.exists():
    TMP_DB.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TMP_DB}"
os.environ["DEMO_MODE"] = "true"
os.environ["MQTT_ENABLED"] = "false"

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.services.seed_service import DEMO_EMAIL, DEMO_PASSWORD  # noqa: E402


def test_smartfarm_end_to_end_and_safety() -> None:
    with TestClient(app) as client:
        # 1. Health check
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["app"] == "SmartFarm"

        # 2. Demo login & Demo Farm report verification (120 plants, 85 irrigated, 21.25 L)
        login_res = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
        assert login_res.status_code == 200
        demo_token = login_res.json()["access_token"]
        demo_headers = {"Authorization": f"Bearer {demo_token}"}

        dash = client.get("/api/dashboard/overview", headers=demo_headers)
        assert dash.status_code == 200
        ddata = dash.json()
        assert ddata["stats"]["total_plants"] == 120
        assert ddata["stats"]["plants_irrigated"] == 85
        # Optional sensors must not fabricate data when not connected
        assert ddata["live_sensors"]["soil_salinity"]["status"] == "not_connected"
        assert ddata["live_sensors"]["soil_salinity"]["value"] is None
        assert ddata["live_sensors"]["soil_temperature"]["status"] == "not_connected"
        assert ddata["live_sensors"]["battery"]["status"] == "not_connected"

        daily_rep = client.get("/api/reports/daily", headers=demo_headers)
        assert daily_rep.status_code == 200
        rep = daily_rep.json()
        assert rep["total_plants"] == 120
        assert rep["plants_inspected"] == 120
        assert rep["plants_irrigated"] == 85
        assert rep["plants_no_irrigation_required"] == 35
        assert rep["failed_irrigation_operations"] == 1
        assert abs(rep["total_water_consumed_liters"] - 21.25) < 0.05

        # 3. Export PDF, Excel, and CSV
        pdf = client.get("/api/reports/export/pdf?report_type=daily", headers=demo_headers)
        assert pdf.status_code == 200
        assert pdf.content.startswith(b"%PDF")

        xlsx = client.get("/api/reports/export/excel?report_type=daily", headers=demo_headers)
        assert xlsx.status_code == 200
        assert xlsx.content[:2] == b"PK"

        csv_res = client.get("/api/reports/export/csv?report_type=daily", headers=demo_headers)
        assert csv_res.status_code == 200
        assert "PLANT_001" in csv_res.text

        # 4. Register new farmer -> verify tenant isolation & Setup Wizard auto-generation
        reg = client.post(
            "/api/auth/register",
            json={
                "name": "Amina Hassan",
                "email": "amina@example.com",
                "password": "StrongPassword2026!",
                "preferred_language": "ar",
            },
        )
        assert reg.status_code == 201
        f2_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        assert client.get("/api/farms", headers=f2_headers).json() == []

        wizard_farm = client.post(
            "/api/farms",
            headers=f2_headers,
            json={
                "name": "Nile Valley Plot",
                "total_plants": 15,
                "plant_type": "Cucumber",
                "soil_type": "sandy_loam",
                "rows": 3,
                "columns": 5,
                "settings": {"moisture_threshold": 38.0, "target_moisture": 62.0, "max_pump_runtime": 25},
            },
        )
        assert wizard_farm.status_code == 201
        f2_farm_id = wizard_farm.json()["id"]

        plants = client.get(f"/api/farms/{f2_farm_id}/plants", headers=f2_headers).json()
        assert len(plants) == 15
        assert plants[0]["plant_code"] == "PLANT_001"
        assert plants[14]["plant_code"] == "PLANT_015"

        # 5. Register real ESP32 robot -> verify offline command rejection & authenticated telemetry
        r_res = client.post(
            "/api/robots",
            headers=f2_headers,
            json={"robot_code": "ESP32_REAL_01", "name": "Rover Alpha", "farm_id": f2_farm_id, "hardware_mode": "real"},
        )
        assert r_res.status_code == 201
        robot_id = r_res.json()["id"]
        device_token = r_res.json()["device_token"]

        # Unconfirmed MANUAL switch must be rejected
        bad_mode = client.post(f"/api/robots/{robot_id}/mode", headers=f2_headers, json={"mode": "MANUAL", "confirmed": False})
        assert bad_mode.status_code == 400

        assert client.post(f"/api/robots/{robot_id}/mode", headers=f2_headers, json={"mode": "MANUAL", "confirmed": True}).status_code == 200

        # Movement command when real ESP32 is offline must fail (503) — never fake hardware success
        offline_cmd = client.post(f"/api/robots/{robot_id}/commands", headers=f2_headers, json={"command": "FORWARD", "expires_in_seconds": 2})
        assert offline_cmd.status_code == 503

        # Unauthorized telemetry rejected
        assert client.post("/api/iot/telemetry", json={"robot_id": "ESP32_REAL_01", "soil_moisture": 25.0}).status_code == 401

        # Authorized telemetry with low tank (5%) brings robot online
        t_res = client.post(
            "/api/iot/telemetry",
            headers={"X-Device-Token": device_token},
            json={
                "message_id": "MSG_TEST_001",
                "robot_id": "ESP32_REAL_01",
                "plant_id": "PLANT_001",
                "soil_moisture": 24.0,
                "water_level": 5.0,
                "left_distance": 45.0,
                "right_distance": 52.0,
                "light_intensity": 500.0,
            },
        )
        assert t_res.status_code == 200
        assert t_res.json()["status"] == "ingested"

        # Duplicate message_id ignored
        dup_res = client.post(
            "/api/iot/telemetry",
            headers={"X-Device-Token": device_token},
            json={"message_id": "MSG_TEST_001", "robot_id": "ESP32_REAL_01", "soil_moisture": 24.0},
        )
        assert dup_res.json()["status"] == "duplicate_ignored"

        # Pump activation when water tank is empty (5%) must be blocked!
        bad_pump = client.post(f"/api/robots/{robot_id}/commands", headers=f2_headers, json={"command": "START_PUMP"})
        assert bad_pump.status_code == 400

        # Irrigation rule evaluation blocks when tank is empty
        eval_empty = client.post(
            "/api/irrigation/evaluate",
            headers=f2_headers,
            json={"plant_id": plants[0]["id"], "robot_id": robot_id, "soil_moisture": 24.0, "water_tank_level": 5.0},
        )
        assert eval_empty.status_code == 200
        assert eval_empty.json()["should_irrigate"] is False
        assert eval_empty.json()["safety_blocked"] is True

        # Irrigation rule evaluation approves when tank is 70%
        eval_ok = client.post(
            "/api/irrigation/evaluate",
            headers=f2_headers,
            json={"plant_id": plants[0]["id"], "robot_id": robot_id, "soil_moisture": 24.0, "water_tank_level": 70.0},
        )
        assert eval_ok.status_code == 200
        assert eval_ok.json()["should_irrigate"] is True

        # Emergency stop always succeeds
        estop = client.post(f"/api/robots/{robot_id}/emergency-stop", headers=f2_headers)
        assert estop.status_code == 200
        assert estop.json()["command"] == "EMERGENCY_STOP"

        # Reset E-stop requires confirmation and restores idle state
        assert client.post(f"/api/robots/{robot_id}/reset-emergency-stop", headers=f2_headers, json={"confirmed": False}).status_code == 400
        reset_res = client.post(f"/api/robots/{robot_id}/reset-emergency-stop", headers=f2_headers, json={"confirmed": True})
        assert reset_res.status_code == 200
        assert reset_res.json()["operating_state"] == "idle"

        # Configurable hardware pin & servo mapping
        pin_res = client.put(
            f"/api/robots/{robot_id}/pin-config",
            headers=f2_headers,
            json={"pin_config": {"motor_driver": "TB6612FNG", "servo_1_purpose": "probe_arm", "servo_2_purpose": "nozzle_pan"}},
        )
        assert pin_res.status_code == 200
        assert pin_res.json()["pin_config"]["motor_driver"] == "TB6612FNG"

        # Custom route ordering
        reversed_ids = [p["id"] for p in reversed(plants)]
        route_res = client.put(f"/api/farms/{f2_farm_id}/route-order", headers=f2_headers, json=reversed_ids)
        assert route_res.status_code == 200
        assert route_res.json()["total_plants"] == 15


def test_missions_notifications_analytics_and_ws() -> None:
    with TestClient(app) as client:
        login_res = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
        assert login_res.status_code == 200
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Weekly, Monthly, Individual Plant Reports & Analytics
        weekly = client.get("/api/reports/weekly", headers=headers)
        assert weekly.status_code == 200
        assert weekly.json()["total_plants"] == 120

        monthly = client.get("/api/reports/monthly", headers=headers)
        assert monthly.status_code == 200
        assert monthly.json()["total_plants"] == 120

        analytics = client.get("/api/analytics/overview", headers=headers)
        assert analytics.status_code == 200
        assert analytics.json()["ai_module_status"]["ml_ready"] is True

        # Demo step simulation
        step = client.post("/api/demo/step", headers=headers)
        assert step.status_code == 200
        assert step.json()["is_demo"] is True

        # Mission lifecycle
        farms = client.get("/api/farms", headers=headers).json()
        robots = client.get("/api/robots", headers=headers).json()
        m_start = client.post(
            "/api/missions/start",
            headers=headers,
            json={"robot_id": robots[0]["id"], "farm_id": farms[0]["id"], "mission_name": "Test Patrol"},
        )
        assert m_start.status_code == 201
        m_id = m_start.json()["id"]
        assert client.post(f"/api/missions/{m_id}/pause", headers=headers).json()["status"] == "paused"
        assert client.post(f"/api/missions/{m_id}/resume", headers=headers).json()["status"] == "running"
        assert client.post(f"/api/missions/{m_id}/complete", headers=headers).json()["status"] == "completed"

        # Notifications
        notifs = client.get("/api/notifications", headers=headers).json()
        assert len(notifs) >= 1
        assert client.patch("/api/notifications/read-all", headers=headers).status_code == 200

        # WebSocket /ws/robots/{robot_id}
        with client.websocket_connect(f"/ws/robots/ROBOT_01?token={token}") as ws:
            ws.send_text("ping")
            pong = ws.receive_json()
            assert pong["event"] == "pong"


def test_communication_timeout_expiration_iot_irrigation_and_mqtt_validation() -> None:
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from app.db.session import SessionLocal
    from app.models.robot import Robot, RobotCommand
    from app.mqtt.client import SmartFarmMQTTClient

    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={"name": "Timeout Tester", "email": "timeout@example.com", "password": "StrongPassword2026!"},
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        farm = client.post(
            "/api/farms",
            headers=headers,
            json={"name": "Timeout Farm", "total_plants": 4, "plant_type": "Pepper", "soil_type": "loamy"},
        ).json()
        rob = client.post(
            "/api/robots",
            headers=headers,
            json={"robot_code": "ESP32_TIMEOUT_01", "name": "Timeout Rover", "farm_id": farm["id"], "hardware_mode": "real"},
        ).json()
        robot_id = rob["id"]
        dev_tok = rob["device_token"]

        # Bring robot online via telemetry
        assert client.post(
            "/api/iot/telemetry",
            headers={"X-Device-Token": dev_tok},
            json={"robot_id": "ESP32_TIMEOUT_01", "plant_id": "PLANT_001", "soil_moisture": 26.0, "water_level": 75.0},
        ).status_code == 200

        # Record real hardware irrigation event via HTTP endpoint
        irr_res = client.post(
            "/api/iot/irrigation",
            headers={"X-Device-Token": dev_tok},
            json={
                "event_id": "REAL_IRR_001",
                "robot_id": "ESP32_TIMEOUT_01",
                "plant_id": "PLANT_001",
                "event": "IRRIGATION_COMPLETED",
                "duration_seconds": 18,
                "water_used_ml": 150.0,
                "water_measurement": "measured",
                "moisture_before": 26.0,
                "moisture_after": 54.0,
                "tank_level_before": 75.0,
            },
        )
        assert irr_res.status_code == 200

        # Switch to MANUAL and issue a command, then simulate expiration & heartbeat timeout
        assert client.post(f"/api/robots/{robot_id}/mode", headers=headers, json={"mode": "MANUAL", "confirmed": True}).status_code == 200
        cmd = client.post(
            f"/api/robots/{robot_id}/commands",
            headers=headers,
            json={"command": "FORWARD", "expires_in_seconds": 1},
        ).json()
        assert cmd["status"] == "pending"

        # Backdate last_seen and cmd.expires_at to simulate communication loss & expiration
        db = SessionLocal()
        try:
            r_obj = db.query(Robot).filter(Robot.id == robot_id).first()
            assert r_obj is not None
            r_obj.last_seen = datetime.now(timezone.utc) - timedelta(seconds=120)
            r_obj.pump_active = True
            c_obj = db.query(RobotCommand).filter(RobotCommand.command_id == cmd["command_id"]).first()
            assert c_obj is not None
            c_obj.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
            db.commit()
        finally:
            db.close()

        status_res = client.get(f"/api/robots/{robot_id}/status", headers=headers)
        assert status_res.status_code == 200
        sdata = status_res.json()
        assert sdata["robot"]["connection_status"] == "offline"
        assert sdata["robot"]["pump_active"] is False
        assert sdata["last_command"]["status"] == "expired"
        assert any(e["event_type"] == "communication_lost" for e in sdata["recent_events"])

        # MQTT client rejects malformed payloads cleanly without raising
        mqtt_bridge = SmartFarmMQTTClient()
        mqtt_bridge._on_message(None, None, SimpleNamespace(topic="smartfarm/robots/ESP32_TIMEOUT_01/telemetry", payload=b"{bad-json"))
        mqtt_bridge._on_message(None, None, SimpleNamespace(topic="smartfarm/robots/ESP32_TIMEOUT_01/telemetry", payload=b'{"soil_moisture": 9999}'))

        # Toggle optional sensor configuration
        sensors = client.get(f"/api/sensors?robot_id={robot_id}", headers=headers).json()
        ec_sensor = next(s for s in sensors if s["sensor_type"] == "soil_salinity")
        assert ec_sensor["is_available"] is False
        toggled = client.put(f"/api/sensors/{ec_sensor['id']}/config", headers=headers, json={"is_available": True}).json()
        assert toggled["is_available"] is True


def test_add_plant_and_batch_route_reordering() -> None:
    with TestClient(app) as client:
        # Register farmer A and create a 3-plant farm
        reg_a = client.post(
            "/api/auth/register",
            json={"name": "Farmer A", "email": "farmer_a_plants@example.com", "password": "StrongPassword2026!"},
        )
        assert reg_a.status_code == 201
        headers_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}

        farm = client.post(
            "/api/farms",
            headers=headers_a,
            json={"name": "Greenhouse Alpha", "total_plants": 3, "plant_type": "Strawberry", "soil_type": "coco_peat"},
        ).json()
        farm_id = farm["id"]

        # 1. Add plant with auto-generated plant_code (PLANT_004)
        p4_res = client.post(
            f"/api/farms/{farm_id}/plants",
            headers=headers_a,
            json={
                "name": "Strawberry Extra 1",
                "plant_type": "Strawberry",
                "row_number": 2,
                "column_number": 1,
                "moisture_threshold": 40.0,
                "target_moisture": 65.0,
                "notes": "Near south vent",
            },
        )
        assert p4_res.status_code == 201
        p4 = p4_res.json()
        assert p4["plant_code"] == "PLANT_004"
        assert p4["route_order"] == 4
        assert p4["moisture_threshold"] == 40.0

        # 2. Add plant with custom plant_code (PLANT_VIP) & verify duplicate rejection (409)
        p5_res = client.post(
            f"/api/farms/{farm_id}/plants",
            headers=headers_a,
            json={"plant_code": "PLANT_VIP", "name": "VIP Berry", "plant_type": "Strawberry"},
        )
        assert p5_res.status_code == 201
        assert p5_res.json()["plant_code"] == "PLANT_VIP"

        dup_res = client.post(
            f"/api/farms/{farm_id}/plants",
            headers=headers_a,
            json={"plant_code": "PLANT_VIP", "name": "Duplicate Berry", "plant_type": "Strawberry"},
        )
        assert dup_res.status_code == 409

        # Verify farm total_plants updated to 5
        farm_after = client.get(f"/api/farms/{farm_id}", headers=headers_a).json()
        assert farm_after["total_plants"] == 5

        # 3. Batch route reordering: move PLANT_VIP first, PLANT_004 second, then 3, 2, 1
        plants_before = client.get(f"/api/farms/{farm_id}/plants", headers=headers_a).json()
        by_code = {p["plant_code"]: p["id"] for p in plants_before}
        new_order_ids = [
            by_code["PLANT_VIP"],
            by_code["PLANT_004"],
            by_code["PLANT_003"],
            by_code["PLANT_002"],
            by_code["PLANT_001"],
        ]

        reorder_res = client.put(
            f"/api/farms/{farm_id}/route-order",
            headers=headers_a,
            json=new_order_ids,
        )
        assert reorder_res.status_code == 200
        assert reorder_res.json()["total_plants"] == 5

        plants_after = client.get(f"/api/farms/{farm_id}/plants", headers=headers_a).json()
        assert [p["plant_code"] for p in plants_after] == ["PLANT_VIP", "PLANT_004", "PLANT_003", "PLANT_002", "PLANT_001"]
        assert [p["route_order"] for p in plants_after] == [1, 2, 3, 4, 5]

        # 4. Tenant isolation: another farmer cannot add plant or reorder route
        reg_b = client.post(
            "/api/auth/register",
            json={"name": "Farmer B", "email": "farmer_b_plants@example.com", "password": "StrongPassword2026!"},
        )
        headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}
        assert client.post(
            f"/api/farms/{farm_id}/plants",
            headers=headers_b,
            json={"name": "Intruder", "plant_type": "Tomato"},
        ).status_code == 404
        assert client.put(
            f"/api/farms/{farm_id}/route-order",
            headers=headers_b,
            json=new_order_ids,
        ).status_code == 404


def test_route_sync_estop_obstacle_timeout_dedup_and_hysteresis(monkeypatch) -> None:
    import json
    from types import SimpleNamespace
    from app.db.session import SessionLocal
    from app.models.farm import Plant
    from app.models.irrigation import IrrigationEvent
    from app.models.sensor import SensorReading
    from app.mqtt.client import SmartFarmMQTTClient, mqtt_client

    published_msgs: list[tuple[str, dict]] = []

    def fake_publish(robot_code: str, payload: dict) -> bool:
        published_msgs.append((robot_code, payload))
        return True

    monkeypatch.setattr(mqtt_client, "publish_command", fake_publish)

    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={"name": "Safety Lead", "email": "safety_lead@example.com", "password": "StrongPassword2026!"},
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        farm = client.post(
            "/api/farms",
            headers=headers,
            json={
                "name": "Safety Plot",
                "total_plants": 4,
                "plant_type": "Tomato",
                "soil_type": "loamy",
                "settings": {"moisture_threshold": 35.0, "target_moisture": 60.0, "hysteresis_buffer": 4.0},
            },
        ).json()
        farm_id = farm["id"]

        rob = client.post(
            "/api/robots",
            headers=headers,
            json={"robot_code": "ESP32_SYNC_01", "name": "Sync Rover", "farm_id": farm_id, "hardware_mode": "real"},
        ).json()
        robot_id = rob["id"]
        dev_tok = rob["device_token"]

        # Bring robot online
        assert client.post(
            "/api/iot/telemetry",
            headers={"X-Device-Token": dev_tok},
            json={"robot_id": "ESP32_SYNC_01", "soil_moisture": 50.0, "water_level": 80.0},
        ).status_code == 200

        # 1. Custom route ordering + START_MISSION publishes ordered route[]
        plants = client.get(f"/api/farms/{farm_id}/plants", headers=headers).json()
        by_code = {p["plant_code"]: p["id"] for p in plants}
        custom_ids = [by_code["PLANT_003"], by_code["PLANT_001"], by_code["PLANT_004"], by_code["PLANT_002"]]
        assert client.put(f"/api/farms/{farm_id}/route-order", headers=headers, json=custom_ids).status_code == 200

        m_res = client.post(
            "/api/missions/start",
            headers=headers,
            json={"robot_id": robot_id, "farm_id": farm_id, "mission_name": "Custom Route"},
        )
        assert m_res.status_code == 201
        start_cmds = [p for (_, p) in published_msgs if p.get("command") == "START_MISSION"]
        assert len(start_cmds) == 1
        assert start_cmds[0]["route"] == ["PLANT_003", "PLANT_001", "PLANT_004", "PLANT_002"]

        # 2. Obstacle timeout over MQTT pauses mission & creates critical alert
        bridge = SmartFarmMQTTClient()
        obs_payload = json.dumps({"event": "OBSTACLE_TIMEOUT", "description": "Blocked for 15s"}).encode()
        bridge._on_message(None, None, SimpleNamespace(topic="smartfarm/robots/ESP32_SYNC_01/status", payload=obs_payload))

        st = client.get(f"/api/robots/{robot_id}/status", headers=headers).json()
        assert st["robot"]["operating_state"] == "paused"
        assert st["active_mission_status"] == "paused"
        assert any(e["event_type"] == "obstacle_timeout" for e in st["recent_events"])

        # 3. Emergency stop -> SET_MODE AUTO does NOT clear E-stop; explicit RESET_ESTOP required
        assert client.post(f"/api/robots/{robot_id}/emergency-stop", headers=headers).status_code == 200
        assert client.post(f"/api/robots/{robot_id}/mode", headers=headers, json={"mode": "AUTO", "confirmed": True}).status_code == 200
        assert client.get(f"/api/robots/{robot_id}/status", headers=headers).json()["robot"]["operating_state"] == "emergency_stopped"

        assert client.post(f"/api/robots/{robot_id}/reset-emergency-stop", headers=headers, json={"confirmed": False}).status_code == 400
        assert client.post(f"/api/robots/{robot_id}/reset-emergency-stop", headers=headers, json={"confirmed": True}).status_code == 200
        assert any(p.get("command") == "RESET_ESTOP" and p.get("confirmed") is True for (_, p) in published_msgs)
        assert client.get(f"/api/robots/{robot_id}/status", headers=headers).json()["robot"]["operating_state"] == "idle"

        # 4. Offline replay deduplication (telemetry + irrigation)
        tel_msg = json.dumps({"message_id": "OFFLINE_MSG_1", "plant_id": "PLANT_003", "soil_moisture": 29.0, "water_level": 75.0}).encode()
        bridge._on_message(None, None, SimpleNamespace(topic="smartfarm/robots/ESP32_SYNC_01/telemetry", payload=tel_msg))
        bridge._on_message(None, None, SimpleNamespace(topic="smartfarm/robots/ESP32_SYNC_01/telemetry", payload=tel_msg))

        irr_msg = json.dumps({
            "event_id": "OFFLINE_IRR_1",
            "plant_id": "PLANT_003",
            "event": "IRRIGATION_COMPLETED",
            "duration_seconds": 15,
            "water_used_ml": 125.0,
            "water_measurement": "estimated",
        }).encode()
        bridge._on_message(None, None, SimpleNamespace(topic="smartfarm/robots/ESP32_SYNC_01/irrigation", payload=irr_msg))
        bridge._on_message(None, None, SimpleNamespace(topic="smartfarm/robots/ESP32_SYNC_01/irrigation", payload=irr_msg))

        db = SessionLocal()
        try:
            assert db.query(SensorReading).filter(SensorReading.message_id == "OFFLINE_MSG_1:soil_moisture").count() == 1
            assert db.query(IrrigationEvent).filter(IrrigationEvent.event_uid == "OFFLINE_IRR_1").count() == 1
            p3 = db.query(Plant).filter(Plant.id == by_code["PLANT_003"]).first()
            assert p3 is not None and p3.current_status == "irrigated"
        finally:
            db.close()

        # 5. Irrigation hysteresis: threshold=35%, buffer=4% -> effective=31% when plant is 'irrigated'
        # At 33.0%, PLANT_003 ('irrigated') must NOT trigger; PLANT_001 ('not_inspected') MUST trigger
        eval_hyst_skip = client.post(
            "/api/irrigation/evaluate",
            headers=headers,
            json={"plant_id": by_code["PLANT_003"], "robot_id": robot_id, "soil_moisture": 33.0, "water_tank_level": 75.0},
        ).json()
        assert eval_hyst_skip["should_irrigate"] is False

        eval_hyst_trig = client.post(
            "/api/irrigation/evaluate",
            headers=headers,
            json={"plant_id": by_code["PLANT_001"], "robot_id": robot_id, "soil_moisture": 33.0, "water_tank_level": 75.0},
        ).json()
        assert eval_hyst_trig["should_irrigate"] is True

        # 6. Settings update syncs SYNC_SETTINGS to real ESP32
        assert client.put(
            f"/api/settings?farm_id={farm_id}",
            headers=headers,
            json={"moisture_threshold": 36.0, "target_moisture": 64.0, "hysteresis_buffer": 5.0, "max_pump_runtime": 25},
        ).status_code == 200
        sync_cmds = [p for (_, p) in published_msgs if p.get("command") == "SYNC_SETTINGS"]
        assert len(sync_cmds) == 1
        assert sync_cmds[0]["moisture_threshold"] == 36.0
        assert sync_cmds[0]["hysteresis_buffer"] == 5.0

