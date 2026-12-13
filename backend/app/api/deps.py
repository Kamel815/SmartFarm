"""FastAPI authentication and device authorization dependencies."""

from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token, verify_device_token
from app.db.session import get_db
from app.models.robot import Robot
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")

    payload = decode_access_token(credentials.credentials)
    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.")

    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject.")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    return user


def get_authenticated_robot(
    x_device_token: Optional[str] = Header(default=None, alias="X-Device-Token"),
    x_robot_id: Optional[str] = Header(default=None, alias="X-Robot-Id"),
    db: Session = Depends(get_db),
) -> Robot:
    """Authenticate an ESP32 device via X-Device-Token (and optional X-Robot-Id)."""
    if not x_device_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing X-Device-Token header.")

    query = db.query(Robot)
    if x_robot_id:
        robot = query.filter(Robot.robot_code == x_robot_id).first()
        if robot and verify_device_token(x_device_token, robot.device_token_hash):
            return robot
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid ESP32 device credentials.")

    for robot in query.all():
        if verify_device_token(x_device_token, robot.device_token_hash):
            return robot
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid ESP32 device token.")
