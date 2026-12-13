"""Security utilities: PBKDF2 password hashing, JWT tokens, and IoT device token verification."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Any, Optional

import jwt
from jwt.exceptions import InvalidTokenError

from app.core.config import get_settings

PBKDF2_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with random salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash."""
    try:
        scheme, iter_str, salt, expected_hex = password_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def create_access_token(subject: str | int, role: str = "farmer", expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT access token."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: dict[str, Any] = {
        "sub": str(subject),
        "role": role,
        "type": "access",
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> Optional[dict[str, Any]]:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if payload.get("type") != "access":
            return None
        return payload
    except InvalidTokenError:
        return None


def generate_device_token() -> tuple[str, str, str]:
    """Return (raw_token, sha256_hash, hint) for ESP32 device authentication."""
    raw = f"sf_dev_{secrets.token_urlsafe(24)}"
    return raw, hash_device_token(raw), f"{raw[:7]}...{raw[-4:]}"


def hash_device_token(raw_token: str) -> str:
    """Hash a device token with SHA-256."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def verify_device_token(raw_token: str, stored_hash: str) -> bool:
    """Constant-time comparison of an ESP32 device token."""
    return hmac.compare_digest(hash_device_token(raw_token), stored_hash)
