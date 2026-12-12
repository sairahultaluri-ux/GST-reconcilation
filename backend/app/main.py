import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
