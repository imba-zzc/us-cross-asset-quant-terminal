from __future__ import annotations
import bisect
import datetime
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple
import numpy as np

from ..models.valuation import (
    CompanyFundamentals,
    ConstituentSnapshot,
    FcfBreakdownRow,
    FundamentalObservation,
    IndexConstituentHolding,
    IndexValuationCharts,
    IndexValuationPoint,
    IndexValuationSummaryCard,
    MetricSummaryStats,
    MultiIndexChartRow,
    ShareObservation,
    SpreadChartRow,
    StockPriceHistory,
    ValuationDashboardResponse,
    ValuationMetadata,
)


INDEX_SPECS: Dict[str, Dict[str, str]] = {
    "NDX": {
        "name_zh": "纳斯达克 100",
        "name_en": "Nasdaq 100",
        "benchmark_ticker": "^NDX",
        "etf_proxy": "XQQ / QQQ",
        "weighting_method": "market_cap",
        "weighting_label_zh": "市值加权聚合 (Harmonic)",
        "weighting_label_en": "Cap-Weighted Aggregate",
    },
    "SPX": {
        "name_zh": "标普 500",
        "name_en": "S&P 500",
        "benchmark_ticker": "^GSPC",
        "etf_proxy": "SPY",
        "weighting_method": "market_cap",
        "weighting_label_zh": "市值加权聚合 (Harmonic)",
        "weighting_label_en": "Cap-Weighted Aggregate",
    },
    "DJI": {
        "name_zh": "道琼斯 30",
        "name_en": "Dow Jones 30",
        "benchmark_ticker": "^DJI",
        "etf_proxy": "DIA",
        "weighting_method": "price_weighted",
        "weighting_label_zh": "价格加权 (DJIA 官方口径)",
        "weighting_label_en": "Price-Weighted (DJIA Official)",
    },
}

INDEX_ORDER: Tuple[str, ...] = ("NDX", "SPX", "DJI")

# Standard clean single-class US megacaps used to infer ETF float total market cap for ADR/multi-class calibration
CALIBRATION_ANCHOR_TICKERS = {
    "AAPL", "MSFT", "NVDA", "AMZN", "AVGO", "JPM", "LLY", "XOM", "UNH", "HD",
    "PG", "JNJ", "COST", "ABBV", "CVX", "KO", "PEP", "MRK", "CRM", "ORCL",
}

STANDARD_ADR_RATIOS = (0.1, 0.2, 0.25, 0.5, 2.0, 3.0, 4.0, 5.0, 8.0, 10.0)


def _date_diff_days(d_later: str, d_earlier: str) -> int:
    try:
        return (datetime.date.fromisoformat(d_later) - datetime.date.fromisoformat(d_earlier)).days
    except ValueError:
        return 999999


def unadjust_split_price(
    obs_date: str,
    split_adj_close: float,
    splits: Sequence[Tuple[str, float]],
) -> float:
    """
    Converts a Yahoo split-adjusted close back into the actual nominal trading price on `obs_date`
    by reversing all subsequent stock splits (sp_date > obs_date).
    """
    factor = 1.0
    for sp_date, ratio in splits:
        if sp_date > obs_date:
            factor *= ratio
    return split_adj_close * factor


def align_as_filed_shares(
    share_obs: ShareObservation,
    target_date: str,
    splits: Sequence[Tuple[str, float]],
) -> float:
    """
    Aligns an as-filed SEC share count (whose split basis corresponds to `ref_date`)
    to `target_date` across any stock splits occurring between `ref_date` and `target_date`.
    """
    ref_date = share_obs.filed_date or share_obs.end_date
    shares = share_obs.shares
    for sp_date, ratio in splits:
        if ref_date < sp_date <= target_date:
            shares *= ratio
        elif target_date < sp_date <= ref_date:
            shares /= ratio
    return shares


def clean_share_series(
    shares: Sequence[ShareObservation],
    splits: Sequence[Tuple[str, float]],
    reference_date: str,
    max_deviation_factor: float = 12.0,
) -> List[ShareObservation]:
    """
    Filters out well-known SEC EDGAR XBRL `scale="3"` / `scale="6"` (1,000x / 1,000,000x)
    share-count filing typos by comparing each observation's split-adjusted share count
    against the issuer's own historical median split-adjusted share count.
    """
    valid = [s for s in shares if s.shares is not None and s.shares > 0 and math.isfinite(s.shares)]
    if len(valid) < 4:
        return valid

    adj_vals = [align_as_filed_shares(s, reference_date, splits) for s in valid]
    med = float(np.median(adj_vals))
    if med <= 0 or not math.isfinite(med):
        return valid

    lo = med / max_deviation_factor
    hi = med * max_deviation_factor
    cleaned = [s for s, adj in zip(valid, adj_vals) if lo <= adj <= hi]
    return cleaned if cleaned else valid


class _IndexedSeries:
    """Fast bisect-backed lookup for date-ascending series."""

    def __init__(self, dates: List[str], items: List[Any]) -> None:
        self.dates = dates
        self.items = items

    def latest_on_or_before(self, target_date: str, max_age_days: int) -> Optional[Any]:
        if not self.dates:
            return None
        idx = bisect.bisect_right(self.dates, target_date) - 1
        if idx < 0:
            return None
        if _date_diff_days(target_date, self.dates[idx]) > max_age_days:
            return None
        return self.items[idx]


def _build_fx_lookup(fx_rates: Dict[str, StockPriceHistory]) -> Dict[str, _IndexedSeries]:
    out: Dict[str, _IndexedSeries] = {}
    for ccy, hist in fx_rates.items():
        if hist.prices:
            out[ccy.upper()] = _IndexedSeries(
                [p.date for p in hist.prices],
                [p.close for p in hist.prices],
            )
    return out


