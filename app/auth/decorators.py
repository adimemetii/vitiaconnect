from datetime import datetime, timezone
from functools import wraps

from flask import flash, redirect, request, session, url_for
from flask_login import current_user

from ..extensions import db
from ..models import UserSession


def session_is_valid():
    token = session.get("db_session_token")
    if not token:
        return False
    record = UserSession.query.filter_by(session_token=token).first()
    if not record:
        session.clear()
        return False
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        session.clear()
        return False
    return True


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated or not session_is_valid():
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user.is_authenticated and current_user.role != "admin" and session_is_valid():
            flash("Kjo hapësirë është vetëm për administratorët.", "warning")
            return redirect(url_for("main.user_dashboard"))
        if not current_user.is_authenticated or current_user.role != "admin" or not session_is_valid():
            flash("Kjo hapësirë është vetëm për administratorët.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped
