from pathlib import Path
from typing import Optional, Sequence

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split

from app.core.feature_engineer import model_feature_columns

MIN_CLASS_SAMPLES = 5


class ConversionPredictor:
    def __init__(
        self,
        feature_columns: Optional[Sequence[str]] = None,
        test_size: float = 0.2,
        random_state: int = 42,
    ):
        self.feature_columns = list(feature_columns or model_feature_columns())
        self.test_size = test_size
        self.random_state = random_state
        self.model = RandomForestClassifier(
            n_estimators=150,
            min_samples_leaf=3,
            class_weight="balanced",
            random_state=random_state,
            n_jobs=1,
        )
        self.metrics_: dict = {}
        self._fitted = False

    def fit(self, sessions: pd.DataFrame) -> "ConversionPredictor":
        features = sessions.loc[:, self.feature_columns].astype(float)
        target = sessions["converted"].astype(int)
        class_counts = target.value_counts()
        if len(class_counts) < 2 or class_counts.min() < MIN_CLASS_SAMPLES:
            raise ValueError(
                f"need at least {MIN_CLASS_SAMPLES} converted and non-converted sessions to train"
            )

        x_train, x_test, y_train, y_test = train_test_split(
            features,
            target,
            test_size=self.test_size,
            stratify=target,
            random_state=self.random_state,
        )
        self.model.fit(x_train, y_train)
        probabilities = self.model.predict_proba(x_test)[:, 1]
        predicted = (probabilities >= 0.5).astype(int)

        self.metrics_ = {
            "roc_auc": round(float(roc_auc_score(y_test, probabilities)), 4),
            "precision": round(float(precision_score(y_test, predicted, zero_division=0)), 4),
            "recall": round(float(recall_score(y_test, predicted, zero_division=0)), 4),
            "f1": round(float(f1_score(y_test, predicted, zero_division=0)), 4),
            "confusion_matrix": confusion_matrix(y_test, predicted, labels=[0, 1]).tolist(),
            "n_train": int(len(x_train)),
            "n_test": int(len(x_test)),
            "positive_rate": round(float(target.mean()), 4),
            "feature_importances": self._ranked_importances(),
        }
        self._fitted = True
        return self

    def predict_proba(self, sessions: pd.DataFrame) -> np.ndarray:
        self._require_fitted()
        return self.model.predict_proba(sessions.loc[:, self.feature_columns].astype(float))[:, 1]

    def out_of_fold_proba(self, sessions: pd.DataFrame, n_splits: int = 5) -> np.ndarray:
        features = sessions.loc[:, self.feature_columns].astype(float)
        target = sessions["converted"].astype(int)
        splits = min(n_splits, int(target.value_counts().min()))
        folds = StratifiedKFold(n_splits=splits, shuffle=True, random_state=self.random_state)
        return cross_val_predict(
            clone(self.model), features, target, cv=folds, method="predict_proba"
        )[:, 1]

    def save(self, path: Path | str) -> None:
        self._require_fitted()
        joblib.dump(
            {
                "model": self.model,
                "feature_columns": self.feature_columns,
                "metrics": self.metrics_,
                "test_size": self.test_size,
                "random_state": self.random_state,
            },
            path,
        )

    @classmethod
    def load(cls, path: Path | str) -> "ConversionPredictor":
        payload = joblib.load(path)
        predictor = cls(
            feature_columns=payload["feature_columns"],
            test_size=payload["test_size"],
            random_state=payload["random_state"],
        )
        predictor.model = payload["model"]
        predictor.metrics_ = payload["metrics"]
        predictor._fitted = True
        return predictor

    def _ranked_importances(self) -> list[dict]:
        ranked = sorted(
            zip(self.feature_columns, self.model.feature_importances_),
            key=lambda pair: pair[1],
            reverse=True,
        )
        return [{"feature": name, "importance": round(float(score), 4)} for name, score in ranked]

    def _require_fitted(self) -> None:
        if not self._fitted:
            raise RuntimeError("ConversionPredictor has not been fitted")
