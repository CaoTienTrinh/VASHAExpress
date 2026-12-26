"""Typed reports. Validation aliases accept DE names without exposing them to clients."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Mode = Literal["delivery", "pickup"]


class Row(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False)


class TaskMetrics(Row):
    total_tasks: int = Field(validation_alias="task_count")
    average_duration_minutes: float | None = Field(validation_alias="avg_duration_min")


class Daily(TaskMetrics):
    event_date: date
    courier_slots: int


class Hourly(TaskMetrics):
    hour_of_day: int


class Weekday(TaskMetrics):
    day_of_week: int


class TimeTrend(Row):
    peak_hour: int | None
    daily: list[Daily]
    hourly: list[Hourly]
    weekday: list[Weekday]


class City(TaskMetrics):
    city: str
    region_count: int
    aoi_slots: int
    p50_duration_minutes: float | None = Field(validation_alias="p50_duration_min")


class Region(TaskMetrics):
    city: str
    task_type: Mode
    region_id: int | None
    region_key: str
    unique_aois: int
    p50_duration_minutes: float | None = Field(validation_alias="p50_duration_min")


class Area(TaskMetrics):
    aoi_type: int | None


class Regions(Row):
    by_city: list[City]
    top_regions: list[Region]
    by_aoi_type: list[Area]


class CourierSummary(Row):
    total_couriers: int
    total_tasks: int | None
    avg_tasks_per_courier: float | None
    median_tasks_per_courier: float | None
    avg_tasks_per_active_day: float | None
    average_duration_minutes: float | None = Field(validation_alias="avg_duration_min")
    median_p50_duration_min: float | None


class Courier(Row):
    task_type: Mode
    city: str
    courier_id: int
    courier_key: str
    total_tasks: int
    active_days: int
    tasks_per_active_day: float | None
    average_duration_minutes: float | None = Field(validation_alias="avg_duration_min")
    p50_duration_minutes: float | None = Field(validation_alias="p50_duration_min")
    p90_duration_minutes: float | None = Field(validation_alias="p90_duration_min")


class Couriers(Row):
    summary: CourierSummary
    couriers: list[Courier]


class DurationStats(Row):
    city: str
    total_tasks: int
    valid_duration_tasks: int
    mean_min: float | None
    std_min: float | None
    p25_min: float | None
    p50_min: float | None
    p75_min: float | None
    p90_min: float | None
    p95_min: float | None


class Bucket(Row):
    duration_bucket: str
    total_tasks: int = Field(validation_alias="task_count")


class Duration(Row):
    task_type: Mode
    by_city: list[DurationStats]
    distribution_buckets: list[Bucket]
    by_hour: list[Hourly]


class SlaRates(Row):
    total_pickups: int | None
    early_pct: float | None
    in_window_pct: float | None
    late_pct: float | None
    before_deadline_sla_pct: float | None


class OverallSla(SlaRates):
    early_count: int | None
    in_window_count: int | None
    late_count: int | None
    avg_window_span_min: float | None
    avg_lateness_when_late_min: float | None


class CitySla(SlaRates):
    city: str


class HourSla(Row):
    hour_of_day: int
    total_pickups: int
    in_window_pct: float | None
    late_pct: float | None


class PickupSla(Row):
    overall: OverallSla
    by_city: list[CitySla]
    by_hour: list[HourSla]


class Cell(TaskMetrics):
    city: str
    lat: float
    lng: float
    courier_slots: int


class SpatialDensity(Row):
    grid_resolution_deg: float
    cell_count: int
    hotspots: list[Cell]
    cells: list[Cell]


class ModeMetrics(TaskMetrics):
    task_type: Mode
    p50_duration_minutes: float | None = Field(validation_alias="p50_duration_min")


class OverallMode(ModeMetrics):
    share_pct: float
    p90_duration_minutes: float | None = Field(validation_alias="p90_duration_min")


class CityMode(ModeMetrics):
    city: str


class HourMode(Row):
    hour_of_day: int
    delivery_tasks: int
    pickup_tasks: int


class CompareModes(Row):
    overall: list[OverallMode]
    by_city: list[CityMode]
    by_hour: list[HourMode]
