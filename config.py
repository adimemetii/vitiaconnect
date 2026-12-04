"""Environment-driven MySQL/MariaDB configuration for VitiaConnect."""
import os
import secrets
from pathlib import Path
from urllib.parse import parse_qsl, quote_plus, urlencode, urlsplit, urlunsplit

from dotenv import load_dotenv

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent


def _bool(name, default=False):
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes", "on"}


def _environment_name():
    return (os.getenv("APP_ENV") or os.getenv("FLASK_ENV") or "production").strip().lower()


def _local_database_defaults_allowed():
    return _environment_name() in {"development", "dev", "local", "test", "testing"}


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
        if explicit.startswith(("mysql://", "mariadb://")):
            explicit = explicit.replace("://", "+pymysql://", 1)
        if not explicit.startswith(("mysql+pymysql://", "mariadb+pymysql://")):
            raise RuntimeError("VitiaConnect requires a MySQL/MariaDB DATABASE_URL.")
        # Aiven's MySQL URI uses ssl-mode=REQUIRED. Remove that provider
        # option from the URL; the valid PyMySQL SSL mapping is supplied via
        # connect_args below without exposing or hardcoding credentials.
        parsed = urlsplit(explicit)
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        ssl_mode = query.pop("ssl-mode", query.pop("sslmode", "")).upper()
        ssl_ca = os.getenv("DB_SSL_CA")
        if ssl_mode in {"VERIFY_CA", "VERIFY_IDENTITY"} and not ssl_ca:
            raise RuntimeError("DB_SSL_CA must be set when DATABASE_URL uses verified Aiven SSL.")
        if ssl_mode or ssl_ca:
            explicit = urlunsplit(parsed._replace(query=urlencode(query)))
        return explicit

    if not _local_database_defaults_allowed():
        required = ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD")
        missing = [name for name in required if not os.getenv(name)]
        if missing:
            raise RuntimeError(
                "Production database is not configured. Set DATABASE_URL or "
                + ", ".join(required)
                + "."
            )
    host = os.getenv("DB_HOST", "127.0.0.1")
    port = os.getenv("DB_PORT", "3306")
    name = os.getenv("DB_NAME", "vitiaconnect")
    user = os.getenv("DB_USER", "root")
    password = os.getenv("DB_PASSWORD", "")
    return f"mysql+pymysql://{quote_plus(user)}:{quote_plus(password)}@{host}:{port}/{name}?charset=utf8mb4"


def database_info(database_uri):
    """Return safe connection metadata for logs; never include the password."""
    parsed = urlsplit(database_uri)
    raw_url = os.getenv("DATABASE_URL", "")
    raw_query = dict(parse_qsl(urlsplit(raw_url).query, keep_blank_values=True))
    return {
        "driver": parsed.scheme,
        "host": parsed.hostname or "unknown",
        "port": parsed.port or 3306,
        "database": parsed.path.lstrip("/") or "unknown",
        "user": parsed.username or "unknown",
        "ssl": _bool("DB_SSL") or bool(os.getenv("DB_SSL_CA")) or bool(raw_query.get("ssl-mode")),
    }


def database_connect_args():
    args = {"connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "10"))}
    raw_url = os.getenv("DATABASE_URL", "")
    raw_query = dict(parse_qsl(urlsplit(raw_url).query, keep_blank_values=True))
    ssl_mode = raw_query.get("ssl-mode", raw_query.get("sslmode", "")).upper()
    ssl_ca = os.getenv("DB_SSL_CA") or raw_query.get("ssl_ca")
    ssl_required = _bool("DB_SSL") or bool(ssl_ca) or bool(ssl_mode)
    if ssl_required:
        ssl_options = {}
        if ssl_ca:
            ssl_options["ca"] = ssl_ca
        verify = _bool("DB_SSL_VERIFY") or ssl_mode in {"VERIFY_CA", "VERIFY_IDENTITY"}
        if verify:
            ssl_options["verify_mode"] = "required"
            ssl_options["check_hostname"] = ssl_mode == "VERIFY_IDENTITY" or _bool("DB_SSL_VERIFY")
        args["ssl"] = ssl_options
    return args


_DATABASE_URI = mysql_url()


class Config:
    APP_ENV = _environment_name()
    SECRET_KEY = _secret("SECRET_KEY")
    DEBUG = _bool("FLASK_DEBUG", os.getenv("FLASK_ENV", "production").lower() == "development")
    SQLALCHEMY_DATABASE_URI = _DATABASE_URI
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
        "pool_timeout": int(os.getenv("DB_POOL_TIMEOUT", "30")),
        "pool_size": int(os.getenv("DB_POOL_SIZE", "5")),
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "5")),
        "connect_args": database_connect_args(),
    }
    DATABASE_INFO = database_info(_DATABASE_URI)
    DB_STARTUP_RETRIES = int(os.getenv("DB_STARTUP_RETRIES", "5"))
    DB_STARTUP_BACKOFF = float(os.getenv("DB_STARTUP_BACKOFF", "1"))
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("COOKIE_SECURE", _environment_name() == "production")
    SESSION_REFRESH_EACH_REQUEST = True
    PERMANENT_SESSION_LIFETIME = int(os.getenv("SESSION_HOURS", "8")) * 3600
    MAX_FORM_MEMORY_SIZE = 512 * 1024
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
    # Leave room for multipart headers while keeping the file itself capped
    # by the upload service at MAX_UPLOAD_MB.
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024 + 512 * 1024
    # Keep user photos outside Flask's public static directory; in production
    # point this at a persistent Render disk or another mounted volume.
    UPLOAD_FOLDER = Path(os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))).expanduser()
    PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
    SESSION_HOURS = int(os.getenv("SESSION_HOURS", "8"))
    ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@vitiaconnect.local")
    SMTP_HOST = os.getenv("SMTP_HOST", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM = os.getenv("SMTP_FROM", "noreply@vitiaconnect.local")
