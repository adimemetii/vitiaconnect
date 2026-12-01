from flask import current_app

from .extensions import db
from .models import User


def seed_admin():
    username = current_app.config.get("ADMIN_USERNAME", "admin")
    admin = User.query.filter_by(username=username).first()
    if not admin:
        password = current_app.config.get("ADMIN_PASSWORD")
        if not password or password in {"admin123", "replace-with-a-unique-admin-password"}:
            raise RuntimeError("ADMIN_PASSWORD must be set before creating the admin account.")
        admin = User(username=username, email=current_app.config.get("ADMIN_EMAIL", "admin@vitiaconnect.local"), full_name="Administrator i Vitisë", role="admin")
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
    elif not admin.full_name:
        admin.full_name = "Administrator i Vitisë"
        db.session.commit()
    return admin
