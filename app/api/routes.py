from flask import Blueprint, current_app, jsonify, request, session, url_for
from flask_login import current_user
from sqlalchemy.orm import defer, joinedload, load_only, selectinload

from ..auth.decorators import admin_required, login_required
from ..extensions import db
from ..main.routes import _similar_reports
from ..models import Report, ReportPhoto, User
from ..services.analytics import dashboard_payload
from ..services.classifier import classify_report

api_bp = Blueprint("api", __name__)


def _csrf_valid():
    token = request.headers.get("X-CSRFToken") or request.form.get("csrf_token")
    return bool(token and token == session.get("csrf_token"))


@api_bp.get("/stats")
def stats():
    return jsonify(dashboard_payload())


@api_bp.get("/reports")
def reports():
    # Public map payload is deliberately anonymized. Private details require ownership.
    query = Report.query.options(load_only(
        Report.id, Report.tracking_code, Report.category, Report.latitude,
        Report.longitude, Report.status, Report.urgency_score, Report.created_at,
    )).order_by(Report.created_at.desc())
    if request.args.get("status"):
        query = query.filter_by(status=request.args["status"])
    if request.args.get("category"):
        query = query.filter_by(category=request.args["category"])
    return jsonify({"reports": [{"id": item.id, "tracking_code": item.tracking_code, "category": item.category, "latitude": item.latitude, "longitude": item.longitude, "status": item.status, "status_label": item.status_label, "urgency_score": item.urgency_score, "images": []} for item in query.limit(500).all()]})


@api_bp.get("/admin/reports")
@admin_required
def admin_reports():
    """Return the private, map-ready report payload for administrators.

    The public map intentionally receives an anonymized payload. The admin
    map needs the protected detail and photo routes as well, so it must not
    reuse that public contract or expose database paths directly.
    """
    query = Report.query.options(load_only(
        Report.id, Report.tracking_code, Report.title, Report.category,
        Report.latitude, Report.longitude, Report.address_text, Report.village,
        Report.status, Report.urgency_score, Report.created_at, Report.updated_at,
        Report.photo_path, Report.photo_width, Report.photo_height,
    ), selectinload(Report.photos).load_only(
        ReportPhoto.id, ReportPhoto.photo_path, ReportPhoto.photo_display_path,
    )).order_by(Report.created_at.desc())
    if request.args.get("status"):
        query = query.filter_by(status=request.args["status"])
    if request.args.get("category"):
        query = query.filter_by(category=request.args["category"])

    payload = []
    for item in query.limit(500).all():
        images = []
        photo_url = None
        photo_display_url = None
        photo_items = item.photos
        if photo_items:
            for photo in photo_items:
                try:
                    image_url = url_for("admin.report_photo", report_id=item.id, photo_id=photo.id, variant="display")
                    images.append(image_url)
                    if photo_url is None:
                        photo_url = url_for("admin.report_photo", report_id=item.id, photo_id=photo.id, variant="original")
                        photo_display_url = image_url
                except Exception:
                    current_app.logger.exception("admin_report_photo_url_failed report_id=%s photo_id=%s", item.id, photo.id)
        elif item.photo_path:
            try:
                photo_url = url_for("admin.report_photo", report_id=item.id, variant="original")
                photo_display_url = url_for("admin.report_photo", report_id=item.id, variant="display")
                images.append(photo_display_url)
            except Exception:
                current_app.logger.exception("admin_report_photo_url_failed report_id=%s", item.id)
        payload.append({
            "id": item.id,
            "tracking_code": item.tracking_code,
            "title": item.title,
            "category": item.category,
            "latitude": item.latitude,
            "longitude": item.longitude,
            "address_text": item.address_text,
            "village": item.village,
            "status": item.status,
            "status_label": item.status_label,
            "urgency_score": item.urgency_score,
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "updated_at": item.updated_at.isoformat() if item.updated_at else None,
            "detail_url": url_for("admin.report_detail", report_id=item.id),
            "photo_url": photo_url,
            "photo_display_url": photo_display_url,
            "images": images,
            "photo_width": item.photo_width,
            "photo_height": item.photo_height,
        })
    return jsonify({"reports": payload})


