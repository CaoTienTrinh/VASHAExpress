import os
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.main import create_app

PATH = "/api/v1/analytics/regions"
KEY = "a" * 64


@patch.dict(os.environ, ANALYTICS_API_KEY=KEY, DE_BASE_URL="http://de-fastapi:8080")
class BackendTests(unittest.TestCase):
    def test_mapping(self):
        def respond(request):
            self.assertEqual(request.headers["X-API-Key"], KEY)
            self.assertEqual(request.url.path, "/api/v1/logistics/regions")
            self.assertEqual(dict(request.url.params), dict(city="Shanghai", task_type="all", top_regions="1"))
            return httpx.Response(200, json={
                "use_case": "BE-19", "top_regions": [], "by_aoi_type": [],
                "by_city": [dict(city="Shanghai", task_count=42, region_count=2,
                                 aoi_slots=4, avg_duration_min=None, p50_duration_min=15)],
            })

        with TestClient(create_app(transport=httpx.MockTransport(respond))) as client:
            self.assertEqual(client.get(PATH + "?top_regions=201").status_code, 422)
            result = client.get(PATH + "?city=Shanghai&top_regions=1")
            self.assertEqual(result.json()["data"]["by_city"][0]["total_tasks"], 42)
            self.assertNotIn(KEY, result.text)

    def test_errors(self):
        for status, expected in [(401, 502), (503, 503), (200, 502), (302, 502)]:
            with self.subTest(status=status):
                transport = httpx.MockTransport(lambda req: httpx.Response(status, text=KEY))
                with TestClient(create_app(transport=transport)) as client:
                    result = client.get(PATH)
                    self.assertEqual(result.status_code, expected)
                    self.assertNotIn(KEY, result.text)

    def test_timeout(self):
        def timeout(request):
            raise httpx.ReadTimeout("timeout")
        with TestClient(create_app(transport=httpx.MockTransport(timeout))) as client:
            self.assertEqual(client.get(PATH).status_code, 504)

    def test_requires_key(self):
        os.environ.pop("ANALYTICS_API_KEY")
        with self.assertRaises(RuntimeError):
            create_app()
