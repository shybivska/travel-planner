"""Реальні ціни в плані та історія цін перельоту з Google Flights."""

from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "trip_items",
        sa.Column("live_price", sa.Numeric(10, 2), nullable=False, server_default="0"),
    )
    op.add_column("trip_items", sa.Column("price_factor", sa.Float()))
    op.add_column("trip_items", sa.Column("price_note", sa.String(255)))
    op.create_check_constraint(
        op.f("ck_trip_items_live_price_range"),
        "trip_items",
        "live_price BETWEEN 0 AND unit_price",
    )
    op.add_column(
        "live_price_cache",
        sa.Column("price_history", sa.JSON(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("live_price_cache", "price_history")
    op.drop_constraint(op.f("ck_trip_items_live_price_range"), "trip_items", type_="check")
    op.drop_column("trip_items", "price_note")
    op.drop_column("trip_items", "price_factor")
    op.drop_column("trip_items", "live_price")
