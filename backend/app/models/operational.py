"""Dữ liệu đơn hàng thuộc Operational Database."""
from sqlalchemy import BigInteger, Double, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class OperationalBase(DeclarativeBase):
    pass


class PickupOrder(OperationalBase):
    __tablename__ = "pickup_orders"

    order_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    region_id: Mapped[int | None] = mapped_column(BigInteger)
    city: Mapped[str | None] = mapped_column(String(100))
    courier_id: Mapped[int | None] = mapped_column(BigInteger)
    accept_time: Mapped[str | None] = mapped_column(Text)
    time_window_start: Mapped[str | None] = mapped_column(Text)
    time_window_end: Mapped[str | None] = mapped_column(Text)
    lng: Mapped[float | None] = mapped_column(Double)
    lat: Mapped[float | None] = mapped_column(Double)
    aoi_id: Mapped[int | None] = mapped_column(BigInteger)
    aoi_type: Mapped[int | None] = mapped_column(BigInteger)
    pickup_time: Mapped[str | None] = mapped_column(Text)
    pickup_gps_time: Mapped[str | None] = mapped_column(Text)
    pickup_gps_lng: Mapped[float | None] = mapped_column(Double)
    pickup_gps_lat: Mapped[float | None] = mapped_column(Double)
    accept_gps_time: Mapped[str | None] = mapped_column(Text)
    accept_gps_lng: Mapped[float | None] = mapped_column(Double)
    accept_gps_lat: Mapped[float | None] = mapped_column(Double)
    ds: Mapped[int | None] = mapped_column(BigInteger)


class DeliveryOrder(OperationalBase):
    __tablename__ = "delivery_orders"

    order_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    region_id: Mapped[int | None] = mapped_column(BigInteger)
    city: Mapped[str | None] = mapped_column(String(100))
    courier_id: Mapped[int | None] = mapped_column(BigInteger)
    lng: Mapped[float | None] = mapped_column(Double)
    lat: Mapped[float | None] = mapped_column(Double)
    aoi_id: Mapped[int | None] = mapped_column(BigInteger)
    aoi_type: Mapped[int | None] = mapped_column(BigInteger)
    accept_time: Mapped[str | None] = mapped_column(Text)
    accept_gps_time: Mapped[str | None] = mapped_column(Text)
    accept_gps_lng: Mapped[float | None] = mapped_column(Double)
    accept_gps_lat: Mapped[float | None] = mapped_column(Double)
    delivery_time: Mapped[str | None] = mapped_column(Text)
    delivery_gps_time: Mapped[str | None] = mapped_column(Text)
    delivery_gps_lng: Mapped[float | None] = mapped_column(Double)
    delivery_gps_lat: Mapped[float | None] = mapped_column(Double)
    ds: Mapped[int | None] = mapped_column(BigInteger)
