"""Focused regression checks for request-boundary failures."""
import unittest

from app import create_app


class RequestBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config.update(TESTING=True)

    def test_classify_accepts_null_json_fields(self):
        response = self.app.test_client().post(
            "/api/classify",
            json={"title": None, "description": None},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("category", response.get_json())

    def test_classify_accepts_non_string_json_fields(self):
        response = self.app.test_client().post(
            "/api/classify",
            json={"title": 123, "description": False},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("clean_title", response.get_json())


if __name__ == "__main__":
    unittest.main()
