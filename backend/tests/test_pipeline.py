import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.database import Database
from app.core.feature_engineer import FeatureEngineer, model_feature_columns
from app.core.models import EVENT_COLUMNS, EVENT_TYPES, PAGE_SECTIONS, UserSession
from app.core.simulator import ClickstreamSimulator
from app.main import Settings, create_app
from app.ml.predictor import ConversionPredictor
from app.ml.segmentation import PERSONAS, UserSegmenter

N_SESSIONS = 400
REFERENCE_TIME_MS = 1_760_000_000_000


@pytest.fixture(scope="module")
def events() -> pd.DataFrame:
    return ClickstreamSimulator(seed=11, reference_time_ms=REFERENCE_TIME_MS).generate(N_SESSIONS)


@pytest.fixture(scope="module")
def sessions(events) -> pd.DataFrame:
    return FeatureEngineer().transform(events)


@pytest.fixture(scope="module")
def segmenter(sessions) -> UserSegmenter:
    return UserSegmenter().fit(sessions)


@pytest.fixture(scope="module")
def predictor(sessions) -> ConversionPredictor:
    return ConversionPredictor().fit(sessions)


@pytest.fixture()
def client(tmp_path):
    settings = Settings(
        database_path=tmp_path / "test.db",
        model_dir=tmp_path / "models",
        allowed_origins=("http://localhost:5173",),
        seed_on_startup=False,
    )
    return TestClient(create_app(settings))


def event_row(session_id, event_type, ts, section=None, value=0.0, tag=None, conversion=False):
    return {
        "session_id": session_id,
        "event_type": event_type,
        "timestamp_ms": ts,
        "section": section,
        "tag": tag,
        "css_selector": None,
        "text_snippet": None,
        "x": None,
        "y": None,
        "value": value,
        "is_conversion": conversion,
    }


class TestSimulator:
    def test_event_schema(self, events):
        assert list(events.columns) == list(EVENT_COLUMNS)
        assert set(events["event_type"]).issubset(set(EVENT_TYPES))
        assert events["session_id"].nunique() == N_SESSIONS

    def test_same_seed_is_reproducible(self):
        first = ClickstreamSimulator(seed=3, reference_time_ms=REFERENCE_TIME_MS).generate(50)
        second = ClickstreamSimulator(seed=3, reference_time_ms=REFERENCE_TIME_MS).generate(50)
        pd.testing.assert_frame_equal(first, second)

    def test_covers_most_interaction_types(self, events):
        assert len(set(events["event_type"])) >= 11


class TestFeatureEngineer:
    def test_one_row_per_session(self, sessions):
        assert len(sessions) == N_SESSIONS
        assert sessions["session_id"].is_unique
        assert list(sessions.columns) == FeatureEngineer().columns

    def test_model_features_are_present_and_finite(self, sessions):
        features = sessions[model_feature_columns()]
        assert features.shape == (N_SESSIONS, len(model_feature_columns()))
        assert np.isfinite(features.to_numpy(dtype=float)).all()

    def test_attention_proportions_are_bounded(self, sessions):
        attention = sessions[[f"attention_{s}" for s in PAGE_SECTIONS]]
        assert (attention >= 0).all().all()
        assert (attention.sum(axis=1) <= 1.0 + 1e-9).all()

    def test_scores_stay_in_range(self, sessions):
        assert sessions["engagement_score"].between(0, 100).all()
        assert (sessions["friction_index"] >= 0).all()
        assert set(sessions["converted"].unique()) <= {0, 1}

    def test_rows_validate_as_user_sessions(self, sessions):
        record = sessions.iloc[0].to_dict()
        record["converted"] = bool(record["converted"])
        assert UserSession(**record).session_id == record["session_id"]

    def test_known_session_values(self):
        rows = [
            event_row("s1", "hover_dwell", 10_000, "hero", value=10_000),
            event_row("s1", "hover_dwell", 30_000, "pricing", value=20_000),
            event_row("s1", "click", 12_000, "hero", tag="button"),
            event_row("s1", "click", 13_000, "hero", tag="div"),
            event_row("s1", "rage_click", 15_000, "pricing", value=4),
            event_row("s1", "form_abandon", 25_000, "checkout", value=1),
            event_row("s1", "scroll_depth", 20_000, "pricing", value=64),
            event_row("s1", "tab_visibility", 16_000, None, value=0),
            event_row("s1", "tab_visibility", 20_000, None, value=0),
            event_row("s1", "click", 30_000, "checkout", tag="button", conversion=True),
        ]
        result = FeatureEngineer().transform(pd.DataFrame(rows)).iloc[0]

        assert result["duration_ms"] == 30_000
        assert result["attention_hero"] == pytest.approx(10_000 / 30_000)
        assert result["attention_pricing"] == pytest.approx(20_000 / 30_000)
        assert result["click_count"] == 2
        assert result["meaningful_clicks"] == 1
        assert result["rage_clicks"] == 1
        assert result["form_abandons"] == 1
        assert result["tab_switches"] == 2
        assert result["rapid_tab_switches"] == 1
        assert result["friction_index"] == pytest.approx(2 * 1 + 1.5 * 1 + 1)
        assert result["max_scroll_depth"] == 64
        assert result["exit_section"] == "pricing"
        assert result["converted"] == 1

    def test_empty_input_returns_empty_frame_with_schema(self):
        empty = pd.DataFrame(columns=list(EVENT_COLUMNS))
        result = FeatureEngineer().transform(empty)
        assert result.empty
        assert list(result.columns) == FeatureEngineer().columns

    def test_missing_columns_are_rejected(self):
        with pytest.raises(ValueError):
            FeatureEngineer().transform(pd.DataFrame({"session_id": ["a"]}))


