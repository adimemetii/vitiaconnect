def urgency_score(category, text, upvotes=0, age_days=0, hotspot_density=0):
    score = 18
    if category in {"Ndriçim publik", "Ujësjellës/Kanalizim", "Shenja trafiku/Sinjalizim"}:
        score += 18
    if category in {"Gropa në rrugë", "Trotuare të dëmtuara"}:
        score += 10
    clean = text.lower()
    score += min(30, sum(10 for word in ("rrezik", "aksident", "fëmij", "femij", "kabllo", "urgjent") if word in clean))
    score += min(18, upvotes * 2) + min(12, int(age_days * .7)) + min(15, hotspot_density * 3)
    return max(0, min(100, int(score)))
