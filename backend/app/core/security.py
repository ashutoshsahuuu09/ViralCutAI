from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from pwdlib import PasswordHash

from app.core.config import Settings

password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_access_token(subject: str, settings: Settings) -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    return jwt.encode({"sub": subject, "exp": expires}, settings.jwt_secret.get_secret_value(), algorithm=settings.jwt_algorithm)


def decode_subject(token: str, settings: Settings) -> str:
    try:
        subject = jwt.decode(token, settings.jwt_secret.get_secret_value(), algorithms=[settings.jwt_algorithm]).get("sub")
        if not isinstance(subject, str):
            raise ValueError("Invalid token subject")
        return subject
    except JWTError as exc:
        raise ValueError("Invalid or expired access token") from exc
