"""Public analytics routes and their supported filters."""
from datetime import date
from typing import Annotated, Literal, Self, TypeVar

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.responses import DataResponse

from . import schemas
from .application import GetReport, Report

router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics"])
T = TypeVar("T")


class CityFilter(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    city: str | None = Field(None, min_length=1, max_length=80)


class TaskFilter(CityFilter):
    task_type: Literal["all", "delivery", "pickup"] = "all"


class DateFilter(CityFilter):
    date_from: date | None = None
    date_to: date | None = None

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must not exceed date_to")
        return self


class TrendFilter(DateFilter, TaskFilter):
    pass


class RegionFilter(TaskFilter):
    top_regions: int = Field(25, ge=1, le=200)


class CourierFilter(TaskFilter):
    limit: int = Field(30, ge=1, le=200)
    sort_by: Literal["total_tasks", "tasks_per_active_day", "avg_duration_min"] = "total_tasks"


class AreaFilter(CityFilter):
    aoi_type: int | None = None


class SlaFilter(DateFilter, AreaFilter):
    pass


class DensityFilter(TaskFilter):
    min_tasks: int = Field(1, ge=1)
    limit: int = Field(500, ge=1, le=5000)


async def query_report(request: Request, filters: CityFilter, report: Report, schema: type[T]):
    use_case: GetReport = request.app.state.get_report
    params = filters.model_dump(mode="json", exclude_none=True)
    return {"data": await use_case.execute(report, params, schema)}


@router.get("/time-trend", response_model=DataResponse[schemas.TimeTrend])
async def time_trend(request: Request, filters: Annotated[TrendFilter, Query()]):
    return await query_report(request, filters, Report.TIME_TREND, schemas.TimeTrend)


@router.get("/regions", response_model=DataResponse[schemas.Regions])
async def regions(request: Request, filters: Annotated[RegionFilter, Query()]):
    return await query_report(request, filters, Report.REGIONS, schemas.Regions)


@router.get("/couriers", response_model=DataResponse[schemas.Couriers])
async def couriers(request: Request, filters: Annotated[CourierFilter, Query()]):
    return await query_report(request, filters, Report.COURIERS, schemas.Couriers)


@router.get("/delivery-duration", response_model=DataResponse[schemas.Duration])
async def delivery_duration(request: Request, filters: Annotated[AreaFilter, Query()]):
    return await query_report(request, filters, Report.DELIVERY_DURATION, schemas.Duration)


@router.get("/pickup-duration", response_model=DataResponse[schemas.Duration])
async def pickup_duration(request: Request, filters: Annotated[AreaFilter, Query()]):
    return await query_report(request, filters, Report.PICKUP_DURATION, schemas.Duration)


@router.get("/pickup-sla", response_model=DataResponse[schemas.PickupSla])
async def pickup_sla(request: Request, filters: Annotated[SlaFilter, Query()]):
    return await query_report(request, filters, Report.PICKUP_SLA, schemas.PickupSla)


@router.get("/spatial-density", response_model=DataResponse[schemas.SpatialDensity])
async def spatial_density(request: Request, filters: Annotated[DensityFilter, Query()]):
    return await query_report(request, filters, Report.SPATIAL_DENSITY, schemas.SpatialDensity)


@router.get("/compare-modes", response_model=DataResponse[schemas.CompareModes])
async def compare_modes(request: Request, filters: Annotated[CityFilter, Query()]):
    return await query_report(request, filters, Report.COMPARE_MODES, schemas.CompareModes)
