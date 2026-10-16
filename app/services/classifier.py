from analytics.classifier import classify_text


def classify_report(title, description):
    title = title if isinstance(title, str) else "" if title is None else str(title)
    description = description if isinstance(description, str) else "" if description is None else str(description)
    result = classify_text(f"{title} {description}")
    result["clean_title"] = " ".join(title.split())
    result["summary"] = f"{result['category']} · besueshmëri {int(result['confidence'] * 100)}%"
    return result
