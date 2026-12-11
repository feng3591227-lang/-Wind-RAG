import re
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import config
from ..db import utcnow
from .models import User, UserSession
from .security import hash_password, hash_token, new_session_token, verify_password

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(email: str) -> str:
    value = email.strip().lower()
    if not _EMAIL_RE.match(value):
        raise HTTPException(status_code=400, detail="邮箱格式不正确")
    return value


def register(session: Session, email: str, password: str, display_name: str) -> User:
    normalized = normalize_email(email)
    exists = session.query(User).filter(User.email == normalized).first()
    if exists is not None:
        raise HTTPException(status_code=409, detail="该邮箱已注册")
    user = User(
        email=normalized,
        display_name=display_name.strip(),
        password_hash=hash_password(password),
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def authenticate(session: Session, email: str, password: str) -> User:
    normalized = normalize_email(email)
    user = session.query(User).filter(User.email == normalized).first()
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=401, detail="邮箱或密码不正确")
    return user


def create_session(session: Session, user: User) -> str:
    token = new_session_token()
    record = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=utcnow() + timedelta(hours=config.SESSION_TTL_HOURS),
    )
    session.add(record)
    session.commit()
    return token


def revoke(session: Session, token: str) -> None:
    record = session.query(UserSession).filter(UserSession.token_hash == hash_token(token)).first()
    if record is not None and record.revoked_at is None:
        record.revoked_at = utcnow()
        session.commit()


def get_user_by_token(session: Session, token: str) -> User | None:
    record = (
        session.query(UserSession)
        .filter(UserSession.token_hash == hash_token(token))
        .first()
    )
    if record is None or record.revoked_at is not None:
        return None
    if record.expires_at <= utcnow():
        return None
    user = session.get(User, record.user_id)
    if user is None or not user.is_active:
        return None
    return user


def update_profile(
    session: Session, user: User, display_name: str | None, password: str | None
) -> User:
    if display_name is not None:
        user.display_name = display_name.strip()
    if password is not None:
        user.password_hash = hash_password(password)
    session.commit()
    session.refresh(user)
    return user
