import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import settings

password_hash = PasswordHash(
    (
        Argon2Hasher(),
        BcryptHasher(),
    )
)


ALGORITHM = "HS256"


def derive_key(purpose: str) -> bytes:
    """Derive a purpose-specific signing key so tokens of one kind never verify as another."""
    return hmac.new(
        settings.SECRET_KEY.encode(), f"token-key:{purpose}".encode(), hashlib.sha256
    ).digest()


def create_access_token(subject: str | Any, expires_delta: timedelta) -> str:
    expire = datetime.now(UTC) + expires_delta
    to_encode = {"exp": expire, "sub": str(subject)}
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def verify_password(
    plain_password: str, hashed_password: str
) -> tuple[bool, str | None]:
    return password_hash.verify_and_update(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return password_hash.hash(password)


def password_fingerprint(hashed_password: str) -> str:
    """Keyed digest of the stored password hash, used to bind reset tokens to it.

    It changes whenever the password hash changes, so a reset token stops
    working once the password was reset or changed.
    """
    return hmac.new(
        derive_key("password-fingerprint"),
        hashed_password.encode(),
        hashlib.sha256,
    ).hexdigest()
