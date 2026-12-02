# Clickstream Attention ML

A clickstream and attention intelligence platform. It captures granular browser interactions, computes per-section attention and friction metrics with NumPy and Pandas, segments visitors and predicts conversion with scikit-learn, and (in later phases) lets business teams query the results through a LangChain + FAISS assistant in a React dashboard.

The full specification is in [docs/PRD.md](docs/PRD.md).

## Status

| Phase | Scope | State |
| :--- | :--- | :--- |
| 1 | Backend data engine, ML pipeline, REST API, tests | Complete |
| 2 | LangChain + FAISS RAG analyst, `POST /api/ask` | Planned |
| 3 | React + Vite dashboard | Planned |
| 4 | JavaScript tracker SDK and Chrome extension | Planned |

## Quick start

Requires Python 3.11 or newer.

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
uvicorn app.main:app --reload
```

Generate a dataset and inspect it:

```bash
curl -X POST "http://localhost:8000/api/simulate?n_sessions=500"
curl http://localhost:8000/api/overview
curl http://localhost:8000/api/segments
curl http://localhost:8000/api/model-metrics
```

Interactive API docs are served at `http://localhost:8000/docs`.

## API

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Liveness check |
| `POST` | `/api/ingest` | Store a batch of tracked events (1 to 1000 per request) |
| `POST` | `/api/simulate` | Replace simulated traffic with `n_sessions` (100 to 1000), then rebuild features and retrain models |
| `GET` | `/api/overview` | KPIs, per-section attention and drop-off, conversion funnel |
| `GET` | `/api/segments` | Persona distribution and per-persona statistics |
| `GET` | `/api/model-metrics` | ROC-AUC, precision, recall, F1, confusion matrix, feature importances, silhouette score |

Read endpoints return an empty-state payload (`has_data: false` or `trained: false`) until the first simulation or pipeline run.

## Backend layout

```
backend/
  app/
    core/
      models.py             Pydantic schemas and shared constants
      database.py           SQLite access for events, sessions and model runs
      simulator.py          ClickstreamSimulator
      feature_engineer.py   FeatureEngineer (vectorised per-session features)
    ml/
      segmentation.py       UserSegmenter (StandardScaler + KMeans)
      predictor.py          ConversionPredictor (RandomForest)
      pipeline.py           AnalyticsPipeline orchestration and read models
    main.py                 FastAPI application factory
  tests/test_pipeline.py
  models/                   Persisted joblib artifacts (git-ignored)
```

## How the metrics are defined

- **Section dwell** is the sum of `hover_dwell` durations in that section.
- **Attention proportion** is section dwell divided by the larger of session duration and total dwell, so proportions never exceed 1.
- **Engagement score** is 0 to 100: 40% dwell (saturating at 2 minutes), 30% scroll depth, 30% meaningful clicks (saturating at 8).
- **Friction index** is `2 * rage_clicks + 1.5 * form_abandons + rapid_tab_switches`. A rapid switch is a tab-hidden event within 30 seconds of the previous one. Sessions at or above 4.0 count as friction alerts.
- **Drop-off rate** for a section is the share of sessions that reached it (at least 1 second of dwell) and ended there without converting.
- **Conversion** is any click flagged `is_conversion`. Conversion clicks are excluded from click counts so the label does not leak into the features.
- **Conversion probability** stored per session comes from 5-fold out-of-fold predictions, not in-sample scores.

## Configuration

Copy `.env.example` to `.env` at the repository root.

| Variable | Used by | Description |
| :--- | :--- | :--- |
| `ALLOWED_ORIGINS` | backend | Comma-separated CORS origins |
| `SEED_ON_STARTUP` | backend | Simulate 500 sessions on boot when the database has none |
| `DATABASE_PATH` | backend | SQLite file location (defaults to `backend/clickstream.db`) |
| `MODEL_DIR` | backend | Directory for joblib artifacts (defaults to `backend/models`) |
| `GEMINI_API_KEY` | backend, Phase 2 | Gemini access for the RAG analyst |
| `VITE_API_BASE_URL` | frontend, Phase 3 | Backend base URL |

## Deployment

The backend deploys to Render using `render.yaml` (root directory `backend`). Render's free tier has an ephemeral filesystem, so the database is recreated after each spin-down; `SEED_ON_STARTUP=true` repopulates it automatically.
