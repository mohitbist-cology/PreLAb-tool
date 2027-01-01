from __future__ import annotations

from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.routers import (
    audit,
    auth,
    behavior,
    dosing,
    evaluations,
    projects,
    randomization,
    reports,
    sample_size,
    sex_id,
    sharing,
    subjects,
    undo,
)
from app.seed import seed_builtin_assays


def _ensure_additive_columns() -> None:
    """Safely add new nullable columns to existing SQLite / PostgreSQL tables without losing any data."""
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    if "projects" not in insp.get_table_names():
        return
    existing = {c["name"] for c in insp.get_columns("projects")}
    is_pg = engine.dialect.name == "postgresql"
    json_type = "JSON" if is_pg else "JSON"
    with engine.begin() as conn:
        if "detected_disease" not in existing:
            conn.execute(text("ALTER TABLE projects ADD COLUMN detected_disease VARCHAR(80)"))
        if "evaluation_parameters_json" not in existing:
            conn.execute(text(f"ALTER TABLE projects ADD COLUMN evaluation_parameters_json {json_type}"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _ensure_additive_columns()
    db = SessionLocal()
    try:
        seed_builtin_assays(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=f"{settings.APP_NAME} API",
    description=f"{settings.APP_TAGLINE} — Preclinical Research Management System (PRMS).",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_static_cache_headers(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "ok",
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_dialect": engine.dialect.name,
    }


for router in (
    auth.router,
    projects.router,
    sample_size.router,
    subjects.router,
    randomization.router,
    dosing.router,
    behavior.router,
    reports.router,
    audit.router,
    sex_id.router,
    evaluations.router,
    sharing.router,
    undo.router,
):
    app.include_router(router, prefix=settings.API_V1_PREFIX)


# Serve built React frontend in single-container production deployments (e.g., Google Cloud Run)
_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
if _STATIC_DIR.is_dir():
    _assets_dir = _STATIC_DIR / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path == "health":
            raise HTTPException(status_code=404, detail="Not found")
        candidate = _STATIC_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(_STATIC_DIR / "index.html"))
