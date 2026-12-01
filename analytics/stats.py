from collections import Counter


def moving_average(values, window=4):
    if not values:
        return 0
    sample = values[-window:]
    return round(sum(sample) / len(sample), 1)


def trend_prediction(reports):
    counts = Counter(r.created_at.date() for r in reports if r.created_at)
    return moving_average([counts[key] for key in sorted(counts)], 7)
