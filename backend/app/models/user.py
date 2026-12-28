from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import REVIEW_STATUSES, ROLES, one_of


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        # разом з unique гарантує унікальність email без урахування регістру
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint(one_of("role", ROLES), name="role"),
        CheckConstraint(
            one_of("guide_status", REVIEW_STATUSES), name="guide_status"
        ),
        CheckConstraint(
            "(role = 'guide') = (guide_status IS NOT NULL)", name="guide_has_status"
        ),
        # модератор може бути лише один
        Index(
            "ix_users_single_moderator",
            "role",
            unique=True,
            postgresql_where=text("role = 'moderator'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str | None] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20), default="user", server_default="user")
    guide_status: Mapped[str | None] = mapped_column(String(20))  # лише для гідів
    reject_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    trips: Mapped[list["Trip"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
