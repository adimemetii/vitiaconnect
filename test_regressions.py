"""Focused regression checks for request-boundary failures."""
import unittest
from io import BytesIO

from werkzeug.datastructures import FileStorage

from app import create_app
from app.main.routes import _save_photo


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

    def test_photo_upload_rejects_fake_image_bytes(self):
        with self.app.app_context():
            filename, error = _save_photo(
                FileStorage(stream=BytesIO(b"not an image"), filename="report.png")
            )
        self.assertIsNone(filename)
        self.assertIn("nuk është një imazh i vlefshëm", error)


if __name__ == "__main__":
    unittest.main()
