"""Static smoke checks that do not require a running MySQL server."""
from pathlib import Path

config_source = Path("config.py").read_text(encoding="utf-8")
schema_source = Path("db/schema.sql").read_text(encoding="utf-8")
route_sources = "\n".join(Path(path).read_text(encoding="utf-8") for path in ["app/main/routes.py", "app/auth/routes.py", "app/admin/routes.py", "app/api/routes.py"])

assert "mysql+pymysql://" in config_source
assert "sqlite" not in config_source.lower()
assert "CREATE TABLE IF NOT EXISTS users" in schema_source
assert "CREATE DATABASE" not in schema_source.upper()
assert "DROP TABLE" not in schema_source.upper()
for required in ["/login", "/register", "/raporto", "/raportet-e-mia", "/site.webmanifest", "/harta"]:
    assert f'"{required}"' in route_sources, required
for required in ["user_id", "full_name", "messages", "report_status_history", "changed_by", "in_review", "in_progress"]:
    assert required in schema_source, required
assert 'current_user.role == "admin"' in route_sources
assert "42.22 <= lat <= 42.45" in route_sources
assert "if not csrf_valid():" in route_sources
assert 'name="csrf-token"' in Path("app/templates/base.html").read_text(encoding="utf-8")
assert "X-CSRFToken" in Path("app/static/js/app.js").read_text(encoding="utf-8")

print("VitiaConnect static smoke test: PASS")
