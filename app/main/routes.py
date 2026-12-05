import hashlib
import json
import math
import os
import uuid
from datetime import UTC, datetime
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    Response,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
)
from flask_login import current_user
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import defer, load_only, selectinload

from analytics.duplicates import haversine_m
from analytics.urgency import urgency_score

from ..auth.decorators import login_required, session_is_valid
from .. import log_database_error
from ..extensions import db
from ..models import (
    CATEGORIES,
    Message,
    Report,
    ReportPhoto,
    ReportPhoto,
    ReportStatusHistory,
    SETTLEMENTS,
    Upvote,
    User,
)
from ..services.analytics import dashboard_payload, invalidate_dashboard_cache
from ..services.classifier import classify_report
from ..services.photos import delete_photo, find_photo, save_photo

main_bp = Blueprint("main", __name__)
_boundary_geometry = None
MAX_REPORT_PHOTOS = 5


def csrf_valid():
    return request.form.get("csrf_token") == session.get("csrf_token") or request.headers.get("X-CSRFToken") == session.get("csrf_token")


def _local_referrer(fallback):
    referrer = request.referrer
    if not referrer:
        return fallback
    parsed = urlsplit(referrer)
    if parsed.scheme or parsed.netloc:
        if parsed.scheme not in {"http", "https"} or parsed.netloc != request.host:
            return fallback
    if not parsed.path.startswith("/") or parsed.path.startswith("//"):
        return fallback
    return referrer


def _boundary_contains(lat, lng):
    # The GeoJSON boundary reaches east to ~21.516 and north to ~42.444.
    # Keep the envelope wide enough for all villages; the polygon below is
    # still the source of truth whenever Shapely and the GeoJSON are present.
    if not (42.22 <= lat <= 42.45 and 21.14 <= lng <= 21.52):
        return False
    global _boundary_geometry
    if _boundary_geometry is None:
        try:
            from shapely.geometry import GeometryCollection, Point, shape
            path = os.path.join(current_app.root_path, "static", "data", "viti_boundary.geojson")
            with open(path, encoding="utf-8") as boundary_file:
                payload = json.load(boundary_file)
            shapes = [shape(feature["geometry"]) for feature in payload.get("features", []) if feature.get("geometry")]
            _boundary_geometry = shapes[0] if len(shapes) == 1 else GeometryCollection(shapes)
        except Exception:
            _boundary_geometry = False
    if _boundary_geometry:
        from shapely.geometry import Point
        point = Point(lng, lat)
        return _boundary_geometry.contains(point) or _boundary_geometry.touches(point)
    return True


def _coords():
    try:
        lat = float(request.form.get("latitude")) if request.form.get("latitude") else None
        lng = float(request.form.get("longitude")) if request.form.get("longitude") else None
    except (TypeError, ValueError):
        return None, None, "Koordinatat nuk janë të vlefshme."
    if (lat is None) != (lng is None):
        return None, None, "Zgjidhni pikën në hartë ose plotësoni të dyja koordinatat."
    if lat is None and lng is None:
        return None, None, "Zgjidhni një pikë në hartë para se ta dërgoni raportimin."
    if lat is not None and (not math.isfinite(lat) or not math.isfinite(lng)):
        return None, None, "Koordinatat nuk janë të vlefshme."
    if lat is not None and not _boundary_contains(lat, lng):
        return lat, lng, "Kjo pikë duket jashtë kufijve të Komunës së Vitisë."
    return lat, lng, None


def _save_photo(uploaded):
    max_upload_mb = current_app.config.get("MAX_UPLOAD_MB", current_app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024))
    max_bytes = max_upload_mb * 1024 * 1024
    asset, error = save_photo(uploaded, current_app.config["UPLOAD_FOLDER"], max_bytes)
    return (asset.original_path if asset else None), error


def _save_photo_details(uploaded):
    max_upload_mb = current_app.config.get("MAX_UPLOAD_MB", current_app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024))
    max_bytes = max_upload_mb * 1024 * 1024
    return save_photo(uploaded, current_app.config["UPLOAD_FOLDER"], max_bytes)


