"""Хешування паролів (Argon2) і токени доступу (JWT, HS256)."""

from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from app.config import ACCESS_TOKEN_EXPIRE_MINUTES, SECRET_KEY

ALGORITHM = "HS256"
password_hasher = PasswordHash.recommended()
# потрібен, щоб вхід з неіснуючим email тривав стільки ж, скільки з існуючим
DUMMY_HASH = password_hasher.hash("dummy-password")


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)


def create_access_token(user_id: int, lifetime: timedelta | None = None) -> str:
    lifetime = lifetime or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": str(user_id), "exp": datetime.now(timezone.utc) + lifetime}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def read_user_id(token: str) -> int | None:
    """id користувача з токена або None, якщо токен недійсний чи прострочений."""
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        return int(payload["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return None
