from __future__ import annotations
import concurrent.futures
import datetime
import logging
import threading
from typing import Dict, List, Optional, Any
from sqlalchemy.orm import Session

from ..config import settings
from ..db.database import SessionLocal
from ..db.repository import (
    MOCK_PROVIDER_PREFIX,
    get_latest_valuation_date,
    pending_eod_symbols,
    upsert_records,
)
from ..models.dashboard import TickerSkewRecord
from ..models.market_data import InterestRateObservation
from ..providers.base import MarketDataProvider
from ..providers.factory import get_market_data_provider
from ..analytics.pricing import year_fraction
from ..models.dashboard import Chain
from ..analytics.quality import smile_source, carry_available, rate_available, parity_failure, positive
from ..analytics.constant_maturity import combine_terms
from ..analytics.forward import estimate_implied_forward_and_carry
from ..analytics.option_selection import (
    maturity_bracket,
    select_target_expiration_candidates,
    order_expiration_candidates_for_fetch,
    filter_valid_quotes,
    calculate_chain_iv_and_deltas,
    calculate_atm_iv,
    select_25delta_iv,
)
from ..analytics.skew import calculate_raw_put_skew
from ..analytics.volatility_metrics import (
    calculate_butterfly_25d,
    calculate_chain_volume_metrics,
    calculate_implied_move,
    calculate_normalized_skew,
    extract_iv_smile_points,
)
from ..db.score_projection import score_incoming

logger = logging.getLogger(__name__)


def apply_universe_scoring(
    db: Optional[Session],
    records: List[TickerSkewRecord],
    valuation_date: str,
    is_mock: bool = False,
    merge_existing_for_cross_sectional: bool = False,
) -> None:
    """
    Computes Skew Score / 52W Skew Rank and 52W IV Rank in-place for `records`.
    Prefers empirical rolling 52-week min/max bounds from SQLite history when >= MIN_HISTORY_FOR_ROLLING_52W
    valid observations exist; falls back to config baselines during cold start / mock mode.
    """
    if not records:
        return

    book = score_incoming(None if is_mock else db, records, valuation_date, merge_existing_for_cross_sectional)
    for rec in records:
        book.apply(rec)


class PublicationUnavailable(RuntimeError):
    """A failed discovery leaves the current snapshot untouched."""


class RefreshProgress:
    def __init__(self):
        self.status: str = "idle"  # "idle" | "running" | "completed" | "error"
        self.current_symbol: Optional[str] = None
        self.completed_count: int = 0
        self.total_count: int = 0
        self.valid_count: int = 0
        self.unavailable_count: int = 0
        self.status_message: str = "Idle"
        self.started_at: Optional[str] = None
        self.finished_at: Optional[str] = None
        self.warnings: List[str] = []
        self.error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "current_symbol": self.current_symbol,
            "completed_count": self.completed_count,
            "total_count": self.total_count,
            "valid_count": self.valid_count,
            "unavailable_count": self.unavailable_count,
            "status_message": self.status_message,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "warnings": list(self.warnings),
            "error": self.error,
        }


