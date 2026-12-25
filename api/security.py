"""Password hashing and login tokens."""

import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

TOKEN_LIFETIME = timedelta(hours=24)

SECRET = os.environ.get("JWT_SECRET", "")
if not SECRET:
    SECRET = secrets.token_hex(32)
    logging.getLogger(__name__).warning(
        "JWT_SECRET is not set, so everyone is logged out whenever the API restarts"
    )

hasher = PasswordHasher()  # Argon2id with the library's recommended settings
UNKNOWN_USER_HASH = hasher.hash(secrets.token_hex(16))


def hash_password(password: str) -> str:
    return hasher.hash(password)  # adds a random salt, stored inside the result


def password_matches(password_hash: str | None, password: str) -> bool:
    """Pass None for an unknown user: it takes as long as a wrong password."""
    try:
        return hasher.verify(password_hash or UNKNOWN_USER_HASH, password)
    except (VerificationError, InvalidHashError):
        return False


def create_token(user_id: int) -> str:
    """A signed note saying who the user is. It can be read but not changed."""
    claims = {"sub": str(user_id), "exp": datetime.now(timezone.utc) + TOKEN_LIFETIME}
    return jwt.encode(claims, SECRET, algorithm="HS256")


def read_token(token: str) -> int | None:
    """Return the user ID, or None if the token is forged, broken or expired."""
    try:
        claims = jwt.decode(
            token, SECRET, algorithms=["HS256"], options={"require": ["sub", "exp"]}
        )
        return int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return None
