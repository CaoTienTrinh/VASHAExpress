"""create pickup and delivery orders

Revision ID: 4875631bba56
Revises: 887e48d1f496
Create Date: 2026-12-27 22:18:24.891929

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4875631bba56'
down_revision: Union[str, Sequence[str], None] = '887e48d1f496'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "pickup_orders",
        sa.Column("order_id", sa.BigInteger, primary_key=True, autoincrement=False),
        sa.Column("region_id", sa.BigInteger),
        sa.Column("city", sa.String(100)),
        sa.Column("courier_id", sa.BigInteger),
        sa.Column("accept_time", sa.Text),
        sa.Column("time_window_start", sa.Text),
        sa.Column("time_window_end", sa.Text),
        sa.Column("lng", sa.Double),
        sa.Column("lat", sa.Double),
        sa.Column("aoi_id", sa.BigInteger),
        sa.Column("aoi_type", sa.BigInteger),
        sa.Column("pickup_time", sa.Text),
        sa.Column("pickup_gps_time", sa.Text),
        sa.Column("pickup_gps_lng", sa.Double),
        sa.Column("pickup_gps_lat", sa.Double),
        sa.Column("accept_gps_time", sa.Text),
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
        sa.Column("accept_time", sa.Text),
        sa.Column("accept_gps_time", sa.Text),
        sa.Column("accept_gps_lng", sa.Double),
        sa.Column("accept_gps_lat", sa.Double),
        sa.Column("delivery_time", sa.Text),
        sa.Column("delivery_gps_time", sa.Text),
        sa.Column("delivery_gps_lng", sa.Double),
        sa.Column("delivery_gps_lat", sa.Double),
        sa.Column("ds", sa.BigInteger),
    )


def downgrade() -> None:
    op.drop_table("delivery_orders")
    op.drop_table("pickup_orders")