class TestUserSegmenter:
    def test_every_persona_is_assigned_once(self, segmenter):
        assert sorted(segmenter.cluster_personas_.values()) == sorted(PERSONAS)

    def test_predictions_use_known_personas(self, segmenter, sessions):
        labels = segmenter.predict(sessions)
        assert len(labels) == N_SESSIONS
        assert set(labels) <= set(PERSONAS)

    def test_silhouette_is_within_bounds(self, segmenter):
        assert -1.0 <= segmenter.metrics_["silhouette_score"] <= 1.0
        assert sum(segmenter.metrics_["cluster_sizes"].values()) == N_SESSIONS

    def test_profile_accounts_for_all_sessions(self, segmenter, sessions):
        profiled = sessions.assign(segment=segmenter.predict(sessions))
        assert sum(row["sessions"] for row in segmenter.profile(profiled)) == N_SESSIONS

    def test_save_and_load_preserve_predictions(self, segmenter, sessions, tmp_path):
        path = tmp_path / "segmenter.joblib"
        segmenter.save(path)
        restored = UserSegmenter.load(path)
        assert (restored.predict(sessions) == segmenter.predict(sessions)).all()

    def test_rejects_unsupported_cluster_count(self):
        with pytest.raises(ValueError):
            UserSegmenter(n_clusters=3)

    def test_requires_fit_before_predict(self, sessions):
        with pytest.raises(RuntimeError):
            UserSegmenter().predict(sessions)


class TestConversionPredictor:
    def test_metrics_are_bounded(self, predictor):
        metrics = predictor.metrics_
        for name in ("roc_auc", "precision", "recall", "f1"):
            assert 0.0 <= metrics[name] <= 1.0
        assert metrics["roc_auc"] > 0.7

    def test_split_is_80_20_and_confusion_matrix_matches(self, predictor):
        metrics = predictor.metrics_
        assert metrics["n_train"] + metrics["n_test"] == N_SESSIONS
        assert metrics["n_test"] == round(0.2 * N_SESSIONS)
        assert np.sum(metrics["confusion_matrix"]) == metrics["n_test"]

    def test_feature_importances_are_ranked_and_normalised(self, predictor):
        importances = predictor.metrics_["feature_importances"]
        scores = [item["importance"] for item in importances]
        assert scores == sorted(scores, reverse=True)
        assert sum(scores) == pytest.approx(1.0, abs=0.01)
        assert {item["feature"] for item in importances} == set(model_feature_columns())

    def test_probabilities_are_valid(self, predictor, sessions):
        probabilities = predictor.predict_proba(sessions)
        assert probabilities.shape == (N_SESSIONS,)
        assert ((probabilities >= 0) & (probabilities <= 1)).all()

    def test_out_of_fold_probabilities_are_valid(self, predictor, sessions):
        probabilities = predictor.out_of_fold_proba(sessions)
        assert probabilities.shape == (N_SESSIONS,)
        assert ((probabilities >= 0) & (probabilities <= 1)).all()

    def test_save_and_load_preserve_predictions(self, predictor, sessions, tmp_path):
        path = tmp_path / "predictor.joblib"
        predictor.save(path)
        restored = ConversionPredictor.load(path)
        np.testing.assert_allclose(restored.predict_proba(sessions), predictor.predict_proba(sessions))

    def test_single_class_is_rejected(self, sessions):
        with pytest.raises(ValueError):
            ConversionPredictor().fit(sessions.assign(converted=0))


class TestDatabase:
    def test_event_round_trip_and_source_filtering(self, events, tmp_path):
        database = Database(tmp_path / "events.db")
        sample = events.head(200)
        assert database.insert_events(sample, source="simulated") == 200
        assert database.insert_events(sample.head(10), source="live") == 10
        assert database.event_counts() == {"simulated": 200, "live": 10}

        database.delete_events(source="simulated")
        loaded = database.load_events()
        assert len(loaded) == 10
        assert list(loaded.columns) == list(EVENT_COLUMNS)


