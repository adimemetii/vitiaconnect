"""Environment-driven MySQL/MariaDB configuration for VitiaConnect."""
import os
import secrets
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent


def _bool(name, default=False):
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes", "on"}


def _secret(name):
    value = os.getenv(name)
    if value and value not in {"change-this-vitiaconnect-secret", "vendos-nje-secret-te-gjate", "replace-with-a-long-random-secret"}:
        return value
    if os.getenv("FLASK_ENV", "production").lower() == "development" or _bool("FLASK_DEBUG"):
        return secrets.token_urlsafe(32)
    raise RuntimeError(f"{name} must be set in the environment.")


def mysql_url():
    explicit = os.getenv("DATABASE_URL")
    if explicit:
        if explicit.startswith("mysql://"):
            explicit = "mysql+pymysql://" + explicit[len("mysql://"):]
        if not explicit.startswith(("mysql+pymysql://", "mariadb+pymysql://")):
            raise RuntimeError("VitiaConnect requires a MySQL/MariaDB DATABASE_URL.")
        return explicit
    host = os.getenv("DB_HOST", "127.0.0.1")
    port = os.getenv("DB_PORT", "3306")
    name = os.getenv("DB_NAME", "vitiaconnect")
    user = os.getenv("DB_USER", "root")
    password = os.getenv("DB_PASSWORD", "")
    return f"mysql+pymysql://{quote_plus(user)}:{quote_plus(password)}@{host}:{port}/{name}?charset=utf8mb4"


class Config:
    SECRET_KEY = _secret("SECRET_KEY")
    DEBUG = _bool("FLASK_DEBUG", os.getenv("FLASK_ENV", "production").lower() == "development")
    SQLALCHEMY_DATABASE_URI = mysql_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
        "connect_args": {"connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "10"))},
    }
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("COOKIE_SECURE", False)
    SESSION_REFRESH_EACH_REQUEST = True
    PERMANENT_SESSION_LIFETIME = int(os.getenv("SESSION_HOURS", "8")) * 3600
    MAX_FORM_MEMORY_SIZE = 512 * 1024
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_MB", "5")) * 1024 * 1024
    # Keep user photos outside Flask's public static directory; access goes through an ownership-checked route.
    UPLOAD_FOLDER = BASE_DIR / "uploads"
    SESSION_HOURS = int(os.getenv("SESSION_HOURS", "8"))
    ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@vitiaconnect.local")
    SMTP_HOST = os.getenv("SMTP_HOST", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM = os.getenv("SMTP_FROM", "noreply@vitiaconnect.local")
