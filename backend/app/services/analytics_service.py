from __future__ import annotations
import datetime
import math
import os
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from sqlalchemy.orm import Session

from ..analytics.advanced_vol import calculate_implied_correlation_and_dispersion
from ..analytics.market_calendar import is_us_equity_trading_day, previous_us_trading_day
from ..analytics.quality import valid_term
from ..analytics.scoring import classify_skew_score, classify_iv_rank
from ..db.score_projection import score_book
from ..analytics.backtest import BacktestObs, run_custom_signal_backtest, run_regime_forward_backtest
from ..analytics.cds_pricing import (
    calculate_forward_hazard_curve,
    calibrate_merton_leverage,
    merton_fair_cds_bps,
)
from ..analytics.liquidity_metrics import compute_daily_liquidity_stress_history
from ..analytics.volatility_metrics import (
    calculate_butterfly_25d,
    calculate_normalized_skew,
    calculate_realized_volatility,
    calculate_vrp,
    classify_joint_regime,
)
from ..config import settings
from ..db.cds_repository import get_cds_observations, get_latest_cds_date
from ..db.liquidity_repository import get_liquidity_series_map
from ..db.models import CdsSpreadRecordDB, OptionSkewRecordDB
from ..db.repository import (
    MOCK_PROVIDER_PREFIX,
    get_available_dates,
    get_latest_valuation_date,
    get_records_for_date,
)
from .cds_service import load_cds_entity_configs, resolve_options_symbol_for_cds
from .dashboard_service import _enrich_records_from_history
from .liquidity_service import liquidity_service
from .scheduler_service import scheduler_service


SECTOR_LABELS: Dict[str, str] = {
    "mag7": "Mag 7",
    "ai_semis": "AI & Semis",
    "cloud_tech": "Cloud & Tech",
    "crypto_fintech": "Crypto & Fintech",
    "space_defense": "Space & Defense",
    "broad_etf": "ETFs & Macro",
    "value_health": "Fin & Health",
}


def _pearson_corr(xs: List[float], ys: List[float]) -> Optional[float]:
    n = min(len(xs), len(ys))
    if n < 10:
        return None
    mx = sum(xs[:n]) / n
    my = sum(ys[:n]) / n
    num = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    dx = math.sqrt(sum((xs[i] - mx) ** 2 for i in range(n)))
    dy = math.sqrt(sum((ys[i] - my) ** 2 for i in range(n)))
    if dx <= 1e-12 or dy <= 1e-12:
        return None
    return round(num / (dx * dy), 3)


def _latest_zscore(vals: List[float]) -> Optional[float]:
    if len(vals) < 10:
        return None
    mean_v = sum(vals) / len(vals)
    std_v = math.sqrt(sum((v - mean_v) ** 2 for v in vals) / (len(vals) - 1))
    if std_v <= 1e-9:
        return 0.0
    return round((vals[-1] - mean_v) / std_v, 2)


