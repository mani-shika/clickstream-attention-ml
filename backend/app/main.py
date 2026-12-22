import json
import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pandas as pd
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request ,Response
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.runnables import Runnable
from pydantic import ValidationError

from app.core.database import Database
from app.core.models import AskRequest, EventBatch
from app.core.ratelimit import RateLimiter
from app.ml.pipeline import AnalyticsPipeline
from app.rag.analyst import DEFAULT_MODEL, ClickstreamRAGAnalyst

load_dotenv()

BACKEND_DIR = Path(__file__).resolve().parents[1]
MAX_INGEST_BYTES = 1_000_000
INGEST_PATH = "/api/ingest"
logger = logging.getLogger("clickstream")


@dataclass(frozen=True)
class Settings:
    database_path: Path
    model_dir: Path
    allowed_origins: tuple[str, ...]
    seed_on_startup: bool
    seed_sessions: int = 500
    gemini_api_key: Optional[str] = None
    gemini_model: str = DEFAULT_MODEL
    ask_limit_per_minute: int = 20
    heavy_limit_per_minute: int = 6

    @classmethod
    def from_env(cls) -> "Settings":
        origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173")
        return cls(
            database_path=Path(os.getenv("DATABASE_PATH") or BACKEND_DIR / "clickstream.db"),
            model_dir=Path(os.getenv("MODEL_DIR") or BACKEND_DIR / "models"),
            allowed_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
            seed_on_startup=os.getenv("SEED_ON_STARTUP", "false").lower() == "true",
            gemini_api_key=(os.getenv("GEMINI_API_KEY") or "").strip() or None,
            gemini_model=os.getenv("GEMINI_MODEL") or DEFAULT_MODEL,
        )


def limit_requests(limiter: RateLimiter):
    def check(request: Request) -> None:
        client = request.client.host if request.client else "unknown"
        if not limiter.allow(client):
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Wait a moment and try again.",
                headers={"Retry-After": str(int(limiter.window_seconds))},
            )

    return Depends(check)


def create_app(settings: Optional[Settings] = None, llm: Optional[Runnable] = None) -> FastAPI:
    settings = settings or Settings.from_env()
    database = Database(settings.database_path)
    pipeline = AnalyticsPipeline(database, settings.model_dir)
    analyst = ClickstreamRAGAnalyst(
        api_key=settings.gemini_api_key, model_name=settings.gemini_model, llm=llm
    )
    ask_limit = limit_requests(RateLimiter(settings.ask_limit_per_minute))
    heavy_limit = limit_requests(RateLimiter(settings.heavy_limit_per_minute))

    def refresh_index() -> int:
        snapshot = pipeline.snapshot()
        if not snapshot["overview"]["has_data"]:
            return 0
        return analyst.rebuild(snapshot)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.seed_on_startup and not pipeline.has_sessions():
            logger.info("seeding %d simulated sessions", settings.seed_sessions)
            pipeline.simulate(settings.seed_sessions)
        refresh_index()
        yield

    app = FastAPI(title="Clickstream Attention Intelligence API", version="0.2.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    @app.middleware("http")
    async def open_ingest_to_any_origin(request: Request, call_next):
        if request.url.path != INGEST_PATH:
            return await call_next(request)
        if request.method == "OPTIONS":
            return Response(
                status_code=204,
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "POST, OPTIONS",
                    "Access-Control-Allow-Headers": "content-type",
                    "Access-Control-Max-Age": "86400",
                },
            )
        response = await call_next(request)
        response.headers["Access-Control-Allow-Origin"] = "*"
        return response

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post(INGEST_PATH)
    async def ingest(request: Request) -> dict:
        body = await request.body()
        if len(body) > MAX_INGEST_BYTES:
            raise HTTPException(status_code=413, detail="Batch is too large")
        try:
            batch = EventBatch.model_validate_json(body)
        except ValidationError as error:
            raise HTTPException(status_code=422, detail=json.loads(error.json(include_url=False))) from error
        frame = pd.DataFrame([event.model_dump() for event in batch.events])
        return {"accepted": database.insert_events(frame, source="live")}

    @app.post("/api/simulate", dependencies=[heavy_limit])
    def simulate(
        n_sessions: int = Query(500, ge=100, le=1000),
        seed: Optional[int] = Query(None),
    ) -> dict:
        try:
            summary = pipeline.simulate(n_sessions, seed)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return {**summary, "index_documents": refresh_index()}

    @app.post("/api/retrain", dependencies=[heavy_limit])
    def retrain() -> dict:
        try:
            summary = pipeline.run()
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return {**summary, "index_documents": refresh_index()}

    @app.get("/api/overview")
    def overview() -> dict:
        return pipeline.overview()

    @app.get("/api/segments")
    def segments() -> dict:
        return pipeline.segments()

    @app.get("/api/model-metrics")
    def model_metrics() -> dict:
        return pipeline.model_metrics()

    @app.post("/api/ask", dependencies=[ask_limit])
    def ask(payload: AskRequest) -> dict:
        return analyst.ask(payload.question)

    return app


app = create_app()