def _photo_blobs(asset):
    if not asset:
        return None, None
    folder = Path(current_app.config["UPLOAD_FOLDER"])
    original = folder / (asset.source_path or asset.original_path)
    display = folder / asset.display_path
    return original.read_bytes(), display.read_bytes()


def _photo_blob_response(item, variant):
    blob = item.photo_display_blob if variant == "display" else item.photo_blob
    if not blob and variant == "display":
        blob = item.photo_blob
    if not blob:
        return None
    if variant == "display":
        mime = "image/png"
    else:
        suffix = Path(item.photo_source_path or item.photo_path or "").suffix.lower()
        mime = {".heic": "image/heic", ".heif": "image/heif"}.get(suffix, item.photo_mime or "application/octet-stream")
    return Response(blob, mimetype=mime)


def _photo_location(photo_path):
    """Find a stored photo in the current or legacy upload directory."""
    return find_photo(photo_path, current_app.config["UPLOAD_FOLDER"], os.path.join(current_app.root_path, "static", "uploads"))


def _photo_url(endpoint, **values):
    path = url_for(endpoint, **values)
    base_url = current_app.config.get("PUBLIC_BASE_URL", "")
    return f"{base_url}{path}" if base_url else url_for(endpoint, _external=True, **values)


def _similar_reports(title, description, category, lat=None, lng=None, exclude_id=None):
    try:
        lat = float(lat) if lat not in (None, "") else None
        lng = float(lng) if lng not in (None, "") else None
    except (TypeError, ValueError):
        lat, lng = None, None
    text = f"{title} {description}".lower()
    matches = []
    reports = Report.query.options(load_only(
        Report.id, Report.user_id, Report.tracking_code, Report.title,
        Report.description, Report.category, Report.latitude, Report.longitude,
        Report.status,
    )).filter(Report.status != "rejected").order_by(Report.created_at.desc()).limit(250).all()
    for item in reports:
        if exclude_id and item.id == exclude_id:
            continue
        distance = haversine_m(lat, lng, item.latitude, item.longitude) if None not in (lat, lng, item.latitude, item.longitude) else 999999
        similarity = SequenceMatcher(None, text, f"{item.title} {item.description}".lower()).ratio()
        if (category == item.category and distance <= 180) or similarity >= .48:
            matches.append((0 if category == item.category else 1, distance, -similarity, item))
    matches.sort(key=lambda row: (row[0], row[1], row[2]))
    return [item for _, _, _, item in matches[:4]]


@main_bp.get("/")
def index():
    if current_user.is_authenticated and current_user.role == "admin" and session_is_valid():
        return redirect(url_for("admin.dashboard"))
    data = dashboard_payload()
    # Landing-page cards never disclose another user's private report details.
    reports = Report.query.filter_by(user_id=current_user.id).order_by(Report.created_at.desc()).limit(4).all() if current_user.is_authenticated else []
    return render_template("index.html", data=data, reports=reports)


@main_bp.get("/login")
def login_alias():
    return redirect(url_for("auth.login", next=request.args.get("next", "")))


@main_bp.get("/register")
def register_alias():
    return redirect(url_for("auth.register", next=request.args.get("next", "")))


@main_bp.get("/dashboard")
@login_required
def user_dashboard():
    if current_user.role == "admin":
        return redirect(url_for("admin.dashboard"))
    reports = Report.query.filter_by(user_id=current_user.id).order_by(Report.updated_at.desc(), Report.created_at.desc()).limit(6).all()
    unread = Message.query.filter_by(recipient_id=current_user.id, is_read=False).count()
    return render_template("dashboard.html", reports=reports, unread_count=unread)


