import csv
import io
import subprocess
import sys
from datetime import datetime, timezone
from urllib.parse import urlsplit

from flask import Blueprint, current_app, flash, jsonify, make_response, redirect, render_template, request, session, url_for
from sqlalchemy import func
from sqlalchemy.orm import joinedload, load_only

from ..auth.decorators import admin_required
from ..extensions import db
from ..models import ActivityLog, Comment, Message, Report, ReportStatusHistory, STATUS_LABELS, STATUSES, User
from ..services.analytics import dashboard_payload

admin_bp = Blueprint("admin", __name__)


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
        load_only(Report.id, Report.user_id, Report.tracking_code, Report.title, Report.category, Report.status, Report.urgency_score, Report.created_at, Report.updated_at),
        joinedload(Report.user).load_only(User.id, User.username, User.full_name),
    )
    if status:
        query = query.filter_by(status=status)
    if category:
        query = query.filter_by(category=category)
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
    return render_template("admin/dashboard.html", admin_layout=True, data=dashboard_payload(), reports=pagination.items, pagination=pagination, selected_status=status, selected_category=category, selected_user=username, search=search, date_from=date_from, date_to=date_to, users=users, selected_sort=sort, selected_direction=direction)


@admin_bp.get("/raportimet")
@admin_required
def reports():
    return dashboard()


@admin_bp.get("/harta")
@admin_required
def map_view():
    return render_template("admin/map.html", admin_layout=True)


@admin_bp.get("/raportimet/<int:report_id>")
@admin_required
def report_detail(report_id):
    return render_template("admin/report_detail.html", admin_layout=True, report=Report.query.get_or_404(report_id))


@admin_bp.post("/raportimet/<int:report_id>/status")
@admin_required
def update_status(report_id):
    if not _csrf_ok():
        return jsonify({"error": "CSRF token i pavlefshëm"}), 400
    item = Report.query.get_or_404(report_id)
    new_status = request.form.get("status", "").strip()
    if new_status not in STATUSES:
        return jsonify({"error": "Status i pavlefshëm"}), 400
    old_status = item.status
    item.status = new_status
    item.updated_at = datetime.now(timezone.utc)
    note = request.form.get("note", "Përditësim nga administrata").strip()[:500]
    db.session.add(ReportStatusHistory(report_id=item.id, old_status=old_status, new_status=new_status, changed_by=session["user_id"], note=note))
    if item.user_id != session.get("user_id"):
        db.session.add(Message(report_id=item.id, sender_id=session["user_id"], recipient_id=item.user_id, body=f"Statusi i raportimit {item.tracking_code} u ndryshua në: {STATUS_LABELS[new_status]}. {note}".strip()))
    _log("status_change", f"{item.tracking_code}: {old_status} → {new_status}")
    db.session.commit()
    from ..services.notifications import send_status_email
    send_status_email(item)
    if request.is_json or request.headers.get("Accept", "").startswith("application/json"):
        return jsonify({"ok": True, "report": item.to_dict(include_private=True)})
    flash(f"Statusi u ndryshua në “{STATUS_LABELS[new_status]}”.", "success")
    return redirect(_admin_back_url(url_for("admin.report_detail", report_id=item.id)))


@admin_bp.post("/raportimet/<int:report_id>/message")
@admin_required
def send_message(report_id):
    if not _csrf_ok():
        flash("Sesioni skadoi.", "error")
        return redirect(_admin_back_url(url_for("admin.report_detail", report_id=report_id)))
    item = Report.query.get_or_404(report_id)
    body = " ".join(request.form.get("body", "").split())
    if body:
        db.session.add(Message(report_id=item.id, sender_id=session["user_id"], recipient_id=item.user_id, body=body[:4000]))
        _log("message_sent", f"Mesazh te {item.tracking_code}")
        db.session.commit()
        flash("Mesazhi u dërgua.", "success")
    else:
        flash("Shkruaj një mesazh.", "error")
    return redirect(_admin_back_url(url_for("admin.report_detail", report_id=report_id)))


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


@admin_bp.post("/analitika/ritrajno")
@admin_required
def retrain():
    try:
        result = subprocess.run([sys.executable, "-m", "analytics.train"], cwd=str(current_app.root_path + "/.."), capture_output=True, text=True, timeout=90)
        message = "Modeli u ritrajnua me sukses." if result.returncode == 0 else "Ritrajnimi kërkon varësitë e analytics."
    except Exception:
        message = "Ritrajnimi nuk u ekzekutua; klasifikuesi fallback vazhdon të funksionojë."
    _log("model_retrain", message)
    db.session.commit()
    flash(message, "success" if "sukses" in message else "warning")
    return redirect(url_for("admin.dashboard"))


@admin_bp.get("/aktiviteti")
@admin_required
def activity():
    return render_template("admin/activity.html", admin_layout=True, logs=ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(150).all())


@admin_bp.get("/export.csv")
@admin_required
def export_csv():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Kodi", "Përdoruesi", "Titulli", "Kategoria", "Statusi", "Urgjenca", "Krijuar"])
    for item in Report.query.order_by(Report.created_at.desc()).all():
        writer.writerow([item.id, item.tracking_code, item.user.username if item.user else "", item.title, item.category, item.status_label, item.urgency_score, item.created_at.isoformat() if item.created_at else ""])
    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=vitiaconnect-raportime.csv"
    return response