def _convert_to_usd(
    obs: FundamentalObservation,
    fx_lookup: Dict[str, _IndexedSeries],
) -> Optional[float]:
    ccy = (obs.currency or "USD").upper()
    if ccy == "USD":
        return obs.value
    fx_series = fx_lookup.get(ccy)
    if fx_series is None:
        return None
    rate = fx_series.latest_on_or_before(obs.end_date, max_age_days=45)
    if rate is None or rate <= 0:
        return None
    return obs.value * float(rate)


def _calibrate_constituent_shares(
    holdings_by_index: Dict[str, List[IndexConstituentHolding]],
    fundamentals_by_cik: Dict[str, CompanyFundamentals],
    prices_by_ticker: Dict[str, StockPriceHistory],
    latest_date: str,
) -> Dict[str, Tuple[str, float, Optional[float]]]:
    """
    Calibrates ADR share multipliers (e.g., PDD 4:1 ADS, AZN 1:2 ADS) and provides
    ETF-weight-anchored split-adjusted shares for rare multi-class issuers whose XBRL
    companyfacts omit top-level share counts (e.g., Visa V, Berkshire Hathaway BRK-B).

    Returns per-CIK tuple:
        (calibration_label, sec_share_multiplier, anchored_split_adj_shares_if_no_sec)
    """
    # Estimate total market cap implied by SPY (primary) and XQQ (fallback for NDX-only issuers)
    etf_weight_by_cik: Dict[str, Tuple[str, float, str]] = {}
    for idx_id in ("SPX", "NDX"):
        for h in holdings_by_index.get(idx_id, []):
            if h.cik not in etf_weight_by_cik and h.etf_weight_pct > 0:
                etf_weight_by_cik[h.cik] = (idx_id, h.etf_weight_pct, h.ticker)

    # Compute raw SEC market cap on latest_date for every CIK
    raw_latest_mcap: Dict[str, float] = {}
    latest_split_adj_price: Dict[str, float] = {}
    for idx_id in ("SPX", "NDX", "DJI"):
        for h in holdings_by_index.get(idx_id, []):
            if h.cik in raw_latest_mcap:
                continue
            ph = prices_by_ticker.get(h.ticker)
            if not ph or not ph.prices:
                continue
            p_idx = _IndexedSeries([p.date for p in ph.prices], ph.prices)
            p_pt = p_idx.latest_on_or_before(latest_date, max_age_days=25)
            if p_pt is None:
                continue
            latest_split_adj_price[h.cik] = p_pt.close
            comp = fundamentals_by_cik.get(h.cik)
            if comp and comp.shares:
                cleaned_shares = clean_share_series(comp.shares, ph.splits, latest_date)
                sh_idx = _IndexedSeries([s.end_date for s in cleaned_shares], cleaned_shares)
                sh_pt = sh_idx.latest_on_or_before(latest_date, max_age_days=520)
                if sh_pt is not None:
                    p_act = unadjust_split_price(p_pt.date, p_pt.close, ph.splits)
                    sh_aligned = align_as_filed_shares(sh_pt, p_pt.date, ph.splits)
                    if p_act > 0 and sh_aligned > 0:
                        raw_latest_mcap[h.cik] = p_act * sh_aligned

    # Infer each ETF's total market cap from median of clean single-class US megacap anchors
    implied_index_mcap: Dict[str, float] = {}
    for idx_id in ("SPX", "NDX"):
        estimates: List[float] = []
        for h in holdings_by_index.get(idx_id, []):
            if h.ticker in CALIBRATION_ANCHOR_TICKERS and h.cik in raw_latest_mcap and h.etf_weight_pct > 0.2:
                estimates.append(raw_latest_mcap[h.cik] / (h.etf_weight_pct / 100.0))
        if estimates:
            implied_index_mcap[idx_id] = float(np.median(estimates))

    calibration: Dict[str, Tuple[str, float, Optional[float]]] = {}
    all_ciks = {h.cik for hs in holdings_by_index.values() for h in hs}
    for cik in all_ciks:
        raw_mc = raw_latest_mcap.get(cik)
        etf_info = etf_weight_by_cik.get(cik)
        implied_mc: Optional[float] = None
        if etf_info is not None:
            src_idx, wt_pct, _ticker = etf_info
            if src_idx in implied_index_mcap and wt_pct > 0:
                implied_mc = implied_index_mcap[src_idx] * (wt_pct / 100.0)

        if raw_mc is not None and raw_mc > 0:
            if implied_mc is None or implied_mc <= 0:
                calibration[cik] = ("sec_as_filed", 1.0, None)
                continue
            ratio = raw_mc / implied_mc
            # Normal US equities (including modest float vs total shares differences) stay 100% unmodified
            if 0.40 <= ratio <= 2.25:
                calibration[cik] = ("sec_as_filed", 1.0, None)
            else:
                # Check if raw_mc / implied_mc matches a standard ADR share ratio (e.g., PDD 4:1, AZN 0.5:1)
                snapped = None
                for adr_r in STANDARD_ADR_RATIOS:
                    if abs(ratio - adr_r) / adr_r <= 0.18:
                        snapped = adr_r
                        break
                if snapped is not None:
                    calibration[cik] = (f"adr_ratio_{snapped:g}x", 1.0 / snapped, None)
                else:
                    calibration[cik] = ("etf_weight_calibrated", implied_mc / raw_mc, None)
        else:
            # Missing SEC share count (e.g. multi-class V / BRK-B): anchor split-adjusted shares to official ETF weight
            p_adj = latest_split_adj_price.get(cik)
            if implied_mc is not None and implied_mc > 0 and p_adj is not None and p_adj > 0:
                calibration[cik] = ("etf_weight_anchored", 1.0, implied_mc / p_adj)
            else:
                calibration[cik] = ("shares_unavailable", 1.0, None)

    return calibration


