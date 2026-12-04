import logging
import re
import time
from collections import defaultdict, deque
from pathlib import Path
from threading import Lock

from flask import Flask, jsonify, render_template, request, session
from flask_login import current_user
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.exceptions import HTTPException

from config import Config

from .extensions import db, login_manager


DATABASE_UNAVAILABLE_MESSAGE = "Shërbimi i databazës është përkohësisht i padisponueshëm. Provo përsëri pas pak."


def _redact_database_error(error):
    original = getattr(error, "orig", error)
    args = getattr(original, "args", ())
    code = args[0] if args and isinstance(args[0], (int, str)) else type(original).__name__
    message = str(original)[:800]
    message = re.sub(r"(?i)(mysql(?:\+pymysql)?://[^:]+:)[^@]+@", r"\1<redacted>@", message)
    message = re.sub(r"(?i)(password|passwd|pwd)(\s*[=:]\s*)[^\s,;]+", r"\1\2<redacted>", message)
    return code, message


def log_database_error(app, error, stage="request"):
    code, message = _redact_database_error(error)
    info = app.config.get("DATABASE_INFO", {})
    app.logger.error(
        "database_error stage=%s driver=%s host=%s port=%s database=%s user=%s ssl=%s code=%s message=%s",
        stage,
        info.get("driver", "unknown"),
        info.get("host", "unknown"),
        info.get("port", "unknown"),
        info.get("database", "unknown"),
        info.get("user", "unknown"),
        info.get("ssl", False),
        code,
        message,
        exc_info=error,
    )


def warm_database_connection(app):
    """Warm the pool with bounded retries without preventing /health from starting."""
    if app.config.get("TESTING"):
        return True
    retries = max(1, int(app.config.get("DB_STARTUP_RETRIES", 5)))
    backoff = max(0.1, float(app.config.get("DB_STARTUP_BACKOFF", 1)))
    for attempt in range(1, retries + 1):
        try:
            with app.app_context():
                with db.engine.connect() as connection:
                    connection.execute(text("SELECT 1"))
            app.logger.info("database_startup_connected attempt=%s", attempt)
            return True
        except Exception as error:
            log_database_error(app, error, stage=f"startup_attempt_{attempt}")
            if attempt < retries:
                time.sleep(min(backoff * (2 ** (attempt - 1)), 8))
    app.logger.error("database_startup_unavailable retries=%s", retries)
    return False


def create_app(config_class=Config):
    app = Flask(__name__)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)
    app.config.from_object(config_class)
    app.logger.setLevel(logging.INFO)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"

    @login_manager.user_loader
    def load_user(user_id):
        from .models import User
        return db.session.get(User, int(user_id))

    from .admin.routes import admin_bp
    from .api.routes import api_bp
    from .auth.routes import auth_bp
    from .main.routes import main_bp
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(api_bp, url_prefix="/api")
    app.register_blueprint(admin_bp, url_prefix="/admin")

    from .main.context import register_context_processors
    register_context_processors(app)

    # Small dependency-free limiter for the endpoints most likely to be abused.
    # It is intentionally scoped to one process; production deployments should
    # put a shared limiter (for example Redis) in front of multiple workers.
    rate_windows = defaultdict(deque)
    rate_lock = Lock()
    rate_limits = {
        "auth.login": (10, 60),
        "auth.register": (6, 60),
        "api.classify": (60, 60),
        "api.similar": (30, 60),
        "main.report": (12, 60),
    }

    @app.before_request
    def request_rate_limit():
        if request.method != "POST":
            return None
        limit = rate_limits.get(request.endpoint)
        if not limit:
            return None
        max_requests, window_seconds = limit
        key = (request.endpoint, request.remote_addr or "unknown")
        now = __import__("time").monotonic()
        with rate_lock:
            bucket = rate_windows[key]
            while bucket and now - bucket[0] >= window_seconds:
                bucket.popleft()
            if len(bucket) >= max_requests:
                app.logger.warning("rate_limit_exceeded endpoint=%s ip=%s", request.endpoint, request.remote_addr)
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Shumë kërkesa. Provo përsëri pas pak."}), 429
                return render_template("errors/429.html"), 429
            bucket.append(now)
        return None

    @app.context_processor
    def inject_current_user():
        return {"current_user": current_user, "session_token": session.get("db_session_token")}

    @app.errorhandler(413)
    def too_large(_error):
        if request.path.startswith("/api/") or request.is_json or "application/json" in request.headers.get("Accept", ""):
            return jsonify({"ok": False, "error": f"Skedari është shumë i madh. Maksimumi është {app.config['MAX_UPLOAD_MB']} MB."}), 413
        return render_template("errors/413.html"), 413

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(429)
    def too_many_requests(_error):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": "Shumë kërkesa. Provo përsëri pas pak."}), 429
        return render_template("errors/429.html"), 429

    @app.errorhandler(500)
    def server_error(_error):
        try:
            db.session.rollback()
        except Exception:
            pass
        return render_template("errors/500.html"), 500

    @app.errorhandler(OperationalError)
    def database_connection_error(error):
        try:
            db.session.rollback()
        except Exception:
            pass
        log_database_error(app, error)
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": DATABASE_UNAVAILABLE_MESSAGE}), 503
        return render_template("errors/500.html"), 503

    @app.errorhandler(SQLAlchemyError)
    def database_error(error):
        try:
            db.session.rollback()
        except Exception:
            pass
        log_database_error(app, error)
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": DATABASE_UNAVAILABLE_MESSAGE}), 503
        return render_template("errors/500.html"), 503

    @app.errorhandler(Exception)
    def unhandled_error(error):
        if isinstance(error, HTTPException):
            return error
        try:
            db.session.rollback()
        except Exception:
            pass
        app.logger.exception("unhandled_request_error method=%s path=%s", request.method, request.path)
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": "Ndodhi një gabim i papritur. Provo përsëri."}), 500
        return render_template("errors/500.html"), 500

    @app.after_request
    def security_headers(response):
        no_cache_paths = ("/auth/", "/admin", "/dashboard", "/mesazhet", "/njoftimet", "/profili", "/raporto", "/raportet-e-mia")
        if request.path.startswith(no_cache_paths):
            response.headers["Cache-Control"] = "no-store, no-cache, max-age=0, must-revalidate, private"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(self)")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        response.headers.setdefault("Content-Security-Policy", "; ".join([
            "default-src 'self'",
            "base-uri 'self'",
            "form-action 'self'",
            "frame-ancestors 'self'",
            "object-src 'none'",
            "script-src 'self' 'unsafe-inline' https://unpkg.com https://cdn.plot.ly",
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://unpkg.com",
            "font-src 'self' https://fonts.gstatic.com",
            "img-src 'self' data: blob: https:",
            "connect-src 'self' https:",
        ]))
        if request.is_secure:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    warm_database_connection(app)
    return app
