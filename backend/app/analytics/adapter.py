"""Fixed upstream paths and service authentication for logistics reports."""
import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from .application import (
    AnalyticsTimeout, AnalyticsUnavailable, InvalidReport, Params, Report, T,
)

PATHS = {
    Report.TIME_TREND: "time-trend",
    Report.REGIONS: "regions",
    Report.COURIERS: "couriers",
    Report.DELIVERY_DURATION: "delivery-duration",
    Report.PICKUP_DURATION: "pickup-duration",
    Report.PICKUP_SLA: "pickup-sla",
    Report.SPATIAL_DENSITY: "spatial-density",
    Report.COMPARE_MODES: "compare-modes",
}


class Header(BaseModel):
    use_case: str


class ApiKeyAuth(httpx.Auth):
    def __init__(self, key: str):
        self._key = key

    def auth_flow(self, request):
        request.headers["X-API-Key"] = self._key
        yield request


class DEAnalyticsAdapter:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def fetch(self, report: Report, params: Params, schema: type[T]) -> T:
        try:
            path = f"/api/v1/logistics/{PATHS[report]}"
            response = await self.client.get(path, params=params)
            if response.status_code == 503:
                raise AnalyticsUnavailable
            response.raise_for_status()
            if Header.model_validate_json(response.content).use_case != report.value:
                raise InvalidReport
            return TypeAdapter(schema).validate_json(response.content)
        except httpx.TimeoutException as exc:
            raise AnalyticsTimeout from exc
        except (httpx.HTTPStatusError, ValidationError) as exc:
            raise InvalidReport from exc
        except httpx.RequestError as exc:
            raise AnalyticsUnavailable from exc
