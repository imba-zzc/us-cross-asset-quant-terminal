from __future__ import annotations
from typing import Optional, Literal
from pydantic import BaseModel, Field

class OptionEODObservation(BaseModel):
    underlying: str
    valuation_date: str  # YYYY-MM-DD
    expiration: str      # YYYY-MM-DD
    dte: int
    strike: float
    option_type: Literal["call", "put"]
    bid: float
    ask: float
    mid: float
    close: Optional[float] = None
    volume: Optional[int] = None
    count: Optional[int] = None
    provider: str = "thetadata"
    feed: str = "free_eod"
    created_at: Optional[str] = None
    last_trade_at: Optional[str] = None

class StockEODObservation(BaseModel):
    symbol: str
    valuation_date: str  # YYYY-MM-DD
    bid: Optional[float] = None
    ask: Optional[float] = None
    mid: Optional[float] = None
    close: Optional[float] = None
    volume: Optional[int] = None
    price_source: str  # "nbbo_mid" | "close_fallback"
    price: float

class InterestRateObservation(BaseModel):
    valuation_date: str  # YYYY-MM-DD
    rate: Optional[float]  # None for MISSING_RATE, e.g. 0.052 for 5.2%
    source: str = "SOFR"
    warnings: list[str] = Field(default_factory=list)

class ProviderMetadata(BaseModel):
    warnings: list[str] = Field(default_factory=list)
    name: str = "ThetaData"
    plan: str = "Free"
    feed: str = "EOD"
    delay: str = "1_day"
    realtime: bool = False
    iv_source: str = "locally_derived"
    source_label: str = "THETADATA FREE EOD"
    delay_label: str = "1-DAY DELAYED"
