"""Create operational order tables.

Revision ID: a9d71ce4b682
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "a9d71ce4b682"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pickup_orders",
        sa.Column("order_id", sa.BigInteger, primary_key=True, autoincrement=False),
        sa.Column("region_id", sa.BigInteger),
        sa.Column("city", sa.String(100)),
        sa.Column("courier_id", sa.BigInteger),
        sa.Column("accept_time", sa.DateTime(timezone=True)),
        sa.Column("time_window_start", sa.DateTime(timezone=True)),
        sa.Column("time_window_end", sa.DateTime(timezone=True)),
        sa.Column("lng", sa.Double),
        sa.Column("lat", sa.Double),
        sa.Column("aoi_id", sa.BigInteger),
        sa.Column("aoi_type", sa.BigInteger),
        sa.Column("pickup_time", sa.DateTime(timezone=True)),
        sa.Column("pickup_gps_time", sa.DateTime(timezone=True)),
        sa.Column("pickup_gps_lng", sa.Double),
        sa.Column("pickup_gps_lat", sa.Double),
        sa.Column("accept_gps_time", sa.DateTime(timezone=True)),
        sa.Column("accept_gps_lng", sa.Double),
        sa.Column("accept_gps_lat", sa.Double),
        sa.Column("ds", sa.BigInteger),
    )
    op.create_table(
        "delivery_orders",
        sa.Column("order_id", sa.BigInteger, primary_key=True, autoincrement=False),
        sa.Column("region_id", sa.BigInteger),
        sa.Column("city", sa.String(100)),
        sa.Column("courier_id", sa.BigInteger),
        sa.Column("lng", sa.Double),
        sa.Column("lat", sa.Double),
        sa.Column("aoi_id", sa.BigInteger),
        sa.Column("aoi_type", sa.BigInteger),
        sa.Column("accept_time", sa.DateTime(timezone=True)),
        sa.Column("accept_gps_time", sa.DateTime(timezone=True)),
        sa.Column("accept_gps_lng", sa.Double),
        sa.Column("accept_gps_lat", sa.Double),
        sa.Column("delivery_time", sa.DateTime(timezone=True)),
        sa.Column("delivery_gps_time", sa.DateTime(timezone=True)),
        sa.Column("delivery_gps_lng", sa.Double),
        sa.Column("delivery_gps_lat", sa.Double),
        sa.Column("ds", sa.BigInteger),
    )


def downgrade() -> None:
    op.drop_table("delivery_orders")
    op.drop_table("pickup_orders")