@api_bp.get("/admin/reports/<int:report_id>")
@admin_required
def admin_report_detail(report_id):
    """Return one report with a stable, admin-authorized photo URL array."""
    try:
        item = Report.query.options(
            defer(Report.photo_blob),
            defer(Report.photo_display_blob),
            joinedload(Report.user).load_only(User.id, User.username, User.email, User.full_name),
            selectinload(Report.photos).load_only(
                ReportPhoto.id, ReportPhoto.photo_path, ReportPhoto.photo_display_path,
            ),
        ).filter_by(id=report_id).first()
        if item is None:
            return jsonify({"error": "Raportimi nuk u gjet.", "images": []}), 404

        payload = item.to_dict(include_private=True)
        images = []
        photo_url = None
        photo_display_url = None
        photo_items = item.photos
        if photo_items:
            for photo in photo_items:
                try:
                    image_url = url_for("admin.report_photo", report_id=item.id, photo_id=photo.id, variant="display")
                    images.append(image_url)
                    if photo_url is None:
                        photo_url = url_for("admin.report_photo", report_id=item.id, photo_id=photo.id, variant="original")
                        photo_display_url = image_url
                except Exception:
                    current_app.logger.exception("admin_report_photo_url_failed report_id=%s photo_id=%s", item.id, photo.id)
        elif item.photo_path:
            try:
                photo_url = url_for("admin.report_photo", report_id=item.id, variant="original")
                photo_display_url = url_for("admin.report_photo", report_id=item.id, variant="display")
                images.append(photo_display_url)
            except Exception:
                current_app.logger.exception("admin_report_photo_url_failed report_id=%s", item.id)
        payload.update({
            "images": images,
            "photo_url": photo_url,
            "photo_display_url": photo_display_url,
            "detail_url": url_for("admin.report_detail", report_id=item.id),
        })
        return jsonify(payload)
    except Exception:
        db.session.rollback()
        current_app.logger.exception("admin_report_detail_failed report_id=%s", report_id)
        return jsonify({"error": "Detajet e raportimit nuk mund të ngarkoheshin.", "images": []}), 500


@api_bp.get("/my-reports")
@login_required
def my_reports():
    payload = []
    for item in Report.query.options(
        defer(Report.photo_blob),
        defer(Report.photo_display_blob),
        selectinload(Report.photos).load_only(
            ReportPhoto.id, ReportPhoto.photo_path, ReportPhoto.photo_display_path,
        ),
    ).filter_by(user_id=current_user.id).order_by(Report.created_at.desc()).all():
        report = item.to_dict()
        # Always point the citizen map/history back to the protected route.
        # Stored absolute URLs may refer to an old host after a deployment.
        if item.photos:
            images = []
            original_urls = []
            for photo in item.photos:
                try:
                    images.append(url_for("main.report_photo", tracking_code=item.tracking_code, photo_id=photo.id, variant="display"))
                    original_urls.append(url_for("main.report_photo", tracking_code=item.tracking_code, photo_id=photo.id, variant="original"))
                except Exception:
                    current_app.logger.exception("citizen_report_photo_url_failed report_id=%s photo_id=%s", item.id, photo.id)
            report["images"] = images
            report["photo_url"] = original_urls[0] if original_urls else None
            report["photo_display_url"] = images[0] if images else None
        elif item.photo_path:
            report["photo_url"] = url_for("main.report_photo", tracking_code=item.tracking_code, variant="original")
            report["photo_display_url"] = url_for("main.report_photo", tracking_code=item.tracking_code, variant="display")
            report["images"] = [report["photo_display_url"]]
        else:
            report["images"] = []
        payload.append(report)
    return jsonify({"reports": payload})


@api_bp.post("/classify")
def classify():
    payload = request.get_json(silent=True) or {}
    return jsonify(classify_report(payload.get("title", ""), payload.get("description", "")))


@api_bp.post("/similar")
@login_required
def similar():
    if not _csrf_valid():
        return jsonify({"error": "CSRF token i pavlefshëm"}), 400
    payload = request.get_json(silent=True) or {}
    result = classify_report(payload.get("title", ""), payload.get("description", ""))
    items = _similar_reports(payload.get("title", ""), payload.get("description", ""), payload.get("category") or result["category"], payload.get("latitude"), payload.get("longitude"))
    items = [item for item in items if item.user_id == current_user.id]
    return jsonify({"reports": [{"tracking_code": item.tracking_code, "title": item.title, "category": item.category, "status": item.status, "status_label": item.status_label} for item in items]})


@api_bp.get("/dashboard")
@admin_required
def dashboard():
    return jsonify(dashboard_payload())
