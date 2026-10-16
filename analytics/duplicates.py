from difflib import SequenceMatcher
from math import asin, cos, radians, sin, sqrt


def haversine_m(lat1, lon1, lat2, lon2):
    radius = 6371000
    d_lat, d_lon = radians(lat2 - lat1), radians(lon2 - lon1)
    value = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lon / 2) ** 2
    return 2 * radius * asin(sqrt(value))


def duplicate_score(a, b):
    distance = haversine_m(a.latitude, a.longitude, b.latitude, b.longitude) if None not in (a.latitude, a.longitude, b.latitude, b.longitude) else 999999
    text_score = SequenceMatcher(None, f"{a.title} {a.description}".lower(), f"{b.title} {b.description}".lower()).ratio()
    category_match = a.category == b.category
    return {"distance_m": round(distance, 1), "text_similarity": round(text_score, 2), "same_category": category_match, "is_duplicate": distance <= 120 and category_match and text_score >= .34}
