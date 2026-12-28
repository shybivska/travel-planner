"""Ролі користувачів і модерація екскурсій."""

from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

USER_CHECKS = {
    "role": "role IN ('user', 'guide', 'moderator')",
    "guide_status": "guide_status IN ('pending', 'approved', 'rejected')",
    "guide_has_status": "(role = 'guide') = (guide_status IS NOT NULL)",
}


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("role", sa.String(20), nullable=False, server_default="user"),
    )
    op.add_column("users", sa.Column("guide_status", sa.String(20)))
    op.add_column("users", sa.Column("reject_reason", sa.String(500)))
    for name, condition in USER_CHECKS.items():
        op.create_check_constraint(op.f(f"ck_users_{name}"), "users", condition)
    # модератор може бути лише один
    op.create_index(
        "ix_users_single_moderator",
        "users",
        ["role"],
        unique=True,
        postgresql_where=sa.text("role = 'moderator'"),
    )

    op.add_column("activities", sa.Column("guide_id", sa.Integer()))
    op.add_column(
        "activities",
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
    )
    # наявні розваги з тестових даних вважаються схваленими
    op.add_column(
        "activities",
        sa.Column("status", sa.String(20), nullable=False, server_default="approved"),
    )
    op.add_column("activities", sa.Column("reject_reason", sa.String(500)))
    op.add_column(
        "activities",
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column("activities", sa.Column("deleted_at", sa.DateTime(timezone=True)))
    op.create_foreign_key(
        op.f("fk_activities_guide_id"),
        "activities",
        "users",
        ["guide_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(op.f("ix_activities_guide_id"), "activities", ["guide_id"])
    op.create_check_constraint(
        op.f("ck_activities_status"),
        "activities",
        "status IN ('pending', 'approved', 'rejected')",
    )
    # однакові назви дозволені різним гідам; видалені не заважають новим
    op.drop_constraint(
        op.f("uq_activities_destination_id_name"), "activities", type_="unique"
    )
    op.create_index(
        "ix_activities_unique_name",
        "activities",
        ["destination_id", "name", "guide_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
        postgresql_nulls_not_distinct=True,
    )

    # назва екскурсії на момент збереження плану: пізніші зміни гіда її не чіпають
    op.add_column("trip_items", sa.Column("name", sa.String(150)))
    op.execute(
        "UPDATE trip_items SET name = activities.name FROM activities "
        "WHERE trip_items.activity_id = activities.id"
    )


def downgrade() -> None:
    op.drop_column("trip_items", "name")
    # екскурсії гідів у старій схемі неможливі
    op.execute(
        "DELETE FROM trip_items WHERE activity_id IN "
        "(SELECT id FROM activities WHERE guide_id IS NOT NULL)"
    )
    op.execute("DELETE FROM activities WHERE guide_id IS NOT NULL")
    op.drop_index("ix_activities_unique_name", "activities")
    op.create_unique_constraint(
        op.f("uq_activities_destination_id_name"),
        "activities",
        ["destination_id", "name"],
    )
    op.drop_constraint(op.f("ck_activities_status"), "activities", type_="check")
    op.drop_index(op.f("ix_activities_guide_id"), "activities")
    op.drop_constraint(
        op.f("fk_activities_guide_id"), "activities", type_="foreignkey"
    )
    for column in (
        "deleted_at",
        "revision",
        "reject_reason",
        "status",
        "description",
        "guide_id",
    ):
        op.drop_column("activities", column)
    op.drop_index("ix_users_single_moderator", "users")
    for name in USER_CHECKS:
        op.drop_constraint(op.f(f"ck_users_{name}"), "users", type_="check")
    for column in ("reject_reason", "guide_status", "role"):
        op.drop_column("users", column)
