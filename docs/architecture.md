# SmartFarm System Architecture

SmartFarm connects an ESP32-based autonomous irrigation rover to a FastAPI backend coordinator, PostgreSQL database, Mosquitto MQTT broker, WebSocket real-time hub, and a responsive bilingual (English/Arabic RTL) React dashboard.

```
React + TypeScript Dashboard (Vite / Tailwind / TanStack Query / Recharts)
        │  REST (HTTPS/JSON) + WebSocket (/ws/robots/{robot_id}, /ws/live)
        ▼
FastAPI Backend Coordinator (Python 3.12 / SQLAlchemy / Alembic)
        ├── PostgreSQL Database (12 normalized tables)
        ├── Mosquitto MQTT Broker (smartfarm/robots/{robot_id}/...)
        ├── Rule-Based Irrigation & Safety Engine (Hysteresis + Tank Interlocks)
        ├── Reports & Export Engine (PDF / Excel .xlsx / CSV)
        └── Future AI/ML Interface (IrrigationPredictorInterface)
                │
                ▼
         ESP32 Microcontroller (Arduino C++ / PlatformIO)
         ├── Confirmed: Soil Moisture, Water Level, 2x Ultrasonic, LDR, Pump, DC Motors, 2x Servos
         └── Optional (unconfirmed): Soil EC/Salinity, DS18B20 Soil Temp, Flow Sensor
```

## Key Design Principles
1. **Strict Demo vs. Real Hardware Separation**: Demo records are flagged `is_demo=true` and `hardware_mode="demo"`. Real ESP32 telemetry requires `X-Device-Token` or authenticated MQTT and never mixes with simulated numbers.
2. **Truthful Sensor Reporting**: Uninstalled/unconfirmed sensors (`soil_salinity`, `soil_temperature`, `battery`) display `"Not Connected"` instead of fabricated values.
3. **Safety First**: Emergency stop overrides all commands; manual commands expire (`expires_in_seconds`); pump cannot start on an empty tank; ESP32 retains local safety cutoffs offline.
