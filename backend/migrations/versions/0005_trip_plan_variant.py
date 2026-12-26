"""Назва обраного варіанта в подорожі."""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trips", sa.Column("plan_variant", sa.String(20)))
    op.create_check_constraint(
        op.f("ck_trips_plan_variant"),
        "trips",
        "plan_variant IN ('economy', 'balanced', 'comfort')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_trips_plan_variant"), "trips", type_="check")
    op.drop_column("trips", "plan_variant")
