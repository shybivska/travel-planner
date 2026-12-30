"""Місяці сезону напрямків і розваг; рівень безпеки напрямку з джерелом."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

ALL_YEAR = "{1,2,3,4,5,6,7,8,9,10,11,12}"
TABLES = ("destinations", "activities")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(
            table,
            sa.Column(
                "season_months",
                ARRAY(sa.SmallInteger()),
                nullable=False,
                server_default=ALL_YEAR,
            ),
        )
        op.create_check_constraint(
            op.f(f"ck_{table}_season_months"),
            table,
            f"cardinality(season_months) > 0 AND season_months <@ '{ALL_YEAR}'::smallint[]",
        )
    # рівнів ніхто ще не перевіряв, тому всі напрямки починають з unchecked
    op.add_column(
        "destinations",
        sa.Column("safety_level", sa.String(20), nullable=False, server_default="unchecked"),
    )
    op.add_column("destinations", sa.Column("safety_source", sa.String(500)))
    op.add_column("destinations", sa.Column("safety_checked_on", sa.Date()))
    op.create_check_constraint(
        op.f("ck_destinations_safety_level"),
        "destinations",
        "safety_level IN ('unchecked', 'safe', 'caution', 'dangerous')",
    )
    op.create_check_constraint(
        op.f("ck_destinations_safety_has_source"),
        "destinations",
        "CASE WHEN safety_level = 'unchecked' "
        "THEN safety_source IS NULL AND safety_checked_on IS NULL "
        "ELSE safety_source IS NOT NULL AND safety_checked_on IS NOT NULL END",
    )


def downgrade() -> None:
    for name in ("safety_has_source", "safety_level"):
        op.drop_constraint(op.f(f"ck_destinations_{name}"), "destinations", type_="check")
    for column in ("safety_checked_on", "safety_source", "safety_level"):
        op.drop_column("destinations", column)
    for table in TABLES:
        op.drop_constraint(op.f(f"ck_{table}_season_months"), table, type_="check")
        op.drop_column(table, "season_months")
