"""Aggregate API router mounted under /api."""

from fastapi import APIRouter

from app.api.routes import (
    auth,
    farms,
    irrigation,
    missions,
    reports,
    robots,
    sensors,
    settings_notifications,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(farms.router)
api_router.include_router(sensors.router)
api_router.include_router(robots.router)
api_router.include_router(missions.router)
api_router.include_router(irrigation.router)
api_router.include_router(reports.router)
api_router.include_router(settings_notifications.router)
