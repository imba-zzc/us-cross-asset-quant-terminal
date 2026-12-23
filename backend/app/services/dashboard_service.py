from __future__ import annotations
import datetime
import statistics
from collections import defaultdict
from typing import Dict, List, Optional, Tuple
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ..analytics.advanced_vol import (
    calculate_earnings_implied_move,
    calculate_forward_volatility,
    estimate_risk_neutral_tail_probs,
)
from ..analytics.pricing import bsm_greeks
from ..analytics.quality import rate_available, carry_available, finite_or_none, valid_term, lag_day, positive
from ..analytics.market_calendar import previous_us_trading_day
from ..db.score_projection import score_book
from ..analytics.volatility_metrics import (
    session_volatility, SessionVolatility,
    classify_joint_regime,
)
from .calendar_service import get_upcoming_earnings_map
from .option_health import get_option_health
from ..config import settings
from ..db.cds_repository import get_cds_observations, get_latest_cds_date
from ..db.models import OptionSkewRecordDB
from ..db.repository import (
    MOCK_PROVIDER_PREFIX,
    get_latest_valuation_date,
    get_records_for_date,
)
from ..models.dashboard import DashboardResponse, DashboardSummary, TickerSkewRecord
from ..providers.factory import get_market_data_provider
from sqlalchemy.exc import SQLAlchemyError
import logging

logger = logging.getLogger(__name__)

# Reverse alias: Options symbol -> CDS entity symbol
OPTIONS_TO_CDS_ALIAS: Dict[str, str] = {
    "GOOG": "GOOGL",
    "SPY": "CDX_IG",
    "HYG": "CDX_HY",
}


def resolve_cds_symbol_for_option(option_symbol: str) -> str:
    sym = option_symbol.upper()
    return OPTIONS_TO_CDS_ALIAS.get(sym, sym)


def _build_summary(records: List[TickerSkewRecord]) -> DashboardSummary:
    high = sum(1 for r in records if r.classification == "high")
    balanced = sum(1 for r in records if r.classification == "balanced")
    low = sum(1 for r in records if r.classification == "low")
    unavailable = sum(1 for r in records if r.classification == "unavailable")
    total = len(records) or 1

    iv_high = sum(1 for r in records if r.iv_classification == "high")
    iv_neutral = sum(1 for r in records if r.iv_classification == "neutral")
    iv_low = sum(1 for r in records if r.iv_classification == "low")
    iv_unavail = sum(1 for r in records if r.iv_classification == "unavailable")

    return DashboardSummary(
        high=high,
        balanced=balanced,
        low=low,
        unavailable=unavailable,
        high_pct=round(high / total * 100.0, 1),
        balanced_pct=round(balanced / total * 100.0, 1),
        low_pct=round(low / total * 100.0, 1),
        iv_high=iv_high,
        iv_neutral=iv_neutral,
        iv_low=iv_low,
        iv_unavailable=iv_unavail,
        iv_high_pct=round(iv_high / total * 100.0, 1),
        iv_neutral_pct=round(iv_neutral / total * 100.0, 1),
        iv_low_pct=round(iv_low / total * 100.0, 1),
    )


def snapshot_tail_probabilities(rec: TickerSkewRecord) -> Optional[dict]:
    """Compute detail-only probabilities without mixing demo and persisted observations."""
    if rec.status != "valid":
        return None
    from ..analytics.volatility_surface import primary_smile_nodes
    as_of = datetime.date.fromisoformat(rec.valuation_date)
    return estimate_risk_neutral_tail_probs(
        spot=rec.underlying_price, forward=rec.implied_forward,
        r=rec.risk_free_rate, q=rec.implied_carry, dte=rec.dte,
        smile_points=primary_smile_nodes(rec, as_of),
    )


