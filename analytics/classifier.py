from pathlib import Path
from functools import lru_cache

MODEL_PATH = Path(__file__).resolve().parent / "model.joblib"
KEYWORDS = {
    "Gropa në rrugë": ["grop", "asfalt", "rrug", "gropë"],
    "Ndriçim publik": ["drit", "ndriç", "llamb", "shtyll", "errët", "erret"],
    "Mbeturina/Ndotje": ["mbetur", "plehr", "kosh", "papast", "ndot", "kontejner"],
    "Trotuare të dëmtuara": ["trotuar", "kalldrëm", "pllaka", "karrocë"],
    "Ujësjellës/Kanalizim": ["ujë", "uje", "kanaliz", "gyp", "rrjedh", "përmbyt", "permbyt"],
    "Shenja trafiku/Sinjalizim": ["shenj", "semafor", "sinjal", "trafik", "kryqëzim"],
    "Gjelbërim/Parqe": ["park", "gjelbër", "gjelber", "lodr", "pemë", "peme", "bar"],
    "Kafshë endacake": ["qen", "mace", "endacak", "kafsh"],
}


def _keyword_classify(text):
    clean = text.lower()
    scores = {category: sum(clean.count(word) for word in words) for category, words in KEYWORDS.items()}
    category = max(scores, key=scores.get) if scores and max(scores.values()) else "Tjetër"
    best = scores.get(category, 0)
    confidence = min(.96, .52 + best * .12) if best else .34
    if confidence < .5:
        category = "Tjetër"
    department = {"Ndriçim publik": "Shërbimet publike", "Ujësjellës/Kanalizim": "Ndërmarrja e ujësjellësit", "Mbeturina/Ndotje": "Higjiena publike", "Gjelbërim/Parqe": "Hapësirat publike"}.get(category, "Shërbimet publike")
    urgent_words = ["rrezik", "aksident", "fëmij", "kabllo", "zjarr", "rrezikshëm", "urgjent"]
    high_words = ["dëmtuar rëndë", "shumë", "menjëherë", "rrjedh"]
    priority = "urgent" if any(word in clean for word in urgent_words) else ("high" if any(word in clean for word in high_words) else "normal")
    return {"category": category, "confidence": round(confidence, 2), "department": department, "priority": priority}


@lru_cache(maxsize=1)
def _load_model():
    try:
        import joblib
        return joblib.load(MODEL_PATH) if MODEL_PATH.exists() else None
    except Exception:
        return None


def classify_text(text):
    model = _load_model()
    if model:
        try:
            probs = model.predict_proba([text])[0]
            index = probs.argmax()
            result = _keyword_classify(text)
            result["category"] = model.classes_[index] if probs[index] >= .5 else "Tjetër"
            result["confidence"] = float(probs[index])
            return result
        except Exception:
            pass
    return _keyword_classify(text)
