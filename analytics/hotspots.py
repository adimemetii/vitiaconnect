from collections import Counter


def find_hotspots(reports, cell_size=.006):
    groups = {}
    for report in reports:
        if report.latitude is None or report.longitude is None:
            continue
        key = (round(report.latitude / cell_size), round(report.longitude / cell_size))
        groups.setdefault(key, []).append(report)
    result = []
    for items in groups.values():
        if len(items) < 2:
            continue
        result.append({"latitude": sum(r.latitude for r in items) / len(items), "longitude": sum(r.longitude for r in items) / len(items), "count": len(items), "category": Counter(r.category for r in items).most_common(1)[0][0], "rank": 0})
    for rank, item in enumerate(sorted(result, key=lambda x: x["count"], reverse=True), 1):
        item["rank"] = rank
    return result
