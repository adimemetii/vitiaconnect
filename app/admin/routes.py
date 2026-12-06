import csv
import io
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    make_response,
    redirect,
    render_template,
    Response,
    request,
    send_from_directory,
    session,
    url_for,
)
from sqlalchemy import func
from sqlalchemy.orm import defer, joinedload, load_only, selectinload

from ..auth.decorators import admin_required
from ..extensions import db
from ..models import (
    STATUS_LABELS,
    STATUSES,
    ActivityLog,
    Comment,
    Message,
    Report,
    ReportPhoto,
    ReportStatusHistory,
    SETTLEMENTS,
    User,
)
from ..services.analytics import dashboard_payload, invalidate_dashboard_cache
from ..services.photos import find_photo

admin_bp = Blueprint("admin", __name__)

ACTION_LABELS = {
    "status_change": "Statusi u ndryshua",
    "report_deleted": "Raportimi u fshi",
    "bulk_status_change": "Statuset u ndryshuan në grup",
    "message_sent": "Mesazh i dërguar",
    "note_added": "Shënim i shtuar",
}


def _csrf_ok():
    return request.form.get("csrf_token") == session.get("csrf_token") or request.headers.get("X-CSRFToken") == session.get("csrf_token")


def _admin_back_url(fallback):
    referrer = request.referrer
    if not referrer:
        return fallback
    parsed = urlsplit(referrer)
    if parsed.scheme or parsed.netloc:
        if parsed.scheme not in {"http", "https"} or parsed.netloc != request.host:
            return fallback
    if parsed.path != "/admin" and not parsed.path.startswith("/admin/"):
        return fallback
    return referrer


def _log(action, details=""):
    db.session.add(ActivityLog(admin_id=session.get("user_id"), action=action, details=details, ip=request.remote_addr))


def _photo_location(photo_path):
    """Return the directory and safe filename for a stored report photo.

    New uploads live outside the static directory. The second location keeps
    older records readable after the upload directory was moved for security.
    """
    return find_photo(photo_path, current_app.config["UPLOAD_FOLDER"], Path(current_app.root_path) / "static" / "uploads")


def _delete_report_photo_files(report):
    """Remove filesystem copies belonging to a deleted report."""
    paths = {report.photo_path, report.photo_display_path, report.photo_source_path}
    paths.update(
        path
        for photo in report.photos
        for path in (photo.photo_path, photo.photo_display_path, photo.photo_source_path)
    )
    for path in paths:
        location = _photo_location(path)
        if not location:
            continue
        directory, filename = location
        try:
            (Path(directory) / filename).unlink()
        except OSError:
            current_app.logger.warning("Could not remove report photo %s", filename)


def _export_rows():
    rows = []
    for item in Report.query.options(joinedload(Report.user)).order_by(Report.created_at.desc()).all():
        rows.append({
            "ID": item.id,
            "Kodi": item.tracking_code,
            "Përdoruesi": item.user.username if item.user else "",
            "Titulli": item.title,
            "Kategoria": item.category,
            "Statusi": item.status_label,
            "Urgjenca": item.urgency_score,
            "Krijuar": item.created_at.isoformat() if item.created_at else "",
        })
    return rows


@admin_bp.get("/login")
def login():
    return redirect(url_for("auth.login", next=request.args.get("next", url_for("admin.dashboard"))))


@admin_bp.get("/logout")
def logout():
    return redirect(url_for("auth.logout"))


@admin_bp.get("/")
@admin_required
def root():
    return redirect(url_for("admin.dashboard"))


