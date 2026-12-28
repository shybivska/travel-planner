from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import User
from app.security import DUMMY_HASH, hash_password, verify_password


class EmailTaken(Exception):
    pass


def register_user(
    db: Session,
    email: str,
    password: str,
    full_name: str | None,
    role: str = "user",
) -> User:
    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name or None,
        role=role,
        guide_status="pending" if role == "guide" else None,
    )
    db.add(user)
    try:
        db.commit()  # унікальність перевіряє сама база, тож гонок немає
    except IntegrityError as error:
        db.rollback()
        raise EmailTaken from error
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    valid = verify_password(password, user.password_hash if user else DUMMY_HASH)
    return user if user and valid else None
