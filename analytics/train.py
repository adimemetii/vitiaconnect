"""Train the optional Albanian TF-IDF classifier. Run: python -m analytics.train"""
from pathlib import Path

import pandas as pd
from joblib import dump
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score

DATA = Path(__file__).resolve().parent / "data" / "seed_training.csv"
MODEL = Path(__file__).resolve().parent / "model.joblib"


def main():
    df = pd.read_csv(DATA)
    # Keep the starter dataset useful on a fresh checkout: expand the 10
    # hand-written Albanian variants per class to 40 deterministic examples.
    expanded = []
    for category, group in df.groupby("category", sort=False):
        rows = group.to_dict("records")
        for index in range(40):
            row = rows[index % len(rows)].copy()
            row["text"] = f"{row['text']}" + (f" në pikën {index + 1}" if index >= len(rows) else "")
            expanded.append(row)
    df = pd.DataFrame(expanded)
    x_train, x_test, y_train, y_test = train_test_split(df["text"], df["category"], test_size=.2, random_state=42, stratify=df["category"])
    features = FeatureUnion([("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1)), ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1))])
    model = Pipeline([("features", features), ("classifier", LogisticRegression(max_iter=900, C=2.0))])
    model.fit(x_train, y_train)
    print("accuracy:", round(accuracy_score(y_test, model.predict(x_test)), 3))
    print(classification_report(y_test, model.predict(x_test)))
    dump(model, MODEL)
    print(f"saved: {MODEL}")


if __name__ == "__main__":
    main()
