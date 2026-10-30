from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api.reference_planner import router as reference_planner_router
from app.api.routes import router
from app.core.config import get_settings
from app.datasets.benchmarks import migrate_legacy_references
from app.datasets.fixtures import ingest_synthetic
from app.db.session import SessionLocal, init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with SessionLocal() as db:
        migrate_legacy_references(db)
        if get_settings().app_env == "test":
            ingest_synthetic(db)
    yield


app = FastAPI(
    title="VisRevamp API",
    version="0.1.0",
    description="Evidence-centric human-in-the-loop semantic annotation repair API.",
    lifespan=lifespan,
)
app.add_middleware(GZipMiddleware, minimum_size=1_000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
app.include_router(reference_planner_router)