def _prepare_constituent_lookups(
    holdings: Sequence[IndexConstituentHolding],
    fundamentals_by_cik: Dict[str, CompanyFundamentals],
    prices_by_ticker: Dict[str, StockPriceHistory],
    fx_lookup: Dict[str, _IndexedSeries],
    share_calibration: Dict[str, Tuple[str, float, Optional[float]]],
    latest_date: str,
) -> List[Dict[str, Any]]:
    prepared: List[Dict[str, Any]] = []
    for h in holdings:
        comp = fundamentals_by_cik.get(h.cik)
        ph = prices_by_ticker.get(h.ticker)
        if comp is None or ph is None or not ph.prices:
            continue

        cal_label, sh_mult, anchored_adj_shares = share_calibration.get(h.cik, ("sec_as_filed", 1.0, None))
        cleaned_shares = clean_share_series(comp.shares, ph.splits, latest_date) if comp.shares else []
        if not cleaned_shares and anchored_adj_shares is None:
            continue

        def _usd_series(obs_list: List[FundamentalObservation]) -> _IndexedSeries:
            dates: List[str] = []
            vals: List[Tuple[float, str, Optional[str], str]] = []
            for o in obs_list:
                usd_v = _convert_to_usd(o, fx_lookup)
                if usd_v is not None and math.isfinite(usd_v):
                    dates.append(o.end_date)
                    vals.append((usd_v, o.end_date, o.filed_date, o.currency))
            return _IndexedSeries(dates, vals)

        sector_norm = (h.sector or "").strip().lower()
        is_fin = bool(comp.is_financial_xbrl)
        if sector_norm and "financial" not in sector_norm:
            is_fin = False

        prepared.append(
            {
                "holding": h,
                "comp": comp,
                "is_financial": is_fin,
                "prices": _IndexedSeries([p.date for p in ph.prices], ph.prices),
                "splits": ph.splits,
                "shares": _IndexedSeries([s.end_date for s in cleaned_shares], cleaned_shares),
                "rev": _usd_series(comp.revenue_ttm),
                "ni": _usd_series(comp.net_income_ttm),
                "eq": _usd_series(comp.book_equity),
                "ocf": _usd_series(comp.ocf_ttm),
                "capex": _usd_series(comp.capex_ttm),
                "cal_label": cal_label,
                "sh_mult": sh_mult,
                "anchored_adj_shares": anchored_adj_shares,
            }
        )
    return prepared


def _constituent_market_cap_and_price(
    rec: Dict[str, Any],
    target_date: str,
) -> Tuple[Optional[float], Optional[float], Optional[str]]:
    """
    Returns (market_cap_usd, nominal_price_usd, matched_price_date) on `target_date`.
    """
    p_pt = rec["prices"].latest_on_or_before(target_date, max_age_days=25)
    if p_pt is None or p_pt.close <= 0:
        return None, None, None

    p_actual = unadjust_split_price(p_pt.date, p_pt.close, rec["splits"])
    if p_actual <= 0:
        return None, None, None

    anchored = rec["anchored_adj_shares"]
    if anchored is not None:
        mcap = p_pt.close * anchored
        return (mcap if mcap > 0 else None), p_actual, p_pt.date

    sh_obs = rec["shares"].latest_on_or_before(target_date, max_age_days=520)
    if sh_obs is None:
        return None, None, None

    sh_aligned = align_as_filed_shares(sh_obs, p_pt.date, rec["splits"]) * rec["sh_mult"]
    if sh_aligned <= 0:
        return None, None, None

    mcap = p_actual * sh_aligned
    if not math.isfinite(mcap) or mcap <= 0:
        return None, None, None
    return mcap, p_actual, p_pt.date


def _is_plausible_fundamental(val: float, mcap: float, max_multiple_of_mcap: float) -> bool:
    """Guards strictly against 1000x/1000000x SEC XBRL unit-scaling typos in individual filings."""
    if not math.isfinite(val) or mcap <= 0:
        return False
    return abs(val) <= mcap * max_multiple_of_mcap


