from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy.orm import Session

from .config import Settings
from .db import get_session
from .models import User
from .repositories import UserRepository
from .security import decode_token

SessionDep = Annotated[Session, Depends(get_session)]
_token = OAuth2PasswordBearer(tokenUrl="/auth/token")


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_settings)]


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid credentials or expired access token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def current_user(token: Annotated[str, Depends(_token)], session: SessionDep, settings: SettingsDep) -> User:
    try:
        user_id = decode_token(token, settings)
    except (InvalidTokenError, ValueError, TypeError, AttributeError):
        raise unauthorized() from None
    user = UserRepository(session).get(user_id)
    if user is None:
        raise unauthorized()
    return user


UserDep = Annotated[User, Depends(current_user)]
