from pathlib import Path
from typing import Optional

import joblib
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

PERSONAS = ("High-Intent Buyer", "Deep Reader", "Friction / Confused", "Quick Bounce")

SEGMENT_FEATURES = (
    "duration_ms",
    "engagement_score",
    "friction_index",
    "max_scroll_depth",
    "meaningful_clicks",
    "attention_pricing",
    "attention_checkout",
)
SILHOUETTE_SAMPLE_LIMIT = 5000


class UserSegmenter:
    def __init__(self, n_clusters: int = 4, random_state: int = 42):
        if n_clusters != len(PERSONAS):
            raise ValueError(f"n_clusters must equal the number of personas ({len(PERSONAS)})")
        self.n_clusters = n_clusters
        self.random_state = random_state
        self.pipeline = Pipeline(
            [
                ("scaler", StandardScaler()),
                ("kmeans", KMeans(n_clusters=n_clusters, n_init=10, random_state=random_state)),
            ]
        )
        self.cluster_personas_: Optional[dict[int, str]] = None
        self.metrics_: dict = {}

    def fit(self, sessions: pd.DataFrame) -> "UserSegmenter":
        if len(sessions) <= self.n_clusters:
            raise ValueError(f"need more than {self.n_clusters} sessions to segment")
        matrix = self._matrix(sessions)
        labels = self.pipeline.fit_predict(matrix)
        if len(np.unique(labels)) < 2:
            raise ValueError("sessions are too uniform to form distinct segments")

        self.cluster_personas_ = self._assign_personas()
        sample_size = SILHOUETTE_SAMPLE_LIMIT if len(sessions) > SILHOUETTE_SAMPLE_LIMIT else None
        score = silhouette_score(
            self.pipeline.named_steps["scaler"].transform(matrix),
            labels,
            sample_size=sample_size,
            random_state=self.random_state,
        )
        sizes = pd.Series(labels).map(self.cluster_personas_).value_counts()
        self.metrics_ = {
            "silhouette_score": round(float(score), 4),
            "n_clusters": self.n_clusters,
            "features": list(SEGMENT_FEATURES),
            "cluster_sizes": {persona: int(sizes.get(persona, 0)) for persona in PERSONAS},
        }
        return self

    def predict(self, sessions: pd.DataFrame) -> np.ndarray:
        self._require_fitted()
        labels = self.pipeline.predict(self._matrix(sessions))
        return np.array([self.cluster_personas_[int(label)] for label in labels])

    def profile(self, sessions: pd.DataFrame, segments: Optional[pd.Series] = None) -> list[dict]:
        segments = sessions["segment"] if segments is None else segments
        total = len(sessions)
        rows = []
        for persona in PERSONAS:
            group = sessions.loc[segments == persona]
            if group.empty:
                continue
            rows.append(
                {
                    "persona": persona,
                    "sessions": int(len(group)),
                    "share": round(len(group) / total, 4),
                    "avg_engagement_score": round(float(group["engagement_score"].mean()), 2),
                    "avg_friction_index": round(float(group["friction_index"].mean()), 2),
                    "avg_duration_s": round(float(group["duration_ms"].mean()) / 1000, 1),
                    "avg_scroll_depth": round(float(group["max_scroll_depth"].mean()), 1),
                    "conversion_rate": round(float(group["converted"].mean()), 4),
                }
            )
        return rows

    def save(self, path: Path | str) -> None:
        self._require_fitted()
        joblib.dump(
            {
                "pipeline": self.pipeline,
                "cluster_personas": self.cluster_personas_,
                "metrics": self.metrics_,
                "random_state": self.random_state,
            },
            path,
        )

    @classmethod
    def load(cls, path: Path | str) -> "UserSegmenter":
        payload = joblib.load(path)
        segmenter = cls(random_state=payload["random_state"])
        segmenter.pipeline = payload["pipeline"]
        segmenter.cluster_personas_ = payload["cluster_personas"]
        segmenter.metrics_ = payload["metrics"]
        return segmenter

    def _matrix(self, sessions: pd.DataFrame) -> np.ndarray:
        frame = sessions.loc[:, list(SEGMENT_FEATURES)].astype(float).copy()
        frame["duration_ms"] = np.log1p(frame["duration_ms"])
        return frame.to_numpy()

    def _assign_personas(self) -> dict[int, str]:
        centroids = self.pipeline.named_steps["kmeans"].cluster_centers_
        z = {name: centroids[:, i] for i, name in enumerate(SEGMENT_FEATURES)}
        affinity = np.column_stack(
            [
                z["attention_checkout"] + z["attention_pricing"] + 0.5 * z["meaningful_clicks"],
                z["duration_ms"] + z["max_scroll_depth"] - 0.5 * z["friction_index"],
                1.5 * z["friction_index"],
                -(z["duration_ms"] + z["engagement_score"] + z["max_scroll_depth"]),
            ]
        )
        clusters, personas = linear_sum_assignment(-affinity)
        return {int(c): PERSONAS[p] for c, p in zip(clusters, personas)}

    def _require_fitted(self) -> None:
        if self.cluster_personas_ is None:
            raise RuntimeError("UserSegmenter has not been fitted")