def compute_index_valuation_history(
    index_id: str,
    holdings: Sequence[IndexConstituentHolding],
    benchmark_prices: StockPriceHistory,
    fundamentals_by_cik: Dict[str, CompanyFundamentals],
    prices_by_ticker: Dict[str, StockPriceHistory],
    fx_rates: Dict[str, StockPriceHistory],
    share_calibration: Dict[str, Tuple[str, float, Optional[float]]],
    max_years: int = 10,
) -> Tuple[List[IndexValuationPoint], List[ConstituentSnapshot]]:
    """
    Computes weekly historical valuation series (PE, PS, PB, PCF, P/FCF, FCF Yield, Aggregate FCF $B)
    for BOTH cash-flow bases (`ex_financials` and `all`) plus latest auditable constituent snapshots.
    """
    idx_upper = index_id.upper()
    spec = INDEX_SPECS[idx_upper]
    weighting_method = spec["weighting_method"]  # market_cap (NDX/SPX) | price_weighted (DJI)

    if not holdings or not benchmark_prices.prices:
        return [], []

    bench_prices = benchmark_prices.prices
    latest_date = bench_prices[-1].date

    fx_lookup = _build_fx_lookup(fx_rates)
    prepared = _prepare_constituent_lookups(
        holdings, fundamentals_by_cik, prices_by_ticker, fx_lookup, share_calibration, latest_date
    )
    if not prepared:
        return [], []
    cutoff_date = (datetime.date.fromisoformat(latest_date) - datetime.timedelta(days=int(max_years * 366))).isoformat()
    eval_points = [p for p in bench_prices if p.date >= cutoff_date]
    if not eval_points:
        eval_points = bench_prices[-52:]

    min_required = max(10, int(len(holdings) * 0.50))
    all_series_points: List[IndexValuationPoint] = []

    for basis in ("ex_financials", "all"):
        for bp in eval_points:
            d = bp.date

            # Accumulators for valuation ratios (market_cap weighted or price weighted)
            num_pe = den_pe = 0.0
            num_ps = den_ps = 0.0
            num_pb = den_pb = 0.0
            num_pcf = den_pcf = 0.0
            num_fcf = den_fcf = 0.0

            # Aggregate real dollar fundamentals ($ USD) for audit & FCF decomposition
            agg_mcap = 0.0
            agg_ni = 0.0
            agg_rev = 0.0
            agg_eq = 0.0
            agg_ocf = 0.0
            agg_capex = 0.0
            agg_fcf = 0.0

            cov_total = cov_pe = cov_ps = cov_pb = cov_pcf = cov_fcf = 0

            for rec in prepared:
                mcap, p_act, _p_date = _constituent_market_cap_and_price(rec, d)
                if mcap is None or p_act is None:
                    continue
                cov_total += 1
                agg_mcap += mcap

                # Weight numerator: mcap for Cap-Weighted (SPX/NDX); nominal price for Price-Weighted (DJI)
                # Corresponding denominator multiplier: 1.0 for Cap-Weighted; (p_act / mcap) = (1 / shares) for Price-Weighted
                w_num = mcap if weighting_method == "market_cap" else p_act
                d_scale = 1.0 if weighting_method == "market_cap" else (p_act / mcap)

                # 1. PE (TTM Net Income) — always all constituents
                ni_tup = rec["ni"].latest_on_or_before(d, max_age_days=460)
                if ni_tup is not None and _is_plausible_fundamental(ni_tup[0], mcap, 5.0):
                    num_pe += w_num
                    den_pe += ni_tup[0] * d_scale
                    agg_ni += ni_tup[0]
                    cov_pe += 1

                # 2. PS (TTM Revenue) — always all constituents
                rev_tup = rec["rev"].latest_on_or_before(d, max_age_days=460)
                if rev_tup is not None and rev_tup[0] > 0 and _is_plausible_fundamental(rev_tup[0], mcap, 30.0):
                    num_ps += w_num
                    den_ps += rev_tup[0] * d_scale
                    agg_rev += rev_tup[0]
                    cov_ps += 1

                # 3. PB (MRQ Stockholders' Equity) — always all constituents
                eq_tup = rec["eq"].latest_on_or_before(d, max_age_days=460)
                if eq_tup is not None and _is_plausible_fundamental(eq_tup[0], mcap, 15.0):
                    num_pb += w_num
                    den_pb += eq_tup[0] * d_scale
                    agg_eq += eq_tup[0]
                    cov_pb += 1

                # 4 & 5. PCF (TTM Operating Cash Flow) & FCF (TTM OCF - TTM CapEx)
                if basis == "ex_financials" and rec["is_financial"]:
                    continue

                ocf_tup = rec["ocf"].latest_on_or_before(d, max_age_days=460)
                if ocf_tup is not None and _is_plausible_fundamental(ocf_tup[0], mcap, 5.0):
                    num_pcf += w_num
                    den_pcf += ocf_tup[0] * d_scale
                    agg_ocf += ocf_tup[0]
                    cov_pcf += 1

                    cap_tup = rec["capex"].latest_on_or_before(d, max_age_days=460)
                    cap_val: Optional[float] = None
                    if cap_tup is not None and _is_plausible_fundamental(cap_tup[0], mcap, 5.0):
                        cap_val = abs(cap_tup[0])
                    elif rec["is_financial"]:
                        # Banks/insurers in `all` mode typically do not break out industrial PP&E CapEx
                        cap_val = 0.0

                    if cap_val is not None:
                        fcf_val = ocf_tup[0] - cap_val
                        num_fcf += w_num
                        den_fcf += fcf_val * d_scale
                        agg_capex += cap_val
                        agg_fcf += fcf_val
                        cov_fcf += 1

            if cov_total < min_required:
                continue

            pe_val = (num_pe / den_pe) if (cov_pe >= min_required and den_pe > 0) else None
            ps_val = (num_ps / den_ps) if (cov_ps >= min_required and den_ps > 0) else None
            pb_val = (num_pb / den_pb) if (cov_pb >= min_required and den_pb > 0) else None

            min_cf_req = max(8, int(min_required * 0.65))
            pcf_val = (num_pcf / den_pcf) if (cov_pcf >= min_cf_req and den_pcf > 0) else None
            p_fcf_val = (num_fcf / den_fcf) if (cov_fcf >= min_cf_req and den_fcf > 0) else None
            fcf_yield_val = ((den_fcf / num_fcf) * 100.0) if (cov_fcf >= min_cf_req and num_fcf > 0) else None

            all_series_points.append(
                IndexValuationPoint(
                    index_id=idx_upper,
                    basis=basis,
                    obs_date=d,
                    index_price=round(bp.close, 2),
                    pe=round(pe_val, 3) if pe_val is not None else None,
                    ps=round(ps_val, 3) if ps_val is not None else None,
                    pb=round(pb_val, 3) if pb_val is not None else None,
                    pcf=round(pcf_val, 3) if pcf_val is not None else None,
                    p_fcf=round(p_fcf_val, 3) if p_fcf_val is not None else None,
                    fcf_yield_pct=round(fcf_yield_val, 3) if fcf_yield_val is not None else None,
                    total_market_cap_t=round(agg_mcap / 1e12, 4) if agg_mcap > 0 else None,
                    ttm_net_income_b=round(agg_ni / 1e9, 3) if cov_pe >= min_required else None,
                    ttm_revenue_b=round(agg_rev / 1e9, 3) if cov_ps >= min_required else None,
                    book_equity_b=round(agg_eq / 1e9, 3) if cov_pb >= min_required else None,
                    ttm_ocf_b=round(agg_ocf / 1e9, 3) if cov_pcf >= min_cf_req else None,
                    ttm_capex_b=round(agg_capex / 1e9, 3) if cov_fcf >= min_cf_req else None,
                    ttm_fcf_b=round(agg_fcf / 1e9, 3) if cov_fcf >= min_cf_req else None,
                    constituent_count=len(holdings),
                    covered_pe=cov_pe,
                    covered_ps=cov_ps,
                    covered_pb=cov_pb,
                    covered_pcf=cov_pcf,
                    covered_fcf=cov_fcf,
                    weighting_method=weighting_method,
                )
            )

    # Build latest auditable constituent snapshots
    snapshots: List[ConstituentSnapshot] = []
    for rec in prepared:
        h: IndexConstituentHolding = rec["holding"]
        mcap, p_act, p_date = _constituent_market_cap_and_price(rec, latest_date)
        ni_tup = rec["ni"].latest_on_or_before(latest_date, max_age_days=460)
        rev_tup = rec["rev"].latest_on_or_before(latest_date, max_age_days=460)
        eq_tup = rec["eq"].latest_on_or_before(latest_date, max_age_days=460)
        ocf_tup = rec["ocf"].latest_on_or_before(latest_date, max_age_days=460)
        cap_tup = rec["capex"].latest_on_or_before(latest_date, max_age_days=460)

        ni_v = ni_tup[0] if (ni_tup and mcap and _is_plausible_fundamental(ni_tup[0], mcap, 5.0)) else None
        rev_v = rev_tup[0] if (rev_tup and mcap and rev_tup[0] > 0 and _is_plausible_fundamental(rev_tup[0], mcap, 30.0)) else None
        eq_v = eq_tup[0] if (eq_tup and mcap and _is_plausible_fundamental(eq_tup[0], mcap, 15.0)) else None
        ocf_v = ocf_tup[0] if (ocf_tup and mcap and _is_plausible_fundamental(ocf_tup[0], mcap, 5.0)) else None
        cap_v = abs(cap_tup[0]) if (cap_tup and mcap and _is_plausible_fundamental(cap_tup[0], mcap, 5.0)) else None
        fcf_v = (ocf_v - cap_v) if (ocf_v is not None and cap_v is not None) else (ocf_v if (ocf_v is not None and rec["is_financial"]) else None)

        period_dates = [t[1] for t in (rev_tup, ni_tup, eq_tup, ocf_tup) if t is not None]
        filed_dates = [t[2] for t in (rev_tup, ni_tup, eq_tup, ocf_tup) if t is not None and t[2]]
        ccy = next((t[3] for t in (rev_tup, ni_tup, eq_tup, ocf_tup) if t is not None), "USD")

        snapshots.append(
            ConstituentSnapshot(
                index_id=idx_upper,
                cik=h.cik,
                ticker=h.ticker,
                company_name=h.company_name,
                sector=h.sector,
                is_financial=rec["is_financial"],
                etf_weight_pct=round(h.etf_weight_pct, 4),
                price_usd=round(p_act, 2) if p_act is not None else None,
                price_date=p_date,
                market_cap_b=round(mcap / 1e9, 2) if mcap is not None else None,
                ttm_revenue_b=round(rev_v / 1e9, 3) if rev_v is not None else None,
                ttm_net_income_b=round(ni_v / 1e9, 3) if ni_v is not None else None,
                book_equity_b=round(eq_v / 1e9, 3) if eq_v is not None else None,
                ttm_ocf_b=round(ocf_v / 1e9, 3) if ocf_v is not None else None,
                ttm_capex_b=round(cap_v / 1e9, 3) if cap_v is not None else None,
                ttm_fcf_b=round(fcf_v / 1e9, 3) if fcf_v is not None else None,
                pe=round(mcap / ni_v, 2) if (mcap and ni_v and ni_v > 0) else None,
                ps=round(mcap / rev_v, 2) if (mcap and rev_v and rev_v > 0) else None,
                pb=round(mcap / eq_v, 2) if (mcap and eq_v and eq_v > 0) else None,
                pcf=round(mcap / ocf_v, 2) if (mcap and ocf_v and ocf_v > 0) else None,
                p_fcf=round(mcap / fcf_v, 2) if (mcap and fcf_v and fcf_v > 0) else None,
                fcf_yield_pct=round((fcf_v / mcap) * 100.0, 2) if (mcap and fcf_v is not None) else None,
                latest_period_end=max(period_dates) if period_dates else None,
                latest_filed=max(filed_dates) if filed_dates else None,
                reporting_currency=ccy,
                share_calibration=rec["cal_label"],
                holdings_source=h.holdings_source,
            )
        )

    return all_series_points, snapshots


