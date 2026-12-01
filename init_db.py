"""Compatibility entry point; use db/migrate.py for schema inspection and migration."""
from db.migrate import app

__all__ = ["app"]
