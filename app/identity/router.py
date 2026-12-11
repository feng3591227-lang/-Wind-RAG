from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..db import get_db
from . import service
from .deps import extract_token, require_user
from .models import User
from .schemas import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    UpdateProfileRequest,
    UserResponse,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    user = service.register(db, payload.email, payload.password, payload.display_name)
    token = service.create_session(db, user)
    return AuthResponse(token=token, user=UserResponse.model_validate(user))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = service.authenticate(db, payload.email, payload.password)
    token = service.create_session(db, user)
    return AuthResponse(token=token, user=UserResponse.model_validate(user))


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    token = extract_token(request)
    if token:
        service.revoke(db, token)
    return {"ok": True}


@router.get("/profile", response_model=UserResponse)
def get_profile(user: User = Depends(require_user)):
    return UserResponse.model_validate(user)


@router.put("/profile", response_model=UserResponse)
def update_profile(
    payload: UpdateProfileRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    updated = service.update_profile(db, user, payload.display_name, payload.password)
    return UserResponse.model_validate(updated)
