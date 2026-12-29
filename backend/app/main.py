"""FastAPI application entry point.

Startup performs NO external calls: the Sarvam client is built lazily by
``SarvamGateway`` only when a service explicitly invokes it, and the health
endpoint checks local state only.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import REPO_ROOT, Settings, get_settings
from .errors import register_error_handlers
from .explanations import Explanations
from .explanations import router as explanations_router
from .limits import PublicDemoMiddleware
from .bills import BillAnalysisService
from .bills import router as bills_router
from .offers import OfferAnalysisService
from .offers import router as offers_router
from .sarvam_client import SarvamGateway
from .schemas import HealthResponse
from .subscriptions.routes import router as subscriptions_router
from .subscriptions.service import SubscriptionService

FRONTEND_DIST = REPO_ROOT / "dist"


def create_app(settings: Settings | None = None, gateway: SarvamGateway | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logger = logging.getLogger(__name__)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        # Startup makes no external calls by design (see module docstring).
        logger.info(
            "backend started env=%s sarvam_configured=%s (no external calls made)",
            settings.app_env,
            settings.sarvam_configured,
        )
        yield

    app = FastAPI(title="PaisaGuard Backend", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    # Constructing the gateway does not construct the SDK client or call out.
    app.state.sarvam_gateway = gateway or SarvamGateway(settings)
    app.state.explanations = Explanations(app.state.sarvam_gateway)
    app.state.offer_service = OfferAnalysisService(app.state.sarvam_gateway, settings)
    app.state.bill_service = BillAnalysisService(app.state.sarvam_gateway, settings)
    app.state.subscription_service = SubscriptionService(app.state.sarvam_gateway)

    app.add_middleware(PublicDemoMiddleware, settings=settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials="*" not in settings.cors_origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
    register_error_handlers(app)
    app.include_router(offers_router)
    app.include_router(bills_router)
    app.include_router(subscriptions_router)
    app.include_router(explanations_router)

    @app.get("/api/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """Local-only health check. Never contacts Sarvam or any external API."""
        return HealthResponse(
            status="ok",
            service="paisaguard-backend",
            environment=settings.app_env,
            sarvam_configured=settings.sarvam_configured,
        )

    if settings.production:
        index = FRONTEND_DIST / "index.html"
        assets = FRONTEND_DIST / "assets"
        if not index.is_file() or not assets.is_dir():
            raise RuntimeError("Compiled frontend is missing. Run npm run build before starting production.")

        # Hash navigation only needs the entry document. API paths keep their normal routing.
        @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
        @app.api_route("/index.html", methods=["GET", "HEAD"], include_in_schema=False)
        def frontend() -> FileResponse:
            return FileResponse(index, media_type="text/html", headers={"Cache-Control": "no-cache"})

        app.mount("/assets", StaticFiles(directory=assets), name="frontend-assets")

    return app


app = create_app()
