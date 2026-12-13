# SmartFarm Database Schema

Managed with SQLAlchemy 2.x and Alembic (`backend/migrations/versions/001_initial_schema.py`).

## Normalized Tables
1. `users`: Farmer/admin accounts, PBKDF2 password hashes, language preference.
2. `farms`: Farm metadata, total plants, plant type, soil type, demo flag.
3. `plants`: Individual plant records (`PLANT_001`..`PLANT_N`), row/column, `route_order`, optional coordinates, threshold overrides, status.
4. `farm_settings`: Configurable moisture trigger, target moisture, hysteresis buffer, max pump runtime, tank thresholds, calibrated flow rate, flow sensor flag.
5. `robots`: Rover registry, `hardware_mode` (`demo` | `real`), `operation_mode` (`AUTO` | `MANUAL`), `connection_status`, `pin_config`, hashed device token.
6. `sensors`: 7 hardware sensor definitions per robot, `is_optional`, `is_available`, `connection_status`, last reading.
7. `sensor_readings`: Time-series readings indexed by `plant_id`, `robot_id`, `sensor_type`, `recorded_at`, and unique `message_id` for deduplication.
8. `irrigation_events`: Irrigation start/end, duration, `water_amount_ml`, `water_amount_type` (`measured` | `estimated` | `unavailable`), before/after moisture, status, failure reason.
9. `missions`: Autonomous patrol runs with progress counters and route plant IDs.
10. `robot_commands`: Full command audit log with `expires_at`, execution status, and errors.
11. `robot_events`: Operational timeline events (`robot_started`, `plant_inspected`, `water_tank_low`, `obstacle_detected`, `emergency_stop`, etc.).
12. `notifications`: Categorized user alerts (`agricultural`, `hardware`, `system`) with read/unread state.

## PostgreSQL Backup & Recovery Guidance
- **Daily Logical Backup (`pg_dump`)**:
  ```bash
  pg_dump -U smartfarm -h localhost -F c -b -v -f "smartfarm_backup_$(date +%F).dump" smartfarm_db
  ```
- **Docker Compose Backup**:
  ```bash
  docker exec smartfarm-postgres pg_dump -U smartfarm -F c smartfarm_db > smartfarm_backup.dump
  ```
- **Restore & Verify (`pg_restore`)**:
  ```bash
  pg_restore -U smartfarm -h localhost -d smartfarm_db --clean --if-exists smartfarm_backup.dump
  ```
- **Retention**: Schedule daily automated backups with a 14–30 day rolling retention window and verify restores periodically on a staging database before applying schema migrations (`alembic upgrade head`).
