import os
import subprocess
import sys
import unittest

from fastapi import APIRouter, FastAPI

from app.core.controller_checks import validate_controllers
from app.core.responses import ApiResponse, PageResponse, Paging


class ControllerChecks(unittest.TestCase):
    def setUp(self):
        self.app = FastAPI()
        self.router = APIRouter(prefix="/orders")

    def validate(self):
        parent = APIRouter(prefix="/v1")
        parent.include_router(self.router)
        self.app.include_router(parent)
        validate_controllers(self.app)

    def test_missing_both(self):
        @self.router.get("")
        def list_orders():
            return []

        with self.assertRaises(RuntimeError) as exc:
            self.validate()
        for expected in ("API001", "API002", "API003", "params: Paging",
                         "PageResponse[ItemOut]", "test_controller_checks.py:", "list_orders"):
            self.assertIn(expected, str(exc.exception))

    def test_missing_envelope(self):
        @self.router.post("", response_model=dict)
        def create_order():
            return {}

        with self.assertRaisesRegex(RuntimeError, "API001"):
            self.validate()

    def test_array_without_pagination(self):
        @self.router.get("", response_model=ApiResponse[list[int]])
        def orders():
            return {}

        with self.assertRaisesRegex(RuntimeError, "API002"):
            self.validate()

    def test_manual_page_parameters(self):
        @self.router.get("", response_model=PageResponse[int])
        def orders(page: int = 1, page_size: int = 20):
            return {}

        with self.assertRaisesRegex(RuntimeError, "API003"):
            self.validate()

    def test_page_and_detail(self):
        @self.router.get("", response_model=PageResponse[int])
        def list_orders(params: Paging):
            return {}

        @self.router.get("/{order_id}", response_model=ApiResponse[int])
        def detail(order_id: int):
            return {}

        self.validate()

class ProjectControllers(unittest.TestCase):
    def test_registered_controllers(self):
        # Keep database settings isolated from the PostgreSQL test fixtures.
        env = dict(os.environ, DATABASE_URL="postgresql+psycopg://localhost/unused",
                   JWT_SECRET="test-only-" * 5, ANALYTICS_API_KEY="a" * 64,
                   DE_BASE_URL="http://de-fastapi:8080")
        result = subprocess.run(
            [sys.executable, "-c", "from app.main import create_app; create_app()"],
            env=env, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
