from __future__ import annotations
import logging
import mimetypes
import os
import sys
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import settings, FRONTEND_DIST_DIR
from .db.database import engine, init_db
from .services.scheduler_service import scheduler_service
from .api import (
    overview_router,
    health_router,
    config_router,
    dashboard_router,
    ticker_router,
    refresh_router,
    cds_router,
    analytics_router,
    liquidity_router,
    workspace_router,
    valuation_router,
    positioning_router,
)

# Ensure standard web MIME types are registered reliably on Windows (Registry can override .js)
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/javascript", ".mjs")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("image/x-icon", ".ico")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("font/woff2", ".woff2")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
# HTTPX request summaries include the complete query string at INFO.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("us_quant_terminal")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing database...")
    init_db()
    scheduler_service.start()
    logger.info("Database initialized. Ready to serve.")
    try:
        yield
    finally:
        scheduler_service.stop()
        if getattr(app.state, "desktop_instance", None):
            engine.dispose()


app = FastAPI(
    title="US Cross-Asset Quant Terminal API",
    description="Options, credit, liquidity, valuation, positioning and research. THETADATA FREE EOD · 1-DAY DELAYED. Option IV and Delta are local BSM estimates.",
    version=__version__,
    lifespan=lifespan,
)

# Restrict CORS origins to configured local/trusted frontends
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Register routers under /api
app.include_router(overview_router, prefix="/api")
app.include_router(health_router, prefix="/api")
app.include_router(config_router, prefix="/api")
app.include_router(dashboard_router, prefix="/api")
app.include_router(ticker_router, prefix="/api")
app.include_router(refresh_router, prefix="/api")
app.include_router(cds_router, prefix="/api")
app.include_router(analytics_router, prefix="/api")
app.include_router(liquidity_router, prefix="/api")
app.include_router(workspace_router, prefix="/api")
app.include_router(valuation_router, prefix="/api")
app.include_router(positioning_router, prefix="/api")


def _should_serve_frontend() -> bool:
    if FRONTEND_DIST_DIR is None or not (FRONTEND_DIST_DIR / "index.html").is_file():
        return False
    if getattr(sys, "frozen", False):
        return True
    return os.environ.get("SERVE_FRONTEND", "").strip().lower() in ("1", "true", "yes")


if _should_serve_frontend():
    logger.info("Serving bundled static frontend from %s", FRONTEND_DIST_DIR)
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST_DIR), html=True), name="frontend")
else:
    @app.get("/")
    def index():
        return {
            "name": "US Cross-Asset Quant Terminal API",
            "docs": "/docs",
            "provider": settings.DATA_PROVIDER,
            "plan": settings.THETADATA_PLAN,
        }
