from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.identity.models import User


def get_user_by_email(
    db: Session,
    email: str,
) -> User | None:

    statement = select(User).where(
        User.email == email.strip().lower()
    )

    return db.scalar(statement)


def add_user(
    db: Session,
    user: User,
) -> User:

    db.add(user)
    db.flush()

    return user
