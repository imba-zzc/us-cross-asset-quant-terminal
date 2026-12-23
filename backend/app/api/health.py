from __future__ import annotations
import datetime
from fastapi import APIRouter, Request
from .. import __version__
from ..providers.factory import get_market_data_provider
from ..services.scheduler_service import scheduler_service

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check(request: Request):
    instance = getattr(request.app.state, "desktop_instance", None)
    provider = get_market_data_provider()
    return {
        "status": "healthy",
        "application": "us-cross-asset-quant-terminal",
        **({"desktop_instance": instance} if instance else {}),
        "version": __version__,
        "provider_configured": provider.is_configured(),
        "provider_name": provider.get_provider_metadata().name,
        "auto_sync": scheduler_service.get_status(),
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
