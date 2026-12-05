from flask import Blueprint, jsonify, request, session, url_for
from flask_login import current_user
from sqlalchemy.orm import defer, load_only

from ..auth.decorators import admin_required, login_required
from ..main.routes import _similar_reports
from ..models import Report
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
    return jsonify({"reports": [{"id": item.id, "tracking_code": item.tracking_code, "category": item.category, "latitude": item.latitude, "longitude": item.longitude, "status": item.status, "status_label": item.status_label, "urgency_score": item.urgency_score} for item in query.limit(500).all()]})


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
    )).order_by(Report.created_at.desc())
    if request.args.get("status"):
        query = query.filter_by(status=request.args["status"])
    if request.args.get("category"):
        query = query.filter_by(category=request.args["category"])

    payload = []
    for item in query.limit(500).all():
        has_photo = bool(item.photo_path)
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
            "photo_url": url_for("admin.report_photo", report_id=item.id, variant="original") if has_photo else None,
            "photo_display_url": url_for("admin.report_photo", report_id=item.id, variant="display") if has_photo else None,
            "photo_width": item.photo_width,
            "photo_height": item.photo_height,
        })
    return jsonify({"reports": payload})


@api_bp.get("/my-reports")
@login_required
def my_reports():
    payload = []
    for item in Report.query.options(defer(Report.photo_blob), defer(Report.photo_display_blob)).filter_by(user_id=current_user.id).order_by(Report.created_at.desc()).all():
        report = item.to_dict()
        # Always point the citizen map/history back to the protected route.
        # Stored absolute URLs may refer to an old host after a deployment.
        if item.photo_path:
            report["photo_url"] = url_for("main.report_photo", tracking_code=item.tracking_code, variant="original")
            report["photo_display_url"] = url_for("main.report_photo", tracking_code=item.tracking_code, variant="display")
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
