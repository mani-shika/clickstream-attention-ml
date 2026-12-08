import threading
from pathlib import Path
from typing import Optional

import pandas as pd

from app.core.database import Database
from app.core.feature_engineer import FRICTION_ALERT_THRESHOLD, FeatureEngineer
from app.core.models import PAGE_SECTIONS
from app.core.simulator import ClickstreamSimulator
from app.ml.predictor import ConversionPredictor
from app.ml.segmentation import UserSegmenter

FUNNEL_STAGES = ("hero", "features", "pricing", "checkout")
SEGMENTER_FILE = "segmenter.joblib"
PREDICTOR_FILE = "predictor.joblib"


class AnalyticsPipeline:
    def __init__(self, database: Database, model_dir: Path | str):
        self.database = database
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.feature_engineer = FeatureEngineer()
        self._lock = threading.RLock()

    def simulate(self, n_sessions: int = 500, seed: Optional[int] = None) -> dict:
        with self._lock:
            events = ClickstreamSimulator(seed=seed).generate(n_sessions)
            self.database.delete_events(source="simulated")
            self.database.insert_events(events, source="simulated")
            summary = self.run()
        return {"sessions_generated": n_sessions, "events_generated": int(len(events)), **summary}

    def run(self) -> dict:
        with self._lock:
            events = self.database.load_events()
            if events.empty:
                raise ValueError("no events to train on; ingest events or run a simulation first")
            sessions = self.feature_engineer.transform(events)

            segmenter = UserSegmenter().fit(sessions)
            predictor = ConversionPredictor().fit(sessions)

            sessions["segment"] = segmenter.predict(sessions)
            sessions["conversion_probability"] = predictor.out_of_fold_proba(sessions).round(4)

            self.database.replace_sessions(sessions)
            segmenter.save(self.model_dir / SEGMENTER_FILE)
            predictor.save(self.model_dir / PREDICTOR_FILE)
            self.database.save_model_run("segmentation", segmenter.metrics_, len(sessions))
            self.database.save_model_run("conversion", predictor.metrics_, len(sessions))

        return {
            "total_sessions": int(len(sessions)),
            "roc_auc": predictor.metrics_["roc_auc"],
            "silhouette_score": segmenter.metrics_["silhouette_score"],
        }

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "overview": self.overview(),
                "segments": self.segments(),
                "model_metrics": self.model_metrics(),
            }

    def has_sessions(self) -> bool:
        with self._lock:
            return not self.database.load_sessions().empty

    def overview(self) -> dict:
        with self._lock:
            sessions = self.database.load_sessions()
            sources = self.database.event_counts()
        if sessions.empty:
            return {
                "has_data": False,
                "data_sources": sources,
                "kpis": {
                    "total_sessions": 0,
                    "conversion_rate": 0.0,
                    "avg_engagement_score": 0.0,
                    "friction_alerts": 0,
                    "avg_session_seconds": 0.0,
                },
                "section_attention": [],
                "funnel": [],
            }

        total = len(sessions)
        converted = int(sessions["converted"].sum())
        return {
            "has_data": True,
            "data_sources": sources,
            "kpis": {
                "total_sessions": total,
                "conversion_rate": round(converted / total, 4),
                "avg_engagement_score": round(float(sessions["engagement_score"].mean()), 2),
                "friction_alerts": int((sessions["friction_index"] >= FRICTION_ALERT_THRESHOLD).sum()),
                "avg_session_seconds": round(float(sessions["duration_ms"].mean()) / 1000, 1),
            },
            "section_attention": self._section_attention(sessions),
            "funnel": self._funnel(sessions, converted),
        }

    def segments(self) -> dict:
        with self._lock:
            sessions = self.database.load_sessions()
            run = self.database.latest_model_run("segmentation")
        if sessions.empty or "segment" not in sessions.columns:
            return {"has_data": False, "total_sessions": 0, "silhouette_score": None, "segments": []}
        return {
            "has_data": True,
            "total_sessions": int(len(sessions)),
            "silhouette_score": run["metrics"]["silhouette_score"] if run else None,
            "segments": UserSegmenter().profile(sessions),
        }

    def model_metrics(self) -> dict:
        with self._lock:
            conversion = self.database.latest_model_run("conversion")
            segmentation = self.database.latest_model_run("segmentation")
        if conversion is None or segmentation is None:
            return {"trained": False}
        return {
            "trained": True,
            "trained_at": conversion["created_at"],
            "n_sessions": conversion["n_sessions"],
            "conversion_model": conversion["metrics"],
            "segmentation": segmentation["metrics"],
        }

    @staticmethod
    def _section_attention(sessions: pd.DataFrame) -> list[dict]:
        total = len(sessions)
        rows = []
        for section in PAGE_SECTIONS:
            reached = sessions[f"reached_{section}"] == 1
            n_reached = int(reached.sum())
            exits = int(((sessions["exit_section"] == section) & (sessions["converted"] == 0)).sum())
            converted_after = int(sessions.loc[reached, "converted"].sum())
            rows.append(
                {
                    "section": section,
                    "avg_attention_pct": round(float(sessions[f"attention_{section}"].mean()) * 100, 2),
                    "reach_rate": round(n_reached / total, 4),
                    "drop_off_rate": round(exits / n_reached, 4) if n_reached else 0.0,
                    "conversion_rate_when_reached": round(converted_after / n_reached, 4) if n_reached else 0.0,
                }
            )
        return rows

    @staticmethod
    def _funnel(sessions: pd.DataFrame, converted: int) -> list[dict]:
        total = len(sessions)
        counts = [(stage, int(sessions[f"reached_{stage}"].sum())) for stage in FUNNEL_STAGES]
        counts.append(("converted", converted))
        funnel = []
        previous = total
        for stage, count in counts:
            funnel.append(
                {
                    "stage": stage,
                    "sessions": count,
                    "rate": round(count / total, 4),
                    "drop_off_from_previous": round(max(previous - count, 0) / previous, 4) if previous else 0.0,
                }
            )
            previous = count
        return funnel