class TestApi:
    def test_health(self, client):
        assert client.get("/health").json() == {"status": "ok"}

    def test_empty_state_before_any_data(self, client):
        assert client.get("/api/overview").json()["has_data"] is False
        assert client.get("/api/segments").json()["has_data"] is False
        assert client.get("/api/model-metrics").json() == {"trained": False}

    def test_ingest_accepts_valid_events_and_truncates_snippets(self, client):
        payload = {
            "events": [
                {
                    "session_id": "live-1",
                    "event_type": "click",
                    "timestamp_ms": 1000,
                    "section": "Pricing",
                    "tag": "BUTTON",
                    "text_snippet": "x" * 200,
                }
            ]
        }
        response = client.post("/api/ingest", json=payload)
        assert response.status_code == 200
        assert response.json() == {"accepted": 1}

    def test_ingest_rejects_unknown_event_types(self, client):
        payload = {"events": [{"session_id": "a", "event_type": "bogus", "timestamp_ms": 1}]}
        assert client.post("/api/ingest", json=payload).status_code == 422

    def test_ingest_rejects_empty_batches(self, client):
        assert client.post("/api/ingest", json={"events": []}).status_code == 422

    def test_simulate_populates_every_read_endpoint(self, client):
        response = client.post("/api/simulate", params={"n_sessions": 200, "seed": 5})
        assert response.status_code == 200
        assert response.json()["total_sessions"] == 200

        overview = client.get("/api/overview").json()
        assert overview["has_data"] is True
        assert overview["kpis"]["total_sessions"] == 200
        assert len(overview["section_attention"]) == len(PAGE_SECTIONS)
        assert overview["funnel"][-1]["stage"] == "converted"

        segments = client.get("/api/segments").json()
        assert {row["persona"] for row in segments["segments"]} <= set(PERSONAS)
        assert sum(row["sessions"] for row in segments["segments"]) == 200

        metrics = client.get("/api/model-metrics").json()
        assert metrics["trained"] is True
        assert 0.0 <= metrics["conversion_model"]["roc_auc"] <= 1.0
        assert -1.0 <= metrics["segmentation"]["silhouette_score"] <= 1.0

    def test_simulate_twice_replaces_previous_simulated_sessions(self, client):
        client.post("/api/simulate", params={"n_sessions": 100, "seed": 1})
        client.post("/api/simulate", params={"n_sessions": 100, "seed": 2})
        assert client.get("/api/overview").json()["kpis"]["total_sessions"] == 100

    def test_simulate_validates_session_count(self, client):
        assert client.post("/api/simulate", params={"n_sessions": 5}).status_code == 422

    def test_ingest_accepts_text_plain_bodies_from_the_browser_sdk(self, client):
        payload = {"events": [{"session_id": "live-2", "event_type": "scroll_depth", "timestamp_ms": 5, "value": 40}]}
        response = client.post(
            "/api/ingest",
            content=json.dumps(payload),
            headers={"Content-Type": "text/plain;charset=UTF-8"},
        )
        assert response.status_code == 200
        assert response.json() == {"accepted": 1}

    def test_ingest_rejects_malformed_and_oversized_bodies(self, client):
        assert client.post("/api/ingest", content="not json").status_code == 422
        assert client.post("/api/ingest", content=b" " * 1_000_001).status_code == 413

    def test_retrain_without_events_is_rejected(self, client):
        response = client.post("/api/retrain")
        assert response.status_code == 422
        assert "no events" in response.json()["detail"]

    def test_retrain_with_too_few_sessions_is_rejected(self, client):
        events = [event_row(f"s{i}", "click", 1000, "hero", tag="button") for i in range(3)]
        cleaned = [{key: value for key, value in event.items() if value is not None} for event in events]
        client.post("/api/ingest", content=json.dumps({"events": cleaned}))
        assert client.post("/api/retrain").status_code == 422

    def test_ingested_events_flow_through_retrain_into_every_read_endpoint(self, client):
        generated = ClickstreamSimulator(seed=9, reference_time_ms=REFERENCE_TIME_MS).generate(150)
        records = generated.astype(object).where(generated.notna(), None).to_dict("records")
        for start in range(0, len(records), 1000):
            chunk = records[start : start + 1000]
            response = client.post("/api/ingest", content=json.dumps({"events": chunk}))
            assert response.status_code == 200

        retrained = client.post("/api/retrain")
        assert retrained.status_code == 200
        assert retrained.json()["total_sessions"] == 150
        assert retrained.json()["index_documents"] > 0

        overview = client.get("/api/overview").json()
        assert overview["kpis"]["total_sessions"] == 150
        assert overview["data_sources"] == {"live": len(records)}
        assert client.get("/api/model-metrics").json()["trained"] is True
