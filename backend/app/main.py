"""FastAPI entry point for SmartFarm Autonomous Smart Irrigation Platform."""

import asyncio
from contextlib import asynccontextmanager
import logging
from typing import AsyncGenerator

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.base import Base
from app.db.session import SessionLocal, engine
import app.models  # noqa: F401
from app.models.robot import Robot
from app.mqtt.client import mqtt_client
from app.services.seed_service import ensure_demo_environment
from app.websocket.manager import ws_manager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            ensure_demo_environment(db)
        finally:
            db.close()
    except Exception as exc:
        logger.warning("Startup DB initialization warning: %s", exc)

    mqtt_client.set_event_loop(asyncio.get_running_loop())
    mqtt_client.start()
    logger.info("SmartFarm API started (DEMO_MODE=%s, MQTT_ENABLED=%s)", settings.DEMO_MODE, settings.MQTT_ENABLED)
    yield
    mqtt_client.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="SmartFarm API",
        description="Autonomous Smart Irrigation Robot & Intelligent Agriculture Management Platform",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix=settings.API_PREFIX)

    @app.get("/health", tags=["Health"])
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "app": settings.APP_NAME,
            "demo_mode": settings.DEMO_MODE,
            "mqtt_enabled": settings.MQTT_ENABLED,
            "mqtt_connected": mqtt_client.connected,
        }

    @app.websocket("/ws/robots/{robot_id}")
    async def websocket_robot(
        websocket: WebSocket,
        robot_id: str,
        token: str = Query(...),
    ) -> None:
        payload = decode_access_token(token)
        if not payload or not payload.get("sub"):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        user_id = int(payload["sub"])
        db = SessionLocal()
        try:
            robot = db.query(Robot).filter(
                Robot.user_id == user_id,
                (Robot.robot_code == robot_id) | (Robot.id == (int(robot_id) if robot_id.isdigit() else -1)),
            ).first()
            if not robot:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return
        finally:
            db.close()

        await ws_manager.connect_robot(robot_id, websocket)
        try:
            while True:
                msg = await websocket.receive_text()
                if msg == "ping":
                    await websocket.send_json({"event": "pong", "data": {}})
        except WebSocketDisconnect:
            await ws_manager.disconnect_robot(robot_id, websocket)

    @app.websocket("/ws/live")
    async def websocket_live(
        websocket: WebSocket,
        token: str = Query(...),
    ) -> None:
        payload = decode_access_token(token)
        if not payload or not payload.get("sub"):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        user_id = int(payload["sub"])
        await ws_manager.connect_user(user_id, websocket)
        try:
            while True:
                msg = await websocket.receive_text()
                if msg == "ping":
                    await websocket.send_json({"event": "pong", "data": {}})
        except WebSocketDisconnect:
            await ws_manager.disconnect_user(user_id, websocket)

    return app


app = create_app()
