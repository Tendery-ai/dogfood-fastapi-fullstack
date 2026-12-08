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
ACCESS_TOKEN_TYPE = "access"
RESET_TOKEN_TYPE = "password_reset"
RESET_TOKEN_AUDIENCE = "password-reset"
_RESET_KEY_CONTEXT = b"password-reset-v1"


def derive_reset_key() -> str:
    """Signing key for password reset tokens, distinct from the login key."""
    return hmac.new(
        settings.SECRET_KEY.encode(), _RESET_KEY_CONTEXT, hashlib.sha256
    ).hexdigest()


def password_fingerprint(hashed_password: str) -> str:
    """
    Non-reversible fingerprint of the stored password hash. Embedded in reset
    tokens so they stop working once the password changes.
    """
    return hmac.new(
        derive_reset_key().encode(), hashed_password.encode(), hashlib.sha256
    ).hexdigest()[:32]


def create_access_token(subject: str | Any, expires_delta: timedelta) -> str:
    expire = datetime.now(UTC) + expires_delta
    to_encode = {
        "exp": expire,
        "sub": str(subject),
        "type": ACCESS_TOKEN_TYPE,
    }
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def verify_password(
    plain_password: str, hashed_password: str
) -> tuple[bool, str | None]:
    return password_hash.verify_and_update(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return password_hash.hash(password)