def get_cross_asset_divergence(
    db: Session,
    lookback_days: int = 180,
    focus_symbol: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Equity Volatility x 5Y Credit (CDS) Cross-Asset Divergence Analytics.
    Aligns overlapping equities/ETFs with their corresponding DTCC 5Y CDS spreads
    (including GOOG <-> GOOGL, SPY <-> CDX_IG, HYG <-> CDX_HY).
    """
    cds_entities = load_cds_entity_configs()
    opt_universe = set(settings.tickers)

    # Identify all overlapping (option_symbol, cds_entity) pairs
    overlaps: List[Tuple[str, Any]] = []
    for ent in cds_entities:
        opt_sym = resolve_options_symbol_for_cds(ent.symbol)
        if opt_sym in opt_universe:
            overlaps.append((opt_sym, ent))

    latest_opt = get_latest_valuation_date(db, exclude_mock=True)
    latest_cds = get_latest_cds_date(db)
    ref_end_str = max([d for d in (latest_opt, latest_cds) if d], default=None)
    if not ref_end_str or not overlaps:
        return {
            "as_of_date": ref_end_str,
            "lookback_days": lookback_days,
            "pairs": [],
            "focus_pair": None,
            "series": [],
        }

    start_str: Optional[str] = None
    if lookback_days > 0:
        start_str = (datetime.date.fromisoformat(ref_end_str) - datetime.timedelta(days=lookback_days)).isoformat()

    opt_syms = list({o for o, _ in overlaps})
    opt_q = db.query(
        OptionSkewRecordDB.symbol,
        OptionSkewRecordDB.valuation_date,
        OptionSkewRecordDB.atm_iv,
        OptionSkewRecordDB.put_25d_iv,
        OptionSkewRecordDB.raw_put_skew_vol_points,
        OptionSkewRecordDB.iv_rank,
        OptionSkewRecordDB.underlying_price,
    ).filter(
        OptionSkewRecordDB.symbol.in_(opt_syms),
        OptionSkewRecordDB.status == "valid",
        ~OptionSkewRecordDB.provider.startswith(MOCK_PROVIDER_PREFIX),
    )
    if start_str:
        opt_q = opt_q.filter(OptionSkewRecordDB.valuation_date >= start_str)
    opt_rows = opt_q.order_by(OptionSkewRecordDB.valuation_date.asc()).all()

    book = score_book(db)
    opt_by_sym_date: Dict[str, Dict[str, Dict[str, Optional[float]]]] = defaultdict(dict)
    for row in opt_rows:
        opt_by_sym_date[row[0]][row[1]] = {
            "atm_iv_pct": round(float(row[2]) * 100.0, 2) if row[2] is not None else None,
            "put_25d_iv_pct": round(float(row[3]) * 100.0, 2) if row[3] is not None else None,
            "raw_skew_vol": round(float(row[4]), 2) if row[4] is not None else None,
            "iv_rank": round(float(row[5]), 1) if row[5] is not None else None,
            "skew_score": book.score(row[1], row[0]),
            "spot": round(float(row[6]), 2) if row[6] is not None else None,
        }

    cds_obs = get_cds_observations(db, start_date=start_str, include_sample_trades=False)
    cds_by_sym_date: Dict[str, Dict[str, float]] = defaultdict(dict)
    cds_curve_latest: Dict[str, Any] = {}
    for co in cds_obs:
        if co.status == "valid" and co.par_spread_bps is not None:
            cds_by_sym_date[co.symbol][co.trade_date] = float(co.par_spread_bps)
            cds_curve_latest[co.symbol] = co

    pairs_summary: List[Dict[str, Any]] = []
    aligned_series_map: Dict[str, List[Dict[str, Any]]] = {}

    for opt_sym, ent in overlaps:
        o_map = opt_by_sym_date.get(opt_sym, {})
        c_map = cds_by_sym_date.get(ent.symbol, {})
        all_dates = sorted(set(o_map.keys()) | set(c_map.keys()))

        # Forward-fill CDS up to 5 calendar days only for visual/alignment reference when sparse,
        # while tracking exact observed CDS prints for strict stats
        series: List[Dict[str, Any]] = []
        joint_cds: List[float] = []
        joint_put_iv: List[float] = []
        joint_atm_iv: List[float] = []
        last_cds_val: Optional[float] = None
        last_cds_date: Optional[datetime.date] = None

        for d_str in all_dates:
            o = o_map.get(d_str)
            c_exact = c_map.get(d_str)
            d_obj = datetime.date.fromisoformat(d_str)
            if c_exact is not None:
                last_cds_val = c_exact
                last_cds_date = d_obj

            c_carried: Optional[float] = c_exact
            if c_carried is None and last_cds_val is not None and last_cds_date is not None:
                if (d_obj - last_cds_date).days <= 5:
                    c_carried = last_cds_val

            series.append(
                {
                    "date": d_str,
                    "cds_bps": round(c_exact, 2) if c_exact is not None else None,
                    "cds_aligned_bps": round(c_carried, 2) if c_carried is not None else None,
                    "put_25d_iv_pct": o["put_25d_iv_pct"] if o else None,
                    "atm_iv_pct": o["atm_iv_pct"] if o else None,
                    "raw_skew_vol": o["raw_skew_vol"] if o else None,
                    "iv_rank": o["iv_rank"] if o else None,
                    "skew_score": o["skew_score"] if o else None,
                    "spot": o["spot"] if o else None,
                }
            )

            if c_carried is not None and o is not None:
                if o["put_25d_iv_pct"] is not None:
                    joint_cds.append(c_carried)
                    joint_put_iv.append(o["put_25d_iv_pct"])
                if o["atm_iv_pct"] is not None:
                    joint_atm_iv.append(o["atm_iv_pct"])

        aligned_series_map[opt_sym] = series
        aligned_series_map[ent.symbol] = series

        # Calibrate Structural Merton Leverage on entity's trailing median CDS & Equity ATM IV
        merton_lev: Optional[float] = None
        merton_fair_latest: Optional[float] = None
        merton_resid_latest: Optional[float] = None
        valid_joint_spots = [
            float(pt["spot"])
            for pt in series
            if pt.get("spot") is not None and pt.get("cds_aligned_bps") is not None and pt.get("atm_iv_pct") is not None
        ]
        if joint_cds and joint_atm_iv:
            med_cds_v = statistics.median(joint_cds)
            med_iv_dec = statistics.median(joint_atm_iv) / 100.0
            merton_lev = calibrate_merton_leverage(
                med_cds_v,
                med_iv_dec,
                risk_free_rate=settings.CDS_FALLBACK_RISK_FREE_RATE,
                recovery=settings.CDS_RECOVERY_RATE,
            )
            ref_spot = statistics.median(valid_joint_spots) if valid_joint_spots else None
            if merton_lev is not None:
                for pt in series:
                    iv_p = pt.get("atm_iv_pct")
                    if iv_p is not None and iv_p > 0:
                        lev_t = merton_lev
                        if ref_spot and pt.get("spot") and pt["spot"] > 0:
                            # Spot declines raise effective leverage L_t = L* * (S_ref / S_t)
                            lev_t = min(0.97, max(0.02, merton_lev * (ref_spot / float(pt["spot"]))))
                        mf = merton_fair_cds_bps(
                            float(iv_p) / 100.0,
                            lev_t,
                            risk_free_rate=settings.CDS_FALLBACK_RISK_FREE_RATE,
                            recovery=settings.CDS_RECOVERY_RATE,
                        )
                        pt["merton_fair_cds_bps"] = mf
                        if mf is not None and pt.get("cds_aligned_bps") is not None:
                            pt["merton_residual_bps"] = round(float(pt["cds_aligned_bps"]) - mf, 2)
                        else:
                            pt["merton_residual_bps"] = None
                    else:
                        pt["merton_fair_cds_bps"] = None
                        pt["merton_residual_bps"] = None

                last_m_pt = next((pt for pt in reversed(series) if pt.get("merton_fair_cds_bps") is not None), None)
                if last_m_pt:
                    merton_fair_latest = last_m_pt["merton_fair_cds_bps"]
                    merton_resid_latest = last_m_pt["merton_residual_bps"]

        latest_co = cds_curve_latest.get(ent.symbol)
        fwd_hazard = (
            calculate_forward_hazard_curve(
                spread_1y_bps=latest_co.spread_1y_bps,
                spread_3y_bps=latest_co.spread_3y_bps,
                spread_5y_bps=latest_co.par_spread_bps,
                spread_10y_bps=latest_co.spread_10y_bps,
                recovery=latest_co.recovery_rate or settings.CDS_RECOVERY_RATE,
            )
            if latest_co
            else None
        )

        latest_o_date = max(o_map.keys()) if o_map else None
        latest_c_date = max(c_map.keys()) if c_map else None
        latest_o = o_map.get(latest_o_date) if latest_o_date else None
        latest_c = c_map.get(latest_c_date) if latest_c_date else None

        cds_chg_5d: Optional[float] = None
        cds_chg_30d: Optional[float] = None
        if latest_c_date and latest_c is not None:
            ld = datetime.date.fromisoformat(latest_c_date)
            c_dates_sorted = sorted(c_map.keys())
            c5 = [c_map[d] for d in c_dates_sorted[:-1] if 5 <= (ld - datetime.date.fromisoformat(d)).days <= 16]
            if c5:
                cds_chg_5d = round(latest_c - c5[-1], 2)
            c30 = [c_map[d] for d in c_dates_sorted[:-1] if 25 <= (ld - datetime.date.fromisoformat(d)).days <= 48]
            if c30:
                cds_chg_30d = round(latest_c - c30[-1], 2)

        cds_z = _latest_zscore(joint_cds)
        put_iv_z = _latest_zscore(joint_put_iv)
        atm_iv_z = _latest_zscore(joint_atm_iv)
        div_z = round(cds_z - put_iv_z, 2) if (cds_z is not None and put_iv_z is not None) else None
        corr_put = _pearson_corr(joint_cds, joint_put_iv)
        corr_atm = _pearson_corr(joint_cds[: len(joint_atm_iv)], joint_atm_iv)

        # Classify divergence regime
        signal = "unavailable"
        if latest_c is not None and latest_o is not None:
            iv_r = latest_o.get("iv_rank")
            if (cds_chg_5d is not None and cds_chg_5d >= settings.ALERT_CDS_WIDENING_BPS and iv_r is not None and iv_r < 45) or (
                div_z is not None and div_z >= 1.25
            ):
                signal = "credit_leading_stress"
            elif div_z is not None and div_z <= -1.25:
                signal = "options_leading_stress"
            else:
                signal = "aligned"

        pairs_summary.append(
            {
                "option_symbol": opt_sym,
                "cds_symbol": ent.symbol,
                "entity_name": ent.name,
                "category": ent.category,
                "subsector": ent.subsector,
                "color": ent.color,
                "latest_cds_date": latest_c_date,
                "cds_5y_bps": round(latest_c, 2) if latest_c is not None else None,
                "cds_change_5d_bps": cds_chg_5d,
                "cds_change_30d_bps": cds_chg_30d,
                "latest_option_date": latest_o_date,
                "put_25d_iv_pct": latest_o["put_25d_iv_pct"] if latest_o else None,
                "atm_iv_pct": latest_o["atm_iv_pct"] if latest_o else None,
                "raw_skew_vol": latest_o["raw_skew_vol"] if latest_o else None,
                "iv_rank": latest_o["iv_rank"] if latest_o else None,
                "skew_score": latest_o["skew_score"] if latest_o else None,
                "spot": latest_o["spot"] if latest_o else None,
                "cds_zscore": cds_z,
                "put_iv_zscore": put_iv_z,
                "atm_iv_zscore": atm_iv_z,
                "divergence_z": div_z,
                "corr_cds_put_iv": corr_put,
                "corr_cds_atm_iv": corr_atm,
                "aligned_points": len(joint_cds),
                "divergence_signal": signal,
                "merton_implied_leverage": merton_lev,
                "merton_fair_cds_bps": merton_fair_latest,
                "merton_residual_bps": merton_resid_latest,
                "forward_hazard_curve": fwd_hazard if (fwd_hazard and fwd_hazard.get("points")) else None,
            }
        )

    pairs_summary.sort(
        key=lambda p: (
            0 if p["divergence_signal"] == "credit_leading_stress" else (1 if p["divergence_signal"] == "options_leading_stress" else 2),
            -(abs(p["divergence_z"]) if p["divergence_z"] is not None else -1.0),
            -(p["cds_5y_bps"] or -1.0),
        )
    )

    chosen_pair = None
    if focus_symbol:
        fs = focus_symbol.upper()
        chosen_pair = next(
            (p for p in pairs_summary if p["option_symbol"] == fs or p["cds_symbol"] == fs),
            None,
        )
    if chosen_pair is None:
        chosen_pair = next(
            (p for p in pairs_summary if p["cds_5y_bps"] is not None and p["put_25d_iv_pct"] is not None),
            pairs_summary[0] if pairs_summary else None,
        )

    chosen_series = aligned_series_map.get(chosen_pair["option_symbol"], []) if chosen_pair else []

    return {
        "as_of_date": ref_end_str,
        "lookback_days": lookback_days,
        "pairs": pairs_summary,
        "focus_pair": chosen_pair,
        "series": chosen_series,
    }


def get_matrix_trajectories(
    db: Session,
    as_of_date: Optional[str] = None,
    days: int = 20,
    symbols: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Returns trailing (valuation_date, skew_score, iv_rank) trajectory points per ticker
    up to `as_of_date` for 2D Matrix RRG-style rotational comet tails.
    """
    target_date = as_of_date or get_latest_valuation_date(db, exclude_mock=True)
    if not target_date:
        return {"as_of_date": None, "days": days, "trajectories": {}}

    from ..analytics.quality import lag_day
    window_dates = [lag_day(target_date, max(2, min(days, 60)) - 1)]

    target_syms = [s.upper() for s in symbols] if symbols else list(settings.tickers)
    rows = (
        db.query(
            OptionSkewRecordDB.symbol,
            OptionSkewRecordDB.valuation_date,
            OptionSkewRecordDB.iv_rank,
            OptionSkewRecordDB.raw_put_skew_vol_points,
            OptionSkewRecordDB.atm_iv,
        )
        .filter(
            OptionSkewRecordDB.symbol.in_(target_syms),
            OptionSkewRecordDB.valuation_date >= window_dates[0],
            OptionSkewRecordDB.valuation_date <= target_date,
            OptionSkewRecordDB.status == "valid",
            ~OptionSkewRecordDB.provider.startswith(MOCK_PROVIDER_PREFIX),
        )
        .order_by(OptionSkewRecordDB.valuation_date.asc())
        .all()
    )

    trajectories: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    book = score_book(db)
    for sym, d_str, ivr, raw_sk, atm_iv in rows:
        sk = book.score(d_str, sym)
        if sk is None or ivr is None:
            continue
        trajectories[sym].append(
            {
                "date": d_str,
                "skew_score": round(float(sk), 1),
                "iv_rank": round(float(ivr), 1),
                "raw_skew_vol": round(float(raw_sk), 2) if raw_sk is not None else None,
                "atm_iv_pct": round(float(atm_iv) * 100.0, 1) if atm_iv is not None else None,
            }
        )

    return {
        "as_of_date": target_date,
        "skew_score_method": book.policy.method,
        "days": len(window_dates),
        "trajectories": dict(trajectories),
    }


def get_market_breadth_and_sectors(
    db: Session,
    lookback_days: int = 365,
) -> Dict[str, Any]:
    """
    Computes:
      1. Sector-level aggregated heatmap stats on the latest trading day.
      2. Daily universe fear breadth time-series (High Skew %, High IV %, Backwardation %,
         median skew/IV) overlaid with SPY price.
    """
    latest_date = get_latest_valuation_date(db, exclude_mock=True)
    if not latest_date:
        return {"as_of_date": None, "sectors": [], "breadth_series": []}

    # Latest enriched snapshot for rich sector aggregation (includes VRP & regime shifts)
    latest_records = [
        r for r in get_records_for_date(db, latest_date, exclude_mock=True) if r.symbol in set(settings.tickers)
    ]
    _enrich_records_from_history(db, latest_records, latest_date)

    sec_buckets: Dict[str, List[Any]] = defaultdict(list)
    for r in latest_records:
        sec_id = r.sector or settings.ticker_metadata.get(r.symbol, {}).get("sector") or "other"
        sec_buckets[sec_id].append(r)

    sectors_out: List[Dict[str, Any]] = []
    for sec_id, label in SECTOR_LABELS.items():
        items = sec_buckets.get(sec_id, [])
        if not items:
            continue
        valid = [x for x in items if x.status == "valid"]
        skews = [x.skew_score for x in valid if x.skew_score is not None]
        ivrs = [x.iv_rank for x in valid if x.iv_rank is not None]
        raw_sks = [x.raw_put_skew_vol_points for x in valid if x.raw_put_skew_vol_points is not None]
        atm_ivs = [x.atm_iv * 100.0 for x in valid if x.atm_iv is not None]
        vrps = [x.vrp_vol_points for x in valid if x.vrp_vol_points is not None]
        terms = [x.term_slope_30_90 for x in valid if x.term_slope_30_90 is not None]
        n_v = len(valid) or 1
        high_sk = sum(1 for x in valid if x.classification == "high")
        high_iv = sum(1 for x in valid if x.iv_classification == "high")
        bwd_cnt = sum(1 for t in terms if t > 0)
        shift_cnt = sum(1 for x in valid if x.regime_shifted)

        sectors_out.append(
            {
                "sector_id": sec_id,
                "label": label,
                "total_count": len(items),
                "valid_count": len(valid),
                "median_skew_score": round(statistics.median(skews), 1) if skews else None,
                "median_iv_rank": round(statistics.median(ivrs), 1) if ivrs else None,
                "median_raw_skew_vol": round(statistics.median(raw_sks), 2) if raw_sks else None,
                "median_atm_iv_pct": round(statistics.median(atm_ivs), 1) if atm_ivs else None,
                "median_vrp_vol": round(statistics.median(vrps), 2) if vrps else None,
                "high_skew_pct": round(high_sk / n_v * 100.0, 1) if valid else None,
                "high_iv_pct": round(high_iv / n_v * 100.0, 1) if valid else None,
                "backwardation_pct": round(bwd_cnt / len(terms) * 100.0, 1) if terms else None,
                "regime_shift_count": shift_cnt,
                "tickers": [x.symbol for x in sorted(items, key=lambda z: -(z.skew_score or -1))],
            }
        )

    # Historical daily breadth series
    start_str: Optional[str] = None
    if lookback_days > 0:
        start_str = (datetime.date.fromisoformat(latest_date) - datetime.timedelta(days=lookback_days)).isoformat()

    q = db.query(
        OptionSkewRecordDB.valuation_date,
        OptionSkewRecordDB.symbol,
        OptionSkewRecordDB.iv_rank,
        OptionSkewRecordDB.raw_put_skew_vol_points,
        OptionSkewRecordDB.atm_iv,
        OptionSkewRecordDB.term_slope_30_90,
        OptionSkewRecordDB.underlying_price,
        OptionSkewRecordDB.iv_90d, OptionSkewRecordDB.term_expiration, OptionSkewRecordDB.term_dte,
    ).filter(
        OptionSkewRecordDB.status == "valid",
        OptionSkewRecordDB.symbol.in_(list(settings.tickers)),
        ~OptionSkewRecordDB.provider.startswith(MOCK_PROVIDER_PREFIX),
    )
    if start_str:
        q = q.filter(OptionSkewRecordDB.valuation_date >= start_str)

    by_date: Dict[str, List[Tuple]] = defaultdict(list)
    book = score_book(db)
    for row in q.order_by(OptionSkewRecordDB.valuation_date.asc()).all():
        skew = classify_skew_score(book.score(row[0], row[1]), book.policy.low, book.policy.high)
        iv = classify_iv_rank(row[2], book.policy.iv_low, book.policy.iv_high)
        by_date[row[0]].append((*row[:2], skew, iv, row[3], row[4], row[5] if valid_term(row) else None, row[6]))

    breadth_series: List[Dict[str, Any]] = []
    for d_str in sorted(by_date.keys()):
        day_rows = by_date[d_str]
        n = len(day_rows)
        if n == 0:
            continue
        high_sk = sum(1 for r in day_rows if r[2] == "high")
        low_sk = sum(1 for r in day_rows if r[2] == "low")
        high_iv = sum(1 for r in day_rows if r[3] == "high")
        low_iv = sum(1 for r in day_rows if r[3] == "low")
        sks = [float(r[4]) for r in day_rows if r[4] is not None]
        ivs = [float(r[5]) * 100.0 for r in day_rows if r[5] is not None]
        terms = [float(r[6]) for r in day_rows if r[6] is not None]
        spy_px = next((round(float(r[7]), 2) for r in day_rows if r[1] == "SPY" and r[7] is not None), None)

        breadth_series.append(
            {
                "date": d_str,
                "valid_count": n,
                "high_skew_pct": round(high_sk / n * 100.0, 1),
                "low_skew_pct": round(low_sk / n * 100.0, 1),
                "high_iv_pct": round(high_iv / n * 100.0, 1),
                "low_iv_pct": round(low_iv / n * 100.0, 1),
                "backwardation_pct": round(sum(1 for t in terms if t > 0) / len(terms) * 100.0, 1) if terms else None,
                "median_skew_vol": round(statistics.median(sks), 2) if sks else None,
                "median_atm_iv_pct": round(statistics.median(ivs), 1) if ivs else None,
                "spy_price": spy_px,
            }
        )

    return {
        "as_of_date": latest_date,
        "lookback_days": lookback_days,
        "sectors": sectors_out,
        "breadth_series": breadth_series,
    }


def get_peer_comparison(
    db: Session,
    symbols: List[str],
    lookback_days: int = 180,
) -> Dict[str, Any]:
    """
    Aligned multi-ticker comparison across Put Skew, Skew Rank, ATM IV, IV Rank,
    Term Slope, VRP, Butterfly, and Spot Price.
    """
    clean_syms = []
    for s in symbols:
        su = s.strip().upper()
        if su and su not in clean_syms:
            clean_syms.append(su)
    clean_syms = clean_syms[:8]
    if not clean_syms:
        return {"symbols": [], "lookback_days": lookback_days, "series": [], "latest": []}

    latest_date = get_latest_valuation_date(db, exclude_mock=True)
    if not latest_date:
        return {"symbols": clean_syms, "lookback_days": lookback_days, "series": [], "latest": []}

    # Fetch extra 35 calendar days to warm up HV20/VRP
    visible_start: Optional[str] = None
    fetch_start: Optional[str] = None
    if lookback_days > 0:
        ld = datetime.date.fromisoformat(latest_date)
        visible_start = (ld - datetime.timedelta(days=lookback_days)).isoformat()
        fetch_start = (ld - datetime.timedelta(days=lookback_days + 40)).isoformat()

    q = db.query(
        OptionSkewRecordDB.symbol,
        OptionSkewRecordDB.valuation_date,
        OptionSkewRecordDB.underlying_price,
        OptionSkewRecordDB.raw_put_skew_vol_points,
        OptionSkewRecordDB.atm_iv,
        OptionSkewRecordDB.iv_rank,
        OptionSkewRecordDB.term_slope_30_90,
        OptionSkewRecordDB.put_25d_iv,
        OptionSkewRecordDB.call_25d_iv,
        OptionSkewRecordDB.raw_put_skew,
        OptionSkewRecordDB.iv_90d, OptionSkewRecordDB.term_expiration, OptionSkewRecordDB.term_dte,
    ).filter(
        OptionSkewRecordDB.symbol.in_(clean_syms),
        OptionSkewRecordDB.status == "valid",
        ~OptionSkewRecordDB.provider.startswith(MOCK_PROVIDER_PREFIX),
    )
    if fetch_start:
        q = q.filter(OptionSkewRecordDB.valuation_date >= fetch_start)

    by_sym: Dict[str, List[Tuple]] = defaultdict(list)
    book = score_book(db)
    for row in q.order_by(OptionSkewRecordDB.valuation_date.asc()).all():
        by_sym[row[0]].append((*row[:4], book.score(row[1], row[0]), *row[4:6],
                               row[6] if valid_term(row) else None, *row[7:10]))

    by_date: Dict[str, Dict[str, Any]] = {}
    latest_cards: List[Dict[str, Any]] = []

    for sym in clean_syms:
        s_rows = by_sym.get(sym, [])
        prices: List[float] = []
        last_item: Optional[Dict[str, Any]] = None
        for r in s_rows:
            d_str = r[1]
            px = float(r[2]) if r[2] is not None else None
            if px is not None and px > 0:
                prices.append(px)
            hv20 = calculate_realized_volatility(prices[-25:], window=20, min_returns=15)
            atm_iv = float(r[5]) if r[5] is not None else None
            vrp_vol, _ = calculate_vrp(atm_iv, hv20)
            bf = calculate_butterfly_25d(r[8], r[9], atm_iv)
            norm_sk = calculate_normalized_skew(r[10], atm_iv)

            item = {
                "symbol": sym,
                "date": d_str,
                "spot": round(px, 2) if px is not None else None,
                "raw_skew_vol": round(float(r[3]), 2) if r[3] is not None else None,
                "skew_score": round(float(r[4]), 1) if r[4] is not None else None,
                "atm_iv_pct": round(atm_iv * 100.0, 2) if atm_iv is not None else None,
                "iv_rank": round(float(r[6]), 1) if r[6] is not None else None,
                "term_slope_30_90": round(float(r[7]), 2) if r[7] is not None else None,
                "vrp_vol": vrp_vol,
                "butterfly_25d_vol": bf,
                "normalized_skew": norm_sk,
            }
            last_item = item
            if visible_start and d_str < visible_start:
                continue
            bucket = by_date.setdefault(d_str, {"date": d_str})
            bucket[f"{sym}__raw_skew_vol"] = item["raw_skew_vol"]
            bucket[f"{sym}__skew_score"] = item["skew_score"]
            bucket[f"{sym}__atm_iv_pct"] = item["atm_iv_pct"]
            bucket[f"{sym}__iv_rank"] = item["iv_rank"]
            bucket[f"{sym}__term_slope_30_90"] = item["term_slope_30_90"]
            bucket[f"{sym}__vrp_vol"] = item["vrp_vol"]
            bucket[f"{sym}__spot"] = item["spot"]

        if last_item:
            latest_cards.append(last_item)

    series = [by_date[d] for d in sorted(by_date.keys())]
    return {
        "skew_score_method": book.policy.method,
        "symbols": clean_syms,
        "lookback_days": lookback_days,
        "latest": latest_cards,
        "series": series,
    }


def _backtest_inputs(db, symbol, lookback_days, liquidity_filter, as_of_date=None):
    """Keep the price timeline independent of option quality and the scope of ranking."""
    row = OptionSkewRecordDB
    query = db.query(
        row.symbol, row.valuation_date, row.underlying_price, row.status, row.iv_rank,
        row.atm_iv, row.raw_put_skew_vol_points, row.term_slope_30_90, row.iv_90d, row.term_dte, row.term_expiration,
    ).filter(~row.provider.startswith(MOCK_PROVIDER_PREFIX))
    if symbol and symbol.upper() != "ALL":
        query = query.filter(row.symbol == symbol.upper())
    else:
        query = query.filter(row.symbol.in_(list(settings.tickers)))
    if as_of_date:
        query = query.filter(row.valuation_date <= as_of_date)
    latest = query.order_by(row.valuation_date.desc()).first()
    start = None
    if latest and lookback_days > 0:
        start = datetime.date.fromisoformat(latest.valuation_date) - datetime.timedelta(days=lookback_days)
        query = query.filter(row.valuation_date >= (start - datetime.timedelta(days=40)).isoformat())

    book = score_book(db)
    obs_by_sym = defaultdict(list)
    prices = defaultdict(list)
    previous = {}
    for r in query.order_by(row.valuation_date, row.symbol):
        day = datetime.date.fromisoformat(r.valuation_date)
        if not is_us_equity_trading_day(day):
            continue
        sym, px = r.symbol, r.underlying_price
        history = prices[sym]
        if previous.get(sym) != previous_us_trading_day(day) or not px or px <= 0:
            history.clear()
        previous[sym] = day
        if px and px > 0:
            history.append(px)
        if start and day < start:
            continue
        valid = r.status == "valid"
        iv = r.atm_iv if valid else None
        hv = calculate_realized_volatility(history[-21:], window=20, min_returns=15)
        vrp, _ = calculate_vrp(iv, hv)
        obs_by_sym[sym].append(BacktestObs(
            symbol=sym, valuation_date=r.valuation_date, underlying_price=px,
            skew_score=book.score(r.valuation_date, sym) if valid else None,
            iv_rank=r.iv_rank if valid else None, atm_iv=iv,
            raw_put_skew_vol_points=r.raw_put_skew_vol_points if valid else None,
            vrp_vol_points=vrp, term_slope_30_90=r.term_slope_30_90 if valid and valid_term(r) else None,
            signal_valid=valid,
        ))
    regimes = None
    if liquidity_filter and liquidity_filter != "all":
        raw_liq = get_liquidity_series_map(db, start_date=None)
        liq_hist = compute_daily_liquidity_stress_history(raw_liq, thresholds_override=settings.liquidity_thresholds)
        regimes = {x["date"]: x["regime"] for x in liq_hist}
    return obs_by_sym, regimes, book.policy


def get_regime_backtest(
    db: Session,
    symbol: Optional[str] = None,
    horizons: Sequence[int] = (5, 10, 20),
    lookback_days: int = 0,
    cooldown_days: int = 0,
    transitions_only: bool = False,
    liquidity_filter: str = "all",
    as_of_date: Optional[str] = None,
) -> Dict[str, Any]:
    obs_by_sym, liq_regime_by_date, policy = _backtest_inputs(
        db, symbol, lookback_days, liquidity_filter, as_of_date
    )
    dates_seen = {o.valuation_date for series in obs_by_sym.values() for o in series}
    regimes = run_regime_forward_backtest(
        obs_by_sym,
        horizons=horizons,
        skew_low_max=policy.low,
        skew_high_min=policy.high,
        iv_low_max=policy.iv_low,
        iv_high_min=policy.iv_high,
        cooldown_days=cooldown_days,
        transitions_only=transitions_only,
        liquidity_regime_by_date=liq_regime_by_date,
        liquidity_filter=liquidity_filter,
    )

    sorted_dates = sorted(dates_seen)
    return {
        "entry_lag_sessions": 1,
        "skew_score_method": policy.method,
        "scope": symbol.upper() if (symbol and symbol.upper() != "ALL") else "ALL",
        "horizons": [int(h) for h in horizons],
        "date_start": sorted_dates[0] if sorted_dates else None,
        "date_end": sorted_dates[-1] if sorted_dates else None,
        "trading_days": len(sorted_dates),
        "symbols_evaluated": len(obs_by_sym),
        "cooldown_days": int(cooldown_days),
        "transitions_only": bool(transitions_only),
        "liquidity_filter": liquidity_filter,
        "thresholds": {
            "skew_low_max": policy.low,
            "skew_high_min": policy.high,
            "iv_low_max": policy.iv_low,
            "iv_high_min": policy.iv_high,
        },
        "regimes": list(regimes.values()),
    }


def get_custom_signal_backtest(
    db: Session,
    symbol: Optional[str] = None,
    horizon: int = 10,
    direction: str = "long",
    min_skew_score: Optional[float] = None,
    max_skew_score: Optional[float] = None,
    min_iv_rank: Optional[float] = None,
    max_iv_rank: Optional[float] = None,
    min_vrp: Optional[float] = None,
    max_vrp: Optional[float] = None,
    min_term_slope: Optional[float] = None,
    max_term_slope: Optional[float] = None,
    cooldown_days: int = 5,
    liquidity_filter: str = "all",
    lookback_days: int = 0,
    as_of_date: Optional[str] = None,
) -> Dict[str, Any]:
    obs_by_sym, liq_regime_by_date, policy = _backtest_inputs(
        db, symbol, lookback_days, liquidity_filter, as_of_date
    )
    res = run_custom_signal_backtest(
        obs_by_sym,
        horizon=horizon,
        direction=direction,
        min_skew_score=min_skew_score,
        max_skew_score=max_skew_score,
        min_iv_rank=min_iv_rank,
        max_iv_rank=max_iv_rank,
        min_vrp=min_vrp,
        max_vrp=max_vrp,
        min_term_slope=min_term_slope,
        max_term_slope=max_term_slope,
        cooldown_days=cooldown_days,
        liquidity_regime_by_date=liq_regime_by_date,
        liquidity_filter=liquidity_filter,
    )
    return {
        "entry_lag_sessions": 1,
        "skew_score_method": policy.method,
        "scope": symbol.upper() if (symbol and symbol.upper() != "ALL") else "ALL",
        "horizon": horizon,
        "term_filter_active": min_term_slope is not None or max_term_slope is not None,
        "valid_observations": sum(o.signal_valid for series in obs_by_sym.values() for o in series),
        "term_observations": sum(o.term_slope_30_90 is not None for series in obs_by_sym.values() for o in series),
        "direction": direction,
        "cooldown_days": cooldown_days,
        "liquidity_filter": liquidity_filter,
        **res,
    }


def _lead_lag_correlation(
    dates: List[str],
    x_map: Dict[str, float],
    y_map: Dict[str, float],
    lags: Sequence[int] = (-10, -5, -3, -1, 0, 1, 3, 5, 10),
) -> List[Dict[str, Any]]:
    """
    Computes lead-lag Pearson correlation between X(t) and Y(t + lag).
    Positive lag (e.g. +5) means X leads Y by 5 trading days.
    """
    out: List[Dict[str, Any]] = []
    n = len(dates)
    for lag in lags:
        xs: List[float] = []
        ys: List[float] = []
        for idx, d in enumerate(dates):
            j = idx + lag
            if 0 <= j < n:
                xv = x_map.get(d)
                yv = y_map.get(dates[j])
                if xv is not None and yv is not None:
                    xs.append(xv)
                    ys.append(yv)
        corr = _pearson_corr(xs, ys)
        out.append({"lag_days": int(lag), "corr": corr, "samples": len(xs)})
    return out


def get_tri_pillar_overview(
    db: Session,
    lookback_days: int = 365,
) -> Dict[str, Any]:
    """
    Three-Pillar Cross-Asset Synthesis aligning:
      - Pillar 1 (Options): Fear Breadth (High Skew %), High IV %, SPY ATM IV & VRP
      - Pillar 2 (Credit):  Big Tech 5Y CDS Median, CDX.NA.IG, CDX.NA.HY
      - Pillar 3 (Macro Liquidity): Composite Liquidity Stress (0-100), Fed Net Liquidity ($T), SOFR-IORB, MOVE
    Plus Lead-Lag Cross-Correlations and a unified 3-Pillar Macro Regime Clock.
    """
    breadth = get_market_breadth_and_sectors(db, lookback_days=lookback_days)
    raw_liq = get_liquidity_series_map(db, start_date=None)
    liq_hist = compute_daily_liquidity_stress_history(raw_liq, thresholds_override=settings.liquidity_thresholds)
    liq_dash = liquidity_service.get_dashboard(db, lookback_days=lookback_days)

    latest_opt = breadth.get("as_of_date")
    latest_cds = get_latest_cds_date(db)
    latest_liq = liq_dash.as_of_date
    ref_end = max([d for d in (latest_opt, latest_cds, latest_liq) if d], default=None)
    start_str: Optional[str] = None
    if ref_end and lookback_days > 0:
        start_str = (datetime.date.fromisoformat(ref_end) - datetime.timedelta(days=lookback_days)).isoformat()

    # SPY ATM IV & VRP daily series
    spy_rows = (
        db.query(OptionSkewRecordDB.valuation_date, OptionSkewRecordDB.atm_iv, OptionSkewRecordDB.underlying_price)
        .filter(
            OptionSkewRecordDB.symbol == "SPY",
            OptionSkewRecordDB.status == "valid",
            ~OptionSkewRecordDB.provider.startswith(MOCK_PROVIDER_PREFIX),
        )
        .order_by(OptionSkewRecordDB.valuation_date.asc())
        .all()
    )
    spy_by_date: Dict[str, Dict[str, Optional[float]]] = {}
    spy_prices: List[float] = []
    for d_str, atm_iv, px in spy_rows:
        if px is not None and px > 0:
            spy_prices.append(float(px))
        hv20 = calculate_realized_volatility(spy_prices[-25:], window=20, min_returns=15)
        vrp, _ = calculate_vrp(float(atm_iv) if atm_iv else None, hv20)
        spy_by_date[d_str] = {
            "spy_atm_iv_pct": round(float(atm_iv) * 100.0, 2) if atm_iv is not None else None,
            "spy_vrp_vol": vrp,
        }

    # CDS daily Big Tech median + CDX IG / HY
    cds_obs = get_cds_observations(db, start_date=start_str, include_sample_trades=False)
    bt_by_date: Dict[str, List[float]] = defaultdict(list)
    cdx_ig_by_date: Dict[str, float] = {}
    cdx_hy_by_date: Dict[str, float] = {}
    for co in cds_obs:
        if co.status != "valid" or co.par_spread_bps is None:
            continue
        if co.category == "big_tech":
            bt_by_date[co.trade_date].append(float(co.par_spread_bps))
        elif co.symbol == "CDX_IG":
            cdx_ig_by_date[co.trade_date] = float(co.par_spread_bps)
        elif co.symbol == "CDX_HY":
            cdx_hy_by_date[co.trade_date] = float(co.par_spread_bps)
    bt_med_by_date = {d: round(statistics.median(vs), 2) for d, vs in bt_by_date.items() if vs}

    breadth_by_date = {b["date"]: b for b in breadth.get("breadth_series", [])}
    liq_by_date = {x["date"]: x for x in liq_hist if (not start_str or x["date"] >= start_str)}

    all_dates = sorted(
        (set(breadth_by_date.keys()) | set(liq_by_date.keys()) | set(bt_med_by_date.keys()) | set(cdx_ig_by_date.keys()))
    )
    if start_str:
        all_dates = [d for d in all_dates if d >= start_str]

    series: List[Dict[str, Any]] = []
    liq_stress_map: Dict[str, float] = {}
    move_map: Dict[str, float] = {}
    fear_map: Dict[str, float] = {}
    spy_iv_map: Dict[str, float] = {}
    cds_map: Dict[str, float] = {}

    last_cds: Optional[float] = None
    last_ig: Optional[float] = None
    last_hy: Optional[float] = None
    last_liq: Optional[Dict[str, Any]] = None

    for d in all_dates:
        b = breadth_by_date.get(d)
        l = liq_by_date.get(d)
        sp = spy_by_date.get(d)
        if l:
            last_liq = l
        if d in bt_med_by_date:
            last_cds = bt_med_by_date[d]
        if d in cdx_ig_by_date:
            last_ig = cdx_ig_by_date[d]
        if d in cdx_hy_by_date:
            last_hy = cdx_hy_by_date[d]

        ls_val = l["composite_stress"] if l else (last_liq["composite_stress"] if last_liq else None)
        mv_val = l["move_index"] if l else (last_liq["move_index"] if last_liq else None)
        fb_val = b["high_skew_pct"] if b else None
        siv_val = sp["spy_atm_iv_pct"] if sp else None

        if ls_val is not None:
            liq_stress_map[d] = float(ls_val)
        if mv_val is not None:
            move_map[d] = float(mv_val)
        if fb_val is not None:
            fear_map[d] = float(fb_val)
        if siv_val is not None:
            spy_iv_map[d] = float(siv_val)
        if last_cds is not None:
            cds_map[d] = float(last_cds)

        series.append(
            {
                "date": d,
                "liquidity_stress": l["composite_stress"] if l else None,
                "fed_net_liquidity_t": l["fed_net_liquidity_t"] if l else None,
                "sofr_iorb_bps": l["sofr_iorb_bps"] if l else None,
                "move_index": l["move_index"] if l else None,
                "hy_oas_bps": l["hy_oas_bps"] if l else None,
                "high_skew_pct": fb_val,
                "high_iv_pct": b["high_iv_pct"] if b else None,
                "median_skew_vol": b["median_skew_vol"] if b else None,
                "spy_price": b["spy_price"] if b else None,
                "spy_atm_iv_pct": siv_val,
                "spy_vrp_vol": sp["spy_vrp_vol"] if sp else None,
                "big_tech_cds_bps": bt_med_by_date.get(d),
                "cdx_ig_bps": cdx_ig_by_date.get(d),
                "cdx_hy_bps": cdx_hy_by_date.get(d),
            }
        )

    # Current snapshot & 3-Pillar Macro Regime Clock
    cur_liq = liq_dash.diagnosis.composite_stress_score
    cur_breadth = breadth["breadth_series"][-1]["high_skew_pct"] if breadth.get("breadth_series") else None
    cur_high_iv = breadth["breadth_series"][-1]["high_iv_pct"] if breadth.get("breadth_series") else None
    cur_cds_bt = bt_med_by_date[max(bt_med_by_date.keys())] if bt_med_by_date else None
    cur_cdx_ig = cdx_ig_by_date[max(cdx_ig_by_date.keys())] if cdx_ig_by_date else None

    liq_tight = cur_liq is not None and cur_liq >= 50.0
    opt_stressed = (cur_breadth is not None and cur_breadth >= 30.0) or (cur_high_iv is not None and cur_high_iv >= 35.0)
    cds_stressed = (cur_cds_bt is not None and cur_cds_bt >= 100.0) or (cur_cdx_ig is not None and cur_cdx_ig >= 70.0)
    stress_pillars = sum(1 for x in (liq_tight, opt_stressed, cds_stressed) if x)

    if cur_liq is None and cur_breadth is None and cur_cds_bt is None:
        clock = {
            "regime": "unavailable",
            "label_zh": "三支柱数据待同步",
            "label_en": "Awaiting Multi-Pillar Data",
            "summary_zh": "请同步期权、CDS 与宏观流动性数据以激活三支柱跨资产状态机。",
            "summary_en": "Sync Options, CDS, and Macro Liquidity feeds to activate the 3-pillar regime clock.",
        }
    elif stress_pillars == 0:
        clock = {
            "regime": "risk_on_abundant",
            "label_zh": "三支柱共振宽松 · 风险偏好友好",
            "label_en": "Broad Risk-On · Abundant Liquidity",
            "summary_zh": "宏观流动性充裕、期权恐慌广度温和、科技信用利差平稳，跨资产风险共振低。",
            "summary_en": "Macro liquidity is supportive, equity tail-hedging breadth is contained, and credit spreads are calm.",
        }
    elif stress_pillars == 3:
        clock = {
            "regime": "systemic_stress",
            "label_zh": "三支柱同步承压 · 系统性防御",
            "label_en": "Synchronized Tri-Pillar Stress",
            "summary_zh": "货币管道收紧、权益尾部恐慌扩散与信用利差走阔三重共振，建议优先控制总敞口与尾部风险。",
            "summary_en": "Macro funding strain, wide options fear breadth, and wider credit spreads are reinforcing simultaneously.",
        }
    elif liq_tight and not opt_stressed:
        clock = {
            "regime": "liquidity_leading_warning",
            "label_zh": "流动性先行预警 · 权益尚处自满",
            "label_en": "Liquidity Leading Warning · Complacent Equities",
            "summary_zh": "宏观流动性压力已抬升，但期权市场恐慌广度仍偏低，警惕低波环境下突然补跌与尾部对冲窗口。",
            "summary_en": "Macro liquidity stress is rising while equity options remain calm — classic early tail-hedging window.",
        }
    else:
        clock = {
            "regime": "divergent_transition",
            "label_zh": "跨资产结构分化 · 过渡警戒",
            "label_en": "Cross-Asset Divergence · Transition",
            "summary_zh": "三支柱出现局部承压与分化，建议结合股债背离 Z-Score 与领涨板块离散度甄别结构性机会。",
            "summary_en": "Localized pressure across pillars warrants tracking Equity-Credit divergence and sector dispersion.",
        }

    return {
        "as_of_dates": {"options": latest_opt, "cds": latest_cds, "liquidity": latest_liq},
        "lookback_days": lookback_days,
        "regime_clock": clock,
        "snapshot": {
            "liquidity_stress": cur_liq,
            "liquidity_regime": liq_dash.diagnosis.regime,
            "high_skew_pct": cur_breadth,
            "high_iv_pct": cur_high_iv,
            "big_tech_cds_median_bps": cur_cds_bt,
            "cdx_ig_bps": cur_cdx_ig,
        },
        "lead_lag": {
            "liquidity_to_fear_breadth": _lead_lag_correlation(all_dates, liq_stress_map, fear_map),
            "liquidity_to_big_tech_cds": _lead_lag_correlation(all_dates, liq_stress_map, cds_map),
            "move_to_spy_iv": _lead_lag_correlation(all_dates, move_map, spy_iv_map),
        },
        "series": series,
    }


def get_dispersion_and_correlation(
    db: Session,
    lookback_days: int = 180,
) -> Dict[str, Any]:
    """
    Zero-extra-API Implied Correlation Proxy, Volatility Dispersion, and Relative Skew Analytics
    across SPY / QQQ / SMH / SOXX vs their constituent equity baskets from persisted SQLite EOD data.
    """
    latest_date = get_latest_valuation_date(db, exclude_mock=True)
    if not latest_date:
        return {"as_of_date": None, "baskets": [], "series": [], "relative_rankings": []}

    start_str: Optional[str] = None
    if lookback_days > 0:
        start_str = (datetime.date.fromisoformat(latest_date) - datetime.timedelta(days=lookback_days)).isoformat()

    q = db.query(
        OptionSkewRecordDB.valuation_date,
        OptionSkewRecordDB.symbol,
        OptionSkewRecordDB.atm_iv,
        OptionSkewRecordDB.raw_put_skew_vol_points,
        OptionSkewRecordDB.iv_rank,
    ).filter(
        OptionSkewRecordDB.status == "valid",
        OptionSkewRecordDB.symbol.in_(list(settings.tickers)),
        ~OptionSkewRecordDB.provider.startswith(MOCK_PROVIDER_PREFIX),
    )
    if start_str:
        q = q.filter(OptionSkewRecordDB.valuation_date >= start_str)

    by_date_sym: Dict[str, Dict[str, Dict[str, Optional[float]]]] = defaultdict(dict)
    book = score_book(db)
    for d_str, sym, atm_iv, raw_sk, ivr in q.order_by(OptionSkewRecordDB.valuation_date.asc()).all():
        by_date_sym[d_str][sym] = {
            "atm_iv": float(atm_iv) if atm_iv is not None else None,
            "raw_skew": float(raw_sk) if raw_sk is not None else None,
            "iv_rank": float(ivr) if ivr is not None else None,
            "skew_score": book.score(d_str, sym),
        }

    etf_set = {s for s, m in settings.ticker_metadata.items() if m.get("sector") == "broad_etf"}
    mag7_syms = [s for s, m in settings.ticker_metadata.items() if m.get("sector") == "mag7"]
    semi_syms = [s for s, m in settings.ticker_metadata.items() if m.get("sector") == "ai_semis"]
    all_single_stocks = [s for s in settings.tickers if s not in etf_set]

    basket_defs = [
        ("spy_universe", "SPY vs Single Stocks", "SPY 对比全池个股", "SPY", all_single_stocks),
        ("qqq_mag7", "QQQ vs Mag 7", "QQQ 对比七巨头 (Mag 7)", "QQQ", mag7_syms),
        ("smh_semis", "SMH vs AI & Semis", "SMH 对比 AI 半导体", "SMH", semi_syms),
        ("soxx_semis", "SOXX vs AI & Semis", "SOXX 对比 AI 半导体", "SOXX", semi_syms),
    ]

    sorted_dates = sorted(by_date_sym.keys())
    series: List[Dict[str, Any]] = []
    latest_baskets: List[Dict[str, Any]] = []

    for d_str in sorted_dates:
        day_map = by_date_sym[d_str]
        pt: Dict[str, Any] = {"date": d_str}
        for bid, _, _, idx_sym, members in basket_defs:
            idx_row = day_map.get(idx_sym)
            idx_iv = idx_row["atm_iv"] if idx_row else None
            idx_sk = idx_row["raw_skew"] if idx_row else None
            c_ivs = [day_map[s]["atm_iv"] for s in members if s in day_map and day_map[s]["atm_iv"] is not None]
            c_sks = [day_map[s]["raw_skew"] for s in members if s in day_map and day_map[s]["raw_skew"] is not None]
            res = calculate_implied_correlation_and_dispersion(idx_iv, c_ivs, idx_sk, c_sks)
            pt[f"{bid}__corr_pct"] = res["implied_correlation_pct"]
            pt[f"{bid}__disp_vol"] = res["dispersion_vol_points"]
        series.append(pt)

    latest_map = by_date_sym.get(latest_date, {})
    for bid, title_en, title_zh, idx_sym, members in basket_defs:
        idx_row = latest_map.get(idx_sym)
        idx_iv = idx_row["atm_iv"] if idx_row else None
        idx_sk = idx_row["raw_skew"] if idx_row else None
        c_ivs = [latest_map[s]["atm_iv"] for s in members if s in latest_map and latest_map[s]["atm_iv"] is not None]
        c_sks = [latest_map[s]["raw_skew"] for s in members if s in latest_map and latest_map[s]["raw_skew"] is not None]
        res = calculate_implied_correlation_and_dispersion(idx_iv, c_ivs, idx_sk, c_sks)

        # Historical 1Y / lookback percentile of current implied correlation & dispersion
        hist_corrs = [x[f"{bid}__corr_pct"] for x in series if x.get(f"{bid}__corr_pct") is not None]
        corr_pct_rank: Optional[float] = None
        if res["implied_correlation_pct"] is not None and len(hist_corrs) >= 5:
            less = sum(1 for v in hist_corrs if v < res["implied_correlation_pct"])
            corr_pct_rank = round(less / max(1, len(hist_corrs) - 1) * 100.0, 1)

        latest_baskets.append(
            {
                "id": bid,
                "title_en": title_en,
                "title_zh": title_zh,
                "index_symbol": idx_sym,
                **res,
                "corr_percentile": corr_pct_rank,
            }
        )

    # Cross-sectional Relative Skew & Vol Ratio vs SPY
    spy_latest = latest_map.get("SPY") or {}
    spy_iv = spy_latest.get("atm_iv")
    spy_sk = spy_latest.get("raw_skew")
    relative_rankings: List[Dict[str, Any]] = []
    for sym, row in latest_map.items():
        if sym == "SPY":
            continue
        s_iv = row.get("atm_iv")
        s_sk = row.get("raw_skew")
        relative_rankings.append(
            {
                "symbol": sym,
                "sector": settings.ticker_metadata.get(sym, {}).get("sector", "other"),
                "atm_iv_pct": round(s_iv * 100.0, 1) if s_iv is not None else None,
                "vol_ratio_vs_spy": round(s_iv / spy_iv, 2) if (s_iv and spy_iv and spy_iv > 0) else None,
                "raw_skew_vol": round(s_sk, 2) if s_sk is not None else None,
                "relative_skew_vs_spy": round(s_sk - spy_sk, 2) if (s_sk is not None and spy_sk is not None) else None,
                "iv_rank": round(row["iv_rank"], 1) if row.get("iv_rank") is not None else None,
                "skew_score": round(row["skew_score"], 1) if row.get("skew_score") is not None else None,
            }
        )
    relative_rankings.sort(
        key=lambda x: -(x["relative_skew_vs_spy"] if x["relative_skew_vs_spy"] is not None else -999.0)
    )

    return {
        "as_of_date": latest_date,
        "lookback_days": lookback_days,
        "spy_atm_iv_pct": round(spy_iv * 100.0, 2) if spy_iv else None,
        "spy_raw_skew_vol": round(spy_sk, 2) if spy_sk is not None else None,
        "baskets": latest_baskets,
        "series": series,
        "relative_rankings": relative_rankings,
    }


def get_data_health_report(db: Session) -> Dict[str, Any]:
    """
    Comprehensive Data Quality, 52W Empirical Coverage & DB Hygiene diagnostics.
    """
    from .option_health import get_option_health
    options, ticker_health = get_option_health(db)

    # CDS health overview
    cds_rows = (
        db.query(
            CdsSpreadRecordDB.symbol,
            CdsSpreadRecordDB.trade_date,
            CdsSpreadRecordDB.status,
            CdsSpreadRecordDB.spread_1y_bps,
            CdsSpreadRecordDB.spread_10y_bps,
        ).all()
    )
    cds_latest = get_latest_cds_date(db)
    cds_dates = sorted({r[1] for r in cds_rows})
    cds_curve_days = sum(1 for r in cds_rows if r[3] is not None or r[4] is not None)

    # Macro Liquidity health overview
    liq_dash = liquidity_service.get_dashboard(db, lookback_days=365)
    liq_inds = liq_dash.indicators
    liq_avail = [c for c in liq_inds if c.latest_value is not None]
    liq_stale = [c for c in liq_avail if c.is_stale]
    liq_missing = [c for c in liq_inds if c.latest_value is None]

    # DB disk size
    db_size_mb: Optional[float] = None
    if settings.DATABASE_URL.startswith("sqlite:///") and settings.DATABASE_URL != "sqlite:///:memory:":
        db_p = Path(settings.DATABASE_URL.replace("sqlite:///", ""))
        if db_p.is_file():
            db_size_mb = round(os.path.getsize(db_p) / (1024 * 1024), 2)

    return {
        "options": options,
        "cds": {
            "entities_configured": len(settings.cds_entities),
            "total_rows": len(cds_rows),
            "trading_days": len(cds_dates),
            "earliest_date": cds_dates[0] if cds_dates else None,
            "latest_date": cds_latest,
            "multi_tenor_curve_rows": cds_curve_days,
        },
        "liquidity": {
            "total_indicators": len(liq_inds),
            "available_indicators": len(liq_avail),
            "core_available": liq_dash.diagnosis.core_available_count,
            "core_total": liq_dash.diagnosis.core_total_count,
            "stale_count": len(liq_stale),
            "missing_count": len(liq_missing),
            "as_of_date": liq_dash.as_of_date,
            "last_synced_at": liq_dash.last_synced_at,
            "composite_stress_score": liq_dash.diagnosis.composite_stress_score,
            "regime": liq_dash.diagnosis.regime,
            "stale_ids": [c.id for c in liq_stale],
            "missing_ids": [c.id for c in liq_missing],
        },
        "storage": {
            "database_size_mb": db_size_mb,
            "auto_sync": scheduler_service.get_status(),
        },
        "tickers": ticker_health,
    }
