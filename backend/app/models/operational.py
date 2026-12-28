"""Dữ liệu đơn hàng thuộc Operational Database.

Các trường *_gps_* ghi thời gian hoặc tọa độ GPS theo từng sự kiện.
Trường ds là ngày lấy hoặc giao hàng tương ứng với bảng.
"""
from sqlalchemy import BigInteger, Double, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class OperationalBase(DeclarativeBase):
    """Tách metadata bảng nghiệp vụ khỏi các bảng của Account Database."""
    pass


class PickupOrder(OperationalBase):
    """Ánh xạ đơn lấy hàng, gồm khung giờ lấy và các mốc GPS."""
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
    """Ánh xạ đơn giao hàng, gồm thời điểm giao và các mốc GPS."""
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
