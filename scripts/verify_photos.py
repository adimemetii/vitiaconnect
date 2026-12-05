"""Verify citizen photo submission through the protected admin image endpoint."""

from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from app.extensions import db
from app.models import Report, User, UserSession


def _authenticate(client, user_id, token):
    with client.session_transaction() as state:
        state["_user_id"] = str(user_id)
        state["_fresh"] = True
        state["user_id"] = user_id
        state["db_session_token"] = token
        state["csrf_token"] = "photo-verification-csrf"


def main():
    with TemporaryDirectory(prefix="vitiaconnect-photo-check-") as upload_dir:
        class VerificationConfig:
            TESTING = True
            SECRET_KEY = "local-photo-verification-only"
            SQLALCHEMY_DATABASE_URI = "sqlite://"
            SQLALCHEMY_TRACK_MODIFICATIONS = False
            SQLALCHEMY_ENGINE_OPTIONS = {}
            UPLOAD_FOLDER = Path(upload_dir)
            MAX_UPLOAD_MB = 10
            MAX_CONTENT_LENGTH = 10 * 1024 * 1024 + 512 * 1024
            SESSION_HOURS = 8

        app = create_app(VerificationConfig)
        with app.app_context():
            db.create_all()
            citizen = User(
                username="photo-citizen",
                email="photo-citizen@example.test",
                full_name="Photo Citizen",
                role="user",
                password_hash="unused",
            )
            admin = User(
                username="photo-admin",
                email="photo-admin@example.test",
                full_name="Photo Admin",
                role="admin",
                password_hash="unused",
            )
            db.session.add_all([citizen, admin])
            db.session.flush()
            citizen_id, admin_id = citizen.id, admin.id
            citizen_token, admin_token = "photo-citizen-token", "photo-admin-token"
            expires_at = datetime.now(UTC) + timedelta(hours=1)
            db.session.add_all([
                UserSession(user_id=citizen_id, session_token=citizen_token, expires_at=expires_at),
                UserSession(user_id=admin_id, session_token=admin_token, expires_at=expires_at),
            ])
            db.session.commit()

        citizen_client = app.test_client()
        _authenticate(citizen_client, citizen_id, citizen_token)
        sample_photos = []
        for index, color in enumerate(((18, 112, 176), (177, 83, 44)), start=1):
            sample = BytesIO()
            Image.new("RGB", (16, 12), color=color).save(sample, format="JPEG")
            sample.seek(0)
            sample_photos.append((sample, f"sample-{index}.jpg"))
        submitted = citizen_client.post(
            "/raporto",
            data={
                "csrf_token": "photo-verification-csrf",
                "title": "Ndriçimi publik nuk punon",
                "description": "Llamba pranë shkollës nuk punon prej disa ditësh.",
                "village": "Viti",
                "address_text": "Pranë shkollës",
                "latitude": "42.321",
                "longitude": "21.361",
                "category": "Ndriçim publik",
                "photos": sample_photos,
            },
            headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"},
        )
        assert submitted.status_code == 201, submitted.get_data(as_text=True)
        tracking_code = submitted.get_json()["redirect"].rsplit("/", 1)[-1]
        citizen_detail = citizen_client.get(f"/raporto/{tracking_code}")
        assert citizen_detail.status_code == 200
        assert citizen_detail.data.count(b"data-photo-image") == 2
        my_reports = citizen_client.get("/api/my-reports")
        own_report = next(item for item in my_reports.get_json()["reports"] if item["tracking_code"] == tracking_code)
        assert len(own_report["images"]) == 2
        print(f"1/5 citizen upload, report, and gallery: PASS ({tracking_code})")

        with app.app_context():
            report_id = Report.query.filter_by(tracking_code=tracking_code).one().id
            no_photo_report = Report(
                user_id=citizen_id,
                tracking_code="VC-2026-NOPHOTO",
                title="Raportim pa fotografi",
                description="Raportim verifikues pa bashkëngjitje fotografie.",
                category="Tjetër",
                village="Viti",
                address_text="Pranë shkollës",
            )
            db.session.add(no_photo_report)
            db.session.commit()
            no_photo_report_id = no_photo_report.id
        admin_client = app.test_client()
        _authenticate(admin_client, admin_id, admin_token)
        detail = admin_client.get(f"/api/admin/reports/{report_id}")
        assert detail.status_code == 200, detail.get_data(as_text=True)
        images = detail.get_json()["images"]
        assert isinstance(images, list) and len(images) == 2, images
        print(f"2/5 admin report detail: PASS ({len(images)} image URL)")

        for image_url in images:
            response = admin_client.get(image_url)
            assert response.status_code == 200, f"{image_url}: HTTP {response.status_code}"
            assert response.mimetype.startswith("image/"), response.mimetype
        print("3/5 image URLs return HTTP 200 and image/*: PASS")

        map_feed = admin_client.get("/api/admin/reports")
        assert map_feed.status_code == 200
        map_report = next(
            item for item in map_feed.get_json()["reports"]
            if item["id"] == report_id
        )
        assert map_report["images"] == images
        html_detail = admin_client.get(map_report["detail_url"])
        assert html_detail.status_code == 200, f"HTTP {html_detail.status_code}"
        assert html_detail.data.count(b"data-photo-lightbox-trigger") == len(images)
        no_photo_detail = admin_client.get(f"/api/admin/reports/{no_photo_report_id}")
        assert no_photo_detail.status_code == 200
        assert no_photo_detail.get_json()["images"] == []
        missing_detail = admin_client.get("/api/admin/reports/2147483647")
        assert missing_detail.status_code == 404
        assert missing_detail.get_json()["images"] == []
        print("4/5 no-photo and missing-report responses: PASS")
        print("5/5 admin map-detail destination: PASS")


if __name__ == "__main__":
    main()