@main_bp.route("/profili", methods=["GET", "POST"])
@login_required
def profile():
    if current_user.role == "admin":
        return redirect(url_for("admin.dashboard"))
    error = None
    if request.method == "POST":
        if not csrf_valid():
            error = "Sesioni skadoi. Rifresko faqen dhe provo përsëri."
        else:
            full_name = " ".join(request.form.get("full_name", "").split())
            email = request.form.get("email", "").strip().lower()
            if len(full_name) < 2:
                error = "Emri duhet të ketë të paktën 2 karaktere."
            elif "@" not in email or len(email) > 180:
                error = "Shkruaj një email të vlefshëm."
            elif User.query.filter(User.email == email, User.id != current_user.id).first():
                error = "Ky email përdoret nga një llogari tjetër."
            else:
                current_user.full_name = full_name
                current_user.email = email
                db.session.commit()
                flash("Profili u përditësua.", "success")
                return redirect(url_for("main.profile"))
    return render_template("profile.html", error=error)


@main_bp.route("/mesazhet", methods=["GET"])
@login_required
def messages():
    if current_user.role == "admin":
        return redirect(url_for("admin.dashboard"))
    reports = Report.query.filter_by(user_id=current_user.id).order_by(Report.updated_at.desc(), Report.created_at.desc()).all()
    thread_messages = Message.query.join(Report).filter(Report.user_id == current_user.id).order_by(Message.created_at.asc()).all()
    unread = [message for message in thread_messages if message.recipient_id == current_user.id and not message.is_read]
    for message in unread:
        message.is_read = True
    if unread:
        db.session.commit()
    threads = {report.id: {"report": report, "messages": []} for report in reports}
    for message in thread_messages:
        threads.setdefault(message.report_id, {"report": message.report, "messages": []})["messages"].append(message)
    return render_template("messages.html", threads=list(threads.values()))


@main_bp.get("/njoftimet")
@login_required
def notifications():
    return redirect(url_for("main.messages"))


@main_bp.post("/mesazhet/<int:report_id>")
@login_required
def send_user_message(report_id):
    if current_user.role == "admin":
        abort(403)
    wants_json = request.headers.get("X-Requested-With") == "XMLHttpRequest" or "application/json" in request.headers.get("Accept", "")

    def failure(message, status=400):
        if wants_json:
            return jsonify({"ok": False, "error": message}), status
        flash(message, "error")
        return redirect(url_for("main.messages"))

    if not csrf_valid():
        return failure("Sesioni skadoi. Rifresko faqen dhe provo përsëri.")
    report = Report.query.filter_by(id=report_id, user_id=current_user.id).first_or_404()
    body = " ".join(request.form.get("body", "").split())
    if not body:
        return failure("Shkruaj një mesazh para se ta dërgosh.")
    admin = User.query.filter_by(role="admin").order_by(User.id.asc()).first()
    if not admin:
        return failure("Administrata nuk është konfiguruar ende.", 503)
    message = Message(report_id=report.id, sender_id=current_user.id, recipient_id=admin.id, body=body[:4000])
    db.session.add(message)
    db.session.commit()
    if wants_json:
        return jsonify({
            "ok": True,
            "message": {
                "body": message.body,
                "sender": "Ti",
                "created_at": message.created_at.strftime("%d.%m.%Y · %H:%M"),
            },
        }), 201
    flash("Mesazhi u dërgua.", "success")
    return redirect(url_for("main.messages"))


@main_bp.get("/logo.png")
def logo():
    return send_file(os.path.join(current_app.root_path, os.pardir, "navbar.png"), mimetype="image/png", max_age=86400)


@main_bp.get("/language/<locale>")
def set_language(locale):
    if locale in {"sq", "en"}:
        session["locale"] = locale
    return redirect(_local_referrer(url_for("main.index")))


