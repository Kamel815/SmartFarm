# SmartFarm MQTT Protocol

Broker: Eclipse Mosquitto (`1883` MQTT, `9001` WebSockets). Topic prefix configurable via `MQTT_TOPIC_PREFIX` (default `smartfarm`).

## Topics
| Direction | Topic | Description |
|---|---|---|
| ESP32 → Backend | `smartfarm/robots/{robot_id}/telemetry` | Periodic sensor & state telemetry |
| ESP32 → Backend | `smartfarm/robots/{robot_id}/sensors` | Individual sensor batch updates |
| ESP32 → Backend | `smartfarm/robots/{robot_id}/status` | Heartbeat & online status |
| ESP32 → Backend | `smartfarm/robots/{robot_id}/irrigation` | Irrigation start/complete/fail events |
| ESP32 → Backend | `smartfarm/robots/{robot_id}/commands/ack` | Command execution acknowledgment |
| Backend → ESP32 | `smartfarm/robots/{robot_id}/commands` | Mode/movement/pump/E-stop commands |

## Telemetry Payload Example
```json
{
  "message_id": "ROBOT_01_1042",
  "robot_id": "ROBOT_01",
  "plant_id": "PLANT_001",
  "soil_moisture": 32.5,
  "water_level": 85,
  "left_distance": 25,
  "right_distance": 40,
  "light_intensity": 420,
  "pump_status": false,
  "robot_mode": "AUTO",
  "timestamp": "2026-12-04T14:00:00Z"
}
```
Note: Omit `soil_temperature` and `soil_salinity` unless those optional probes are physically connected.

## Command Payload Example
```json
{
  "command_id": "CMD_A1B2C3D4",
  "robot_id": "ROBOT_01",
  "command": "FORWARD",
  "mode": "MANUAL",
  "issued_at": "2026-12-04T14:00:00Z",
  "expires_in_seconds": 3
}
```
