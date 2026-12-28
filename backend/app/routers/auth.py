from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from app.dependencies import CurrentUser, DbSession
from app.schemas.auth import RegisterRequest, TokenOut, UserOut
from app.security import create_access_token
from app.services.auth import EmailTaken, authenticate, register_user
from app.services.telegram import notify

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, db: DbSession, background: BackgroundTasks):
    try:
        user = register_user(
            db, data.email, data.password, data.full_name, data.role
        )
    except EmailTaken:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Користувач із таким email уже зареєстрований"
        )
    if user.role == "guide":
        # надсилається після відповіді, тому реєстрацію не затримує
        background.add_task(
            notify,
            "Новий гід чекає підтвердження\n"
            f"Ім'я: {user.full_name or 'не вказано'}\nEmail: {user.email}",
        )
    return user


@router.post("/login", response_model=TokenOut)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DbSession):
    """Форма OAuth2: у полі username вказується email."""
    user = authenticate(db, form.username, form.password)
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Неправильний email або пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenOut(access_token=create_access_token(user.id))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user
