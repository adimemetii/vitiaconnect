from collections import Counter
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from threading import Lock
import time

from sqlalchemy.orm import load_only

from analytics.hotspots import find_hotspots

from ..models import STATUS_LABELS, Report


_CACHE_TTL_SECONDS = 20
_cache = {"expires": 0.0, "payload": None}
_cache_lock = Lock()


def invalidate_dashboard_cache():
    with _cache_lock:
        _cache["expires"] = 0.0
        _cache["payload"] = None


def dashboard_payload(force_refresh=False):
    now_monotonic = time.monotonic()
    with _cache_lock:
        if not force_refresh and _cache["payload"] is not None and _cache["expires"] > now_monotonic:
            return deepcopy(_cache["payload"])
    reports = Report.query.options(load_only(
        Report.id, Report.tracking_code, Report.title, Report.category, Report.status, Report.urgency_score,
        Report.latitude, Report.longitude, Report.village,
        Report.created_at, Report.updated_at,
    )).order_by(Report.created_at.desc()).all()
    status_counts = Counter(r.status for r in reports)
    category_counts = Counter(r.category for r in reports)
    now = datetime.now(UTC)
    resolved = [r for r in reports if r.status == "resolved" and r.created_at and r.updated_at]
    avg_hours = round(sum((r.updated_at - r.created_at).total_seconds() / 3600 for r in resolved) / len(resolved), 1) if resolved else 0
    daily = []
    for offset in range(13, -1, -1):
        day = (now - timedelta(days=offset)).date()
        daily.append({"date": day.isoformat(), "label": day.strftime("%d %b"), "count": sum(1 for r in reports if r.created_at and r.created_at.date() == day)})
    villages = Counter(r.village for r in reports if r.village)
    total = len(reports)
    payload = {
        "total": total, "today": sum(1 for r in reports if r.created_at and r.created_at.date() == now.date()),
        "new": status_counts.get("pending", 0),
        "in_progress": status_counts.get("in_progress", 0),
        "unresolved": sum(1 for r in reports if r.status not in {"resolved", "rejected"}),
        "resolved": status_counts.get("resolved", 0), "urgent": sum(1 for r in reports if (r.urgency_score or 0) >= 75),
        "resolution_rate": round(status_counts.get("resolved", 0) / total * 100) if total else 0,
        "avg_resolution_hours": avg_hours,
        "status_counts": [{"key": key, "label": STATUS_LABELS[key], "value": status_counts.get(key, 0)} for key in STATUS_LABELS],
        "category_counts": [{"label": key, "value": value} for key, value in category_counts.most_common()],
        "village_counts": [{"label": key, "value": value} for key, value in villages.most_common(8)],
        "daily": daily,
        "map_reports": [{"id": r.id, "category": r.category, "latitude": r.latitude, "longitude": r.longitude, "status": r.status, "status_label": r.status_label} for r in reports if r.latitude is not None and r.longitude is not None],
        "hotspots": find_hotspots(reports),
        "recent": [{"id": r.id, "tracking_code": r.tracking_code, "title": r.title, "category": r.category, "village": r.village, "status": r.status, "status_label": r.status_label, "created_at": r.created_at.isoformat() if r.created_at else None, "created_label": r.created_at.strftime("%d.%m.%Y · %H:%M") if r.created_at else "—"} for r in reports[:8]],
    }
    with _cache_lock:
        _cache["payload"] = deepcopy(payload)
        _cache["expires"] = time.monotonic() + _CACHE_TTL_SECONDS
    return payload
