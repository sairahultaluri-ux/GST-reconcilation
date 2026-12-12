import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1 import (
    auth,
    clients,
    dashboard,
    exceptions,
    reconciliation,
    reports,
    settings as settings_router,
    uploads,
    users,
)
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.demo_seeder import ensure_seed_users_and_rules

app_settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = SessionLocal()
    try:
        ensure_seed_users_and_rules(db)
    except Exception:
        # Tables may not exist before initial alembic upgrade head
        db.rollback()
    finally:
        db.close()
    yield


app = FastAPI(
    title=app_settings.APP_NAME,
    version="1.0.0",
    description=(
        "Production-oriented Multi-Client GST Automation & Reconciliation Platform for Chartered Accountants "
        "and audit teams. Assists reconciliation and working preparation; does not replace professional judgment "
        "or GST portal filing validation."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.CORS_ORIGINS,
    allow_origin_regex=r"https://.*\.vercel\.app" if os.getenv("VERCEL") else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(users.router, prefix=API_PREFIX)
app.include_router(clients.router, prefix=API_PREFIX)
app.include_router(uploads.router, prefix=API_PREFIX)
app.include_router(reconciliation.router, prefix=API_PREFIX)
app.include_router(exceptions.router, prefix=API_PREFIX)
app.include_router(reports.router, prefix=API_PREFIX)
app.include_router(dashboard.router, prefix=API_PREFIX)
app.include_router(settings_router.router, prefix=API_PREFIX)


@app.get("/health", tags=["Health"])
@app.get("/api/health", tags=["Health"])
def health_check():
    db_configured = "localhost:5432/gst_reconciliation" not in app_settings.DATABASE_URL
    return {
        "status": "ok",
        "app": app_settings.APP_NAME,
        "env": app_settings.APP_ENV,
        "database_configured": db_configured,
    }


def _mount_frontend_spa() -> None:
    raw_dir = (app_settings.FRONTEND_DIST_DIR or "").strip()
    if not raw_dir:
        return
    dist_dir = Path(raw_dir).resolve()
    index_html = dist_dir / "index.html"
    if not index_html.is_file():
        return

    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="API route not found")
        if full_path:
            candidate = (dist_dir / full_path).resolve()
            if candidate.is_relative_to(dist_dir) and candidate.is_file():
                return FileResponse(str(candidate))
        return FileResponse(str(index_html))


_mount_frontend_spa()
