import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.core.database import Database
from app.core.models import EventBatch
from app.ml.pipeline import AnalyticsPipeline

load_dotenv()

BACKEND_DIR = Path(__file__).resolve().parents[1]
logger = logging.getLogger("clickstream")


@dataclass(frozen=True)
class Settings:
    database_path: Path
    model_dir: Path
    allowed_origins: tuple[str, ...]
    seed_on_startup: bool
    seed_sessions: int = 500

    @classmethod
    def from_env(cls) -> "Settings":
        origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173")
        return cls(
            database_path=Path(os.getenv("DATABASE_PATH") or BACKEND_DIR / "clickstream.db"),
            model_dir=Path(os.getenv("MODEL_DIR") or BACKEND_DIR / "models"),
            allowed_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
            seed_on_startup=os.getenv("SEED_ON_STARTUP", "false").lower() == "true",
        )


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or Settings.from_env()
    database = Database(settings.database_path)
    pipeline = AnalyticsPipeline(database, settings.model_dir)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.seed_on_startup and not pipeline.has_sessions():
            logger.info("seeding %d simulated sessions", settings.seed_sessions)
            pipeline.simulate(settings.seed_sessions)
        yield

    app = FastAPI(title="Clickstream Attention Intelligence API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/api/ingest")
    def ingest(batch: EventBatch) -> dict:
        frame = pd.DataFrame([event.model_dump() for event in batch.events])
        accepted = database.insert_events(frame, source="live")
        return {"accepted": accepted}

    @app.post("/api/simulate")
    def simulate(
        n_sessions: int = Query(500, ge=100, le=1000),
        seed: Optional[int] = Query(None),
    ) -> dict:
        try:
            return pipeline.simulate(n_sessions, seed)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    @app.get("/api/overview")
    def overview() -> dict:
        return pipeline.overview()

    @app.get("/api/segments")
    def segments() -> dict:
        return pipeline.segments()

    @app.get("/api/model-metrics")
    def model_metrics() -> dict:
        return pipeline.model_metrics()

    return app


app = create_app()
