from analytics.classifier import classify_text


def classify_report(title, description):
    result = classify_text(f"{title} {description}")
    result["clean_title"] = " ".join(title.split())
    result["summary"] = f"{result['category']} · besueshmëri {int(result['confidence'] * 100)}%"
    return result