@admin_bp.get("/dashboard")
@admin_required
def dashboard():
    status = request.args.get("status", "")
    category = request.args.get("category", "")
    village = request.args.get("village", "")
    username = request.args.get("user", "")
    search = request.args.get("q", "").strip()
    date_from = request.args.get("date_from", "")
    date_to = request.args.get("date_to", "")
    page_number = max(request.args.get("page", 1, type=int), 1)
    sort = request.args.get("sort", "created_at")
    direction = request.args.get("direction", "desc")
    sort_columns = {"id": Report.id, "created_at": Report.created_at, "status": Report.status, "category": Report.category, "updated_at": Report.updated_at}
    sort_column = sort_columns.get(sort, Report.created_at)
    query = Report.query.options(
        load_only(Report.id, Report.user_id, Report.tracking_code, Report.title, Report.category, Report.photo_path, Report.status, Report.urgency_score, Report.created_at, Report.updated_at),
        joinedload(Report.user).load_only(User.id, User.username, User.full_name),
        selectinload(Report.photos).load_only(ReportPhoto.id),
    )
    if status:
        query = query.filter_by(status=status)
    if category:
        query = query.filter_by(category=category)
    if village:
        query = query.filter_by(village=village)
    if username:
        query = query.join(User).filter(User.username == username)
    if search:
        query = query.filter((Report.tracking_code.ilike(f"%{search}%")) | (Report.title.ilike(f"%{search}%")) | (Report.id == int(search) if search.isdigit() else Report.id.is_(None)))
    if date_from:
        try:
            query = query.filter(Report.created_at >= datetime.fromisoformat(date_from))
        except ValueError:
            pass
    if date_to:
        try:
            query = query.filter(Report.created_at <= datetime.fromisoformat(date_to).replace(hour=23, minute=59, second=59))
        except ValueError:
            pass
    query = query.order_by(sort_column.asc() if direction == "asc" else sort_column.desc())
    users = User.query.order_by(User.username.asc()).all()
    total = query.order_by(None).with_entities(func.count(Report.id)).scalar() or 0
    pagination = query.paginate(page=page_number, per_page=20, error_out=False, count=False)
    pagination.total = total
    return render_template("admin/dashboard.html", admin_layout=True, data=dashboard_payload(), reports=pagination.items, pagination=pagination, selected_status=status, selected_category=category, selected_village=village, settlements=SETTLEMENTS, selected_user=username, search=search, date_from=date_from, date_to=date_to, users=users, selected_sort=sort, selected_direction=direction)


@admin_bp.get("/raportimet")
@admin_required
def reports():
    # Keep old bookmarks working while consolidating reports into Pasqyra.
    return redirect(url_for("admin.dashboard"), code=301)


@admin_bp.get("/harta")
@admin_required
def map_view():
    return render_template("admin/map.html", admin_layout=True)


@admin_bp.get("/raportimet/<int:report_id>")
@admin_required
def report_detail(report_id):
    report = Report.query.options(
        defer(Report.photo_blob),
        defer(Report.photo_display_blob),
        joinedload(Report.user),
        selectinload(Report.photos).load_only(
            ReportPhoto.id,
            ReportPhoto.photo_path,
            ReportPhoto.photo_display_path,
            ReportPhoto.photo_source_path,
            ReportPhoto.photo_width,
            ReportPhoto.photo_height,
        ),
    ).filter(Report.id == report_id).first_or_404()
    return render_template("admin/report_detail.html", admin_layout=True, report=report)


@admin_bp.get("/raportimet/<int:report_id>/foto")
@admin_bp.get("/raportimet/<int:report_id>/foto/<int:photo_id>")
@admin_required
def report_photo(report_id, photo_id=None):
    if photo_id is None:
        item = db.get_or_404(Report, report_id)
        photo = item
        if not item.photo_blob and not item.photo_display_blob:
            photo = ReportPhoto.query.filter_by(report_id=item.id).order_by(ReportPhoto.id.asc()).first() or item
    else:
        item = Report.query.options(load_only(Report.id)).filter_by(id=report_id).first_or_404()
        photo = ReportPhoto.query.filter_by(id=photo_id, report_id=item.id).first_or_404()
    variant = request.args.get("variant", "display").lower()
    if variant not in {"original", "display"}:
        variant = "display"
    blob = photo.photo_display_blob if variant == "display" else photo.photo_blob
    if not blob and variant == "display":
        blob = photo.photo_blob
    if blob:
        if variant == "display":
            mime = "image/png"
        else:
            suffix = Path(photo.photo_source_path or photo.photo_path or "").suffix.lower()
            mime = {".heic": "image/heic", ".heif": "image/heif"}.get(suffix, photo.photo_mime or "application/octet-stream")
        return Response(blob, mimetype=mime)
    requested_path = (
        photo.photo_display_path
        if variant == "display"
        else (photo.photo_source_path or photo.photo_path)
    )
    location = _photo_location(requested_path) or _photo_location(photo.photo_path)
    if not location:
        abort(404)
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