class RefreshService:
    def __init__(self):
        self.progress = RefreshProgress()
        self._lock = threading.Lock()
        self._mock_cache_lock = threading.Lock()
        self._mock_cache: Dict[str, List[TickerSkewRecord]] = {}

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return self.progress.to_dict()

    def get_or_build_mock_snapshot(self, valuation_date: Optional[str] = None) -> tuple[str, List[TickerSkewRecord]]:
        """
        Generates an in-memory demo snapshot using MockMarketDataProvider WITHOUT
        ever writing synthetic data into the production SQLite database.
        """
        provider = get_market_data_provider(force_mock=True)
        target_date = valuation_date or provider.get_latest_available_date()
        with self._mock_cache_lock:
            cached = self._mock_cache.get(target_date)
        if cached is not None:
            records = [r.model_copy(deep=True) for r in cached]
            apply_universe_scoring(None, records, target_date, is_mock=True)
            return target_date, records

        rate_obs = provider.get_risk_free_rate(target_date) or InterestRateObservation(
            valuation_date=target_date, rate=None, source="MISSING_RATE"
        )
        records = [self.process_symbol(provider, sym, target_date, rate_obs) for sym in settings.tickers]
        apply_universe_scoring(None, records, target_date, is_mock=True)

        with self._mock_cache_lock:
            # Keep bounded to last 5 mock dates
            if len(self._mock_cache) >= 5:
                oldest = next(iter(self._mock_cache))
                self._mock_cache.pop(oldest, None)
            self._mock_cache[target_date] = records
        return target_date, list(records)

    def trigger_refresh_async(
        self, valuation_date: Optional[str] = None, force_mock: bool = False, *, only_missing: bool = False
    ) -> bool:
        """Starts refresh in background thread if not already running."""
        with self._lock:
            if self.progress.status == "running":
                return False
            self.progress = RefreshProgress()
            self.progress.status = "running"
            self.progress.started_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
            self.progress.status_message = "Starting EOD refresh..."

        thread = threading.Thread(
            target=self._run_refresh,
            args=(valuation_date, force_mock, only_missing),
            daemon=True,
        )
        thread.start()
        return True

    def _run_refresh(
        self, valuation_date: Optional[str] = None, force_mock: bool = False, only_missing: bool = False
    ) -> None:
        db = SessionLocal()
        try:
            provider = get_market_data_provider(force_mock=force_mock)
            is_mock = force_mock or provider.get_provider_metadata().name.startswith(MOCK_PROVIDER_PREFIX)
            if only_missing:
                self._refresh_missing(db, provider)
            elif is_mock:
                # Never overwrite production SQLite with synthetic Demo Mode records
                with self._mock_cache_lock:
                    self._mock_cache.clear()
                self.run_refresh_sync(db, provider, valuation_date, persist=False)
            else:
                self.run_refresh_sync(db, provider, valuation_date, persist=True)
        except Exception as e:
            logger.warning("Error in refresh thread: %s", type(e).__name__)
            with self._lock:
                self.progress.status = "error"
                self.progress.warnings.append("refresh_failed")
                self.progress.error = ("Could not verify EOD publication. Cached data retained."
                                       if isinstance(e, PublicationUnavailable) else type(e).__name__)
                self.progress.status_message = f"Refresh failed: {type(e).__name__}"
                self.progress.finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        finally:
            db.close()

    def _refresh_missing(self, db: Session, provider: MarketDataProvider) -> None:
        """Discover the actual publication in the worker, then recheck SQLite before fetching."""
        if not provider.is_configured() or provider.get_provider_metadata().name.startswith(MOCK_PROVIDER_PREFIX):
            raise RuntimeError("EOD provider unavailable for automatic refresh.")
        with self._lock:
            self.progress.status_message = "Checking the latest published EOD session..."
        published = provider.get_confirmed_latest_date()
        if not published:
            raise PublicationUnavailable("eod_discovery_failed")
        latest = get_latest_valuation_date(db)
        symbols = [] if latest and latest > published else pending_eod_symbols(db, published, settings.tickers)
        if not symbols:
            with self._lock:
                self.progress.status = "completed"
                self.progress.status_message = f"No newer EOD snapshot published. Cached date: {latest}."
                self.progress.finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
            return
        self.run_refresh_sync(db, provider, valuation_date=published, target_symbols=symbols, only_missing=True)

    def run_refresh_sync(
        self,
        db: Session,
        provider: MarketDataProvider,
        valuation_date: Optional[str] = None,
        target_symbols: Optional[List[str]] = None,
        persist: bool = True,
        only_missing: bool = False,
    ) -> List[TickerSkewRecord]:
        symbols = target_symbols or settings.tickers
        is_mock = provider.get_provider_metadata().name.startswith(MOCK_PROVIDER_PREFIX)

        with self._lock:
            self.progress.total_count = len(symbols)
            self.progress.completed_count = 0
            self.progress.valid_count = 0
            self.progress.unavailable_count = 0

        # Discover or validate valuation date (bypass cache during explicit refresh)
        if not valuation_date:
            if hasattr(provider, "get_latest_available_date"):
                try:
                    valuation_date = provider.get_latest_available_date(bypass_cache=True)  # type: ignore[call-arg]
                except TypeError:
                    valuation_date = provider.get_latest_available_date()

        with self._lock:
            self.progress.status_message = f"Valuation date: {valuation_date}. Fetching risk-free rate..."

        # Query risk-free rate (U.S. Treasury yield or fallback)
        rate_obs = provider.get_risk_free_rate(valuation_date)
        if rate_obs is None:
            if settings.RATE_FALLBACK_ENABLED:
                rate_obs = InterestRateObservation(
                    valuation_date=valuation_date,
                    rate=settings.RATE_FALLBACK_VALUE,
                    source="FALLBACK_RATE",
                )
            else:
                rate_obs = InterestRateObservation(
                    valuation_date=valuation_date,
                    rate=None,
                    source="MISSING_RATE",
                )

        if hasattr(provider, "take_warnings"):
            rate_obs.warnings.extend(provider.take_warnings())

        max_workers = max(1, min(settings.MAX_CONCURRENT_REQUESTS, 4))
        results_by_symbol: Dict[str, TickerSkewRecord] = {}

        def _process_one(sym: str) -> TickerSkewRecord:
            return self.process_symbol(provider, sym, valuation_date, rate_obs)

        if max_workers > 1 and len(symbols) > 1 and not is_mock:
            with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_sym = {executor.submit(_process_one, sym): sym for sym in symbols}
                for fut in concurrent.futures.as_completed(future_to_sym):
                    sym = future_to_sym[fut]
                    try:
                        rec = fut.result()
                    except Exception as e:
                        logger.warning("Unexpected error processing %s: %s", sym, type(e).__name__)
                        rec = TickerSkewRecord(
                            symbol=sym,
                            valuation_date=valuation_date,
                            provider=provider.get_provider_metadata().name,
                            status="processing_error",
                            warnings=[f"unexpected_error: {type(e).__name__}"],
                        )
                    results_by_symbol[sym] = rec
                    with self._lock:
                        self.progress.current_symbol = sym
                        self.progress.completed_count += 1
                        if rec.status == "valid":
                            self.progress.valid_count += 1
                        else:
                            self.progress.unavailable_count += 1
                        self.progress.status_message = (
                            f"Processed {sym} ({self.progress.completed_count}/{len(symbols)})..."
                        )
            records = [results_by_symbol[sym] for sym in symbols]
        else:
            records = []
            for sym in symbols:
                with self._lock:
                    self.progress.current_symbol = sym
                    self.progress.status_message = (
                        f"Processing {sym} ({self.progress.completed_count + 1}/{len(symbols)})..."
                    )
                rec = _process_one(sym)
                records.append(rec)
                with self._lock:
                    self.progress.completed_count += 1
                    if rec.status == "valid":
                        self.progress.valid_count += 1
                    else:
                        self.progress.unavailable_count += 1

        apply_universe_scoring(
            db=db,
            records=records,
            valuation_date=valuation_date,
            is_mock=is_mock,
            merge_existing_for_cross_sectional=bool(target_symbols),
        )

        # Check if entire batch failed (e.g. date not published yet)
        if self.progress.valid_count == 0 and len(records) > 0:
            logger.warning(
                "All %d tickers failed for valuation date %s. Skipping DB overwrite.",
                len(records),
                valuation_date,
            )
            with self._lock:
                self.progress.status = "error"
                self.progress.error = (
                    f"No valid quotes for the {len(records)} requested symbols on {valuation_date}. "
                    "Cached observations retained."
                )
                self.progress.status_message = self.progress.error
                self.progress.finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
            return records

        if is_mock:
            with self._mock_cache_lock:
                self._mock_cache[valuation_date] = list(records)
        elif persist:
            with self._lock:
                self.progress.status_message = "Saving results to database..."
            upsert_records(db, records, only_missing=only_missing)

        with self._lock:
            self.progress.status = "completed"
            self.progress.status_message = (
                f"Completed. {self.progress.valid_count} valid, "
                f"{self.progress.unavailable_count} unavailable."
            )
            self.progress.finished_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        return records

    def _compute_term_iv90(
        self,
        provider: MarketDataProvider,
        symbol: str,
        valuation_date: str,
        expirations: List[str],
        spot: float,
        rate: float,
        chains=None,
        diagnostics=None,
        chain_cache=None,
    ) -> tuple[Optional[float], Optional[str], Optional[int]]:
        """Optional 90D (60-120 DTE) ATM IV lookup for IV30 vs IV90 term structure slope."""
        try:
            term_cands = select_target_expiration_candidates(
                expirations,
                valuation_date,
                target_dte=settings.TERM_TARGET_DTE,
                min_dte=settings.TERM_MIN_DTE,
                max_dte=settings.TERM_MAX_DTE,
            )
            if not term_cands:
                return None, None, None
            ordered = order_expiration_candidates_for_fetch(term_cands, prefer_fridays=True)

            for cand_exp, cand_dte in ordered[:settings.TERM_MAX_CANDIDATES]:
                try:
                    if chain_cache is not None and cand_exp in chain_cache:
                        chain = chain_cache[cand_exp]
                    else:
                        chain = provider.get_option_chain_eod(symbol, cand_exp, valuation_date)
                except Exception as e:
                    if diagnostics is not None:
                        diagnostics.append(f"term:{cand_exp}:chain_fetch_failed")
                    logger.warning("compute_term_iv90_failed: %s", type(e).__name__)
                    continue
                if not chain:
                    continue
                valid_quotes = filter_valid_quotes(
                    [q for q in chain if q.underlying == symbol and q.expiration == cand_exp
                     and q.valuation_date == valuation_date and q.dte == cand_dte],
                    min_mid=settings.MIN_OPTION_MID,
                    max_relative_spread=settings.MAX_RELATIVE_SPREAD,
                )
                if not valid_quotes:
                    continue
                T_term = year_fraction(valuation_date, cand_exp)
                if T_term <= 0:
                    continue
                f_term, q_term, samples, _, warnings = estimate_implied_forward_and_carry(
                    valid_quotes,
                    spot=spot,
                    T=T_term,
                    r=rate,
                    min_mid=settings.MIN_OPTION_MID,
                    max_relative_spread=settings.MAX_RELATIVE_SPREAD,
                )
                failure = parity_failure(spot, T_term, rate, f_term, q_term, samples, warnings)
                if failure:
                    if diagnostics is not None:
                        diagnostics.append(f"term:{cand_exp}:{failure}")
                    continue
                contracts = calculate_chain_iv_and_deltas(
                    valid_quotes,
                    spot=spot,
                    T=T_term,
                    r=rate,
                    q=q_term,
                    iv_min=settings.IV_MIN,
                    iv_max=settings.IV_MAX,
                )
                calls = {c.strike for c in contracts if c.option_type == "call"}
                if not any(c.strike in calls for c in contracts if c.option_type == "put"):
                    if diagnostics is not None:
                        diagnostics.append(f"term:{cand_exp}:missing_call_put_pair_for_forward")
                    continue
                atm_iv_90, _ = calculate_atm_iv(contracts, forward_or_spot=f_term)
                if chains is not None and atm_iv_90 is not None:
                    chains[:] = [c for c in chains if c.expiration != cand_exp]
                    chains.append(Chain(expiration=cand_exp, dte=cand_dte, forward=f_term, rate=rate,
                                        carry=q_term, quotes=contracts, forward_sample_count=samples,
                                        forward_warnings=warnings))
                if atm_iv_90 is not None:
                    return float(atm_iv_90), cand_exp, cand_dte
        except Exception as e:
            if diagnostics is not None:
                diagnostics.append("term_computation_failed")
            logger.debug("90D term structure skipped for %s on %s: %s", symbol, valuation_date, type(e).__name__)
        return None, None, None

    def process_symbol(
        self, provider: MarketDataProvider, symbol: str, valuation_date: str,
        rate_obs: InterestRateObservation, fetch_term_structure: Optional[bool] = None,
    ) -> TickerSkewRecord:
        record = self._process_symbol(provider, symbol, valuation_date, rate_obs, fetch_term_structure)
        if hasattr(provider, "take_warnings"):
            record.warnings.extend(provider.take_warnings())
        return record

    def _process_symbol(
        self,
        provider: MarketDataProvider,
        symbol: str,
        valuation_date: str,
        rate_obs: InterestRateObservation,
        fetch_term_structure: Optional[bool] = None,
    ) -> TickerSkewRecord:
        prov_meta = provider.get_provider_metadata()
        meta = settings.ticker_metadata.get(symbol, {})
        record = TickerSkewRecord(
            symbol=symbol,
            valuation_date=valuation_date,
            risk_free_rate=rate_obs.rate if rate_obs.source != "MISSING_RATE" else None,
            rate_source=rate_obs.source,
            provider=prov_meta.name,
            sector=meta.get("sector"),
            status="valid",
            warnings=list(getattr(rate_obs, "warnings", [])),
        )

        if settings.CONSTANT_MATURITY_ENABLED:
            record.term_method = "constant_maturity_total_variance"
            record.dte = settings.CONSTANT_MATURITY_TARGET_DTE or settings.TARGET_DTE

        # 1. Fetch underlying stock quote
        try:
            underlying = provider.get_underlying_eod(symbol, valuation_date)
            if underlying.symbol != symbol or underlying.valuation_date != valuation_date:
                record.status = "missing_underlying"
                record.warnings.append("underlying_snapshot_mismatch")
                return record
            if not positive(underlying.price):
                record.status = "missing_underlying"
                record.warnings.append("invalid_underlying_price")
                return record
            record.underlying_price = underlying.price
            record.underlying_price_source = underlying.price_source
            if underlying.price_source == "close_fallback":
                record.warnings.append("underlying_close_fallback")
        except Exception as e:
            logger.warning("process_symbol_failed: %s", type(e).__name__)
            record.status = "missing_underlying"
            record.warnings.append(f"underlying_fetch_failed: {type(e).__name__}")
            return record

        if not rate_available(record) or rate_obs.valuation_date > valuation_date:
            record.risk_free_rate = None
            record.status = "missing_rate"
            record.warnings.append("missing_risk_free_rate")
            return record

        # 2. Expirations
        try:
            expirations = provider.get_expirations(symbol, valuation_date)
        except Exception as e:
            logger.warning("process_symbol_failed: %s", type(e).__name__)
            record.status = "no_option_data"
            if settings.CONSTANT_MATURITY_ENABLED:
                record.warnings.append("constant_maturity_unavailable")
            record.warnings.append(f"expirations_fetch_failed: {type(e).__name__}")
            return record

        cache = {}
        if settings.CONSTANT_MATURITY_ENABLED:
            legs = []
            for exp, dte, weight in maturity_bracket(
                    expirations, valuation_date, record.dte, settings.MIN_DTE, settings.MAX_DTE):
                leg = record.model_copy(deep=True)
                leg.expiration, leg.dte = exp, dte
                try:
                    cache[exp] = provider.get_option_chain_eod(symbol, exp, valuation_date)
                except Exception as e:
                    logger.warning("option_chain_fetch_failed: %s", type(e).__name__)
                    cache[exp] = None
                    leg.warnings.append("option_chain_fetch_failed")
                if cache[exp]:
                    self._solve_expiry(leg, cache[exp], rate_obs, exp, dte)
                else:
                    leg.status = "no_option_data"
                    leg.warnings.append("empty_option_chain")
                legs.append((leg, weight))
            record = combine_terms(record, legs)
        else:
            record = self._single_expiry(record, provider, expirations, rate_obs)

        # 10. Optional 90D Term Structure (IV30 - IV90 in vol points)
        do_term = settings.ENABLE_TERM_STRUCTURE if fetch_term_structure is None else fetch_term_structure
        if do_term and record.status == "valid" and record.atm_iv is not None and record.underlying_price is not None:
            iv_90d, term_exp, term_dte = self._compute_term_iv90(
                provider=provider,
                symbol=symbol,
                valuation_date=valuation_date,
                expirations=expirations,
                spot=record.underlying_price,
                rate=rate_obs.rate,
                chains=record.chains, diagnostics=record.warnings, chain_cache=cache,
            )
            if iv_90d is not None:
                record.iv_90d = round(iv_90d, 6)
                record.term_slope_30_90 = round((record.atm_iv - iv_90d) * 100.0, 2)
                record.term_expiration = term_exp
                record.term_dte = term_dte
            else:
                record.warnings.append("term_90d_unavailable")

        return record

    def _single_expiry(self, record, provider, expirations, rate_obs):
        symbol, valuation_date = record.symbol, record.valuation_date
        exp_cands = select_target_expiration_candidates(
            expirations,
            valuation_date,
            target_dte=settings.TARGET_DTE,
            min_dte=settings.MIN_DTE,
            max_dte=settings.MAX_DTE,
        )
        if not exp_cands:
            record.status = "no_valid_expiration"
            record.warnings.append("expiration_selection: no_valid_expiration")
            return record

        # Prioritize Friday standard weekly/monthly expirations on daily-expiry ETFs (fixes SPY/QQQ Mondays)
        ordered_cands = order_expiration_candidates_for_fetch(exp_cands, prefer_fridays=True)

        # 3. Option chain EOD (try up to 8 candidates within [min_dte, max_dte])
        chain = None
        exp = None
        dte = None
        last_chain_err = None

        for cand_exp, cand_dte in ordered_cands[:8]:
            try:
                c_data = provider.get_option_chain_eod(symbol, cand_exp, valuation_date)
                if c_data:
                    chain = c_data
                    exp = cand_exp
                    dte = cand_dte
                    break
            except Exception as e:
                logger.warning("single_expiry_failed: %s", type(e).__name__)
                record.warnings.append("chain_candidate_failed")
                last_chain_err = e
                break

        if not chain or not exp or not dte:
            record.status = "no_option_data"
            err_msg = f"option_chain_fetch_failed: {type(last_chain_err).__name__}" if last_chain_err else "empty_option_chain"
            record.warnings.append(err_msg)
            return record

        return self._solve_expiry(record, chain, rate_obs, exp, dte)

    @staticmethod
    def _solve_expiry(record, chain, rate_obs, exp, dte):
        symbol, valuation_date = record.symbol, record.valuation_date
        record.expiration = exp
        record.dte = dte
        T = year_fraction(valuation_date, exp)

        chain = [q for q in chain if q.underlying == symbol and q.expiration == exp
                 and q.valuation_date == valuation_date and q.dte == dte]
        # 4. Filter valid quotes
        valid_quotes = filter_valid_quotes(
            chain,
            min_mid=settings.MIN_OPTION_MID,
            max_relative_spread=settings.MAX_RELATIVE_SPREAD,
        )
        if not valid_quotes:
            record.status = "invalid_quote"
            record.warnings.append("all_quotes_filtered_due_to_spread_or_mid")
            return record

        # 5. Synthetic forward & carry estimation
        f_val, carry_q, f_samples, f_disp, f_warn = estimate_implied_forward_and_carry(
            valid_quotes,
            spot=record.underlying_price,
            T=T,
            r=rate_obs.rate,
            min_mid=settings.MIN_OPTION_MID,
            max_relative_spread=settings.MAX_RELATIVE_SPREAD,
        )
        record.implied_forward = f_val
        record.implied_carry = carry_q
        record.forward_sample_count = f_samples
        record.forward_dispersion = f_disp
        record.warnings.extend(f_warn)

        failure = parity_failure(record.underlying_price, T, rate_obs.rate, f_val, carry_q, f_samples, f_warn)
        if failure:
            record.forward_dispersion = None
            record.forward_sample_count = 0
            record.status = "missing_carry"
            record.carry_method = "unavailable"
            record.implied_forward = record.implied_carry = None
            if failure not in record.warnings:
                record.warnings.append(failure)
            return record

        # 6. Calculate chain IV and deltas
        contracts = calculate_chain_iv_and_deltas(
            valid_quotes,
            spot=record.underlying_price,
            T=T,
            r=rate_obs.rate,
            q=carry_q,
            iv_min=settings.IV_MIN,
            iv_max=settings.IV_MAX,
        )
        if not contracts:
            record.status = "iv_solver_failed"
            record.warnings.append("no_contracts_solved_for_iv")
            return record

        if f_val and carry_available(record) and rate_available(record):
            record.chains.append(Chain(expiration=exp, dte=dte, forward=f_val, rate=rate_obs.rate,
                                       carry=carry_q, quotes=contracts, forward_sample_count=f_samples,
                                       forward_warnings=f_warn))
        # 7. ATM IV
        atm_iv, atm_method = calculate_atm_iv(contracts, forward_or_spot=f_val)
        record.atm_iv = atm_iv
        record.atm_method = atm_method

        # 8. 25Δ Put & Call selection (with bracket width guard)
        put_iv, put_delta, put_summary, put_err = select_25delta_iv(
            contracts,
            option_type="put",
            target_delta=settings.TARGET_PUT_DELTA,
            max_delta_distance=settings.MAX_DELTA_DISTANCE,
            max_bracket_width=settings.MAX_DELTA_BRACKET_WIDTH,
        )
        record.put_25d_iv = put_iv
        record.put_25d_delta = put_delta
        record.put_contract_details = put_summary
        if put_err:
            record.status = put_err
            record.warnings.append(put_err)

        call_iv, call_delta, call_summary, call_err = select_25delta_iv(
            contracts,
            option_type="call",
            target_delta=settings.TARGET_CALL_DELTA,
            max_delta_distance=settings.MAX_DELTA_DISTANCE,
            max_bracket_width=settings.MAX_DELTA_BRACKET_WIDTH,
        )
        record.call_25d_iv = call_iv
        record.call_25d_delta = call_delta
        record.call_contract_details = call_summary
        if call_err:
            record.status = call_err
            record.warnings.append(call_err)

        # 9. Raw Skew & Enriched Smile / Volume / Curvature Metrics (zero extra API calls)
        if put_iv is not None and call_iv is not None:
            skew_dec, skew_vol = calculate_raw_put_skew(put_iv, call_iv)
            record.raw_put_skew = skew_dec
            record.raw_put_skew_vol_points = skew_vol
        else:
            record.raw_put_skew = None
            record.raw_put_skew_vol_points = None
            if record.status == "valid":
                record.status = "missing_25d_put" if put_iv is None else "missing_25d_call"

        record.butterfly_25d_vol_points = calculate_butterfly_25d(
            record.put_25d_iv, record.call_25d_iv, record.atm_iv
        )
        record.normalized_skew = calculate_normalized_skew(record.raw_put_skew, record.atm_iv)
        imp_pct, imp_usd = calculate_implied_move(record.underlying_price, record.atm_iv, record.dte)
        record.implied_move_pct = imp_pct
        record.implied_move_usd = imp_usd

        put_vol, call_vol, pc_ratio = calculate_chain_volume_metrics(chain, contracts)
        record.put_volume = put_vol
        record.call_volume = call_vol
        record.put_call_volume_ratio = pc_ratio

        smile_pts = extract_iv_smile_points(contracts, forward_or_spot=f_val)
        if smile_pts:
            record.smile_points = smile_pts
            record.smile_source = smile_source(smile_pts)

        return record


refresh_service = RefreshService()
