from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError

from .dependencies import SessionDep, SettingsDep, UserDep, unauthorized
from .repositories import UserRepository
from .schemas import RegisterRequest, TokenResponse, UserResponse
from .security import hash_password, issue_token, needs_rehash, verify_password

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, session: SessionDep):
    email = str(data.email).strip().lower()
    repo = UserRepository(session)
    if repo.by_email(email):
        raise HTTPException(status_code=409, detail="Email is already registered")
    user = repo.add(email, hash_password(data.password))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        # The unique constraint also protects concurrent registration attempts.
        if repo.by_email(email):
            raise HTTPException(status_code=409, detail="Email is already registered") from None
        raise
    session.refresh(user)
    return user


@router.post("/token", response_model=TokenResponse)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], session: SessionDep, settings: SettingsDep, response: Response):
    email = form.username.strip().lower()
    user = UserRepository(session).by_email(email) if len(email) <= 320 else None
    if not verify_password(form.password, user.password_hash if user else None) or user is None:
        raise unauthorized()
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(form.password)
        session.commit()
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return TokenResponse(
        access_token=issue_token(user.id, settings),
        expires_in=settings.token_ttl_minutes * 60,
    )


@router.get("/me", response_model=UserResponse)
def me(user: UserDep):
    return user
