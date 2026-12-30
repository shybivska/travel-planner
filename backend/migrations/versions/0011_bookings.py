"""Заявки на екскурсії гідів, повідомлення в них і сповіщення на сайті."""

from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def created_at() -> sa.Column:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.text("now()"),
    )


def upgrade() -> None:
    op.create_table(
        "bookings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("activity_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("guide_id", sa.Integer(), nullable=False),
        sa.Column("tour_name", sa.String(150), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
        sa.Column("visit_date", sa.Date(), nullable=False),
        sa.Column("people", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        created_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bookings")),
        sa.ForeignKeyConstraint(
            ["activity_id"], ["activities.id"],
            name=op.f("fk_bookings_activity_id_activities"), ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name=op.f("fk_bookings_user_id_users"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["guide_id"], ["users.id"],
            name=op.f("fk_bookings_guide_id_users"), ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'confirmed', 'rejected')", name=op.f("ck_bookings_status")
        ),
        sa.CheckConstraint("people BETWEEN 1 AND 20", name=op.f("ck_bookings_people_range")),
        sa.CheckConstraint("price >= 0", name=op.f("ck_bookings_price_non_negative")),
        sa.CheckConstraint("user_id <> guide_id", name=op.f("ck_bookings_two_people")),
    )
    for column in ("activity_id", "user_id", "guide_id"):
        op.create_index(op.f(f"ix_bookings_{column}"), "bookings", [column])
    op.create_index(
        "ix_bookings_one_active",
        "bookings",
        ["user_id", "activity_id", "visit_date"],
        unique=True,
        postgresql_where=sa.text("status <> 'rejected'"),
    )

    op.create_table(
        "booking_messages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Integer(), nullable=False),
        sa.Column("text", sa.String(1000), nullable=False),
        created_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_booking_messages")),
        sa.ForeignKeyConstraint(
            ["booking_id"], ["bookings.id"],
            name=op.f("fk_booking_messages_booking_id_bookings"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["author_id"], ["users.id"],
            name=op.f("fk_booking_messages_author_id_users"), ondelete="CASCADE",
        ),
    )
    op.create_index(
        op.f("ix_booking_messages_booking_id"), "booking_messages", ["booking_id"]
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        created_at(),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name=op.f("fk_notifications_user_id_users"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["booking_id"], ["bookings.id"],
            name=op.f("fk_notifications_booking_id_bookings"), ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "kind IN ('request', 'confirmed', 'rejected', 'message')",
            name=op.f("ck_notifications_kind"),
        ),
    )
    op.create_index(op.f("ix_notifications_booking_id"), "notifications", ["booking_id"])
    op.create_index(
        "ix_notifications_unread",
        "notifications",
        ["user_id"],
        postgresql_where=sa.text("read_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_table("booking_messages")
    op.drop_table("bookings")
