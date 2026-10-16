"""Small translation helper; add another locale file without changing templates."""
import json
from pathlib import Path


_LOCALES = Path(__file__).with_name("locales")


def translate(key, locale="sq", default=None):
    path = _LOCALES / f"{locale}.json"
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        values = {}
    return values.get(key, default if default is not None else key)