def _enrich_records_from_history(
    db: Session,
    records: List[TickerSkewRecord],
    target_date: str,
    include_tail_pdf: bool = False,
    include_calendar: bool = True,
) -> None:
    """
    Batched enrichment of dashboard records using trailing SQLite history & CDS snapshots:
      - HV20 / HV30 & VRP (IV30 - HV20)
      - 20D option volume spike ratio
      - 1D / 5D movers & regime shift detection (prev_regime_key -> regime_key)
      - Cross-asset 5Y CDS spread & 5D/30D widening overlay
    """
    records = [r for r in records if not r.provider.startswith(MOCK_PROVIDER_PREFIX)]
    if not records:
        return

    symbols = [r.symbol for r in records]
    try:
        end_d = datetime.date.fromisoformat(target_date)
    except ValueError:
        return
    start_str = (end_d - datetime.timedelta(days=65)).isoformat()

    rows = (
        db.query(
            OptionSkewRecordDB.symbol,
            OptionSkewRecordDB.valuation_date,
            OptionSkewRecordDB.underlying_price,
            OptionSkewRecordDB.raw_put_skew_vol_points,
            OptionSkewRecordDB.term_slope_30_90,
            OptionSkewRecordDB.put_volume,
            OptionSkewRecordDB.call_volume,
            OptionSkewRecordDB.status,
            OptionSkewRecordDB.iv_90d, OptionSkewRecordDB.term_expiration, OptionSkewRecordDB.term_dte,
            OptionSkewRecordDB.atm_iv,
        )
        .filter(
            OptionSkewRecordDB.symbol.in_(symbols),
            OptionSkewRecordDB.valuation_date >= start_str,
            OptionSkewRecordDB.valuation_date <= target_date,
            ~OptionSkewRecordDB.provider.startswith(MOCK_PROVIDER_PREFIX),
        )
        .order_by(OptionSkewRecordDB.valuation_date.asc())
        .all()
    )

    # A corrected snapshot supersedes the same session in stored history.
    vols = session_volatility([*rows, *records], as_of=target_date, include_hv30=True)
    hist_by_sym: Dict[str, List[Tuple]] = defaultdict(list)
    book = score_book(db)
    previous = previous_us_trading_day(end_d)
    fifth = previous
    for _ in range(4):
        fifth = previous_us_trading_day(fifth)
    for row in rows:
        hist_by_sym[row.symbol].append((*row[:3], book.score(row.valuation_date, row.symbol),
                                        book.iv_rank(row.valuation_date, row.symbol),
                                        finite_or_none(row.raw_put_skew_vol_points),
                                        row.term_slope_30_90 if valid_term(row) else None,
                                        row.put_volume, row.call_volume, row.status))

    # Batch load recent 45D CDS observations for overlapping issuers
    cds_by_sym: Dict[str, List[Tuple[str, float]]] = defaultdict(list)
    try:
        latest_cds_date = get_latest_cds_date(db)
        if latest_cds_date:
            cds_ref = min(latest_cds_date, target_date)
            cds_start = (datetime.date.fromisoformat(cds_ref) - datetime.timedelta(days=50)).isoformat()
            cds_obs = get_cds_observations(
                db, start_date=cds_start, end_date=cds_ref, include_sample_trades=False
            )
            for co in cds_obs:
                if co.status == "valid" and co.confidence != "low" and co.par_spread_bps is not None:
                    cds_by_sym[co.symbol].append((co.trade_date, float(co.par_spread_bps)))
    except SQLAlchemyError as e:
        logger.debug("enrich_records_from_history_failed: %s", type(e).__name__)

    # Batch load upcoming earnings dates strictly from persisted calendar_events (zero fabrication)
    earnings_map: Dict[str, Tuple[str, int]] = {}
    if include_calendar:
        try:
            earnings_map = get_upcoming_earnings_map(db, symbols, as_of_date=target_date, max_days_ahead=90)
        except SQLAlchemyError as e:
            logger.debug("enrich_records_from_history_failed: %s", type(e).__name__)

    for rec in records:
        series = hist_by_sym.get(rec.symbol, [])
        vol = vols.get((rec.symbol, rec.valuation_date), SessionVolatility())
        rec.hv20, rec.hv30 = vol.hv20, vol.hv30
        rec.vrp_vol_points, rec.iv_rv_ratio = vol.vrp, vol.ratio

        # Volume spike ratio vs trailing 20 prior valid volume days
        if rec.put_volume is not None and rec.call_volume is not None:
            today_vol = rec.put_volume + rec.call_volume
            prior_vols = [
                int(x[7]) + int(x[8])
                for x in series
                if x[1] < target_date and x[7] is not None and x[8] is not None and (int(x[7]) + int(x[8])) > 0
            ][-20:]
            if today_vol > 0 and len(prior_vols) >= 5:
                avg_v = sum(prior_vols) / len(prior_vols)
                if avg_v > 0:
                    rec.volume_spike_ratio = round(today_vol / avg_v, 2)

        # Exact session anchors. A gap never silently lengthens a 1D or 5D move.
        prior = {x[1]: x for x in series if x[9] == "valid"}
        prev1, prev5 = prior.get(previous.isoformat()), prior.get(fifth.isoformat())
        if prev1 and rec.status == "valid":
            if rec.skew_score is not None and prev1[3] is not None:
                rec.skew_score_chg_1d = round(rec.skew_score - float(prev1[3]), 1)
            if rec.iv_rank is not None and prev1[4] is not None:
                rec.iv_rank_chg_1d = round(rec.iv_rank - float(prev1[4]), 1)
            if rec.raw_put_skew_vol_points is not None and prev1[5] is not None:
                rec.raw_skew_chg_1d = round(rec.raw_put_skew_vol_points - float(prev1[5]), 2)
            if rec.term_slope_30_90 is not None and prev1[6] is not None:
                rec.term_slope_chg_1d = round(rec.term_slope_30_90 - float(prev1[6]), 2)

            prev_reg = classify_joint_regime(
                float(prev1[3]) if prev1[3] is not None else None,
                float(prev1[4]) if prev1[4] is not None else None,
                skew_low_max=book.policy.low,
                skew_high_min=book.policy.high,
                iv_low_max=book.policy.iv_low,
                iv_high_min=book.policy.iv_high,
            )
            rec.prev_regime_key = prev_reg
            if rec.regime_key and prev_reg and rec.regime_key != prev_reg:
                rec.regime_shifted = True

        if prev5 and rec.status == "valid":
            if rec.skew_score is not None and prev5[3] is not None:
                rec.skew_score_chg_5d = round(rec.skew_score - float(prev5[3]), 1)
            if rec.iv_rank is not None and prev5[4] is not None:
                rec.iv_rank_chg_5d = round(rec.iv_rank - float(prev5[4]), 1)

        # Cross-asset 5Y CDS overlay
        cds_sym = resolve_cds_symbol_for_option(rec.symbol)
        cds_pts = cds_by_sym.get(cds_sym)
        if cds_pts and (datetime.date.fromisoformat(target_date) - datetime.date.fromisoformat(cds_pts[-1][0])).days <= settings.CDS_STALE_THRESHOLD_DAYS:
            rec.cds_symbol = cds_sym
            last_d_str, last_bps = cds_pts[-1]
            rec.cds_5y_bps = round(last_bps, 2)
            last_d = datetime.date.fromisoformat(last_d_str)
            # 5D delta (5..16 calendar days back)
            c5 = [v for ds, v in cds_pts[:-1] if 5 <= (last_d - datetime.date.fromisoformat(ds)).days <= 16]
            if c5:
                rec.cds_change_5d_bps = round(last_bps - c5[-1], 2)
            c30 = [v for ds, v in cds_pts[:-1] if 25 <= (last_d - datetime.date.fromisoformat(ds)).days <= 48]
            if c30:
                rec.cds_change_30d_bps = round(last_bps - c30[-1], 2)

        # Forward Volatility (30D -> 90D) & Calendar Arbitrage Check
        fwd_res = calculate_forward_volatility(rec.atm_iv, rec.dte, rec.iv_90d, rec.term_dte)
        rec.forward_vol_30_90_pct = fwd_res.get("forward_vol_pct")
        rec.is_calendar_arb = bool(fwd_res.get("is_calendar_arb"))

        # Upcoming Earnings Date & Single-Event Implied Move
        e_info = earnings_map.get(rec.symbol)
        if e_info:
            rec.next_earnings_date, rec.days_to_earnings = e_info
            rec.earnings_implied_move_pct = calculate_earnings_implied_move(
                rec.atm_iv, rec.dte, rec.iv_90d, rec.term_dte, rec.days_to_earnings
            )

        # Locally model-derived BSM first- & second-order Greeks (ATM / 25D Put / 25D Call)
        if (
            rec.status == "valid"
            and rec.underlying_price
            and rec.underlying_price > 0
            and rec.dte
            and rec.dte > 0
            and rec.atm_iv
            and rec.atm_iv > 0
            and rate_available(rec) and carry_available(rec)
        ):
            T = rec.dte / 365.0
            rf = rec.risk_free_rate
            q_val = rec.implied_carry
            greeks_bundle: Dict[str, object] = {
                "method": "local_bsm",
                "atm_call": bsm_greeks(rec.underlying_price, rec.underlying_price, T, rf, q_val, rec.atm_iv, "call"),
            }
            for side, details in (("put", rec.put_contract_details), ("call", rec.call_contract_details)):
                if not details:
                    continue
                candidates = [c for c in details.source_contracts if c.option_type == side
                              and positive(c.strike) and positive(c.iv) and positive(c.ask)
                              and 0 <= c.bid <= c.ask and abs(c.delta) <= 1]
                if not candidates:
                    continue
                contract = min(candidates, key=lambda c: abs(c.delta - details.target_delta))
                greeks_bundle[side + "_25d"] = {
                    **bsm_greeks(rec.underlying_price, contract.strike, T, rf, q_val, contract.iv, side),
                    "strike": contract.strike,
                }
            rec.local_greeks = greeks_bundle

        # Breeden-Litzenberger Risk-Neutral Tail Probabilities & Implied PDF (populated on detail view)
        if include_tail_pdf:
            rec.tail_probs = snapshot_tail_probabilities(rec)