@main_bp.route("/raporto", methods=["GET", "POST"])
@login_required
def report():
    if current_user.role == "admin":
        abort(403)
    if request.method == "POST":
        wants_json = request.headers.get("X-Requested-With") == "XMLHttpRequest" or "application/json" in request.headers.get("Accept", "")

        def failure(message, status=422):
            if wants_json:
                return jsonify({"ok": False, "error": message}), status
            flash(message, "error")
            return render_template("report.html", form=request.form), (503 if status >= 500 else 200)

        if not csrf_valid():
            return failure("Sesioni i formularit skadoi. Rifresko faqen dhe provo përsëri.", 400)
        if request.form.get("website", "").strip():
            return redirect(url_for("main.index"))
        title = " ".join(request.form.get("title", "").split())
        description = " ".join(request.form.get("description", "").split())
        address = " ".join(request.form.get("address_text", "").split())
        village = " ".join(request.form.get("village", "").split())
        if not (5 <= len(title) <= 180) or not (15 <= len(description) <= 2000) or not address or len(address) > 220 or village not in SETTLEMENTS:
            return failure("Plotëso titullin, përshkrimin, vendbanimin dhe adresën me vlera të vlefshme.")
        lat, lng, coordinate_error = _coords()
        if coordinate_error:
            return failure(coordinate_error)
        photo_assets = []
        try:
            analysis = classify_report(title, description)
            category = request.form.get("category", "").strip()
            if category not in CATEGORIES:
                category = analysis["category"]
            uploaded_photos = [photo for photo in request.files.getlist("photos") if photo and photo.filename]
            if not uploaded_photos:
                legacy_photo = request.files.get("photo")
                uploaded_photos = [legacy_photo] if legacy_photo and legacy_photo.filename else []
            if len(uploaded_photos) > MAX_REPORT_PHOTOS:
                return failure(f"Mund të bashkëngjitësh deri në {MAX_REPORT_PHOTOS} fotografi.")
            max_upload_bytes = current_app.config.get("MAX_UPLOAD_MB", 10) * 1024 * 1024
            total_upload_bytes = 0
            for uploaded_photo in uploaded_photos:
                uploaded_photo.stream.seek(0, 2)
                total_upload_bytes += uploaded_photo.stream.tell()
                uploaded_photo.stream.seek(0)
            if total_upload_bytes > max_upload_bytes:
                return failure(f"Fotografitë duhet të jenë gjithsej më të vogla se {max_upload_bytes // (1024 * 1024)} MB.")
            for uploaded_photo in uploaded_photos:
                asset, photo_error = _save_photo_details(uploaded_photo)
                if photo_error:
                    for saved_asset in photo_assets:
                        delete_photo(saved_asset, current_app.config["UPLOAD_FOLDER"])
                    return failure(photo_error)
                if asset:
                    photo_assets.append(asset)
            photo_asset = photo_assets[0] if photo_assets else None
            photo_blobs = [_photo_blobs(asset) for asset in photo_assets]
            photo_blob, photo_display_blob = photo_blobs[0] if photo_blobs else (None, None)
            similar = _similar_reports(title, description, category, lat, lng)
            item = Report(user_id=current_user.id, tracking_code=f"VC-{datetime.now(UTC).year}-{uuid.uuid4().hex[:8].upper()}", title=title, description=description, category=category, category_confidence=analysis["confidence"], latitude=lat, longitude=lng, address_text=address, village=village, photo_path=photo_asset.original_path if photo_asset else None, photo_display_path=photo_asset.display_path if photo_asset else None, photo_source_path=photo_asset.source_path if photo_asset else None, photo_width=photo_asset.width if photo_asset else None, photo_height=photo_asset.height if photo_asset else None, photo_mime=photo_asset.mime_type if photo_asset else None, photo_blob=photo_blob, photo_display_blob=photo_display_blob, status="pending", urgency_score=urgency_score(category, f"{title} {description}"), duplicate_of=similar[0].id if similar else None)
            db.session.add(item)
            db.session.flush()
            item.tracking_code = f"VC-{datetime.now(UTC).year}-{item.id:05d}"
            for asset, (original_blob, display_blob) in zip(photo_assets, photo_blobs):
                db.session.add(ReportPhoto(
                    report_id=item.id,
                    photo_path=asset.original_path,
                    photo_display_path=asset.display_path,
                    photo_source_path=asset.source_path,
                    photo_width=asset.width,
                    photo_height=asset.height,
                    photo_mime=asset.mime_type,
                    photo_blob=original_blob,
                    photo_display_blob=display_blob,
                ))
            if photo_asset:
                item.photo_url = _photo_url("main.report_photo", tracking_code=item.tracking_code, variant="original")
                item.photo_display_url = _photo_url("main.report_photo", tracking_code=item.tracking_code, variant="display")
            db.session.add(ReportStatusHistory(report_id=item.id, new_status="pending", changed_by=current_user.id, note="Raport i pranuar nga qytetari"))
            db.session.commit()
        except Exception:
            db.session.rollback()
            for saved_asset in photo_assets:
                delete_photo(saved_asset, current_app.config["UPLOAD_FOLDER"])
            current_app.logger.exception("report_submission_failed user_id=%s photo_count=%s", current_user.id, len(photo_assets))
            return failure("Raportimi nuk u ruajt. Provo përsëri pas pak.", 503)
        invalidate_dashboard_cache()
        if wants_json:
            return jsonify({"ok": True, "redirect": url_for("main.report_success", tracking_code=item.tracking_code)}), 201
        return redirect(url_for("main.report_success", tracking_code=item.tracking_code))
    return render_template("report.html", form={})


