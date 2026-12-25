from datetime import datetime, timedelta, timezone
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
import jwt

from .config import Settings

_hasher = PasswordHasher()
_dummy_hash = _hasher.hash("not-a-real-account-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, encoded_hash: str | None) -> bool:
    # Run a comparable hash verification even if the account does not exist.
    if len(password) > 128:
        return False
    try:
        valid = _hasher.verify(encoded_hash or _dummy_hash, password)
        return bool(encoded_hash) and valid
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(encoded_hash: str) -> bool:
    return _hasher.check_needs_rehash(encoded_hash)


def issue_token(user_id: UUID, settings: Settings) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(user_id),
            "iat": now,
            "exp": now + timedelta(minutes=settings.token_ttl_minutes),
            "iss": settings.issuer,
            "aud": settings.audience,
        },
        settings.jwt_secret,
        algorithm="HS256",
    )


def decode_token(token: str, settings: Settings) -> UUID:
    claims = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=["HS256"],
        issuer=settings.issuer,
        audience=settings.audience,
        options={"require": ["sub", "iat", "exp", "iss", "aud"]},
    )
    return UUID(claims["sub"])
