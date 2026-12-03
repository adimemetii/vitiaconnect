import secrets
from datetime import UTC, datetime, timedelta

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_user, logout_user
from sqlalchemy import or_

from ..auth.decorators import session_is_valid
from ..extensions import db
from ..models import User, UserSession

auth_bp = Blueprint("auth", __name__)


def _safe_next(value, user=None):
    default = url_for("admin.dashboard") if user and user.role == "admin" else url_for("main.user_dashboard") if user else url_for("main.index")
    if user and user.role == "admin":
        return url_for("admin.dashboard")
    if not value or not value.startswith("/") or value.startswith("//") or value.startswith("/admin"):
        return default
    return value


def _csrf_ok():
    return request.form.get("csrf_token") == session.get("csrf_token")


def _start_session(user):
    token = secrets.token_urlsafe(48)
    record = UserSession(user_id=user.id, session_token=token, expires_at=datetime.now(UTC) + timedelta(hours=current_app.config.get("SESSION_HOURS", 8)))
    db.session.add(record)
    db.session.flush()
    session.clear()
    session["db_session_token"] = token
    session["user_id"] = user.id
    session["csrf_token"] = secrets.token_urlsafe(24)
    login_user(user, remember=False)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated and session_is_valid():
        return redirect(_safe_next(request.args.get("next"), current_user))
    error = None
    if request.method == "POST":
        if not _csrf_ok():
            error = "Sesioni i formularit skadoi. Provo përsëri."
        else:
            identity = request.form.get("identity", "").strip().lower()
            password = request.form.get("password", "")
            user = User.query.filter(or_(User.username == identity, User.email == identity)).first()
            if user and user.check_password(password):
                _start_session(user)
                db.session.commit()
                flash("Mirë se u ktheve në VitiaConnect.", "success")
                return redirect(_safe_next(request.args.get("next") or request.form.get("next"), user))
            error = "Përdoruesi ose fjalëkalimi nuk është i saktë."
    return render_template("auth/login.html", error=error, next=request.args.get("next", ""))


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated and session_is_valid():
        return redirect(_safe_next(request.args.get("next"), current_user))
    error = None
    if request.method == "POST":
        if not _csrf_ok():
            error = "Sesioni i formularit skadoi. Provo përsëri."
        else:
            username = request.form.get("username", "").strip().lower()
            email = request.form.get("email", "").strip().lower()
            full_name = " ".join(request.form.get("full_name", "").split())
            password = request.form.get("password", "")
            confirm = request.form.get("confirm_password", "")
            if len(full_name) < 2 or len(full_name) > 160:
                error = "Shkruaj emrin dhe mbiemrin tënd."
            elif not username:
                error = "Shkruaj një emër përdoruesi."
            elif "@" not in email or len(email) > 180:
                error = "Shkruaj një email të vlefshëm."
            elif len(password) < 8 or password != confirm:
                error = "Fjalëkalimi duhet të ketë 8+ karaktere dhe të përputhet."
            elif User.query.filter(or_(User.username == username, User.email == email)).first():
                error = "Përdoruesi ose email-i ekziston tashmë."
            else:
                user = User(username=username, email=email, full_name=full_name, role="user")
                user.set_password(password)
                db.session.add(user)
                db.session.flush()
                _start_session(user)
                db.session.commit()
                flash("Llogaria u krijua me sukses.", "success")
                return redirect(_safe_next(request.args.get("next") or request.form.get("next") or url_for("main.report")))
    return render_template("auth/register.html", error=error, next=request.args.get("next", ""), form=request.form)


@auth_bp.get("/logout")
def logout():
    token = session.get("db_session_token")
    if token:
        UserSession.query.filter_by(session_token=token).delete()
        db.session.commit()
    logout_user()
    session.clear()
    flash("U çkyçe nga llogaria.", "success")
    response = redirect(url_for("main.index"))
    response.headers["Cache-Control"] = "no-store, no-cache, max-age=0, must-revalidate, private"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    response.headers["Clear-Site-Data"] = '"cache"'
    return response
