# SmartFarm REST & WebSocket API Documentation

Interactive Swagger/OpenAPI docs are available at `http://localhost:8000/docs` when the backend is running.

## Authentication
- `POST /api/auth/register` — Register a farmer account (`name`, `email`, `password`, `preferred_language`).
- `POST /api/auth/login` — Obtain JWT Bearer token.
- `GET /api/auth/me` — Current authenticated user profile.

## Farms & Plants
- `POST /api/farms` — Farm Setup Wizard endpoint; creates Farm, `FarmSettings`, and `PLANT_001`..`PLANT_N`.
- `GET /api/farms`, `GET /api/farms/{farm_id}`, `PUT /api/farms/{farm_id}`, `DELETE /api/farms/{farm_id}`
- `POST /api/farms/{farm_id}/plants`, `GET /api/farms/{farm_id}/plants`
- `GET /api/plants/{plant_id}`, `PUT /api/plants/{plant_id}`, `GET /api/plants/{plant_id}/history`

## Sensors & IoT Ingestion
- `GET /api/sensors`, `GET /api/sensors/status`, `GET /api/sensors/readings`, `GET /api/plants/{plant_id}/readings`
- `PUT /api/sensors/{sensor_id}/config` — Enable/disable optional hardware sensors.
- `POST /api/iot/telemetry` — HTTP telemetry ingestion fallback (requires `X-Device-Token`).
- `POST /api/iot/irrigation` — HTTP irrigation event ingestion (requires `X-Device-Token`).
- `POST /api/iot/commands/{command_id}/ack` — ESP32 command execution acknowledgment.

## Robot Control & Missions
- `GET /api/robots`, `POST /api/robots`, `GET /api/robots/{robot_id}/status`
- `POST /api/robots/{robot_id}/mode` — Switch `AUTO` / `MANUAL` (`confirmed: true` required for `MANUAL`).
- `POST /api/robots/{robot_id}/commands` — Issue directional/pump commands (`FORWARD`, `BACKWARD`, `LEFT`, `RIGHT`, `STOP`, `START_PUMP`, `STOP_PUMP`).
- `POST /api/robots/{robot_id}/emergency-stop` — Immediate priority stop.
- `POST /api/missions/start`, `/pause`, `/resume`, `/complete`, `GET /api/missions/history`

## Irrigation, Reports & Notifications
- `GET /api/irrigation/history`, `GET /api/irrigation/summary`, `GET /api/irrigation/{event_id}`, `POST /api/irrigation/evaluate`
- `GET /api/reports/daily`, `/weekly`, `/monthly`, `/plants/{plant_id}`
- `GET /api/reports/export/pdf`, `/excel`, `/csv`
- `GET /api/settings`, `PUT /api/settings`
- `GET /api/notifications`, `PATCH /api/notifications/{id}/read`, `PATCH /api/notifications/read-all`

## WebSocket
- `WS /ws/robots/{robot_id}?token=<jwt>` — Real-time telemetry, irrigation events, command acks, and emergency stops.
- `WS /ws/live?token=<jwt>` — User-wide live dashboard event stream.
