import base64
import json
from datetime import timedelta

import jwt
import pytest

from database import JWT_ALGORITHM, JWT_SECRET
from security import (
    AppError,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


def test_bcrypt_unique_salts_and_verification():
    h1 = hash_password("Secret123!")
    h2 = hash_password("Secret123!")
    assert h1 != h2
    assert verify_password("Secret123!", h1) is True
    assert verify_password("WrongPass!", h1) is False


def test_refresh_token_sha256_hashing():
    raw = generate_refresh_token()
    hashed = hash_refresh_token(raw)
    assert len(raw) >= 40
    assert len(hashed) == 64
    assert hashed == hash_refresh_token(raw)
    assert hashed != raw


def test_create_and_decode_valid_access_token():
    token = create_access_token(user_id=42, username="arseny", roles=["user"])
    payload = decode_access_token(token)
    assert payload["sub"] == "42"
    assert payload["username"] == "arseny"
    assert payload["roles"] == ["user"]
    assert payload["type"] == "access"


def test_expired_access_token_returns_token_expired():
    token = create_access_token(
        user_id=1,
        username="expired_user",
        roles=["user"],
        expires_delta=timedelta(seconds=-5),
    )
    with pytest.raises(AppError) as exc_info:
        decode_access_token(token)
    assert exc_info.value.status_code == 401
    assert exc_info.value.code == "TOKEN_EXPIRED"


def test_alg_none_attack_is_rejected():
    header = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": "1", "username": "hacker", "roles": ["admin"], "type": "access", "exp": 9999999999}).encode()
    ).rstrip(b"=").decode()
    forged = f"{header}.{payload}."

    with pytest.raises(AppError) as exc_info:
        decode_access_token(forged)
    assert exc_info.value.status_code == 401
    assert exc_info.value.code == "INVALID_ALGORITHM"


def test_wrong_token_type_is_rejected():
    token = jwt.encode(
        {"sub": "1", "username": "u", "roles": ["user"], "type": "refresh", "exp": 9999999999},
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
    with pytest.raises(AppError) as exc_info:
        decode_access_token(token)
    assert exc_info.value.status_code == 401
    assert exc_info.value.code == "INVALID_TOKEN_TYPE"