def compute_all_indices_from_bundle(
    bundle: Dict[str, Any],
    max_years: int = 10,
) -> Tuple[List[IndexValuationPoint], Dict[str, List[ConstituentSnapshot]]]:
    """Computes full historical valuation series and constituent audit snapshots for NDX, SPX, and DJI."""
    holdings_by_index: Dict[str, List[IndexConstituentHolding]] = bundle["holdings_by_index"]
    benchmarks: Dict[str, StockPriceHistory] = bundle["benchmarks"]
    fx_rates: Dict[str, StockPriceHistory] = bundle["fx_rates"]
    fundamentals_by_cik: Dict[str, CompanyFundamentals] = bundle["fundamentals_by_cik"]
    prices_by_ticker: Dict[str, StockPriceHistory] = bundle["prices_by_ticker"]

    latest_dates = [
        b.prices[-1].date for b in benchmarks.values() if b and b.prices
    ]
    if not latest_dates:
        return [], {}
    latest_date = max(latest_dates)

    calibration = _calibrate_constituent_shares(
        holdings_by_index, fundamentals_by_cik, prices_by_ticker, latest_date
    )

    all_points: List[IndexValuationPoint] = []
    snapshots_by_index: Dict[str, List[ConstituentSnapshot]] = {}
    for idx_id in INDEX_ORDER:
        pts, snaps = compute_index_valuation_history(
            index_id=idx_id,
            holdings=holdings_by_index.get(idx_id, []),
            benchmark_prices=benchmarks.get(idx_id, StockPriceHistory(ticker=idx_id)),
            fundamentals_by_cik=fundamentals_by_cik,
            prices_by_ticker=prices_by_ticker,
            fx_rates=fx_rates,
            share_calibration=calibration,
            max_years=max_years,
        )
        all_points.extend(pts)
        snapshots_by_index[idx_id] = snaps

    return all_points, snapshots_by_index


