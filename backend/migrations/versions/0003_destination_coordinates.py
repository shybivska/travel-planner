"""Координати напрямків для запиту погоди."""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name, limit in (("latitude", 90), ("longitude", 180)):
        op.add_column("destinations", sa.Column(name, sa.Numeric(8, 5)))
        op.create_check_constraint(
            op.f(f"ck_destinations_{name}_range"),
            "destinations",
            f"{name} BETWEEN -{limit} AND {limit}",
        )


def downgrade() -> None:
    for name in ("latitude", "longitude"):
        op.drop_constraint(
            op.f(f"ck_destinations_{name}_range"), "destinations", type_="check"
        )
        op.drop_column("destinations", name)
