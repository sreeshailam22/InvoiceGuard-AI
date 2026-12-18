"""FastAPI application entrypoint for InvoiceGuard AI."""

from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.models import Invoice
from app.routers.invoices import router as invoices_router
from app.routers.system import audit_router, dashboard_router, duplicates_router, settings_router
from app.seed import load_sample_invoices

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("invoiceguard")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    init_db()
    if settings.auto_seed_on_empty:
        with SessionLocal() as db:
            count = db.scalar(select(func.count(Invoice.id))) or 0
            if count == 0:
                res = load_sample_invoices(db, settings, actor="Auto Demo Seeder")
                logger.info("Auto-seeded empty database on startup: %s", res)
    logger.info("InvoiceGuard AI backend initialized.")
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="InvoiceGuard AI",
        description="City Council Accounts Payable — Intelligent Invoice Extraction and Verification API",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled server error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected internal error occurred while processing the request."},
        )

    @app.get("/", tags=["health"])
    def root_info():
        return {
            "status": "ok",
            "app": settings.app_name,
            "docs": "/docs",
            "health": "/api/health",
            "frontend": "https://frontend-ruby-five-86.vercel.app",
        }

    @app.get("/api/health", tags=["health"])
    def health_check():
        return {
            "status": "ok",
            "app": settings.app_name,
            "ai_mode": "gemini_ai" if settings.gemini_api_key.strip() else "demo_deterministic",
        }

    app.include_router(invoices_router)
    app.include_router(dashboard_router)
    app.include_router(duplicates_router)
    app.include_router(audit_router)
    app.include_router(settings_router)
    from app.routers.system import demo_router
    app.include_router(demo_router)

    return app


app = create_app()
