from __future__ import annotations
import datetime
import math
from typing import List, Optional, Dict
from ..models.market_data import (
    OptionEODObservation,
    StockEODObservation,
    InterestRateObservation,
    ProviderMetadata,
)
from .base import MarketDataProvider
from ..analytics.market_calendar import previous_us_trading_day
from ..analytics.pricing import bsm_price

# Baseline spots and base volatilities for demonstration universe
MOCK_BASE_DATA: Dict[str, Dict[str, float]] = {
    "AAPL": {"spot": 228.50, "base_iv": 0.28, "skew": 0.025},
    "AMD": {"spot": 152.30, "base_iv": 0.44, "skew": 0.050},
    "AMZN": {"spot": 186.20, "base_iv": 0.32, "skew": 0.030},
    "ANET": {"spot": 310.00, "base_iv": 0.38, "skew": 0.055},
    "APP": {"spot": 92.40, "base_iv": 0.55, "skew": 0.035},
    "ASML": {"spot": 1712.10, "base_iv": 0.40, "skew": 0.007},
    "ASTS": {"spot": 28.60, "base_iv": 0.85, "skew": 0.060},
    "AVGO": {"spot": 165.80, "base_iv": 0.40, "skew": 0.045},
    "BAC": {"spot": 62.67, "base_iv": 0.21, "skew": 0.026},
    "BRK.B": {"spot": 505.33, "base_iv": 0.14, "skew": 0.012},
    "CLSK": {"spot": 11.20, "base_iv": 0.88, "skew": 0.070},
    "COIN": {"spot": 218.00, "base_iv": 0.65, "skew": 0.022},
    "CRCL": {"spot": 101.68, "base_iv": 0.80, "skew": -0.050},
    "CRM": {"spot": 265.00, "base_iv": 0.33, "skew": 0.048},
    "DRAM": {"spot": 59.55, "base_iv": 0.64, "skew": 0.021},
    "GLD": {"spot": 232.00, "base_iv": 0.16, "skew": 0.042},
    "GOOG": {"spot": 172.50, "base_iv": 0.30, "skew": 0.052},
    "HYG": {"spot": 78.40, "base_iv": 0.12, "skew": 0.032},
    "IBIT": {"spot": 36.20, "base_iv": 0.58, "skew": 0.028},
    "IBM": {"spot": 198.50, "base_iv": 0.22, "skew": 0.062},
    "INTC": {"spot": 21.40, "base_iv": 0.48, "skew": 0.058},
    "IREN": {"spot": 8.10, "base_iv": 1.05, "skew": 0.046},
    "ISRG": {"spot": 366.00, "base_iv": 0.36, "skew": 0.015},
    "KO": {"spot": 88.16, "base_iv": 0.18, "skew": 0.009},
    "LITE": {"spot": 52.00, "base_iv": 0.45, "skew": 0.040},
    "LLY": {"spot": 1146.00, "base_iv": 0.32, "skew": 0.004},
    "LMT": {"spot": 525.81, "base_iv": 0.25, "skew": -0.004},
    "LUNR": {"spot": 6.30, "base_iv": 1.10, "skew": 0.065},
    "MARA": {"spot": 17.50, "base_iv": 0.92, "skew": 0.038},
    "META": {"spot": 512.00, "base_iv": 0.35, "skew": 0.049},
    "MRVL": {"spot": 74.50, "base_iv": 0.46, "skew": 0.054},
    "MSFT": {"spot": 420.00, "base_iv": 0.26, "skew": 0.068},
    "MSTR": {"spot": 138.00, "base_iv": 0.82, "skew": 0.015},
    "MU": {"spot": 105.00, "base_iv": 0.48, "skew": 0.042},
    "NET": {"spot": 278.53, "base_iv": 0.52, "skew": 0.003},
    "NFLX": {"spot": 680.00, "base_iv": 0.34, "skew": 0.071},
    "NKE": {"spot": 82.50, "base_iv": 0.29, "skew": 0.056},
    "NOC": {"spot": 515.50, "base_iv": 0.27, "skew": 0.001},
    "NOK": {"spot": 10.02, "base_iv": 0.52, "skew": -0.031},
    "NVDA": {"spot": 178.42, "base_iv": 0.43, "skew": 0.064},
    "ORCL": {"spot": 142.00, "base_iv": 0.31, "skew": 0.050},
    "PLTR": {"spot": 32.50, "base_iv": 0.52, "skew": 0.039},
    "QCOM": {"spot": 168.00, "base_iv": 0.36, "skew": 0.047},
    "QQQ": {"spot": 475.00, "base_iv": 0.19, "skew": 0.055},
    "RIOT": {"spot": 7.80, "base_iv": 0.94, "skew": 0.051},
    "RKLB": {"spot": 6.80, "base_iv": 0.80, "skew": 0.061},
    "SATS": {"spot": 16.20, "base_iv": 0.60, "skew": 0.044},
    "SKHY": {"spot": 175.81, "base_iv": 0.63, "skew": -0.017},
    "SMH": {"spot": 566.01, "base_iv": 0.33, "skew": 0.015},
    "SNDK": {"spot": 1735.03, "base_iv": 0.76, "skew": -0.015},
    "TEST_UNAVAIL": {"spot": 0.0, "base_iv": 0.0, "skew": 0.0},
    "SOFI": {"spot": 7.60, "base_iv": 0.62, "skew": 0.046},
    "SOXX": {"spot": 519.00, "base_iv": 0.38, "skew": 0.070},
    "SPCX": {"spot": 147.91, "base_iv": 0.49, "skew": -0.010},
    "SPY": {"spot": 558.00, "base_iv": 0.15, "skew": 0.048},
    "TSLA": {"spot": 225.00, "base_iv": 0.54, "skew": 0.032},
    "TSM": {"spot": 170.00, "base_iv": 0.37, "skew": 0.035},
    "UNH": {"spot": 396.48, "base_iv": 0.29, "skew": 0.018},
    "V": {"spot": 272.00, "base_iv": 0.18, "skew": 0.047},
    "VRT": {"spot": 88.00, "base_iv": 0.50, "skew": 0.053},
    "WFC": {"spot": 56.50, "base_iv": 0.24, "skew": 0.031},
}

