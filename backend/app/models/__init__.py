"""Export all ORM models for SQLAlchemy and Alembic discovery."""

from app.models.farm import Farm, FarmSettings, Plant
from app.models.irrigation import IrrigationEvent
from app.models.notification import Notification
from app.models.robot import Mission, Robot, RobotCommand, RobotEvent
from app.models.sensor import Sensor, SensorReading
from app.models.user import User

__all__ = [
    "User",
    "Farm",
    "Plant",
    "FarmSettings",
    "Robot",
    "Mission",
    "RobotCommand",
    "RobotEvent",
    "Sensor",
    "SensorReading",
    "IrrigationEvent",
    "Notification",
]
