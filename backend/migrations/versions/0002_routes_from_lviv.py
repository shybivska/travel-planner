"""Виїзд зі Львова, авіамаршрути з пересадкою в Польщі.

Старі тестові рейси (з Києва, без пересадки) та напрямок «Львів» видаляються.
Нові дані завантажує python -m app.seed.
"""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLE = "transport_options"
OLD_UNIQUE = "uq_transport_options_destination_id_kind_provider"
NEW_UNIQUE = "uq_transport_options_destination_id_kind_provider_transfer_city"


def upgrade() -> None:
    # лише тестові дані; історія цін видаляється каскадно
    op.execute("DELETE FROM transport_options")
    op.execute("DELETE FROM destinations WHERE name = 'Львів' AND country = 'Україна'")

    op.add_column(TABLE, sa.Column("transfer_city", sa.String(100)))
    op.add_column(TABLE, sa.Column("transfer_kind", sa.String(20)))
    op.drop_constraint(OLD_UNIQUE, TABLE, type_="unique")
    op.create_unique_constraint(
        NEW_UNIQUE,
        TABLE,
        ["destination_id", "kind", "provider", "transfer_city"],
        postgresql_nulls_not_distinct=True,
    )
    op.create_check_constraint(
        op.f("ck_transport_options_plane_has_transfer"),
        TABLE,
        "(kind = 'plane' AND transfer_city IS NOT NULL "
        "AND transfer_kind IS NOT NULL) OR "
        "(kind <> 'plane' AND transfer_city IS NULL AND transfer_kind IS NULL)",
    )
    op.create_check_constraint(
        op.f("ck_transport_options_transfer_city"),
        TABLE,
        "transfer_city IN ('Краків', 'Жешув', 'Варшава')",
    )
    op.create_check_constraint(
        op.f("ck_transport_options_transfer_kind"),
        TABLE,
        "transfer_kind IN ('train', 'bus')",
    )


def downgrade() -> None:
    op.execute("DELETE FROM transport_options")
    for name in ("plane_has_transfer", "transfer_city", "transfer_kind"):
        op.drop_constraint(op.f(f"ck_transport_options_{name}"), TABLE, type_="check")
    op.drop_constraint(NEW_UNIQUE, TABLE, type_="unique")
    op.create_unique_constraint(OLD_UNIQUE, TABLE, ["destination_id", "kind", "provider"])
    op.drop_column(TABLE, "transfer_kind")
    op.drop_column(TABLE, "transfer_city")
