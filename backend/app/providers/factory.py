from __future__ import annotations
from typing import Optional
from ..config import settings
from .base import MarketDataProvider
from .thetadata import ThetaDataMarketDataProvider
from .mock import MockMarketDataProvider

_provider_instance: Optional[MarketDataProvider] = None

def get_market_data_provider(force_mock: bool = False) -> MarketDataProvider:
    """
    Returns the configured MarketDataProvider singleton.
    """
    global _provider_instance
    if force_mock or settings.DATA_PROVIDER.lower() == "mock":
        return MockMarketDataProvider()

    if _provider_instance is None:
        _provider_instance = ThetaDataMarketDataProvider(
            api_key=settings.THETADATA_API_KEY,
            email=settings.THETADATA_EMAIL,
            password=settings.THETADATA_PASSWORD,
            requests_per_minute=settings.THETADATA_REQUESTS_PER_MINUTE,
            rate_fallback_enabled=settings.RATE_FALLBACK_ENABLED,
            rate_fallback_value=settings.RATE_FALLBACK_VALUE,
        )
    return _provider_instance
