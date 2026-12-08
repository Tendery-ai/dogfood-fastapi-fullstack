from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from pwdlib.hashers.bcrypt import BcryptHasher
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.core.security import (
    create_access_token,
    get_password_hash,
    password_fingerprint,
    verify_password,
)
from app.crud import create_user
from app.models import User, UserCreate
from app.utils import generate_password_reset_token
from tests.utils.user import user_authentication_headers
from tests.utils.utils import random_email, random_lower_string


def test_get_access_token(client: TestClient) -> None:
    login_data = {
        "username": settings.FIRST_SUPERUSER,
        "password": settings.FIRST_SUPERUSER_PASSWORD,
    }
    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=login_data)
    tokens = r.json()
    assert r.status_code == 200
    assert "access_token" in tokens
    assert tokens["access_token"]


def test_get_access_token_incorrect_password(client: TestClient) -> None:
    login_data = {
        "username": settings.FIRST_SUPERUSER,
        "password": "incorrect",
    }
    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=login_data)
    assert r.status_code == 400


def test_use_access_token(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    r = client.post(
        f"{settings.API_V1_STR}/login/test-token",
        headers=superuser_token_headers,
    )
    result = r.json()
    assert r.status_code == 200
    assert "email" in result


def test_recovery_password(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    with (
        patch("app.core.config.settings.SMTP_HOST", "smtp.example.com"),
        patch("app.core.config.settings.SMTP_USER", "admin@example.com"),
    ):
        email = "test@example.com"
        r = client.post(
            f"{settings.API_V1_STR}/password-recovery/{email}",
            headers=normal_user_token_headers,
        )
        assert r.status_code == 200
        assert r.json() == {
            "message": "If that email is registered, we sent a password recovery link"
        }


def test_recovery_password_user_not_exits(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    email = "jVgQr@example.com"
    r = client.post(
        f"{settings.API_V1_STR}/password-recovery/{email}",
        headers=normal_user_token_headers,
    )
    # Should return 200 with generic message to prevent email enumeration attacks
    assert r.status_code == 200
    assert r.json() == {
        "message": "If that email is registered, we sent a password recovery link"
    }


def test_reset_password(client: TestClient, db: Session) -> None:
    email = random_email()
    password = random_lower_string()
    new_password = random_lower_string()

    user_create = UserCreate(
        email=email,
        full_name="Test User",
        password=password,
        is_active=True,
        is_superuser=False,
    )
    user = create_user(session=db, user_create=user_create)
    token = generate_password_reset_token(
        email=email, hashed_password=user.hashed_password
    )
    headers = user_authentication_headers(client=client, email=email, password=password)
    data = {"new_password": new_password, "token": token}

    r = client.post(
        f"{settings.API_V1_STR}/reset-password/",
        headers=headers,
        json=data,
    )

    assert r.status_code == 200
    assert r.json() == {"message": "Password updated successfully"}

    db.refresh(user)
    verified, _ = verify_password(new_password, user.hashed_password)
    assert verified


def test_reset_password_invalid_token(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"new_password": "changethis", "token": "invalid"}
    r = client.post(
        f"{settings.API_V1_STR}/reset-password/",
        headers=superuser_token_headers,
        json=data,
    )
    response = r.json()

    assert "detail" in response
    assert r.status_code == 400
    assert response["detail"] == "Invalid token"


def test_login_with_bcrypt_password_upgrades_to_argon2(
    client: TestClient, db: Session
) -> None:
    """Test that logging in with a bcrypt password hash upgrades it to argon2."""
    email = random_email()
    password = random_lower_string()

    # Create a bcrypt hash directly (simulating legacy password)
    bcrypt_hasher = BcryptHasher()
    bcrypt_hash = bcrypt_hasher.hash(password)
    assert bcrypt_hash.startswith("$2")  # bcrypt hashes start with $2

    user = User(email=email, hashed_password=bcrypt_hash, is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)

    assert user.hashed_password.startswith("$2")

    login_data = {"username": email, "password": password}
    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=login_data)
    assert r.status_code == 200
    tokens = r.json()
    assert "access_token" in tokens

    db.refresh(user)

    # Verify the hash was upgraded to argon2
    assert user.hashed_password.startswith("$argon2")

    verified, updated_hash = verify_password(password, user.hashed_password)
    assert verified
    # Should not need another update since it's already argon2
    assert updated_hash is None


def test_login_with_argon2_password_keeps_hash(client: TestClient, db: Session) -> None:
    """Test that logging in with an argon2 password hash does not update it."""
    email = random_email()
    password = random_lower_string()

    # Create an argon2 hash (current default)
    argon2_hash = get_password_hash(password)
    assert argon2_hash.startswith("$argon2")

    # Create user with argon2 hash
    user = User(email=email, hashed_password=argon2_hash, is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)

    original_hash = user.hashed_password

    login_data = {"username": email, "password": password}
    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=login_data)
    assert r.status_code == 200
    tokens = r.json()
    assert "access_token" in tokens

    db.refresh(user)

    assert user.hashed_password == original_hash
    assert user.hashed_password.startswith("$argon2")


def _create_user(db: Session) -> tuple[User, str]:
    password = random_lower_string()
    user = create_user(
        session=db,
        user_create=UserCreate(email=random_email(), password=password),
    )
    return user, password


def _reset(client: TestClient, token: str, new_password: str) -> int:
    r = client.post(
        f"{settings.API_V1_STR}/reset-password/",
        json={"new_password": new_password, "token": token},
    )
    return r.status_code


def _forge_reset_token(user: User, **overrides: object) -> str:
    """Reset token signed with the derived key; claims can be overridden."""
    now = datetime.now(UTC)
    claims: dict[str, object] = {
        "exp": now + timedelta(hours=1),
        "nbf": now - timedelta(seconds=5),
        "sub": user.email,
        "typ": security.RESET_TOKEN_TYPE,
        "aud": security.RESET_TOKEN_AUDIENCE,
        "pwd": password_fingerprint(user.hashed_password),
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, security.derive_reset_key(), algorithm="HS256")


def test_reset_token_sanity_forged_valid(client: TestClient, db: Session) -> None:
    # The forging helper must produce a token the endpoint accepts, so the
    # rejection tests below fail only because of the overridden claim.
    user, _ = _create_user(db)
    assert _reset(client, _forge_reset_token(user), random_lower_string()) == 200


def test_reset_token_single_use(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )
    first = random_lower_string()
    assert _reset(client, token, first) == 200
    assert _reset(client, token, random_lower_string()) == 400

    db.refresh(user)
    assert verify_password(first, user.hashed_password)[0]


def test_reset_token_invalid_after_password_change(
    client: TestClient, db: Session
) -> None:
    user, password = _create_user(db)
    token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )
    headers = user_authentication_headers(
        client=client, email=user.email, password=password
    )
    new_password = random_lower_string()
    r = client.patch(
        f"{settings.API_V1_STR}/users/me/password",
        headers=headers,
        json={"current_password": password, "new_password": new_password},
    )
    assert r.status_code == 200

    assert _reset(client, token, random_lower_string()) == 400
    db.refresh(user)
    assert verify_password(new_password, user.hashed_password)[0]


