# SmartFarm — Autonomous Smart Irrigation Robot & Intelligent Agriculture Platform

SmartFarm is a full-stack IoT agriculture platform connecting an ESP32 autonomous irrigation rover to a FastAPI backend, PostgreSQL database, MQTT broker, WebSocket real-time dashboard, PDF/Excel/CSV reporting engine, and bilingual (English LTR / Arabic RTL) React SaaS UI.

## Quick Start (Local Development)

### 1. Backend (FastAPI + Alembic)
```powershell
cd smartfarm\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- API Docs: `http://localhost:8000/docs`
- Demo Login: `farmer@smartfarm.demo` / `SmartFarm2026!`

### 2. Frontend (React + TypeScript + Vite)
```powershell
cd smartfarm\frontend
npm install
npm run dev
```
- Dashboard URL: `http://localhost:5173`

### 3. Docker Compose (PostgreSQL + Mosquitto + Backend + Frontend)
```bash
cd smartfarm
docker compose up --build
```

## Documentation
- [System Architecture](docs/architecture.md)
- [API Documentation](docs/api-documentation.md)
- [MQTT Protocol](docs/mqtt-protocol.md)
- [Database Schema](docs/database-schema.md)
- [Hardware Integration](docs/hardware-integration.md)
- [ESP32 Firmware](esp32/README.md)
