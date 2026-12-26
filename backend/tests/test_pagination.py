import unittest
from uuid import uuid4

from pydantic import ValidationError

from app.core.pagination import Page, PageParams
from app.core.responses import PageResponse, error_response, ok


class PaginationTests(unittest.TestCase):
    def test_defaults_and_rounding(self):
        params = PageParams()
        self.assertEqual((params.page, params.page_size, params.offset), (1, 20, 0))
        for total, pages in [(0, 0), (1, 1), (20, 1), (21, 2), (40, 2)]:
            with self.subTest(total=total):
                page = Page[int].from_results(list(range(min(total, 20))), total, params)
                result = PageResponse[int].model_validate(ok(page))
                self.assertEqual(result.data.pagination.total_pages, pages)

    def test_invalid_bounds(self):
        for values in ({"page": 0}, {"page": 1000001}, {"page_size": 0}, {"page_size": 101}):
            with self.assertRaises(ValidationError):
                PageParams(**values)
        with self.assertRaises(ValueError):
            Page[int].from_results([1, 2], 2, PageParams(page_size=1))

    def test_error_serializes_identifiers(self):
        identifier = uuid4()
        response = error_response(404, "Missing", {"id": identifier})
        self.assertEqual(response.status_code, 404)
        self.assertIn(str(identifier), response.body.decode())
