from __future__ import annotations
import datetime
import logging
import math
import threading
import time
from typing import List, Optional, Any, Dict, Tuple
import pandas as pd

from ..analytics.market_calendar import previous_us_trading_day, us_eastern_today
from ..models.market_data import (
    OptionEODObservation,
    StockEODObservation,
    InterestRateObservation,
    ProviderMetadata,
)
from .base import MarketDataProvider

# Never relay SDK info/debug logs that can include authentication payloads.
logging.getLogger("thetadata").disabled = True
logging.getLogger("thetadata.client").disabled = True

try:
    from thetadata import ThetaClient
except ImportError:
    ThetaClient = None

logger = logging.getLogger(__name__)

EXPIRATIONS_CACHE_TTL_SECONDS = 6 * 3600       # 6 hours
LATEST_DATE_CACHE_TTL_SECONDS = 30 * 60        # 30 minutes
MAX_STOCK_CACHE_ENTRIES_PER_SYMBOL = 400

class NoEODData(LookupError):
    """Confirmed empty response, distinct from a failed request."""


class ThetaDataRateLimiter:
    """Thread-safe rate limiter for ThetaData Free tier."""
    def __init__(self, requests_per_minute: int = 25):
        self.interval = 60.0 / max(1, requests_per_minute)
        self.lock = threading.Lock()
        self.last_request_time = 0.0

    def wait(self):
        with self.lock:
            now = time.monotonic()
            elapsed = now - self.last_request_time
            if elapsed < self.interval:
                time.sleep(self.interval - elapsed)
            self.last_request_time = time.monotonic()