# ---------------------------------------------------------------------------
# Dashboard Builder (Statistical Percentiles, Regimes & Multi-Index Charts)
# ---------------------------------------------------------------------------

def _classify_valuation_regime(percentile: Optional[float], higher_is_cheaper: bool = False) -> str:
    if percentile is None or not math.isfinite(percentile):
        return "unavailable"
    # For FCF Yield (%), higher yield = cheaper valuation -> invert percentile for expensiveness regime
    p_exp = (100.0 - percentile) if higher_is_cheaper else percentile
    if p_exp < 25.0:
        return "low"
    if p_exp < 75.0:
        return "fair"
    if p_exp < 90.0:
        return "elevated"
    return "extreme"


def compute_metric_summary_stats(
    series: Sequence[IndexValuationPoint],
    attr_name: str,
    metric_label: str,
    higher_is_cheaper: bool = False,
) -> MetricSummaryStats:
    valid: List[Tuple[str, float]] = []
    for pt in series:
        val = getattr(pt, attr_name, None)
        if val is not None and math.isfinite(float(val)):
            valid.append((pt.obs_date, float(val)))

    if not valid:
        return MetricSummaryStats(metric=metric_label, regime="unavailable", sample_count=0)

    vals = np.array([v for _, v in valid], dtype=float)
    latest_date, latest = valid[-1]
    mean_v = float(np.mean(vals))
    median_v = float(np.median(vals))
    std_v = float(np.std(vals, ddof=1)) if len(vals) >= 2 else 0.0
    min_v = float(np.min(vals))
    max_v = float(np.max(vals))

    # Deterministic midrank empirical percentile within selected window
    below = float(np.sum(vals < latest))
    equal = float(np.sum(vals == latest))
    pct = ((below + 0.5 * equal) / len(vals)) * 100.0 if len(vals) > 0 else None

    def _val_days_ago(days: int) -> Optional[float]:
        target = (datetime.date.fromisoformat(latest_date) - datetime.timedelta(days=days)).isoformat()
        best = None
        for d_s, v_f in valid:
            if d_s <= target:
                best = v_f
            else:
                break
        return best

    v_1w = valid[-2][1] if len(valid) >= 2 else None
    v_1m = _val_days_ago(30)
    v_1y = _val_days_ago(365)

    return MetricSummaryStats(
        metric=metric_label,
        latest=round(latest, 3),
        change_1w=round(latest - v_1w, 3) if v_1w is not None else None,
        change_1m=round(latest - v_1m, 3) if v_1m is not None else None,
        change_1y=round(latest - v_1y, 3) if v_1y is not None else None,
        mean=round(mean_v, 3),
        median=round(median_v, 3),
        std=round(std_v, 3),
        plus_1sd=round(mean_v + std_v, 3),
        minus_1sd=round(mean_v - std_v, 3),
        min_val=round(min_v, 3),
        max_val=round(max_v, 3),
        percentile=round(pct, 1) if pct is not None else None,
        regime=_classify_valuation_regime(pct, higher_is_cheaper=higher_is_cheaper),
        sample_count=len(valid),
    )


