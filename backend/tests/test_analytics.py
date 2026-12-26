"""Offline tests of the public contract and optional live checks against DE."""
import os
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.main import create_app

PREFIX = "/api/v1/analytics/"
ENDPOINTS = {
    "time-trend": "daily",
    "regions": "by_city",
    "couriers": "couriers",
    "delivery-duration": "distribution_buckets",
    "pickup-duration": "distribution_buckets",
    "pickup-sla": "by_hour",
    "spatial-density": "cells",
    "compare-modes": "overall",
}


@patch.dict(os.environ, ANALYTICS_API_KEY="a" * 64, DE_BASE_URL="http://de-fastapi:8080")
class AnalyticsTests(unittest.TestCase):
    def test_public_report_contracts(self):
        spec = create_app().openapi()
        schemas = spec["components"]["schemas"]

        def resolve(model):
            return schemas[model["$ref"].split("/")[-1]] if "$ref" in model else model

        for endpoint, field in ENDPOINTS.items():
            with self.subTest(endpoint=endpoint):
                operation = spec["paths"][PREFIX + endpoint]["get"]
                model = operation["responses"]["200"]["content"]["application/json"]["schema"]
                data = resolve(resolve(model)["properties"]["data"])
                self.assertEqual(data["properties"][field]["type"], "array")

    def test_filter_validation_before_http_call(self):
        def unexpected(request):
            self.fail(f"Unexpected upstream call to {request.url}")

        cases = [
            "time-trend?date_from=2021-06-01&date_to=2021-05-01",
            "pickup-sla?date_from=invalid",
            "regions?task_type=invalid",
            "couriers?limit=201",
            "couriers?sort_by=unknown",
            "spatial-density?min_tasks=0",
            "spatial-density?limit=5001",
            "compare-modes?date_from=2021-05-01",
        ]
        with TestClient(create_app(transport=httpx.MockTransport(unexpected))) as client:
            for case in cases:
                with self.subTest(case=case):
                    self.assertEqual(client.get(PREFIX + case).status_code, 422)

    def test_trend_maps_every_row_and_removes_internal_fields(self):
        def respond(request):
            self.assertEqual(request.url.params["date_from"], "2021-05-01")
            return httpx.Response(200, json={
                "use_case": "BE-18", "peak_hour": 8, "daily": [], "weekday": [],
                "hourly": [
                    {"hour_of_day": 7, "task_count": 2, "avg_duration_min": None},
                    {"hour_of_day": 8, "task_count": 5, "avg_duration_min": 4.7},
                ],
                "duration_ms": 10,
            })

        with TestClient(create_app(transport=httpx.MockTransport(respond))) as client:
            data = client.get(PREFIX + "time-trend?date_from=2021-05-01").json()["data"]
            self.assertEqual(data["hourly"][1]["total_tasks"], 5)
            self.assertIsNone(data["hourly"][0]["average_duration_minutes"])
            self.assertNotIn("duration_ms", data)

    def test_wrong_report_is_rejected(self):
        def respond(request):
            return httpx.Response(200, json={
                "use_case": "BE-22", "task_type": "pickup",
                "by_city": [], "by_hour": [], "distribution_buckets": [],
            })

        with TestClient(create_app(transport=httpx.MockTransport(respond))) as client:
            self.assertEqual(client.get(PREFIX + "delivery-duration").status_code, 502)


@unittest.skipUnless(os.getenv("LIVE_DE") == "1", "Requires a running DE warehouse")
class WarehouseTests(unittest.TestCase):
    def test_all_routes_with_and_without_data(self):
        with TestClient(create_app()) as client:
            for endpoint, field in ENDPOINTS.items():
                for city in (None, "Shanghai", "UnknownCity"):
                    with self.subTest(endpoint=endpoint, city=city):
                        params = {"city": city} if city else {}
                        response = client.get(PREFIX + endpoint, params=params)
                        self.assertEqual(response.status_code, 200)
                        rows = response.json()["data"][field]
                        self.assertEqual(bool(rows), city != "UnknownCity")