class ThetaDataMarketDataProvider(MarketDataProvider):
    """
    Production market data provider using the official ThetaData Python client.
    Strictly queries Free EOD endpoints only (1-day delayed).
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        email: Optional[str] = None,
        password: Optional[str] = None,
        requests_per_minute: int = 25,
        rate_fallback_enabled: bool = False,
        rate_fallback_value: float = 0.052
    ):
        self.api_key = api_key
        self.email = email
        self.password = password
        self.rate_limiter = ThetaDataRateLimiter(requests_per_minute)
        self.rate_fallback_enabled = rate_fallback_enabled
        self.rate_fallback_value = rate_fallback_value
        self._diagnostics = threading.local()
        self._client = None
        self._init_lock = threading.Lock()
        self._cache_lock = threading.Lock()
        self._expirations_cache: Dict[str, Tuple[float, List[str]]] = {}
        self._stock_cache: Dict[str, Dict[str, StockEODObservation]] = {}
        self._latest_date_cache: Optional[Tuple[float, str]] = None

    def _warn(self, code: str) -> None:
        self._diagnostics.codes = list(dict.fromkeys([*getattr(self._diagnostics, "codes", []), code]))

    def take_warnings(self) -> list[str]:
        codes = getattr(self._diagnostics, "codes", [])
        self._diagnostics.codes = []
        return codes

    def is_configured(self) -> bool:
        has_key = bool(self.api_key and self.api_key.strip())
        has_creds = bool(self.email and self.email.strip() and self.password and self.password.strip())
        return has_key or has_creds

    def _get_client(self):
        if ThetaClient is None:
            raise ImportError("The 'thetadata' package is not installed. Run: pip install thetadata")
        if not self.is_configured():
            raise RuntimeError("Neither THETADATA_API_KEY nor (THETADATA_EMAIL + THETADATA_PASSWORD) is configured.")
        with self._init_lock:
            if self._client is None:
                try:
                    clean_key = self.api_key.strip().strip('"\'') if self.api_key else ""
                    clean_email = self.email.strip().strip('"\'') if self.email else ""
                    clean_password = self.password.strip().strip('"\'') if self.password else ""

                    if clean_key:
                        self._client = ThetaClient(api_key=clean_key, dataframe_type="pandas")
                    else:
                        self._client = ThetaClient(email=clean_email, password=clean_password, dataframe_type="pandas")
                except Exception as e:
                    logger.warning("Failed to initialize ThetaClient: %s", type(e).__name__)
                    self._warn("client_init_failed")
                    raise RuntimeError("client_init_failed") from None
            return self._client

    def _execute_with_retry(self, func, *args, max_retries: int = 3, **kwargs) -> Any:
        delay = 1.0
        last_err = None
        for attempt in range(max_retries):
            self.rate_limiter.wait()
            try:
                client = self._get_client()
                return func(client, *args, **kwargs)
            except Exception as e:
                self._warn("eod_request_failed")
                logger.debug("eod_request_failed: %s", type(e).__name__)
                # Never propagate vendor exception text to API warnings, logs or SQLite.
                last_err = RuntimeError("EOD request failed (" + type(e).__name__ + ")")
                err_str = str(e).lower()
                if "not found" in err_str or "no data found" in err_str:
                    raise NoEODData("No data found") from None
                if (
                    "unauthenticated" in err_str
                    or "invalid session" in err_str
                    or "unavailable" in err_str
                    or "connection reset" in err_str
                    or "stream removed" in err_str
                ):
                    logger.warning("ThetaData connection/session reset needed (%s). Reconnecting...", type(e).__name__)
                    with self._init_lock:
                        self._client = None
                logger.warning("ThetaData request attempt %d failed: %s. Retrying in %.1fs...", attempt + 1, type(e).__name__, delay)
                if attempt + 1 < max_retries:
                    time.sleep(delay)
                    delay *= 2.0
        raise last_err

    def get_provider_metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            warnings=list(getattr(self._diagnostics, "codes", [])),
            name="ThetaData",
            plan="Free",
            feed="EOD",
            delay="1_day",
            realtime=False,
            iv_source="locally_derived"
        )

    def get_latest_available_date(self, bypass_cache: bool = False) -> str:
        """
        Walks back from yesterday (US Eastern) up to 12 calendar days checking SPY EOD stock history
        to find the most recent trading day with completed EOD data.
        Results are cached in-memory for 30 minutes to avoid burning rate-limit quota on page loads.
        """
        now = time.monotonic()
        if not bypass_cache:
            with self._cache_lock:
                if self._latest_date_cache and (now - self._latest_date_cache[0]) < LATEST_DATE_CACHE_TTL_SECONDS:
                    return self._latest_date_cache[1]

        latest = self.get_confirmed_latest_date()
        if latest:
            return latest
        fallback_date = previous_us_trading_day().isoformat()
        with self._cache_lock:
            self._latest_date_cache = (time.monotonic(), fallback_date)
        return fallback_date

    def get_confirmed_latest_date(self) -> Optional[str]:
        """Probe the Free EOD feed without interpreting a calendar estimate as a publication."""
        if not self.is_configured():
            return None

        today = us_eastern_today()
        start = today - datetime.timedelta(days=12)
        end = today - datetime.timedelta(days=1)

        def _fetch(client):
            return client.stock_history_eod(symbol="SPY", start_date=start, end_date=end)

        try:
            df = self._execute_with_retry(_fetch)
            if df is not None and not df.empty:
                df.columns = [str(c).lower() for c in df.columns]
                dates = self._quote_days(df)
                dates = dates[dates.between(start, end)]
                if not dates.empty:
                    latest = dates.max().isoformat()
                    with self._cache_lock:
                        self._latest_date_cache = (time.monotonic(), latest)
                    return latest
        except Exception as e:
            self._warn("eod_discovery_failed")
            logger.warning("Could not auto-detect latest EOD date from ThetaData: %s", type(e).__name__)

        return None

    @staticmethod
    def _quote_days(df):
        col = next((c for c in ("created", "date", "timestamp") if c in df), None)
        if col is None:
            raise ValueError("Missing EOD date")
        stamp = pd.to_datetime(df[col], errors="coerce")
        if stamp.dt.tz is not None:
            stamp = stamp.dt.tz_convert("America/New_York")
        return stamp.dt.date

    @staticmethod
    def _parse_stock_row(symbol: str, valuation_date: str, row: Any) -> StockEODObservation:
        def value(name):
            x = row.get(name)
            return float(x) if pd.notna(x) and math.isfinite(float(x)) else None

        bid, ask, close = value("bid"), value("ask"), value("close")
        volume = int(row["volume"]) if pd.notna(row.get("volume")) else None
        if close is not None and close <= 0:
            close = None
        if bid is not None and ask is not None and 0 < bid <= ask:
            price = mid = (bid + ask) / 2.0
            source = "nbbo_mid"
        elif close is not None:
            mid, price, source = None, close, "close_fallback"
        else:
            raise ValueError(f"No usable EOD price for {symbol} on {valuation_date}")

        return StockEODObservation(
            symbol=symbol,
            valuation_date=valuation_date,
            bid=bid,
            ask=ask,
            mid=mid,
            close=close,
            volume=volume,
            price_source=source,
            price=price
        )

    def _put_stock_cache(self, symbol: str, valuation_date: str, obs: StockEODObservation) -> None:
        with self._cache_lock:
            sym_cache = self._stock_cache.setdefault(symbol, {})
            if len(sym_cache) >= MAX_STOCK_CACHE_ENTRIES_PER_SYMBOL:
                oldest_key = min(sym_cache.keys())
                sym_cache.pop(oldest_key, None)
            sym_cache[valuation_date] = obs

    def preload_underlying_history(self, symbol: str, start_date: str, end_date: str) -> Optional[dict[str, StockEODObservation]]:
        """Batch loads EOD stock observations across a date range to optimize backfills."""
        val_start = datetime.datetime.strptime(start_date, "%Y-%m-%d").date()
        val_end = datetime.datetime.strptime(end_date, "%Y-%m-%d").date()
        stock_sym = "BRK.B" if symbol in ("BRK.B", "BRKB", "BRK", "BRK/B") else symbol

        def _fetch(client):
            return client.stock_history_eod(symbol=stock_sym, start_date=val_start, end_date=val_end)

        loaded = {}
        try:
            df = self._execute_with_retry(_fetch)
            if df is not None and not df.empty:
                df.columns = [str(c).lower() for c in df.columns]
                df["quote_day"] = self._quote_days(df)
                for _, row in df[df["quote_day"].between(val_start, val_end)].iterrows():
                    d_key = row["quote_day"].isoformat()
                    try:
                        obs = self._parse_stock_row(symbol, d_key, row)
                    except (TypeError, ValueError):
                        continue
                    self._put_stock_cache(symbol, d_key, obs)
                    loaded[d_key] = obs
                logger.info("Preloaded %d stock EOD records for %s", len(loaded), symbol)
            return loaded
        except NoEODData:
            return {}
        except Exception as e:
            self._warn("history_preload_failed")
            logger.warning("Could not preload stock history for %s: %s", symbol, type(e).__name__)

    def get_underlying_eod(self, symbol: str, valuation_date: str) -> StockEODObservation:
        with self._cache_lock:
            cached = self._stock_cache.get(symbol, {}).get(valuation_date)
        if cached is not None:
            return cached

        val_d = datetime.datetime.strptime(valuation_date, "%Y-%m-%d").date()
        stock_sym = "BRK.B" if symbol in ("BRK.B", "BRKB", "BRK", "BRK/B") else symbol

        def _fetch(client):
            return client.stock_history_eod(symbol=stock_sym, start_date=val_d, end_date=val_d)

        df = self._execute_with_retry(_fetch)
        if df is None or df.empty:
            raise ValueError(f"No EOD stock data for {symbol} on {valuation_date}")

        df.columns = [str(c).lower() for c in df.columns]
        df = df[self._quote_days(df) == val_d]
        if df.empty:
            raise ValueError(f"No matching EOD for {symbol} on {valuation_date}")
        row = df.iloc[-1]
        obs = self._parse_stock_row(symbol, valuation_date, row)
        self._put_stock_cache(symbol, valuation_date, obs)
        return obs

    def get_expirations(self, symbol: str, valuation_date: str) -> List[str]:
        opt_sym = "BRKB" if symbol in ("BRK.B", "BRKB", "BRK", "BRK/B") else symbol.replace(".", "")

        now = time.monotonic()
        raw_dates: Optional[List[str]] = None
        with self._cache_lock:
            entry = self._expirations_cache.get(opt_sym)
            if entry and (now - entry[0]) < EXPIRATIONS_CACHE_TTL_SECONDS:
                raw_dates = entry[1]

        if raw_dates is None:
            def _fetch(client):
                return client.option_list_expirations(symbol=opt_sym)

            df = self._execute_with_retry(_fetch)
            if df is None or df.empty:
                return []

            df.columns = [str(c).lower() for c in df.columns]
            date_col = next((c for c in df.columns if "expiration" in c or "date" in c), df.columns[0])
            raw_dates = list(pd.to_datetime(df[date_col]).dt.strftime("%Y-%m-%d").unique())
            with self._cache_lock:
                self._expirations_cache[opt_sym] = (time.monotonic(), raw_dates)

        # Filter expirations strictly after valuation_date
        return sorted([d for d in raw_dates if d > valuation_date])

    def get_option_chain_eod(
        self,
        symbol: str,
        expiration: str,
        valuation_date: str
    ) -> List[OptionEODObservation]:
        val_d = datetime.date.fromisoformat(valuation_date)
        exp_d = datetime.date.fromisoformat(expiration)
        opt_sym = "BRKB" if symbol in ("BRK.B", "BRKB", "BRK", "BRK/B") else symbol.replace(".", "")

        def _fetch(client):
            return client.option_history_eod(
                start_date=val_d,
                end_date=val_d,
                symbol=opt_sym,
                expiration=exp_d,
                strike="*",
                right="both"
            )

        try:
            df = self._execute_with_retry(_fetch)
        except NoEODData:
            return []
        if df is None or df.empty:
            return []

        df.columns = [str(c).lower() for c in df.columns]
        if {"created", "date", "timestamp"}.intersection(df.columns):
            df = df[self._quote_days(df) == val_d]
        if "expiration" in df:
            df = df[pd.to_datetime(df["expiration"], errors="coerce").dt.date == exp_d]
        if "symbol" in df:
            df = df[df["symbol"].str.upper() == opt_sym]
        return self._normalize_chain(df, symbol, expiration, valuation_date)

    def eod_window(self, symbol: str, start: str, end: str, min_dte: int, max_dte: int):
        """Free historical EOD only. Partition by the quote date, never last trade date."""
        lo, hi = datetime.date.fromisoformat(start), datetime.date.fromisoformat(end)
        if hi < lo or hi > previous_us_trading_day():
            raise ValueError("Invalid delayed EOD interval")
        root = "BRKB" if symbol in ("BRK.B", "BRKB", "BRK", "BRK/B") else symbol.replace(".", "")
        try:
            df = self._execute_with_retry(lambda client: client.option_history_eod(
                start_date=lo, end_date=hi, symbol=root, expiration="*", strike="*", right="both",
                max_dte=max_dte))
        except NoEODData:
            return {}
        if df is None or df.empty:
            return {}
        df.columns = [str(c).lower() for c in df.columns]
        day = self._quote_days(df)
        exp = pd.to_datetime(df["expiration"], errors="coerce").dt.date
        keep = day.between(lo, hi) & exp.notna()
        if "symbol" in df:
            keep &= df["symbol"].str.upper() == root
        out = {}
        for (d, e), part in df[keep].groupby([day[keep], exp[keep]], sort=True):
            if min_dte <= (e - d).days <= max_dte:
                out.setdefault(d.isoformat(), {})[e.isoformat()] = part
        # Decode just the chains selected by the normal expiry picker.
        return {d: {e: (lambda part=part, d=d, e=e: self._normalize_chain(part, symbol, e, d))
                    for e, part in chains.items()} for d, chains in out.items()}

    @staticmethod
    def _normalize_chain(df, symbol, expiration, valuation_date):
        dte = (datetime.date.fromisoformat(expiration) - datetime.date.fromisoformat(valuation_date)).days
        df.columns = [str(c).lower() for c in df.columns]
        observations: List[OptionEODObservation] = []

        for row in df.to_dict("records"):
            if pd.isna(row.get("bid")) or pd.isna(row.get("ask")):
                continue
            strike_raw = row.get("strike")
            if pd.isna(strike_raw):
                continue
            strike = float(strike_raw)
            if strike <= 0 or not all(math.isfinite(x) for x in (strike, float(row["bid"]), float(row["ask"]))):
                continue

            # Option right normalization
            right_raw = str(row.get("right", "")).lower()
            if right_raw in ["call", "c"]:
                opt_type = "call"
            elif right_raw in ["put", "p"]:
                opt_type = "put"
            else:
                continue

            bid = float(row["bid"])
            ask = float(row["ask"])
            close = float(row.get("close", 0.0)) if pd.notna(row.get("close")) else None
            volume = int(row["volume"]) if pd.notna(row.get("volume")) else None
            count = int(row.get("count", 0)) if pd.notna(row.get("count")) else None
            # Strictly compute NBBO midpoint; never fall back to stale trade close outside [bid, ask]
            if ask <= 0 or bid < 0 or ask < bid:
                continue
            mid = (bid + ask) / 2.0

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
                    close=close,
                    volume=volume,
                    count=count,
                    provider="thetadata",
                    feed="free_eod"
                )
            )

        return observations

    @staticmethod
    def _sofr_as_of(df: pd.DataFrame, day: datetime.date) -> Optional[InterestRateObservation]:
        from ..config import settings

        frame = df.rename(columns=lambda col: str(col).lower())
        date_col = next((c for c in ("created", "date", "timestamp") if c in frame), None)
        rate_col = next((c for c in ("rate", "value", "close") if c in frame), None)
        if not date_col or not rate_col:
            logger.warning("sofr_missing_columns")
            return None
        dates = pd.to_datetime(frame[date_col].astype(str).str[:10], format="mixed", errors="coerce")
        rows = frame.assign(_day=dates).loc[dates <= pd.Timestamp(day)].sort_values("_day", kind="stable")
        if rows.empty:
            logger.warning("sofr_no_eligible_date")
            return None
        latest = rows.iloc[-1]
        raw = float(latest[rate_col])
        rate = raw / 100.0 if settings.THETADATA_SOFR_UNIT == "percent" else raw
        if not math.isfinite(rate) or not settings.RISK_FREE_RATE_MIN <= rate <= settings.RISK_FREE_RATE_MAX:
            logger.warning("sofr_rate_out_of_range")
            return None
        return InterestRateObservation(valuation_date=latest["_day"].date().isoformat(), rate=rate, source="SOFR")

    def get_risk_free_rate(self, valuation_date: str) -> Optional[InterestRateObservation]:
        # 1. Primary: U.S. Treasury Par Yield (1M / 3M T-Bills matching option DTE)
        from ..config import settings, DATA_DIR
        from .treasury import get_treasury_provider

        rate_source = getattr(settings, "RISK_FREE_RATE_SOURCE", "treasury").lower()
        tenor = getattr(settings, "TREASURY_TENOR", "1M")

        if rate_source == "treasury":
            try:
                treasury_provider = get_treasury_provider(cache_dir=DATA_DIR / "cache")
                obs = treasury_provider.get_rate(valuation_date, tenor=tenor)
                if obs is not None:
                    return obs
            except Exception as e:
                self._warn("treasury_rate_failed")
                logger.warning("U.S. Treasury rate fetch failed, falling back to ThetaData SOFR: %s", type(e).__name__)

        # 2. Secondary fallback: ThetaData SOFR rate
        val_d = datetime.datetime.strptime(valuation_date, "%Y-%m-%d").date()
        start_d = val_d - datetime.timedelta(days=10)

        def _fetch(client):
            return client.interest_rate_history_eod(symbol="SOFR", start_date=start_d, end_date=val_d)

        try:
            df = self._execute_with_retry(_fetch)
            if df is not None and not df.empty:
                obs = self._sofr_as_of(df, val_d)
                if obs is not None:
                    obs.warnings.extend(self.take_warnings())
                    return obs
        except Exception as e:
            self._warn("sofr_fetch_failed")
            logger.warning("Could not fetch SOFR from ThetaData: %s", type(e).__name__)

        # 3. Tertiary fallback: Static rate if enabled
        if self.rate_fallback_enabled:
            return InterestRateObservation(
                valuation_date=valuation_date,
                rate=self.rate_fallback_value,
                warnings=self.take_warnings(),
                source="FALLBACK_RATE"
            )

        return None
