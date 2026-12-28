"""Спільні залежності ендпоінтів."""

from typing import Annotated

from fastapi import Depends, HTTPException, Path, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import read_user_id

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]
# межі типу INTEGER у PostgreSQL: більше значення спричинило б помилку бази
MAX_ID = 2**31 - 1
ItemId = Annotated[int, Path(ge=1, le=MAX_ID)]


def get_current_user(
    db: DbSession, token: Annotated[str | None, Depends(oauth2_scheme)]
) -> User:
    user_id = read_user_id(token) if token else None
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Потрібно увійти: токен відсутній, недійсний або прострочений",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def forbidden(message: str) -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, message)


# роль читається з бази на кожен запит, а не з токена
def require_guide(user: CurrentUser) -> User:
    if user.role != "guide":
        raise forbidden("Доступно лише гідам")
    return user


def require_approved_guide(user: Annotated[User, Depends(require_guide)]) -> User:
    if user.guide_status != "approved":
        raise forbidden("Спочатку модератор має підтвердити вас як гіда")
    return user


def require_moderator(user: CurrentUser) -> User:
    if user.role != "moderator":
        raise forbidden("Доступно лише модератору")
    return user


Guide = Annotated[User, Depends(require_guide)]
ApprovedGuide = Annotated[User, Depends(require_approved_guide)]
Moderator = Annotated[User, Depends(require_moderator)]