def get_dashboard_data(
    db: Session,
    valuation_date: Optional[str] = None,
    force_mock: bool = False,
    *, research: bool = False,
) -> DashboardResponse:
    use_mock = force_mock or settings.DATA_PROVIDER.lower() == "mock"
    provider = get_market_data_provider(force_mock=use_mock)
    prov_meta = provider.get_provider_metadata()

    # Demo Mock mode stays strictly isolated in-memory and never reads or overwrites real DB rows
    if use_mock:
        from .refresh_service import refresh_service
        target_date, records = refresh_service.get_or_build_mock_snapshot(valuation_date=valuation_date)
        return DashboardResponse(
            skew_score_method=records[0].skew_score_method if records else settings.SKEW_SCORE_METHOD,
            provider=prov_meta,
            valuation_date=target_date,
            summary=_build_summary(records),
            items=records,
            is_stale=False,
            status_message="DEMO_MODE",
        )

    latest_db_date = get_latest_valuation_date(db, exclude_mock=True)
    target_date = valuation_date or latest_db_date

    coverage, _ = get_option_health(db, target_date, include_repair=not research)
    # Never block an HTTP GET request with a multi-minute 60-ticker ThetaData sync
    if not target_date:
        if not provider.is_configured():
            msg = (
                "ThetaData API key not configured. Set THETADATA_API_KEY in .env "
                "or switch to Demo Mock mode."
            )
        else:
            msg = (
                "No THETADATA FREE EOD · 1-DAY DELAYED observations cached yet."
            )
        return DashboardResponse(
            skew_score_method=settings.SKEW_SCORE_METHOD,
            provider=prov_meta,
            coverage=coverage,
            valuation_date=None,
            summary=DashboardSummary(),
            items=[],
            is_stale=False,
            status_message=msg,
        )

    records = get_records_for_date(db, target_date, exclude_mock=True)
    configured_tickers = set(settings.TICKERS)
    records = [r for r in records if r.symbol in configured_tickers]
    _enrich_records_from_history(db, records, target_date, include_calendar=not research)

    # A read-only dashboard never spends a provider request or falls back to an old session.
    is_historical_view = bool(valuation_date and latest_db_date and valuation_date != latest_db_date)
    is_stale = not is_historical_view and bool(coverage["lag_sessions"])

    return DashboardResponse(
        skew_score_method=records[0].skew_score_method if records else settings.SKEW_SCORE_METHOD,
        provider=prov_meta,
        valuation_date=target_date,
        summary=_build_summary(records),
        items=records,
        coverage=coverage,
        is_stale=is_stale,
        status_message="OK",
    )