@main_bp.get("/raporto/sukses/<tracking_code>")
@login_required
def report_success(tracking_code):
    item = Report.query.filter_by(tracking_code=tracking_code.upper()).first_or_404()
    if item.user_id != current_user.id and current_user.role != "admin":
        abort(403)
    return render_template("report_success.html", report=item)


@main_bp.route("/ndiq", methods=["GET", "POST"])
@login_required
def track():
    if request.method == "POST":
        if not csrf_valid():
            flash("Sesioni skadoi. Provo përsëri.", "error")
            return redirect(url_for("main.track"))
        code = request.form.get("tracking_code", "").strip().upper()
        if code:
            return redirect(url_for("main.report_detail", tracking_code=code))
    return render_template("track.html")


@main_bp.get("/raporto/<tracking_code>")
@login_required
def report_detail(tracking_code):
    item = Report.query.options(
        defer(Report.photo_blob),
        defer(Report.photo_display_blob),
        selectinload(Report.photos).load_only(
            ReportPhoto.id,
            ReportPhoto.photo_path,
            ReportPhoto.photo_display_path,
            ReportPhoto.photo_width,
            ReportPhoto.photo_height,
        ),
    ).filter_by(tracking_code=tracking_code.upper()).first_or_404()
    if item.user_id != current_user.id and current_user.role != "admin":
        abort(403)
    comments = [comment for comment in item.comments if comment.is_public]
    similar = [candidate for candidate in _similar_reports(item.title, item.description, item.category, item.latitude, item.longitude, item.id) if candidate.user_id == current_user.id]
    return render_template("report_detail.html", report=item, comments=comments, similar=similar)


@main_bp.get("/raporto/<tracking_code>/foto")
@main_bp.get("/raporto/<tracking_code>/foto/<int:photo_id>")
@login_required
def report_photo(tracking_code, photo_id=None):
    query = Report.query
    if photo_id is not None:
        query = query.options(load_only(Report.id, Report.user_id, Report.tracking_code))
    item = query.filter_by(tracking_code=tracking_code.upper()).first_or_404()
    if item.user_id != current_user.id and current_user.role != "admin":
        abort(403)
    if photo_id is not None:
        photo = ReportPhoto.query.filter_by(id=photo_id, report_id=item.id).first_or_404()
    else:
        photo = item
        if not item.photo_blob and not item.photo_display_blob:
            photo = ReportPhoto.query.filter_by(report_id=item.id).order_by(ReportPhoto.id.asc()).first() or item
    if not photo.photo_path and not photo.photo_blob and not photo.photo_display_blob:
        return render_template("errors/404.html"), 404
    variant = request.args.get("variant", "original").lower()
    if variant not in {"original", "display"}:
        variant = "original"
    blob_response = _photo_blob_response(photo, variant)
    if blob_response:
        return blob_response
    requested_path = (
        photo.photo_display_path
        if variant == "display"
        else (photo.photo_source_path or photo.photo_path)
    )
    location = _photo_location(requested_path) or _photo_location(photo.photo_path)
    if not location:
        return render_template("errors/404.html"), 404
    directory, filename = location
    response = send_from_directory(str(directory), filename)
    if variant != "display":
        source_mime = {
            ".heic": "image/heic",
            ".heif": "image/heif",
        }.get(Path(filename).suffix.lower(), photo.photo_mime)
        if source_mime:
            response.mimetype = source_mime
    return response