def build_valuation_dashboard(
    series_map: Dict[str, List[IndexValuationPoint]],
    years: int = 5,
    basis: str = "ex_financials",
    last_synced_at: Optional[str] = None,
    today: Optional[datetime.date] = None,
    stale_days: int = 10,
) -> ValuationDashboardResponse:
    """
    Transforms persisted weekly valuation points into a complete cross-index dashboard
    with summary stats, valuation bands, multi-index aligned charts, and relative spreads.
    """
    ref_today = today or datetime.date.today()

    # Determine global latest date across indices
    all_latest = [pts[-1].obs_date for pts in series_map.values() if pts]
    as_of_date = max(all_latest) if all_latest else None

    # Slice series to requested lookback window (years == 0 means ALL available)
    sliced_map: Dict[str, List[IndexValuationPoint]] = {}
    cutoff: Optional[str] = None
    if years > 0 and as_of_date:
        cutoff = (datetime.date.fromisoformat(as_of_date) - datetime.timedelta(days=int(years * 365.25))).isoformat()

    for idx_id in INDEX_ORDER:
        pts = series_map.get(idx_id, [])
        if cutoff:
            sliced = [p for p in pts if p.obs_date >= cutoff]
            sliced_map[idx_id] = sliced if sliced else pts
        else:
            sliced_map[idx_id] = list(pts)

    # Build 3 executive index summary cards
    cards: List[IndexValuationSummaryCard] = []
    for idx_id in INDEX_ORDER:
        spec = INDEX_SPECS[idx_id]
        pts = sliced_map.get(idx_id, [])
        latest_pt = pts[-1] if pts else None

        price_1y_pct: Optional[float] = None
        if latest_pt and latest_pt.index_price and latest_pt.index_price > 0:
            target_1y = (datetime.date.fromisoformat(latest_pt.obs_date) - datetime.timedelta(days=365)).isoformat()
            prev_1y = None
            for p in series_map.get(idx_id, []):
                if p.obs_date <= target_1y and p.index_price and p.index_price > 0:
                    prev_1y = p.index_price
                elif p.obs_date > target_1y:
                    break
            if prev_1y:
                price_1y_pct = round(((latest_pt.index_price / prev_1y) - 1.0) * 100.0, 2)

        cards.append(
            IndexValuationSummaryCard(
                index_id=idx_id,
                name_zh=spec["name_zh"],
                name_en=spec["name_en"],
                benchmark_ticker=spec["benchmark_ticker"],
                etf_proxy=spec["etf_proxy"],
                weighting_label_zh=spec["weighting_label_zh"],
                weighting_label_en=spec["weighting_label_en"],
                as_of_date=latest_pt.obs_date if latest_pt else None,
                index_price=latest_pt.index_price if latest_pt else None,
                price_change_1y_pct=price_1y_pct,
                total_market_cap_t=latest_pt.total_market_cap_t if latest_pt else None,
                ttm_revenue_b=latest_pt.ttm_revenue_b if latest_pt else None,
                ttm_net_income_b=latest_pt.ttm_net_income_b if latest_pt else None,
                book_equity_b=latest_pt.book_equity_b if latest_pt else None,
                ttm_ocf_b=latest_pt.ttm_ocf_b if latest_pt else None,
                ttm_capex_b=latest_pt.ttm_capex_b if latest_pt else None,
                ttm_fcf_b=latest_pt.ttm_fcf_b if latest_pt else None,
                constituent_count=latest_pt.constituent_count if latest_pt else 0,
                covered_pe=latest_pt.covered_pe if latest_pt else 0,
                covered_ps=latest_pt.covered_ps if latest_pt else 0,
                covered_pb=latest_pt.covered_pb if latest_pt else 0,
                covered_pcf=latest_pt.covered_pcf if latest_pt else 0,
                covered_fcf=latest_pt.covered_fcf if latest_pt else 0,
                pe=compute_metric_summary_stats(pts, "pe", "pe", higher_is_cheaper=False),
                ps=compute_metric_summary_stats(pts, "ps", "ps", higher_is_cheaper=False),
                pb=compute_metric_summary_stats(pts, "pb", "pb", higher_is_cheaper=False),
                pcf=compute_metric_summary_stats(pts, "pcf", "pcf", higher_is_cheaper=False),
                p_fcf=compute_metric_summary_stats(pts, "p_fcf", "p_fcf", higher_is_cheaper=False),
                fcf_yield_pct=compute_metric_summary_stats(pts, "fcf_yield_pct", "fcf_yield_pct", higher_is_cheaper=True),
                ttm_fcf=compute_metric_summary_stats(pts, "ttm_fcf_b", "ttm_fcf_b", higher_is_cheaper=True),
            )
        )

    # Synchronize dates across NDX, SPX, DJI for multi-line overlay charts
    by_idx_date: Dict[str, Dict[str, IndexValuationPoint]] = {
        idx_id: {p.obs_date: p for p in sliced_map.get(idx_id, [])}
        for idx_id in INDEX_ORDER
    }
    all_dates = sorted({d for m in by_idx_date.values() for d in m.keys()})

    def _build_overlay(attr: str) -> List[MultiIndexChartRow]:
        rows: List[MultiIndexChartRow] = []
        for d in all_dates:
            v_ndx = getattr(by_idx_date["NDX"].get(d), attr, None)
            v_spx = getattr(by_idx_date["SPX"].get(d), attr, None)
            v_dji = getattr(by_idx_date["DJI"].get(d), attr, None)
            if v_ndx is None and v_spx is None and v_dji is None:
                continue
            rows.append(
                MultiIndexChartRow(
                    date=d,
                    ndx=round(float(v_ndx), 3) if v_ndx is not None else None,
                    spx=round(float(v_spx), 3) if v_spx is not None else None,
                    dji=round(float(v_dji), 3) if v_dji is not None else None,
                )
            )
        return rows

    # Rebased index prices (= 100 at window start)
    first_price: Dict[str, Optional[float]] = {}
    for idx_id in INDEX_ORDER:
        pts = sliced_map.get(idx_id, [])
        first_price[idx_id] = next((p.index_price for p in pts if p.index_price and p.index_price > 0), None)

    rebased_rows: List[MultiIndexChartRow] = []
    for d in all_dates:
        vals: Dict[str, Optional[float]] = {}
        for idx_id in INDEX_ORDER:
            pt = by_idx_date[idx_id].get(d)
            base = first_price[idx_id]
            vals[idx_id] = round((pt.index_price / base) * 100.0, 2) if (pt and pt.index_price and base) else None
        if any(v is not None for v in vals.values()):
            rebased_rows.append(MultiIndexChartRow(date=d, ndx=vals["NDX"], spx=vals["SPX"], dji=vals["DJI"]))

    # Cross-index relative valuation spreads
    spread_rows: List[SpreadChartRow] = []
    for d in all_dates:
        p_ndx = by_idx_date["NDX"].get(d)
        p_spx = by_idx_date["SPX"].get(d)
        p_dji = by_idx_date["DJI"].get(d)
        ndx_spx_pe = round(p_ndx.pe - p_spx.pe, 3) if (p_ndx and p_spx and p_ndx.pe is not None and p_spx.pe is not None) else None
        spx_dji_pe = round(p_spx.pe - p_dji.pe, 3) if (p_spx and p_dji and p_spx.pe is not None and p_dji.pe is not None) else None
        ndx_spx_ps = round(p_ndx.ps - p_spx.ps, 3) if (p_ndx and p_spx and p_ndx.ps is not None and p_spx.ps is not None) else None
        ndx_spx_fcfy = (
            round(p_ndx.fcf_yield_pct - p_spx.fcf_yield_pct, 3)
            if (p_ndx and p_spx and p_ndx.fcf_yield_pct is not None and p_spx.fcf_yield_pct is not None)
            else None
        )
        if any(v is not None for v in (ndx_spx_pe, spx_dji_pe, ndx_spx_ps, ndx_spx_fcfy)):
            spread_rows.append(
                SpreadChartRow(
                    date=d,
                    ndx_minus_spx_pe=ndx_spx_pe,
                    spx_minus_dji_pe=spx_dji_pe,
                    ndx_minus_spx_ps=ndx_spx_ps,
                    ndx_minus_spx_fcf_yield=ndx_spx_fcfy,
                )
            )

    fcf_breakdown: Dict[str, List[FcfBreakdownRow]] = {}
    for idx_id in INDEX_ORDER:
        fcf_breakdown[idx_id] = [
            FcfBreakdownRow(
                date=p.obs_date,
                ocf_b=p.ttm_ocf_b,
                capex_b=p.ttm_capex_b,
                fcf_b=p.ttm_fcf_b,
                fcf_yield_pct=p.fcf_yield_pct,
                p_fcf=p.p_fcf,
            )
            for p in sliced_map.get(idx_id, [])
            if p.ttm_ocf_b is not None or p.ttm_fcf_b is not None
        ]

    charts = IndexValuationCharts(
        pe=_build_overlay("pe"),
        ps=_build_overlay("ps"),
        pb=_build_overlay("pb"),
        pcf=_build_overlay("pcf"),
        p_fcf=_build_overlay("p_fcf"),
        fcf_yield_pct=_build_overlay("fcf_yield_pct"),
        ttm_fcf_b=_build_overlay("ttm_fcf_b"),
        index_price_rebased=rebased_rows,
        spreads=spread_rows,
        fcf_breakdown_by_index=fcf_breakdown,
    )

    is_stale = False
    warnings: List[str] = []
    if as_of_date:
        age = (ref_today - datetime.date.fromisoformat(as_of_date)).days
        if age > stale_days:
            is_stale = True
            warnings.append(f"Latest valuation observation ({as_of_date}) is {age} days old.")

    empty = not any(sliced_map.values())
    status_zh = (
        "数据库尚无三大指数估值历史序列。请点击右上角「同步 SEC 财报与行情」拉取真实 SEC EDGAR XBRL 与官方指数成分数据。"
        if empty
        else None
    )
    status_en = (
        "No index valuation series persisted yet. Click 'Sync SEC & Prices' to build real historical trends from U.S. SEC EDGAR XBRL filings and official ETF holdings."
        if empty
        else None
    )

    meta = ValuationMetadata(
        sources=[
            "U.S. SEC EDGAR XBRL CompanyFacts (10-K / 10-Q / 20-F / 40-F)",
            "State Street SPDR Official Holdings (SPY / DIA)",
            "BlackRock iShares Official Holdings (XQQ / Nasdaq-100)",
            "Yahoo Finance Weekly Market Close, Stock Splits & FX (^NDX / ^GSPC / ^DJI)",
        ],
        methodology_summary_zh=(
            "基于当前官方成分股名单，逐家汇总美国 SEC EDGAR 官方 XBRL 财报（TTM 滚动十二个月净利润、营收、经营现金流与自由现金流 OCF−CapEx，及最新股东权益）与除权复原真实历史市值。"
            "纳斯达克100与标普500采用市值加权聚合（总市值÷总基本面），道琼斯30遵循官方价格加权口径（∑股价÷∑每股基本面）。"
        ),
        methodology_summary_en=(
            "Bottom-up constant-constituent historical reconstruction aggregating official U.S. SEC EDGAR XBRL 10-K/10-Q/20-F fundamentals "
            "(exact YTD-to-TTM Net Income, Revenue, Operating Cash Flow, Free Cash Flow = OCF − CapEx, and MRQ Book Equity) against split-unadjusted historical market caps. "
            "NDX & SPX use aggregate market-cap weighting; DJI follows official price-weighted methodology."
        ),
        basis=basis,
        years=years,
        is_stale=is_stale,
        warnings=warnings,
    )

    return ValuationDashboardResponse(
        as_of_date=as_of_date,
        last_synced_at=last_synced_at,
        basis=basis,
        years=years,
        indices=cards,
        charts=charts,
        metadata=meta,
        status_message=status_zh,
        status_message_en=status_en,
    )
