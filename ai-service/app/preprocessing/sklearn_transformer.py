"""
scikit-learn compatible wrapper (proposal: "scikit-learn-compatible preprocessing
pipeline for consistent training and inference").

    from app.preprocessing import make_text_pipeline
    pipe = make_text_pipeline()          # preprocess -> TF-IDF -> LogisticRegression
    pipe.fit(train_texts, train_labels)
    joblib.dump(pipe, "model.joblib")    # preprocessing travels inside the model artefact

Because the preprocessing step is part of the pickled Pipeline, the production
FastAPI service cannot accidentally preprocess differently from training.
"""
from __future__ import annotations

from typing import Iterable, List

from .pipeline import DEFAULT_MAX_CHARS, clean_text_only, ml_analyzer

try:
    from sklearn.base import BaseEstimator, TransformerMixin
except Exception as exc:  # pragma: no cover
    raise ImportError("scikit-learn is required for the sklearn transformer: pip install scikit-learn") from exc


class ScamTextPreprocessor(BaseEstimator, TransformerMixin):
    """Stateless transformer: list[str] -> list[str] of normalised text."""

    def __init__(self, source: str = "text", redact_sensitive: bool = True, max_chars: int = DEFAULT_MAX_CHARS):
        self.source = source
        self.redact_sensitive = redact_sensitive
        self.max_chars = max_chars

    def fit(self, X, y=None):
        return self

    def transform(self, X: Iterable[str]) -> List[str]:
        return [
            clean_text_only(x, source=self.source, redact_sensitive=self.redact_sensitive, max_chars=self.max_chars)
            for x in X
        ]

    def get_feature_names_out(self, input_features=None):  # keeps Pipeline.get_feature_names_out happy
        return ["clean_text"]


def make_text_pipeline(classifier=None, min_df=1):
    """Baseline TF-IDF pipeline used by Module 6 (swap `classifier` for NB / SVM / RF)."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    return Pipeline([
        ("prep", ScamTextPreprocessor()),
        ("tfidf", TfidfVectorizer(analyzer=ml_analyzer, min_df=min_df, sublinear_tf=True)),
        ("clf", classifier or LogisticRegression(max_iter=1000, class_weight="balanced")),
    ])
