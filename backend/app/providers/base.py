from __future__ import annotations
from abc import ABC, abstractmethod
from typing import List, Optional
from ..models.market_data import (
    OptionEODObservation,
    StockEODObservation,
    InterestRateObservation,
    ProviderMetadata,
)

class MarketDataProvider(ABC):
    """
    Abstract interface for market data providers.
    All implementations must return normalized models.
    """

    @abstractmethod
    def is_configured(self) -> bool:
        """Checks if the provider credentials and environment are configured."""
        pass

    @abstractmethod
    def get_provider_metadata(self) -> ProviderMetadata:
        """Returns provider metadata including plan, delay, and data nature."""
        pass

    @abstractmethod
    def get_latest_available_date(self) -> str:
        """Returns the most recent completed EOD valuation date (YYYY-MM-DD)."""
        pass

    def get_confirmed_latest_date(self) -> Optional[str]:
        """Return a published date, or None if the provider could not verify availability."""
        return self.get_latest_available_date()

    @abstractmethod
    def get_underlying_eod(self, symbol: str, valuation_date: str) -> StockEODObservation:
        """Retrieves underlying stock EOD quote/trade on valuation date."""
        pass

    def preload_underlying_history(self, symbol: str, start_date: str, end_date: str) -> Optional[dict[str, StockEODObservation]]:
        """Optional hook to batch preload underlying stock observations across a date range."""
        pass

    @abstractmethod
    def get_expirations(self, symbol: str, valuation_date: str) -> List[str]:
        """Retrieves available option expirations for symbol."""
        pass

    @abstractmethod
    def get_option_chain_eod(
        self,
        symbol: str,
        expiration: str,
        valuation_date: str
    ) -> List[OptionEODObservation]:
        """Retrieves option chain EOD quotes for given expiration and valuation date."""
        pass

    def eod_window(self, symbol: str, start: str, end: str, min_dte: int, max_dte: int):
        """Map quote dates to expirations and lazy normalized EOD chains for batch repair."""
        raise NotImplementedError("Provider does not support historical EOD batches")

    @abstractmethod
    def get_risk_free_rate(self, valuation_date: str) -> Optional[InterestRateObservation]:
        """Retrieves SOFR or benchmark risk-free rate on or immediately prior to valuation date."""
        pass
