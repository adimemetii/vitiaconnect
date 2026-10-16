from flask import current_app

from .extensions import db
from .models import User


def seed_admin():
    username = current_app.config.get("ADMIN_USERNAME", "admin")
    admin = User.query.filter_by(username=username).first()
    if not admin:
        admin = User(username=username, email=current_app.config.get("ADMIN_EMAIL", "admin@vitiaconnect.local"), full_name="Administrator i Vitisë", role="admin")
        admin.set_password(current_app.config.get("ADMIN_PASSWORD", "admin123"))
        db.session.add(admin)
        db.session.commit()
    elif not admin.full_name:
        admin.full_name = "Administrator i Vitisë"
        db.session.commit()
    return admin