@admin_bp.post("/raportimet/<int:report_id>/status")
@admin_required
def update_status(report_id):
    if not _csrf_ok():
        return jsonify({"error": "CSRF token i pavlefshëm"}), 400
    item = db.get_or_404(Report, report_id)
    new_status = request.form.get("status", "").strip()
    if new_status not in STATUSES:
        return jsonify({"error": "Status i pavlefshëm"}), 400
    old_status = item.status
    if old_status == new_status:
        if request.is_json or request.headers.get("Accept", "").startswith("application/json"):
            return jsonify({"ok": True, "report": item.to_dict(include_private=True), "message": "Statusi është tashmë i njëjtë."})
        flash("Statusi është tashmë i njëjtë.", "warning")
        return redirect(_admin_back_url(url_for("admin.report_detail", report_id=item.id)))
    item.status = new_status
    item.updated_at = datetime.now(UTC)
    note = request.form.get("note", "Përditësim nga administrata").strip()[:500]
    db.session.add(ReportStatusHistory(report_id=item.id, old_status=old_status, new_status=new_status, changed_by=session["user_id"], note=note))
    if item.user_id != session.get("user_id"):
        db.session.add(Message(report_id=item.id, sender_id=session["user_id"], recipient_id=item.user_id, body=f"Statusi i raportimit {item.tracking_code} u ndryshua në: {STATUS_LABELS[new_status]}. {note}".strip()))
    _log("status_change", f"{item.tracking_code}: {old_status} → {new_status}")
    db.session.commit()
    invalidate_dashboard_cache()
    from ..services.notifications import send_status_email
    send_status_email(item)
    if request.is_json or request.headers.get("Accept", "").startswith("application/json"):
        return jsonify({"ok": True, "report": item.to_dict(include_private=True)})
    flash(f"Statusi u ndryshua në “{STATUS_LABELS[new_status]}”.", "success")
    return redirect(_admin_back_url(url_for("admin.report_detail", report_id=item.id)))


