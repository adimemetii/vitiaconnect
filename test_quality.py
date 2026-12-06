"""Isolated application-quality tests; they never touch the configured MySQL database."""
from io import BytesIO
from pathlib import Path
import re
import tempfile
import unittest
from urllib.parse import urlsplit

from PIL import Image
from werkzeug.datastructures import FileStorage

from analytics.duplicates import duplicate_score
from app import create_app
from app.extensions import db
from app.main.routes import _boundary_contains, _save_photo, _save_photo_details, _similar_reports
from app.models import Report, ReportStatusHistory, User
from app.services.classifier import classify_report


class TestConfig:
    TESTING = True
    SECRET_KEY = "quality-test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {}
    UPLOAD_FOLDER = Path(tempfile.mkdtemp(prefix="vitiaconnect-test-uploads-"))
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    SESSION_HOURS = 8
    ADMIN_USERNAME = "admin"
    ADMIN_PASSWORD = "admini123"
    ADMIN_EMAIL = "admin@test.local"
    SMTP_HOST = ""


class QualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(TestConfig)
        cls.app_context = cls.app.app_context()
        cls.app_context.push()
        db.create_all()
        cls.admin = User(username="admin", email="admin@test.local", full_name="Administrator", role="admin")
        cls.admin.set_password("admini123")
        cls.user = User(username="citizen", email="citizen@test.local", full_name="Qytetar Test", role="user")
        cls.user.set_password("citizen123")
        db.session.add_all([cls.admin, cls.user])
        db.session.commit()

    @classmethod
    def tearDownClass(cls):
        db.session.remove()
        db.engine.dispose()
        cls.app_context.pop()

    def csrf(self, client, path="/auth/login"):
        response = client.get(path)
        self.assertEqual(response.status_code, 200)
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def login(self, username="admin", password="admini123"):
        client = self.app.test_client()
        token = self.csrf(client)
        response = client.post("/auth/login", data={"csrf_token": token, "identity": username, "password": password})
        self.assertEqual(response.status_code, 302)
        return client

    def test_classifier_returns_public_category(self):
        result = classify_report("Llamba e rrugës", "Ndriçimi publik nuk punon pranë shkollës.")
        self.assertIn("category", result)
        self.assertIn("confidence", result)
        self.assertGreaterEqual(result["confidence"], 0)

    def test_duplicate_detection_scores_nearby_same_category(self):
        first = type("ReportStub", (), {"latitude": 42.3228, "longitude": 21.2744, "category": "Gropa në rrugë", "title": "Gropë në rrugë", "description": "Gropë e madhe pranë shkollës"})()
        second = type("ReportStub", (), {"latitude": 42.3230, "longitude": 21.2745, "category": "Gropa në rrugë", "title": "Gropë në rrugë", "description": "Gropë e madhe pranë shkollës"})()
        result = duplicate_score(first, second)
        self.assertTrue(result["is_duplicate"])
        self.assertLess(result["distance_m"], 120)

    def test_point_in_polygon_accepts_vitia_and_rejects_outside(self):
        self.assertTrue(_boundary_contains(42.321, 21.361))
        self.assertTrue(_boundary_contains(42.34, 21.45))
        self.assertFalse(_boundary_contains(42.10, 21.00))

    def test_upload_validates_real_image_and_rewrites_filename(self):
        stream = BytesIO()
        Image.new("RGB", (32, 24), "#9FA1FF").save(stream, format="PNG")
        stream.seek(0)
        filename, error = _save_photo(FileStorage(stream=stream, filename="evidence.png"))
        self.assertIsNone(error)
        self.assertRegex(filename, r"^[a-f0-9]{32}\.png$")
        self.assertTrue((TestConfig.UPLOAD_FOLDER / filename).exists())

    def test_upload_preserves_original_and_auto_orients_display_copy(self):
        stream = BytesIO()
        image = Image.new("RGB", (20, 40), "#9FA1FF")
        exif = Image.Exif()
        exif[274] = 6
        image.save(stream, format="JPEG", exif=exif)
        original_bytes = stream.getvalue()
        stream.seek(0)

        asset, error = _save_photo_details(FileStorage(stream=stream, filename="phone.jpg"))
        self.assertIsNone(error)
        self.assertEqual((TestConfig.UPLOAD_FOLDER / asset.original_path).read_bytes(), original_bytes)
        with Image.open(TestConfig.UPLOAD_FOLDER / asset.display_path) as display:
            self.assertEqual(display.size, (40, 20))
        self.assertEqual((asset.width, asset.height), (40, 20))

    def test_admin_login_and_status_transition(self):
        report = Report(user_id=self.user.id, tracking_code="VC-2026-TEST1", title="Problem rruge", description="Përshkrim i mjaftueshëm për test.", category="Gropa në rrugë", village="Viti", address_text="Qendër", status="pending", urgency_score=40)
        db.session.add(report)
        db.session.commit()
        db.session.add(ReportStatusHistory(report_id=report.id, new_status="pending", changed_by=self.user.id, note="Fillim"))
        db.session.commit()
        client = self.login()
        response = client.get(f"/admin/raportimet/{report.id}")
        self.assertEqual(response.status_code, 200)
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match)
        response = client.post(f"/admin/raportimet/{report.id}/status", data={"csrf_token": match.group(1).decode(), "status": "in_review", "note": "U shqyrtua"})
        self.assertEqual(response.status_code, 302)
        db.session.expire_all()
        refreshed = db.session.get(Report, report.id)
        self.assertEqual(refreshed.status, "in_review")
        self.assertEqual(refreshed.history[-1].new_status, "in_review")

    def test_admin_can_delete_report(self):
        report = Report(user_id=self.user.id, tracking_code="VC-2026-DELETE", title="Raport për fshirje", description="Përshkrim i mjaftueshëm për test.", category="Tjetër", village="Viti", address_text="Qendër")
        db.session.add(report)
        db.session.commit()
        db.session.add(ReportStatusHistory(report_id=report.id, new_status="pending", changed_by=self.user.id, note="Fillim"))
        db.session.commit()

        client = self.login()
        detail = client.get(f"/admin/raportimet/{report.id}")
        csrf_token = re.search(rb'name="csrf_token" value="([^"]+)"', detail.data).group(1).decode()
        response = client.post(f"/admin/raportimet/{report.id}/delete", data={"csrf_token": csrf_token})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"].split("?")[0], "/admin/dashboard")
        self.assertIsNone(db.session.get(Report, report.id))
        self.assertEqual(ReportStatusHistory.query.filter_by(report_id=report.id).count(), 0)

    def test_admin_can_view_report_photo(self):
        stream = BytesIO()
        Image.new("RGB", (24, 24), "#9FA1FF").save(stream, format="PNG")
        stream.seek(0)
        asset, error = _save_photo_details(FileStorage(stream=stream, filename="admin-photo-test.png"))
        self.assertIsNone(error)
        report = Report(user_id=self.user.id, tracking_code="VC-2026-PHOTO", title="Raport me foto", description="Përshkrim i mjaftueshëm për foton.", category="Tjetër", village="Viti", address_text="Qendër", photo_path=asset.original_path, photo_display_path=asset.display_path, photo_width=asset.width, photo_height=asset.height, photo_mime=asset.mime_type, status="pending")
        db.session.add(report)
        db.session.commit()

        client = self.login()
        detail = client.get(f"/admin/raportimet/{report.id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(f"/admin/raportimet/{report.id}/foto".encode(), detail.data)
        self.assertIn(f"/admin/raportimet/{report.id}/foto?variant=original".encode(), detail.data)
        original = client.get(f"/admin/raportimet/{report.id}/foto?variant=original")
        self.assertEqual(original.status_code, 200)
        self.assertEqual(original.data, (TestConfig.UPLOAD_FOLDER / asset.original_path).read_bytes())
        photo = client.get(f"/admin/raportimet/{report.id}/foto")
        self.assertEqual(photo.status_code, 200)
        self.assertEqual(photo.mimetype, "image/png")
        display = client.get(f"/admin/raportimet/{report.id}/foto?variant=display")
        self.assertEqual(display.status_code, 200)
        self.assertEqual(display.mimetype, "image/png")
        original.close()
        display.close()
        photo.close()

        report.photo_url = "https://old-vitiaconnect.example/raporto/VC-2026-PHOTO/foto"
        report.photo_display_url = "https://old-vitiaconnect.example/raporto/VC-2026-PHOTO/foto?variant=display"
        db.session.commit()
        detail = client.get(f"/admin/raportimet/{report.id}")
        self.assertEqual(detail.status_code, 200)
        self.assertNotIn(b"old-vitiaconnect.example", detail.data)
        self.assertIn(f"/admin/raportimet/{report.id}/foto?variant=original".encode(), detail.data)

    def test_report_submission_json_persists_absolute_photo_urls(self):
        client = self.login("citizen", "citizen123")
        report_page = client.get("/raporto")
        self.assertIn(b'action="/raporto"', report_page.data)
        csrf_token = re.search(rb'name="csrf_token" value="([^"]+)"', report_page.data).group(1).decode()
        stream = BytesIO()
        Image.new("RGB", (40, 24), "#9FA1FF").save(stream, format="PNG")
        stream.seek(0)
        response = client.post(
            "/raporto",
            data={
                "csrf_token": csrf_token,
                "title": "Raportim test me foto",
                "description": "Ky eshte nje pershkrim i mjaftueshem per testim.",
                "village": "Viti",
                "address_text": "Qendra",
                "latitude": "42.321000",
                "longitude": "21.361000",
                "category": "Tjetër",
                "photo": (stream, "test-submit.png"),
            },
            headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 201)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        created = Report.query.filter_by(title="Raportim test me foto", user_id=self.user.id).order_by(Report.id.desc()).first()
        self.assertIsNotNone(created)
        self.assertTrue(created.photo_blob)
        self.assertTrue(created.photo_display_blob)
        self.assertTrue(created.photo_url.startswith("http://localhost/raporto/"))
        self.assertTrue(created.photo_display_url.startswith("http://localhost/raporto/"))
        original = client.get(urlsplit(created.photo_url).path + "?" + urlsplit(created.photo_url).query)
        display = client.get(urlsplit(created.photo_display_url).path + "?" + urlsplit(created.photo_display_url).query)
        self.assertEqual(original.status_code, 200)
        self.assertEqual(display.status_code, 200)
        original.close()
        display.close()
        (TestConfig.UPLOAD_FOLDER / created.photo_path).unlink()
        (TestConfig.UPLOAD_FOLDER / created.photo_display_path).unlink()
        persisted_original = client.get(urlsplit(created.photo_url).path + "?" + urlsplit(created.photo_url).query)
        persisted_display = client.get(urlsplit(created.photo_display_url).path + "?" + urlsplit(created.photo_display_url).query)
        self.assertEqual(persisted_original.status_code, 200)
        self.assertEqual(persisted_display.status_code, 200)
        persisted_original.close()
        persisted_display.close()

    def test_unauthenticated_admin_is_redirected(self):
        response = self.app.test_client().get("/admin/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/auth/login", response.headers["Location"])

    def test_admin_map_feed_is_private_and_contains_protected_photo_urls(self):
        public_response = self.app.test_client().get("/api/admin/reports")
        self.assertEqual(public_response.status_code, 302)
        client = self.login()
        response = client.get("/api/admin/reports")
        self.assertEqual(response.status_code, 200)
        reports = response.get_json()["reports"]
        self.assertTrue(reports)
        with_photo = next((item for item in reports if item["photo_display_url"]), None)
        self.assertIsNotNone(with_photo)
        self.assertIn("/admin/raportimet/", with_photo["photo_display_url"])
        self.assertIn("variant=display", with_photo["photo_display_url"])

    def test_admin_dashboard_filters_by_area_and_shows_resolution_metrics(self):
        in_area = Report(user_id=self.user.id, tracking_code="VC-2026-AREA1", title="Raporti Vitisë", description="Përshkrim i mjaftueshëm për test.", category="Tjetër", village="Viti", address_text="Qendër", status="pending")
        outside_area = Report(user_id=self.user.id, tracking_code="VC-2026-AREA2", title="Raporti Kllokotit", description="Përshkrim i mjaftueshëm për test.", category="Tjetër", village="Kllokot", address_text="Qendër", status="in_progress")
        db.session.add_all([in_area, outside_area])
        db.session.commit()

        response = self.login().get("/admin/dashboard?village=Viti")
        self.assertEqual(response.status_code, 200)
        table = response.get_data(as_text=True).split('<div class="admin-table-wrap">', 1)[1].split("</table>", 1)[0]
        self.assertIn("VC-2026-AREA1", table)
        self.assertNotIn("VC-2026-AREA2", table)
        self.assertIn("Koha mesatare e zgjidhjes".encode(), response.data)
        self.assertIn("Të reja".encode(), response.data)
        self.assertIn("Në proces".encode(), response.data)

    def test_admin_can_assign_report_to_department(self):
        report = Report(user_id=self.user.id, tracking_code="VC-2026-DEPT1", title="Problem komunal", description="Përshkrim i mjaftueshëm për test.", category="Tjetër", village="Viti", address_text="Qendër")
        db.session.add(report)
        db.session.commit()
        client = self.login()
        detail = client.get(f"/admin/raportimet/{report.id}")
        csrf_token = re.search(rb'name="csrf_token" value="([^"]+)"', detail.data).group(1).decode()

        updated = client.post(
            f"/admin/raportimet/{report.id}/department",
            data={"csrf_token": csrf_token, "department": "  Shërbimet   Publike  "},
        )
        self.assertEqual(updated.status_code, 302)
        db.session.refresh(report)
        self.assertEqual(report.department, "Shërbimet Publike")

    def test_report_submission_requires_a_map_coordinate(self):
        client = self.login("citizen", "citizen123")
        report_page = client.get("/raporto")
        csrf_token = re.search(rb'name="csrf_token" value="([^"]+)"', report_page.data).group(1).decode()
        response = client.post("/raporto", data={
            "csrf_token": csrf_token,
            "title": "Raport pa lokacion",
            "description": "Ky raport nuk ka nje pike harte te zgjedhur.",
            "village": "Viti",
            "address_text": "Qendra",
            "category": "Tjetër",
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("Zgjidhni një pikë në hartë", response.get_data(as_text=True))

    def test_admin_bulk_status_transition(self):
        reports = [
            Report(user_id=self.user.id, tracking_code="VC-2026-BULK1", title="Problem një", description="Përshkrim i mjaftueshëm për test.", category="Tjetër", village="Viti", address_text="Qendër", status="pending"),
            Report(user_id=self.user.id, tracking_code="VC-2026-BULK2", title="Problem dy", description="Përshkrim i mjaftueshëm për test.", category="Tjetër", village="Viti", address_text="Qendër", status="pending"),
        ]
        db.session.add_all(reports)
        db.session.commit()
        client = self.login()
        dashboard = client.get("/admin/dashboard")
        csrf_token = re.search(rb'name="csrf_token" value="([^"]+)"', dashboard.data).group(1).decode()
        response = client.post("/admin/raportimet/bulk-status", data={"csrf_token": csrf_token, "status": "in_review", "report_ids": [str(item.id) for item in reports]})
        self.assertEqual(response.status_code, 302)
        for item in reports:
            db.session.expire_all()
            refreshed = db.session.get(Report, item.id)
            self.assertEqual(refreshed.status, "in_review")

    def test_similar_reports_are_found_for_duplicate_flow(self):
        first = Report(user_id=self.user.id, tracking_code="VC-2026-TEST2", title="Mbeturina", description="Kosh i mbushur pranë rrugës kryesore.", category="Mbeturina/Ndotje", village="Viti", address_text="Rruga kryesore", latitude=42.3228, longitude=21.2744, status="pending")
        db.session.add(first)
        db.session.commit()
        results = _similar_reports("Mbeturina", "Kosh i mbushur pranë rrugës kryesore.", "Mbeturina/Ndotje", 42.3229, 21.2745)
        self.assertTrue(any(item.tracking_code == "VC-2026-TEST2" for item in results))

    def test_report_submission_validates_boundary_and_creates_tracking_code(self):
        client = self.login("citizen", "citizen123")
        report_page = client.get("/raporto")
        csrf_token = re.search(rb'name="csrf_token" value="([^"]+)"', report_page.data).group(1).decode()
        payload = {
            "csrf_token": csrf_token,
            "title": "Gropë pranë shkollës",
            "description": "Ka një gropë të madhe që rrezikon kalimtarët.",
            "village": "Viti",
            "address_text": "Rruga e shkollës",
            "latitude": "42.321000",
            "longitude": "21.361000",
            "category": "Gropa në rrugë",
        }
        response = client.post("/raporto", data=payload)
        self.assertEqual(response.status_code, 302)
        created = Report.query.filter_by(title=payload["title"], user_id=self.user.id).order_by(Report.id.desc()).first()
        self.assertIsNotNone(created)
        self.assertRegex(created.tracking_code, r"^VC-20\d{2}-\d{5}$")

        payload["csrf_token"] = csrf_token
        payload["latitude"] = "42.100000"
        payload["longitude"] = "21.000000"
        rejected = client.post("/raporto", data=payload)
        self.assertEqual(rejected.status_code, 200)
        self.assertIn("jashtë kufijve", rejected.get_data(as_text=True))

    def test_similar_api_requires_csrf_for_authenticated_requests(self):
        client = self.login("citizen", "citizen123")
        report_page = client.get("/raporto")
        csrf_token = re.search(rb'<meta name="csrf-token" content="([^"]+)"', report_page.data).group(1).decode()
        payload = {"title": "Mbeturina", "description": "Kosh i mbushur pranë rrugës.", "category": "Mbeturina/Ndotje"}
        self.assertEqual(client.post("/api/similar", json=payload).status_code, 400)
        response = client.post("/api/similar", json=payload, headers={"X-CSRFToken": csrf_token})
        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
