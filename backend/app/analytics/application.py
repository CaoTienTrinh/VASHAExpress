"""The application depends on a read-only gateway, independent of HTTP."""
from dataclasses import dataclass
from enum import Enum
from typing import Protocol, TypeVar

T = TypeVar("T")
Params = dict[str, str | int]


class Report(Enum):
    TIME_TREND = "BE-18"
    REGIONS = "BE-19"
    COURIERS = "BE-20"
    DELIVERY_DURATION = "BE-21"
    PICKUP_DURATION = "BE-22"
    PICKUP_SLA = "BE-23"
    SPATIAL_DENSITY = "BE-24"
    COMPARE_MODES = "BE-25"


class AnalyticsUnavailable(Exception):
    pass


class AnalyticsTimeout(AnalyticsUnavailable):
    pass


class InvalidReport(AnalyticsUnavailable):
    pass


class AnalyticsGateway(Protocol):
    async def fetch(self, report: Report, params: Params, schema: type[T]) -> T: ...


@dataclass(frozen=True)
class GetReport:
    gateway: AnalyticsGateway

    async def execute(self, report: Report, params: Params, schema: type[T]) -> T:
        return await self.gateway.fetch(report, params, schema)
