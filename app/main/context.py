from datetime import datetime
import secrets

from flask import session
from flask_login import current_user

from ..models import CATEGORIES, SETTLEMENTS, STATUS_LABELS, Message
from ..i18n import translate


def register_context_processors(app):
    @app.context_processor
    def inject_shared_context():
        if not session.get("csrf_token"):
            session["csrf_token"] = secrets.token_urlsafe(24)
        unread_count = 0
        if current_user.is_authenticated:
            unread_count = Message.query.filter_by(recipient_id=current_user.id, is_read=False).count()
        return {"categories": CATEGORIES, "settlements": SETTLEMENTS, "status_labels": STATUS_LABELS, "csrf_token": session["csrf_token"], "now_year": datetime.now().year, "unread_count": unread_count, "t": translate}

    @app.template_filter("date_sq")
    def date_sq(value):
        return value.strftime("%d.%m.%Y · %H:%M") if value else "—"

    @app.template_filter("short_date")
    def short_date(value):
        return value.strftime("%d %b") if value else "—"
