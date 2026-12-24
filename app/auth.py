import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import AuthToken, User


CITY_COORDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}


def city_default_coords(city: str) -> tuple[float, float]:
    return CITY_COORDS.get(city.strip().lower(), CITY_COORDS["bengaluru"])


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_hex, dk_hex = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
    except ValueError:
        return False
    actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=len(expected))
    return hmac.compare_digest(actual, expected)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_token(db: Session, user: User, label: str = "session") -> str:
    raw = f"twg_{secrets.token_urlsafe(32)}"
    expires = datetime.now(timezone.utc) + timedelta(days=settings.token_ttl_days)
    db.add(AuthToken(user_id=user.id, token_hash=hash_token(raw), label=label, expires_at=expires))
    db.commit()
    return raw


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_user_by_bearer_token(db: Session, raw_token: str | None) -> User | None:
    if not raw_token:
        return None
    token_hash = hash_token(raw_token.strip())
    stmt = select(AuthToken).where(AuthToken.token_hash == token_hash)
    record = db.scalar(stmt)
    if not record:
        return None
    if _as_utc(record.expires_at) < datetime.now(timezone.utc):
        return None
    return db.get(User, record.user_id)


def extract_bearer(authorization_header: str | None) -> str | None:
    if not authorization_header:
        return None
    parts = authorization_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip()


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    raw_token = extract_bearer(request.headers.get("Authorization"))
    user = get_user_by_bearer_token(db, raw_token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
