"""Призначення єдиного модератора.

    python -m app.make_moderator email@example.com
    python -m app.make_moderator email@example.com --replace

Обліковий запис спершу треба зареєструвати на сайті як «Користувач».
"""

import argparse
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import User


class CannotAssign(Exception):
    pass


def make_moderator(db: Session, email: str, *, replace: bool = False) -> None:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        raise CannotAssign("Такого користувача немає. Спершу зареєструйтеся на сайті.")
    if user.role == "moderator":
        return
    if user.role == "guide":
        raise CannotAssign("Гід не може бути модератором. Візьміть інший акаунт.")
    current = db.scalar(select(User).where(User.role == "moderator"))
    if current is not None:
        if not replace:
            raise CannotAssign(
                f"Модератор уже є: {current.email}. Щоб замінити, додайте --replace."
            )
        current.role = "user"
        db.flush()  # спершу звільнити місце: модератор лише один
    user.role = "moderator"
    db.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="Призначити модератора")
    parser.add_argument("email")
    parser.add_argument("--replace", action="store_true", help="замінити наявного")
    args = parser.parse_args()
    try:
        with SessionLocal.begin() as db:
            make_moderator(db, args.email, replace=args.replace)
    except CannotAssign as error:
        sys.exit(str(error))
    print(f"Модератор: {args.email.strip().lower()}")


if __name__ == "__main__":
    main()