def test_reset_token_rejected_as_access_token(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )
    r = client.get(
        f"{settings.API_V1_STR}/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 403


def test_access_token_rejected_as_reset_token(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    token = create_access_token(user.email, expires_delta=timedelta(minutes=5))
    assert _reset(client, token, random_lower_string()) == 400


def test_access_token_requires_type_claim(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    # Signed with the login key, so only the type check can reject these.
    exp = datetime.now(UTC) + timedelta(minutes=5)
    for extra in ({}, {"type": security.RESET_TOKEN_TYPE}):
        token = jwt.encode(
            {"exp": exp, "sub": str(user.id), **extra},
            settings.SECRET_KEY,
            algorithm="HS256",
        )
        r = client.get(
            f"{settings.API_V1_STR}/users/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 403

    ok = create_access_token(user.id, expires_delta=timedelta(minutes=5))
    r = client.get(
        f"{settings.API_V1_STR}/users/me", headers={"Authorization": f"Bearer {ok}"}
    )
    assert r.status_code == 200


def test_reset_token_claims_enforced(client: TestClient, db: Session) -> None:
    # Signed with the correct derived key and a valid fingerprint; only the
    # claim under test is wrong.
    user, _ = _create_user(db)
    bad_tokens = [
        _forge_reset_token(user, aud="other"),
        _forge_reset_token(user, aud=None),
        _forge_reset_token(user, typ="access"),
        _forge_reset_token(user, typ=None),
        _forge_reset_token(user, pwd=None),
        _forge_reset_token(user, pwd="0" * 32),
        _forge_reset_token(user, exp=datetime.now(UTC) - timedelta(seconds=1)),
    ]
    for token in bad_tokens:
        assert _reset(client, token, random_lower_string()) == 400


def test_reset_token_signed_with_login_key_rejected(
    client: TestClient, db: Session
) -> None:
    user, _ = _create_user(db)
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "exp": now + timedelta(hours=1),
            "sub": user.email,
            "typ": security.RESET_TOKEN_TYPE,
            "aud": security.RESET_TOKEN_AUDIENCE,
            "pwd": password_fingerprint(user.hashed_password),
        },
        settings.SECRET_KEY,
        algorithm="HS256",
    )
    assert _reset(client, token, random_lower_string()) == 400


def test_reset_token_has_no_password_hash(db: Session) -> None:
    user, _ = _create_user(db)
    token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )
    claims = jwt.decode(token, options={"verify_signature": False}, audience=None)
    assert user.hashed_password not in str(claims)


def test_reset_token_default_lifetime_is_short() -> None:
    assert settings.EMAIL_RESET_TOKEN_EXPIRE_HOURS <= 1
