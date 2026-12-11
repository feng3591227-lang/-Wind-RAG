from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..db import get_db
from . import service
from .models import User


def extract_token(request: Request) -> str | None:
    header = request.headers.get("Authorization")
    if header and header.lower().startswith("bearer "):
        return header[7:].strip()
    cookie = request.cookies.get("wind_session")
    if cookie:
        return cookie
    return None


def require_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = extract_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="未登录")
    user = service.get_user_by_token(db, token)
    if user is None:
        raise HTTPException(status_code=401, detail="会话已过期或无效，请重新登录")
    return user