class MockMarketDataProvider(MarketDataProvider):
    """
    Mock market data provider for offline unit testing and development.
    All outputs are explicitly labeled as DEMO DATA.
    """

    def is_configured(self) -> bool:
        return True

    def get_provider_metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            name="MockProvider (DEMO DATA)",
            source_label="DEMO DATA",
            delay_label="SYNTHETIC",
            plan="Demo",
            feed="Synthetic",
            delay="DEMO DATA",
            realtime=False,
            iv_source="locally_derived"
        )

    def get_latest_available_date(self) -> str:
        return previous_us_trading_day().strftime("%Y-%m-%d")

    def get_underlying_eod(self, symbol: str, valuation_date: str) -> StockEODObservation:
        data = MOCK_BASE_DATA.get(symbol)
        if not data or data["spot"] <= 0:
            raise ValueError(f"No mock data for {symbol}")

        spot = data["spot"]
        spread = max(0.02, spot * 0.0005)
        bid = round(spot - spread / 2.0, 2)
        ask = round(spot + spread / 2.0, 2)
        mid = round((bid + ask) / 2.0, 2)

        return StockEODObservation(
            symbol=symbol,
            valuation_date=valuation_date,
            bid=bid,
            ask=ask,
            mid=mid,
            close=spot,
            volume=5000000,
            price_source="nbbo_mid",
            price=mid
        )

    def get_expirations(self, symbol: str, valuation_date: str) -> List[str]:
        data = MOCK_BASE_DATA.get(symbol)
        if not data or data["spot"] <= 0:
            return []

        v_date = datetime.datetime.strptime(valuation_date, "%Y-%m-%d").date()
        # Provide 4 realistic expirations: ~14D, ~29D (30D target), ~50D, ~91D (term structure)
        return [
            (v_date + datetime.timedelta(days=14)).strftime("%Y-%m-%d"),
            (v_date + datetime.timedelta(days=29)).strftime("%Y-%m-%d"),
            (v_date + datetime.timedelta(days=50)).strftime("%Y-%m-%d"),
            (v_date + datetime.timedelta(days=91)).strftime("%Y-%m-%d"),
        ]

    def get_option_chain_eod(
        self,
        symbol: str,
        expiration: str,
        valuation_date: str
    ) -> List[OptionEODObservation]:
        data = MOCK_BASE_DATA.get(symbol)
        if not data or data["spot"] <= 0:
            return []

        spot = data["spot"]
        base_iv = data["base_iv"]
        skew = data["skew"]

        val_d = datetime.datetime.strptime(valuation_date, "%Y-%m-%d").date()
        exp_d = datetime.datetime.strptime(expiration, "%Y-%m-%d").date()
        dte = (exp_d - val_d).days
        T = dte / 365.0
        r = 0.0525
        q = 0.015

        # Generate strikes around spot
        step = 5.0 if spot > 100 else (2.5 if spot > 30 else 1.0)
        min_k = round(spot * 0.75 / step) * step
        max_k = round(spot * 1.25 / step) * step

        strikes = []
        curr = min_k
        while curr <= max_k:
            strikes.append(round(curr, 2))
            curr += step

        observations = []
        for strike in strikes:
            moneyness = math.log(strike / spot)
            # Standard downward-sloping put skew: higher IV for lower strikes
            contract_iv = max(0.05, base_iv - skew * moneyness / 0.15)

            for opt_type in ["call", "put"]:
                theo = bsm_price(spot, strike, T, r, q, contract_iv, opt_type)
                if theo < 0.05:
                    continue

                # Add small spread
                spread = max(0.05, theo * 0.05)
                bid = max(0.01, round(theo - spread / 2.0, 2))
                ask = max(bid + 0.01, round(theo + spread / 2.0, 2))
                mid = round((bid + ask) / 2.0, 2)

                observations.append(
                    OptionEODObservation(
                        underlying=symbol,
                        valuation_date=valuation_date,
                        expiration=expiration,
                        dte=dte,
                        strike=strike,
                        option_type=opt_type,
                        bid=bid,
                        ask=ask,
                        mid=mid,
                        close=theo,
                        volume=1000,
                        provider="mock_provider",
                        feed="demo_data"
                    )
                )

        return observations

    def get_risk_free_rate(self, valuation_date: str) -> Optional[InterestRateObservation]:
        return InterestRateObservation(
            valuation_date=valuation_date,
            rate=0.0379,
            source="US_TREASURY_1M (MOCK)"
        )