@admin_bp.post("/raportimet/<int:report_id>/delete")
@admin_required
def delete_report(report_id):
    if not _csrf_ok():
        flash("Sesioni skadoi. Rifresko faqen dhe provo përsëri.", "error")
        return redirect(url_for("admin.dashboard"))

    item = Report.query.options(selectinload(Report.photos)).filter_by(id=report_id).first_or_404()
    tracking_code = item.tracking_code
    title = item.title

    # Preserve reports that reference this one as a possible duplicate.
    for duplicate in item.duplicates:
        duplicate.duplicate_of = None

    _log("report_deleted", f"{tracking_code}: {title}")
    db.session.delete(item)
    db.session.commit()
    _delete_report_photo_files(item)
    invalidate_dashboard_cache()
    flash(f"Raportimi {tracking_code} u fshi.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.post("/raportimet/<int:report_id>/department")
@admin_required
def assign_department(report_id):
    if not _csrf_ok():
        flash("Sesioni skadoi. Rifresko faqen dhe provo përsëri.", "error")
        return redirect(_admin_back_url(url_for("admin.report_detail", report_id=report_id)))
    department = " ".join(request.form.get("department", "").split())
    if len(department) > 120:
        flash("Emri i departamentit nuk mund të jetë më i gjatë se 120 karaktere.", "error")
        return redirect(_admin_back_url(url_for("admin.report_detail", report_id=report_id)))
    item = db.get_or_404(Report, report_id)
    item.department = department or None
    _log("department_assigned", f"{item.tracking_code}: {department or 'Pa caktim'}")
    db.session.commit()
    flash("Departamenti u përditësua.", "success")
    return redirect(_admin_back_url(url_for("admin.report_detail", report_id=item.id)))


@admin_bp.post("/raportimet/bulk-status")
@admin_required
def bulk_status():
    if not _csrf_ok():
        flash("Sesioni skadoi. Rifresko faqen dhe provo përsëri.", "error")
        return redirect(_admin_back_url(url_for("admin.dashboard")))
    new_status = request.form.get("status", "").strip()
    if new_status not in STATUSES:
        flash("Status i pavlefshëm.", "error")
        return redirect(_admin_back_url(url_for("admin.dashboard")))
    ids = []
    for value in request.form.getlist("report_ids"):
        try:
            ids.append(int(value))
        except (TypeError, ValueError):
            continue
    if not ids:
        flash("Zgjidh të paktën një raportim.", "warning")
        return redirect(_admin_back_url(url_for("admin.dashboard")))
    changed = 0
    for item in Report.query.filter(Report.id.in_(ids)).all():
        old_status = item.status
        if old_status == new_status:
            continue
        item.status = new_status
        item.updated_at = datetime.now(UTC)
        db.session.add(ReportStatusHistory(report_id=item.id, old_status=old_status, new_status=new_status, changed_by=session["user_id"], note="Përditësim në grup nga administrata"))
        if item.user_id != session.get("user_id"):
            db.session.add(Message(report_id=item.id, sender_id=session["user_id"], recipient_id=item.user_id, body=f"Statusi i raportimit {item.tracking_code} u ndryshua në: {STATUS_LABELS[new_status]}."))
        _log("bulk_status_change", f"{item.tracking_code}: {old_status} → {new_status}")
        changed += 1
    db.session.commit()
    invalidate_dashboard_cache()
    flash(f"{changed} raportime u përditësuan.", "success" if changed else "warning")
    return redirect(_admin_back_url(url_for("admin.dashboard")))


@admin_bp.post("/raportimet/<int:report_id>/message")
@admin_required
def send_message(report_id):
    wants_json = request.headers.get("X-Requested-With") == "XMLHttpRequest" or "application/json" in request.headers.get("Accept", "")
    fallback = url_for("admin.report_detail", report_id=report_id)

    def failure(message, status=400):
        if wants_json:
            return jsonify({"ok": False, "error": message}), status
        flash(message, "error")
        return redirect(_admin_back_url(fallback))

    if not _csrf_ok():
        return failure("Sesioni skadoi.")
    item = db.get_or_404(Report, report_id)
    body = " ".join(request.form.get("body", "").split())
    if not body:
        return failure("Shkruaj një mesazh.")

    message = Message(report_id=item.id, sender_id=session["user_id"], recipient_id=item.user_id, body=body[:4000])
    db.session.add(message)
    _log("message_sent", f"Mesazh te {item.tracking_code}")
    db.session.commit()
    if wants_json:
        sender = db.session.get(User, session.get("user_id"))
        return jsonify({
            "ok": True,
            "message": {
                "body": message.body,
                "sender": (sender.full_name or sender.username) if sender else "Ti",
                "created_at": message.created_at.strftime("%d.%m.%Y · %H:%M"),
            },
        }), 201
    flash("Mesazhi u dërgua.", "success")
    return redirect(_admin_back_url(fallback))


@admin_bp.post("/raportimet/<int:report_id>/note")
@admin_required
def add_note(report_id):
    if not _csrf_ok():
        flash("Sesioni skadoi.", "error")
        return redirect(_admin_back_url(url_for("admin.report_detail", report_id=report_id)))
    text = request.form.get("text", "").strip()
    if text:
        db.session.add(Comment(report_id=report_id, admin_id=session["user_id"], text=text[:2000], is_public=request.form.get("is_public") == "1"))
        _log("note_added", f"Shënim te raportimi #{report_id}")
        db.session.commit()
        flash("Shënimi u ruajt.", "success")
    return redirect(_admin_back_url(url_for("admin.report_detail", report_id=report_id)))


@admin_bp.get("/aktiviteti")
@admin_required
def activity():
    return render_template("admin/activity.html", admin_layout=True, logs=ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(150).all(), action_labels=ACTION_LABELS)


@admin_bp.get("/export.csv")
@admin_required
def export_csv():
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    rows = _export_rows()
    writer.writerow(list(rows[0].keys()) if rows else ["ID", "Kodi", "Përdoruesi", "Titulli", "Kategoria", "Statusi", "Urgjenca", "Krijuar"])
    writer.writerows([list(row.values()) for row in rows])
    response = make_response("\ufeff" + output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=vitiaconnect-raportime.csv"
    return response


@admin_bp.get("/export.xlsx")
@admin_required
def export_xlsx():
    try:
        import pandas as pd
    except ImportError:
        return jsonify({"error": "Eksporti Excel kërkon paketën openpyxl."}), 503
    output = io.BytesIO()
    try:
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            pd.DataFrame(_export_rows()).to_excel(writer, index=False, sheet_name="Raportimet")
    except ImportError:
        return jsonify({"error": "Eksporti Excel kërkon paketën openpyxl."}), 503
    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    response.headers["Content-Disposition"] = "attachment; filename=vitiaconnect-raportime.xlsx"
    return response


@admin_bp.get("/export.pdf")
@admin_required
def export_pdf():
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Spacer, Table, TableStyle, Paragraph
    except ImportError:
        return jsonify({"error": "Eksporti PDF kërkon paketën reportlab."}), 503
    output = io.BytesIO()
    document = SimpleDocTemplate(output, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    rows = _export_rows()
    headers = ["ID", "Kodi", "Përdoruesi", "Titulli", "Kategoria", "Statusi", "Urgjenca", "Krijuar"]
    data = [headers] + [[str(row.get(key, ""))[:80] for key in headers] for row in rows]
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#9FA1FF")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#1E1F3B")),
        ("GRID", (0, 0), (-1, -1), .25, colors.HexColor("#DCE0F0")),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    document.build([Paragraph("VitiaConnect · Raportimet", styles["Title"]), Spacer(1, 12), table])
    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = "attachment; filename=vitiaconnect-raportime.pdf"
    return response