@main_bp.get("/raportet-e-mia")
@login_required
def my_reports():
    reports = Report.query.filter_by(user_id=current_user.id).order_by(Report.created_at.desc()).all()
    return render_template("my_reports.html", reports=reports)


@main_bp.post("/raporto/<int:report_id>/upvote")
@login_required
def upvote(report_id):
    if not csrf_valid():
        return jsonify({"error": "CSRF token i pavlefshëm"}), 400
    item = Report.query.with_for_update().filter_by(id=report_id).first_or_404()
    if item.user_id != current_user.id and current_user.role != "admin":
        return jsonify({"error": "Nuk ke qasje në këtë raportim."}), 403
    voter_key = hashlib.sha256(f"{report_id}:{request.remote_addr or current_user.id}".encode()).hexdigest()
    if Upvote.query.filter_by(report_id=report_id, voter_key=voter_key).first():
        return jsonify({"ok": False, "upvotes": item.upvotes, "message": "E ke mbështetur tashmë këtë raportim."})
    item.upvotes = (item.upvotes or 0) + 1
    db.session.add(Upvote(report_id=report_id, voter_key=voter_key))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        item = db.get_or_404(Report, report_id)
        return jsonify({"ok": False, "upvotes": item.upvotes, "message": "E ke mbështetur tashmë këtë raportim."})
    invalidate_dashboard_cache()
    return jsonify({"ok": True, "upvotes": item.upvotes})


@main_bp.get("/harta")
def public_map():
    return render_template("map.html")


@main_bp.get("/statistika")
def public_stats():
    admin_view = current_user.is_authenticated and current_user.role == "admin" and session_is_valid()
    return render_template("stats.html", data=dashboard_payload(), admin_layout=admin_view)


@main_bp.get("/rreth-nesh")
def about():
    return render_template("about.html")


@main_bp.get("/kontakt")
def legacy_contact_redirect():
    """Keep old bookmarks working without restoring the public contact page."""
    return redirect(url_for("main.faq"))


@main_bp.get("/pyetje-te-shpeshta")
def faq():
    return render_template("faq.html")


@main_bp.get("/favicon.png")
def favicon():
    return send_file(
        os.path.join(current_app.root_path, os.pardir, "favicon.png"),
        mimetype="image/png",
        max_age=86400,
    )


@main_bp.get("/manifest.json")
def manifest():
    return send_file(current_app.root_path + "/static/manifest.json", mimetype="application/manifest+json")


@main_bp.get("/site.webmanifest")
def site_webmanifest():
    return send_file(current_app.root_path + "/static/manifest.json", mimetype="application/manifest+json")


@main_bp.get("/sw.js")
def service_worker():
    return send_file(current_app.root_path + "/static/sw.js", mimetype="application/javascript")


@main_bp.get("/health")
def health():
    try:
        with db.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        database = "connected"
    except Exception as error:
        database = "unavailable"
        db.session.rollback()
        log_database_error(current_app, error, stage="health")
    return jsonify({"status": "ok" if database == "connected" else "degraded", "service": "VitiaConnect", "database": database}), (200 if database == "connected" else 503)
