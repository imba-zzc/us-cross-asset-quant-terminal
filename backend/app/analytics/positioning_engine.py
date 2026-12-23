from __future__ import annotations
import datetime
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple
import numpy as np
from scipy.stats import rankdata
from .quality import lag_day, finite_or_none, positive

from ..models.positioning import (
    AssetClassSummaryCard,
    BENCHMARK_CTA_ETFS,
    BenchmarkCtaEtfCard,
    CONTRACT_BY_SYMBOL,
    CTA_CONTRACTS,
    CftcContractCard,
    CftcHistoryPoint,
    CftcReportMode,
    CtaContractCard,
    CtaHistoryPoint,
    CtaScenarioStep,
    EquityAggregateCftcPoint,
    POSITIONING_CONTRACTS,
    PositioningContractSpec,
    PositioningExecutiveDiagnosis,
    PositioningRegime,
)


# Multi-horizon CTA EMA spans: (fast_span, slow_span, weight)
CTA_HORIZONS: Tuple[Tuple[str, int, int, float], ...] = (
    ("short", 10, 30, 0.25),
    ("med", 20, 60, 0.40),
    ("long", 50, 200, 0.35),
)

CTA_TANH_GAIN = 0.65
CTA_VOL_EWMA_SPAN = 20
CTA_VOL_SLOW_WINDOW = 60
CTA_MIN_WARMUP_BARS = 65
CTA_VOL_SCALAR_MIN = 0.30
CTA_VOL_SCALAR_MAX = 1.50
CTA_PIVOT_CONVERGENCE_DAYS = 5


def _ema_alpha(span: int) -> float:
    return 2.0 / (float(span) + 1.0)


def _crossover_rw_std_factor(fast_span: int, slow_span: int) -> float:
    """
    Exact analytical standard-deviation multiplier C(alpha_1, alpha_2) for
    EMA(fast) - EMA(slow) on a unit-step driftless random walk:
      Var(EMA_1 - EMA_2) / (sigma_daily * P)^2
        = q2^2/(1-q2^2) + q1^2/(1-q1^2) - 2*q1*q2/(1-q1*q2),  where q = 1 - alpha.
    Ensures every trend horizon produces a unit-variance z-score under a random walk.
    """
    q1 = 1.0 - _ema_alpha(fast_span)
    q2 = 1.0 - _ema_alpha(slow_span)
    var = (q2 * q2) / (1.0 - q2 * q2) + (q1 * q1) / (1.0 - q1 * q1) - (2.0 * q1 * q2) / (1.0 - q1 * q2)
    return math.sqrt(max(var, 1e-9))


HORIZON_RW_FACTORS: Dict[str, float] = {
    name: _crossover_rw_std_factor(fast, slow)
    for name, fast, slow, _ in CTA_HORIZONS
}


def deterministic_percentile_rank(values: Sequence[float], target: float) -> Optional[float]:
    """
    Deterministic 0-100 empirical percentile rank using scipy average-rank tie-breaking
    (strictly consistent with project AGENTS.md Rule 11).
    """
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    n = len(clean)
    if n < 2 or not math.isfinite(float(target)):
        return None
    ranks = rankdata(clean, method="average")
    # Locate target among clean values; if not exact member, insert and rank
    exact_indices = [i for i, v in enumerate(clean) if abs(v - target) <= 1e-12]
    if exact_indices:
        r = float(ranks[exact_indices[-1]])
        pct = ((r - 1.0) / (n - 1.0)) * 100.0
    else:
        combined = clean + [float(target)]
        r_all = rankdata(combined, method="average")
        r = float(r_all[-1])
        pct = ((r - 1.0) / float(n)) * 100.0
    return round(max(0.0, min(100.0, pct)), 1)


def compute_zscore(values: Sequence[float], target: float) -> Optional[float]:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if len(clean) < 10 or not math.isfinite(float(target)):
        return None
    arr = np.asarray(clean, dtype=float)
    std = float(np.std(arr, ddof=1))
    if std <= 1e-12:
        return None
    mean = float(np.mean(arr))
    return round((float(target) - mean) / std, 2)


def classify_cta_regime(pos: Optional[float]) -> Tuple[PositioningRegime, str, str]:
    if pos is None or not math.isfinite(pos):
        return "unavailable", "暂无数据", "N/A"
    if pos >= 70.0:
        return "max_long", "满仓/重仓做多", "Max / Heavy Long"
    if pos >= 20.0:
        return "long", "趋势偏多", "Trend Long"
    if pos > -20.0:
        return "neutral", "中性/观望", "Neutral / Flat"
    if pos > -70.0:
        return "short", "趋势偏空", "Trend Short"
    return "max_short", "满仓/重仓做空", "Max / Heavy Short"


def classify_cftc_regime(pct_3y: Optional[float], net_val: Optional[float] = None) -> Tuple[PositioningRegime, str, str]:
    if pct_3y is None or not math.isfinite(pct_3y):
        return "unavailable", "暂无数据", "N/A"
    if pct_3y >= 85.0:
        if net_val is not None and net_val <= 0:
            return "crowded_long", "空头极度回补 (≥85%分位)", "Short-Covering High (≥85th)"
        return "crowded_long", "拥挤做多 (≥85%分位)", "Crowded Long (≥85th)"
    if pct_3y >= 65.0:
        if net_val is not None and net_val <= 0:
            return "bullish", "空头回补偏多 (65–85%分位)", "Less Short / Bullish (65–85th)"
        return "bullish", "偏多头寸 (65–85%分位)", "Bullish (65–85th)"
    if pct_3y > 35.0:
        return "neutral", "中性均衡 (35–65%分位)", "Neutral (35–65th)"
    if pct_3y > 15.0:
        if net_val is not None and net_val >= 0:
            return "bearish", "多头减仓偏空 (15–35%分位)", "Less Long / Bearish (15–35th)"
        return "bearish", "偏空头寸 (15–35%分位)", "Bearish (15–35th)"
    if net_val is not None and net_val >= 0:
        return "crowded_short", "多头显著减仓 (≤15%分位)", "Long Liquidation Low (≤15th)"
    return "crowded_short", "拥挤做空 (≤15%分位)", "Crowded Short (≤15th)"


def _compute_convergence_pivot(
    ema_fast: float,
    ema_slow: float,
    fast_span: int,
    slow_span: int,
    current_price: float,
    horizon_days: int = CTA_PIVOT_CONVERGENCE_DAYS,
) -> Optional[float]:
    """
    Exact 5-day convergence trigger price P* where holding price at P* for `horizon_days`
    causes EMA(fast) to cross EMA(slow):
      q1^H * E1 + (1 - q1^H) * P* = q2^H * E2 + (1 - q2^H) * P*
      => P* = (q2^H * E2 - q1^H * E1) / (q2^H - q1^H).
    Falls back to E2 (equilibrium crossover anchor) if the short-window extrapolation falls
    outside +/-35% of spot (deeply entrenched trend).
    """
    if current_price <= 0 or not (math.isfinite(ema_fast) and math.isfinite(ema_slow)):
        return None
    q1h = (1.0 - _ema_alpha(fast_span)) ** horizon_days
    q2h = (1.0 - _ema_alpha(slow_span)) ** horizon_days
    denom = q2h - q1h
    if abs(denom) < 1e-9:
        return round(ema_slow, 4)
    p_star = (q2h * ema_slow - q1h * ema_fast) / denom
    if not math.isfinite(p_star) or p_star <= current_price * 0.65 or p_star >= current_price * 1.35:
        p_star = ema_slow
    if not math.isfinite(p_star) or p_star <= 0:
        return None
    return round(p_star, 4)


def compute_cta_positioning_series(
    dates: Sequence[str],
    closes: Sequence[float],
    target_vol_pct: float = 15.0,
) -> List[Dict[str, Any]]:
    """
    Provider-independent multi-horizon systematic CTA trend-following positioning engine.
    Computes daily signals, hybrid EWMA/60D realized volatility targeting, standardized
    CTA exposure in [-100%, +100%], and exact 5-day crossover trigger pivot levels.
    """
    n = min(len(dates), len(closes))
    if n == 0:
        return []

    prices = np.asarray(closes[:n], dtype=float)
    log_rets = np.full(n, np.nan, dtype=float)
    pct_rets = np.full(n, np.nan, dtype=float)
    for i in range(1, n):
        if prices[i] > 0 and prices[i - 1] > 0:
            log_rets[i] = math.log(prices[i] / prices[i - 1])
            if str(dates[i - 1]) == lag_day(str(dates[i]), 1):
                pct_rets[i] = (prices[i] / prices[i - 1] - 1.0) * 100.0

    # Precompute all 6 EMAs
    emas: Dict[int, np.ndarray] = {}
    unique_spans = sorted({s for _, f, s2, _ in CTA_HORIZONS for s in (f, s2)})
    for span in unique_spans:
        alpha = _ema_alpha(span)
        arr = np.full(n, np.nan, dtype=float)
        arr[0] = prices[0]
        for i in range(1, n):
            arr[i] = alpha * prices[i] + (1.0 - alpha) * arr[i - 1]
        emas[span] = arr

    # Hybrid Realized Volatility: max(EWMA_20, RollingStd_60)
    ewma_var = np.full(n, np.nan, dtype=float)
    alpha_vol = _ema_alpha(CTA_VOL_EWMA_SPAN)
    for i in range(1, n):
        r = log_rets[i]
        if not math.isfinite(r):
            ewma_var[i] = ewma_var[i - 1]
            continue
        if not math.isfinite(ewma_var[i - 1]):
            ewma_var[i] = r * r
        else:
            ewma_var[i] = alpha_vol * (r * r) + (1.0 - alpha_vol) * ewma_var[i - 1]

    rows: List[Dict[str, Any]] = []
    for i in range(n):
        p = float(prices[i])
        ret_1d = round(float(pct_rets[i]), 3) if math.isfinite(pct_rets[i]) else None

        # Warmup guard: never emit fabricated signals before sufficient volatility & MA history
        if i < CTA_MIN_WARMUP_BARS or p <= 0:
            rows.append(
                {
                    "obs_date": dates[i],
                    "close_price": round(p, 5) if p > 0 else None,
                    "daily_return_pct": ret_1d,
                    "short_signal": None,
                    "med_signal": None,
                    "long_signal": None,
                    "composite_signal": None,
                    "realized_vol_pct": None,
                    "vol_scalar": None,
                    "cta_position_pct": None,
                    "pivot_short": None,
                    "pivot_med": None,
                    "pivot_long": None,
                }
            )
            continue

        # 60-day sample std + 20-day EWMA std
        win_rets = log_rets[max(1, i - CTA_VOL_SLOW_WINDOW + 1) : i + 1]
        valid_win = win_rets[np.isfinite(win_rets)]
        std_60 = float(np.std(valid_win, ddof=1)) if len(valid_win) >= 20 else 0.0
        std_ewma = math.sqrt(max(float(ewma_var[i]), 0.0)) if math.isfinite(ewma_var[i]) else 0.0
        sigma_daily = max(std_60, std_ewma, 1e-5)
        ann_vol_pct = sigma_daily * math.sqrt(252.0) * 100.0

        sig_map: Dict[str, float] = {}
        piv_map: Dict[str, Optional[float]] = {}
        comp_sig = 0.0

        for h_name, f_span, s_span, weight in CTA_HORIZONS:
            ef = float(emas[f_span][i])
            es = float(emas[s_span][i])
            rw_sd = sigma_daily * p * HORIZON_RW_FACTORS[h_name]
            z = (ef - es) / max(rw_sd, 1e-9)
            s_val = 100.0 * math.tanh(CTA_TANH_GAIN * z)
            sig_map[h_name] = round(s_val, 2)
            comp_sig += weight * s_val
            piv_map[h_name] = _compute_convergence_pivot(ef, es, f_span, s_span, p)

        vol_scalar = max(CTA_VOL_SCALAR_MIN, min(CTA_VOL_SCALAR_MAX, float(target_vol_pct) / max(ann_vol_pct, 0.5)))
        cta_pos = max(-100.0, min(100.0, comp_sig * vol_scalar))

        rows.append(
            {
                "obs_date": dates[i],
                "close_price": round(p, 5),
                "daily_return_pct": ret_1d,
                "short_signal": sig_map["short"],
                "med_signal": sig_map["med"],
                "long_signal": sig_map["long"],
                "composite_signal": round(comp_sig, 2),
                "realized_vol_pct": round(ann_vol_pct, 2),
                "vol_scalar": round(vol_scalar, 3),
                "cta_position_pct": round(cta_pos, 2),
                "pivot_short": piv_map["short"],
                "pivot_med": piv_map["med"],
                "pivot_long": piv_map["long"],
            }
        )

    return rows


def simulate_cta_1w_scenarios(
    dates: Sequence[str],
    closes: Sequence[float],
    target_vol_pct: float = 15.0,
) -> List[CtaScenarioStep]:
    """
    Deterministic 5-trading-day forward scenario simulator (Goldman/BofA CTA Flow Table style).
    Projects exact CTA positioning change over 1 week across -2σ, -1σ, Flat, +1σ, +2σ moves.
    """
    n = min(len(dates), len(closes))
    if n < CTA_MIN_WARMUP_BARS + 5:
        return []

    # Use trailing 260 trading days for fast exact state replication
    tail_dates = list(dates[max(0, n - 260) : n])
    tail_closes = [float(x) for x in closes[max(0, n - 260) : n]]
    base_series = compute_cta_positioning_series(tail_dates, tail_closes, target_vol_pct=target_vol_pct)
    if not base_series or base_series[-1]["cta_position_pct"] is None or base_series[-1]["realized_vol_pct"] is None:
        return []

    base_pos = float(base_series[-1]["cta_position_pct"])
    base_price = float(tail_closes[-1])
    ann_vol_dec = float(base_series[-1]["realized_vol_pct"]) / 100.0
    sigma_1w = ann_vol_dec * math.sqrt(5.0 / 252.0)

    scenarios_def = [
        ("down_2sigma", "大跌 -2σ", "Big Down (-2σ)", -2.0 * sigma_1w),
        ("down_1sigma", "下跌 -1σ", "Down (-1σ)", -1.0 * sigma_1w),
        ("flat", "横盘 0%", "Flat (0%)", 0.0),
        ("up_1sigma", "上涨 +1σ", "Up (+1σ)", 1.0 * sigma_1w),
        ("up_2sigma", "大涨 +2σ", "Big Up (+2σ)", 2.0 * sigma_1w),
    ]

    last_dt = datetime.date.fromisoformat(tail_dates[-1])
    out: List[CtaScenarioStep] = []
    for key, zh, en, shock_dec in scenarios_def:
        target_price = max(base_price * 0.1, base_price * (1.0 + shock_dec))
        sim_dates = list(tail_dates)
        sim_closes = list(tail_closes)
        daily_mult = (target_price / base_price) ** (1.0 / 5.0)
        cur_p = base_price
        for step in range(1, 6):
            cur_p *= daily_mult
            sim_dates.append((last_dt + datetime.timedelta(days=step)).isoformat())
            sim_closes.append(cur_p)

        sim_series = compute_cta_positioning_series(sim_dates, sim_closes, target_vol_pct=target_vol_pct)
        proj_pos = sim_series[-1]["cta_position_pct"] if sim_series else None
        delta = round(float(proj_pos) - base_pos, 2) if proj_pos is not None else None
        out.append(
            CtaScenarioStep(
                scenario_key=key,  # type: ignore[arg-type]
                label_zh=zh,
                label_en=en,
                shock_pct=round(shock_dec * 100.0, 2),
                projected_price=round(target_price, 4),
                projected_position_pct=round(float(proj_pos), 2) if proj_pos is not None else None,
                delta_position_pct=delta,
            )
        )
    return out


def compute_us_equity_composite_cta(
    per_symbol_series: Dict[str, List[Dict[str, Any]]],
    spx_price_by_date: Optional[Dict[str, float]] = None,
) -> List[Dict[str, Any]]:
    """
    Build weighted US Equity Composite CTA positioning history across ES (50%), NQ (25%),
    RTY (15%), YM (10%) aligned on shared daily dates.
    """
    weights = {c.symbol: c.equity_cta_weight for c in CTA_CONTRACTS if c.equity_cta_weight > 0}
    date_maps: Dict[str, Dict[str, Dict[str, Any]]] = {
        sym: {r["obs_date"]: r for r in per_symbol_series.get(sym, [])}
        for sym in weights
    }
    all_dates = sorted({d for m in date_maps.values() for d in m.keys()})
    out: List[Dict[str, Any]] = []

    for dt in all_dates:
        w_sum = 0.0
        pos_acc = 0.0
        short_acc = 0.0
        med_acc = 0.0
        long_acc = 0.0
        comp_acc = 0.0
        vol_acc = 0.0
        scalar_acc = 0.0
        ret_acc = 0.0
        ret_w = 0.0

        for sym, w in weights.items():
            rec = date_maps[sym].get(dt)
            if not rec or rec.get("cta_position_pct") is None:
                continue
            w_sum += w
            pos_acc += w * float(rec["cta_position_pct"])
            short_acc += w * float(rec["short_signal"] or 0.0)
            med_acc += w * float(rec["med_signal"] or 0.0)
            long_acc += w * float(rec["long_signal"] or 0.0)
            comp_acc += w * float(rec["composite_signal"] or 0.0)
            vol_acc += w * float(rec["realized_vol_pct"] or 0.0)
            scalar_acc += w * float(rec["vol_scalar"] or 1.0)
            if rec.get("daily_return_pct") is not None:
                ret_acc += w * float(rec["daily_return_pct"])
                ret_w += w

        es_rec = date_maps.get("ES", {}).get(dt)
        ref_price = (
            spx_price_by_date.get(dt)
            if spx_price_by_date and dt in spx_price_by_date
            else (es_rec.get("close_price") if es_rec else None)
        )

        # Require at least ES (0.50) or >=60% total weight valid for CTA signals;
        # still preserve warmup close_price rows (signals = None) for exact forward scenario simulation.
        if w_sum < 0.50:
            if ref_price is not None:
                out.append(
                    {
                        "obs_date": dt,
                        "close_price": round(float(ref_price), 2),
                        "daily_return_pct": es_rec.get("daily_return_pct") if es_rec else None,
                        "short_signal": None,
                        "med_signal": None,
                        "long_signal": None,
                        "composite_signal": None,
                        "realized_vol_pct": None,
                        "vol_scalar": None,
                        "cta_position_pct": None,
                        "pivot_short": None,
                        "pivot_med": None,
                        "pivot_long": None,
                    }
                )
            continue

        out.append(
            {
                "obs_date": dt,
                "close_price": round(float(ref_price), 2) if ref_price is not None else None,
                "daily_return_pct": round(ret_acc / ret_w, 3) if ret_w > 0 else None,
                "short_signal": round(short_acc / w_sum, 2),
                "med_signal": round(med_acc / w_sum, 2),
                "long_signal": round(long_acc / w_sum, 2),
                "composite_signal": round(comp_acc / w_sum, 2),
                "realized_vol_pct": round(vol_acc / w_sum, 2),
                "vol_scalar": round(scalar_acc / w_sum, 3),
                "cta_position_pct": round(pos_acc / w_sum, 2),
                "pivot_short": es_rec.get("pivot_short") if es_rec else None,
                "pivot_med": es_rec.get("pivot_med") if es_rec else None,
                "pivot_long": es_rec.get("pivot_long") if es_rec else None,
            }
        )
    return out


def compute_empirical_model_etf_correlation(
    cta_rows_by_symbol: Dict[str, List[Any]],
    etf_bars: Sequence[Dict[str, Any]],
    lookback_days: int = 252,
) -> Optional[float]:
    """
    Empirically validates our multi-asset CTA trend model by correlating simulated
    equal-weight lagged CTA strategy daily returns against real CTA ETF daily returns
    (e.g., DBMF, KMLM, CTA). Returns Pearson r in [-1, 1] or None if insufficient overlap.
    """
    if not etf_bars or len(etf_bars) < 40:
        return None

    etf_rets: Dict[str, float] = {}
    for i in range(1, len(etf_bars)):
        c0 = etf_bars[i - 1].get("close")
        c1 = etf_bars[i].get("close")
        dt = etf_bars[i].get("obs_date")
        if dt and c0 and c1 and c0 > 0 and c1 > 0:
            etf_rets[dt] = math.log(float(c1) / float(c0))

    # Build lagged daily CTA model return per date across all individual contracts
    port_rets_by_date: Dict[str, List[float]] = {}
    for sym, rows in cta_rows_by_symbol.items():
        if sym == "US_EQ_COMP" or len(rows) < 70:
            continue
        for i in range(1, len(rows)):
            prev_pos = _row_val(rows[i - 1], "cta_position_pct")
            ret_pct = _row_val(rows[i], "daily_return_pct")
            dt = _row_val(rows[i], "obs_date")
            if prev_pos is None or ret_pct is None or not dt:
                continue
            port_rets_by_date.setdefault(dt, []).append((float(prev_pos) / 100.0) * (float(ret_pct) / 100.0))

    shared_dates = sorted(set(etf_rets.keys()) & set(port_rets_by_date.keys()))
    if len(shared_dates) > lookback_days:
        shared_dates = shared_dates[-lookback_days:]
    if len(shared_dates) < 40:
        return None

    x = np.asarray([float(np.mean(port_rets_by_date[d])) for d in shared_dates], dtype=float)
    y = np.asarray([etf_rets[d] for d in shared_dates], dtype=float)
    if float(np.std(x)) < 1e-12 or float(np.std(y)) < 1e-12:
        return None
    corr = float(np.corrcoef(x, y)[0, 1])
    return round(corr, 3) if math.isfinite(corr) else None


def compute_cta_cftc_correlation(
    cta_rows: Sequence[Any],
    cftc_rows: Sequence[Any],
    lookback_weeks: int = 104,
) -> Optional[float]:
    """Computes Pearson correlation between weekly Tuesday CTA model positioning and official CFTC Net % OI."""
    if not cta_rows or not cftc_rows:
        return None
    cta_by_dt = {}
    for r in cta_rows:
        dt = _row_val(r, "obs_date")
        pos = _row_val(r, "cta_position_pct")
        if dt and pos is not None:
            cta_by_dt[dt] = float(pos)

    pairs: List[Tuple[float, float]] = []
    for cr in cftc_rows[-lookback_weeks:]:
        dt = _row_val(cr, "report_date")
        cftc_val = cftc_pct_oi(cr)
        if not dt or cftc_val is None:
            continue
        if dt in cta_by_dt:
            pairs.append((cta_by_dt[dt], float(cftc_val)))
    if len(pairs) < 16:
        return None
    x = np.asarray([p[0] for p in pairs], dtype=float)
    y = np.asarray([p[1] for p in pairs], dtype=float)
    if float(np.std(x)) < 1e-12 or float(np.std(y)) < 1e-12:
        return None
    corr = float(np.corrcoef(x, y)[0, 1])
    return round(corr, 3) if math.isfinite(corr) else None


def _row_val(obj: Any, attr: str) -> Any:
    if isinstance(obj, dict):
        return obj.get(attr)
    return getattr(obj, attr, None)


def _find_nearest_pivot(
    price: Optional[float],
    p_short: Optional[float],
    p_med: Optional[float],
    p_long: Optional[float],
) -> Tuple[Optional[float], Optional[str], Optional[float]]:
    if price is None or price <= 0:
        return None, None, None
    cands: List[Tuple[float, float, str]] = []
    for label, pv in (("short", p_short), ("med", p_med), ("long", p_long)):
        if pv is not None and pv > 0:
            dist_pct = ((pv - price) / price) * 100.0
            cands.append((abs(dist_pct), pv, label))
    if not cands:
        return None, None, None
    cands.sort(key=lambda x: x[0])
    _, best_p, best_h = cands[0]
    signed_dist = round(((best_p - price) / price) * 100.0, 2)
    return round(best_p, 4), best_h, signed_dist


def build_cta_contract_card(
    symbol: str,
    rows: Sequence[Any],
    cftc_rows: Optional[Sequence[Any]] = None,
    spec: Optional[PositioningContractSpec] = None,
) -> CtaContractCard:
    if symbol == "US_EQ_COMP":
        name_zh = "美股综合 CTA 仓位指数 (ES/NQ/RTY/YM)"
        name_en = "US Equity Composite CTA Positioning"
        yahoo_symbol = "ES=F / NQ=F / RTY=F / YM=F"
        asset_class = "composite"
        target_vol = 15.5
    else:
        spec = spec or CONTRACT_BY_SYMBOL.get(symbol)
        name_zh = spec.name_zh if spec else symbol
        name_en = spec.name_en if spec else symbol
        yahoo_symbol = (spec.yahoo_symbol or symbol) if spec else symbol
        asset_class = spec.asset_class if spec else "equities"
        target_vol = spec.target_vol_pct if spec else 15.0

    valid_rows = [r for r in rows if _row_val(r, "cta_position_pct") is not None]
    if not valid_rows:
        return CtaContractCard(
            symbol=symbol,
            yahoo_symbol=yahoo_symbol,
            name_zh=name_zh,
            name_en=name_en,
            asset_class=asset_class,  # type: ignore[arg-type]
            target_vol_pct=target_vol,
        )

    latest = valid_rows[-1]
    latest_pos = float(_row_val(latest, "cta_position_pct"))
    price = _row_val(latest, "close_price")
    price_f = float(price) if price is not None else None
    last_date = str(_row_val(latest, "obs_date"))
    previous_day = lag_day(last_date, 1)
    prior_price = next((r for r in reversed(rows) if str(_row_val(r, "obs_date")) == previous_day), None)
    chg_1d_pct = _row_val(latest, "daily_return_pct") if prior_price is not None else None

    def _pos_delta(lag: int) -> Optional[float]:
        target = lag_day(last_date, lag)
        prev = next((_row_val(r, "cta_position_pct") for r in reversed(valid_rows)
                     if str(_row_val(r, "obs_date")) == target), None)
        return round(latest_pos - float(prev), 2) if prev is not None else None

    all_pos_3y = [float(_row_val(r, "cta_position_pct")) for r in valid_rows[-756:]]
    all_pos_1y = [float(_row_val(r, "cta_position_pct")) for r in valid_rows[-252:]]
    pct_3y = deterministic_percentile_rank(all_pos_3y, latest_pos)
    pct_1y = deterministic_percentile_rank(all_pos_1y, latest_pos)

    p_short = _row_val(latest, "pivot_short")
    p_med = _row_val(latest, "pivot_med")
    p_long = _row_val(latest, "pivot_long")
    near_p, near_h, near_dist = _find_nearest_pivot(price_f, p_short, p_med, p_long)

    regime, reg_zh, reg_en = classify_cta_regime(latest_pos)

    # 1-Week 5-Scenario forward simulation from stored historical closes
    dates_all = [str(_row_val(r, "obs_date")) for r in rows if _row_val(r, "close_price") is not None]
    closes_all = [float(_row_val(r, "close_price")) for r in rows if _row_val(r, "close_price") is not None]
    scenarios = simulate_cta_1w_scenarios(dates_all, closes_all, target_vol_pct=target_vol)

    corr_cftc = compute_cta_cftc_correlation(valid_rows, cftc_rows or [])

    return CtaContractCard(
        symbol=symbol,
        yahoo_symbol=yahoo_symbol,
        name_zh=name_zh,
        name_en=name_en,
        asset_class=asset_class,  # type: ignore[arg-type]
        as_of_date=str(_row_val(latest, "obs_date")),
        is_live_quote=bool(_row_val(latest, "is_live_quote")),
        quote_timestamp=_row_val(latest, "quote_timestamp"),
        price=round(price_f, 4) if price_f is not None else None,
        change_1d_pct=round(float(chg_1d_pct), 2) if chg_1d_pct is not None else None,
        cta_position_pct=round(latest_pos, 2),
        change_1d_pos=_pos_delta(1),
        change_5d_pos=_pos_delta(5),
        change_20d_pos=_pos_delta(20),
        samples_1y=sum(map(math.isfinite, all_pos_1y)),
        samples_3y=sum(map(math.isfinite, all_pos_3y)),
        percentile_3y=pct_3y,
        percentile_1y=pct_1y,
        short_signal=_row_val(latest, "short_signal"),
        med_signal=_row_val(latest, "med_signal"),
        long_signal=_row_val(latest, "long_signal"),
        composite_signal=_row_val(latest, "composite_signal"),
        realized_vol_pct=_row_val(latest, "realized_vol_pct"),
        target_vol_pct=target_vol,
        vol_scalar=_row_val(latest, "vol_scalar"),
        pivot_short=p_short,
        pivot_med=p_med,
        pivot_long=p_long,
        nearest_pivot_price=near_p,
        nearest_pivot_horizon=near_h,
        nearest_pivot_dist_pct=near_dist,
        regime=regime,
        regime_label_zh=reg_zh,
        regime_label_en=reg_en,
        scenarios_1w=scenarios,
        corr_to_cftc_1y=corr_cftc,
    )


EQUITY_FUTURES = ("ES", "NQ", "RTY", "YM")


def _reports(rows, mode):
    # Unlabelled inputs are already scoped by the caller (legacy fixtures).
    result = {}
    for row in rows:
        if _row_val(row, "report_mode") not in (None, mode):
            continue
        try:
            day = datetime.date.fromisoformat(str(_row_val(row, "report_date")))
        except ValueError:
            continue
        result[day] = row
    return result


def _number(row, field):
    return finite_or_none(_row_val(row, field))


def cftc_pct_oi(row):
    pct = _number(row, "focus_pct_oi_net")
    if pct is not None:
        return pct
    net, oi = _number(row, "focus_net"), _number(row, "open_interest")
    return finite_or_none(100 * net / oi) if net is not None and positive(oi) else None


def _window(reports, weeks, metric):
    if not reports:
        return []
    cutoff = max(reports) - datetime.timedelta(weeks=weeks)
    days = [d for d in sorted(reports) if d > cutoff][-weeks:]
    return [value for d in days if (value := metric(reports[d])) is not None]


def build_cftc_contract_card(
    spec: PositioningContractSpec,
    rows: Sequence[Any],
    report_mode: CftcReportMode,
    stale_days: int = 12,
) -> CftcContractCard:
    focus_group = "leveraged_funds" if spec.report_type == "tff" else "managed_money"
    fg_zh = "杠杆基金 (Leveraged Funds)" if focus_group == "leveraged_funds" else "管理基金 / CTA (Managed Money)"
    fg_en = "Leveraged Funds" if focus_group == "leveraged_funds" else "Managed Money (CTA/HF)"

    reports = _reports(rows, report_mode)
    if not reports:
        return CftcContractCard(
            symbol=spec.symbol,
            cftc_code=spec.cftc_code,
            name_zh=spec.name_zh,
            name_en=spec.name_en,
            market_name=spec.name_en,
            asset_class=spec.asset_class,  # type: ignore[arg-type]
            report_type=spec.report_type,  # type: ignore[arg-type]
            report_mode=report_mode,
            focus_group=focus_group,  # type: ignore[arg-type]
            focus_group_label_zh=fg_zh,
            focus_group_label_en=fg_en,
            note_zh=spec.note_zh,
            note_en=spec.note_en,
        )

    day = max(reports)
    latest = reports[day]
    report_date = day.isoformat()
    is_stale = False
    try:
        age = (datetime.date.today() - datetime.date.fromisoformat(report_date)).days
        is_stale = age > stale_days
    except Exception:
        pass

    oi = _number(latest, "open_interest")
    f_net = _number(latest, "focus_net")
    pct_oi = cftc_pct_oi(latest)
    unit = "pct_oi" if pct_oi is not None else "contracts" if f_net is not None else None

    def metric(row):
        if unit == "pct_oi":
            return cftc_pct_oi(row)
        return _number(row, "focus_net") if unit else None

    target = metric(latest)
    three_year = _window(reports, 156, metric)
    one_year = _window(reports, 52, metric)
    z_3y = compute_zscore(three_year, target) if target is not None else None
    p_3y = deterministic_percentile_rank(three_year, target) if target is not None else None
    p_1y = deterministic_percentile_rank(one_year, target) if target is not None else None

    def change(current, previous, digits):
        return round(current - previous, digits) if current is not None and previous is not None else None

    prev = reports.get(day - datetime.timedelta(weeks=1))
    month = reports.get(day - datetime.timedelta(weeks=4))
    wow_net = _number(latest, "focus_change_net")
    if wow_net is None:
        wow_net = change(f_net, _number(prev, "focus_net"), 1)
    wow_pct_oi = change(pct_oi, cftc_pct_oi(prev), 2)
    notional = _number(latest, "est_notional_b")
    wow_notional_b = change(notional, _number(prev, "est_notional_b"), 3)
    chg_4w_net = change(f_net, _number(month, "focus_net"), 1)
    am_net = _number(latest, "asset_mgr_net")
    am_pct_oi = round((float(am_net) / float(oi)) * 100.0, 2) if (am_net is not None and oi and float(oi) > 0) else None

    regime, reg_zh, reg_en = classify_cftc_regime(p_3y, float(f_net) if f_net is not None else None)

    return CftcContractCard(
        symbol=spec.symbol,
        cftc_code=spec.cftc_code,
        name_zh=spec.name_zh,
        name_en=spec.name_en,
        market_name=str(_row_val(latest, "market_name") or spec.name_en),
        asset_class=spec.asset_class,  # type: ignore[arg-type]
        report_type=spec.report_type,  # type: ignore[arg-type]
        report_mode=report_mode,
        focus_group=focus_group,  # type: ignore[arg-type]
        focus_group_label_zh=fg_zh,
        focus_group_label_en=fg_en,
        report_date=report_date,
        is_stale=is_stale,
        open_interest=oi,
        focus_long=_number(latest, "focus_long"),
        focus_short=_number(latest, "focus_short"),
        focus_spread=_number(latest, "focus_spread"),
        focus_net=f_net,
        focus_pct_oi_net=round(float(pct_oi), 2) if pct_oi is not None else None,
        wow_change_net=round(float(wow_net), 1) if wow_net is not None else None,
        wow_change_pct_oi=wow_pct_oi,
        change_4w_net=chg_4w_net,
        underlying_price=_number(latest, "underlying_price"),
        est_notional_b=round(notional, 3) if notional is not None else None,
        wow_notional_change_b=wow_notional_b,
        stat_unit=unit, samples_1y=len(one_year), samples_3y=len(three_year),
        zscore_3y=z_3y,
        percentile_3y=p_3y,
        percentile_1y=p_1y,
        traders_long=_number(latest, "traders_focus_long"),
        traders_short=_number(latest, "traders_focus_short"),
        asset_mgr_net=am_net,
        asset_mgr_pct_oi=am_pct_oi,
        dealer_net=_number(latest, "dealer_net"),
        other_net=_number(latest, "other_net"),
        regime=regime,
        regime_label_zh=reg_zh,
        regime_label_en=reg_en,
        note_zh=spec.note_zh,
        note_en=spec.note_en,
        source_dataset=str(_row_val(latest, "source_dataset") or ""),
    )


def build_equity_aggregate_cftc_series(
    cftc_series_map: Dict[str, List[Any]],
    report_mode: CftcReportMode = "futures_only",
) -> List[EquityAggregateCftcPoint]:
    """Keep incomplete weeks. Never use a partial sum as a four-future signal."""
    reports = {sym: _reports(cftc_series_map.get(sym, []), report_mode) for sym in EQUITY_FUTURES}

    def missing(values):
        return [sym for sym in EQUITY_FUTURES if values.get(sym) is None]

    def total(values):
        return None if missing(values) else finite_or_none(round(sum(values.values()), 2))

    out = []
    for day in sorted(set().union(*reports.values())):
        lev, am, dealer = {}, {}, {}
        for sym, rows in reports.items():
            row = rows.get(day)
            lev[sym] = _number(row, "est_notional_b")
            px = _number(row, "underlying_price")
            multiplier = CONTRACT_BY_SYMBOL[sym].notional_multiplier
            if positive(px) and positive(multiplier):
                scale = multiplier * px / 1e9
                for group, field in ((am, "asset_mgr_net"), (dealer, "dealer_net")):
                    net = _number(row, field)
                    if net is not None:
                        group[sym] = finite_or_none(net * scale)

        es = _number(reports["ES"].get(day), "underlying_price")
        out.append(EquityAggregateCftcPoint(
            report_mode=report_mode, report_date=day.isoformat(),
            lev_funds_net_notional_b=total(lev), lev_missing=missing(lev),
            asset_mgr_net_notional_b=total(am), asset_mgr_missing=missing(am),
            dealer_net_notional_b=total(dealer), dealer_missing=missing(dealer),
            spx_price=round(es, 2) if positive(es) else None,
            **{f"{sym.lower()}_net_b": round(v, 3) if v is not None else None for sym, v in lev.items()},
        ))
    return out


def build_asset_class_summaries(
    cta_cards: Sequence[CtaContractCard],
    cftc_cards: Sequence[CftcContractCard],
    equity_latest: Optional[EquityAggregateCftcPoint] = None,
) -> List[AssetClassSummaryCard]:
    defs = (
        ("equities", "美股指数", "US Equities"),
        ("rates", "美债与利率", "US Rates"),
        ("commodities", "大宗商品", "Commodities"),
        ("fx", "外汇与加密", "FX & Crypto"),
    )
    out: List[AssetClassSummaryCard] = []
    for ac, zh, en in defs:
        ctas = [c for c in cta_cards if c.asset_class == ac and c.cta_position_pct is not None]
        cftcs = [c for c in cftc_cards if c.asset_class == ac
                 and (ac != "equities" or c.symbol in EQUITY_FUTURES)]
        cta_avg = round(float(np.mean([c.cta_position_pct for c in ctas])), 1) if ctas else None  # type: ignore[arg-type]
        d5_vals = [c.change_5d_pos for c in ctas if c.change_5d_pos is not None]
        cta_d5 = round(float(np.mean(d5_vals)), 1) if d5_vals else None
        cta_reg, _, _ = classify_cta_regime(cta_avg)

        pcts = [c.percentile_3y for c in cftcs if c.percentile_3y is not None]
        cftc_avg_pct = round(float(np.mean(pcts)), 1) if pcts else None
        notls = [c.est_notional_b for c in cftcs if c.est_notional_b is not None]
        total_notl = round(sum(notls), 2) if notls else None
        crowded = sum(1 for c in cftcs if c.regime in ("crowded_long", "crowded_short"))
        if ac == "equities":
            if equity_latest is None:
                by_symbol = {c.symbol: [c] for c in cftcs if c.symbol in EQUITY_FUTURES}
                modes = {c.report_mode for c in cftcs if c.symbol in EQUITY_FUTURES}
                series = build_equity_aggregate_cftc_series(by_symbol, modes.pop()) if len(modes) == 1 else []
                equity_latest = series[-1] if series else None
            total_notl = equity_latest.lev_funds_net_notional_b if equity_latest else None
            if total_notl is None:
                cftc_avg_pct = crowded = None

        out.append(
            AssetClassSummaryCard(
                asset_class=ac,  # type: ignore[arg-type]
                label_zh=zh,
                label_en=en,
                cta_avg_position_pct=cta_avg,
                cta_change_5d=cta_d5,
                cta_regime=cta_reg,
                cftc_avg_percentile=cftc_avg_pct,
                cftc_total_notional_b=total_notl,
                cftc_crowded_count=crowded,
                contract_count=len(cftcs),
            )
        )
    return out


def build_executive_diagnosis(
    cta_comp: Optional[CtaContractCard],
    cta_cards: Sequence[CtaContractCard],
    cftc_cards: Sequence[CftcContractCard],
    eq_agg: Sequence[EquityAggregateCftcPoint],
) -> PositioningExecutiveDiagnosis:
    eq_cta_pos = cta_comp.cta_position_pct if cta_comp else None
    eq_cta_1d = cta_comp.change_1d_pos if cta_comp else None
    eq_cta_5d = cta_comp.change_5d_pos if cta_comp else None
    eq_cta_pct = cta_comp.percentile_3y if cta_comp else None
    eq_cta_reg, eq_cta_zh, eq_cta_en = classify_cta_regime(eq_cta_pos)

    eq_lev_notl: Optional[float] = None
    eq_lev_wow: Optional[float] = None
    eq_lev_pct: Optional[float] = None
    eq_lev_z: Optional[float] = None
    if eq_agg:
        reports = _reports(eq_agg, eq_agg[-1].report_mode)
        day = max(reports)
        current = reports[day]
        previous = reports.get(day - datetime.timedelta(weeks=1))
        eq_lev_notl = current.lev_funds_net_notional_b
        if eq_lev_notl is not None and previous and previous.lev_funds_net_notional_b is not None:
            eq_lev_wow = round(eq_lev_notl - previous.lev_funds_net_notional_b, 2)
        notl_hist = _window(reports, 156, lambda p: p.lev_funds_net_notional_b)
        if eq_lev_notl is not None and len(notl_hist) >= 10:
            eq_lev_pct = deterministic_percentile_rank(notl_hist, eq_lev_notl)
            eq_lev_z = compute_zscore(notl_hist, eq_lev_notl)
    eq_lev_reg, eq_lev_zh, eq_lev_en = classify_cftc_regime(eq_lev_pct, eq_lev_notl)

    if eq_cta_pos is None and not eq_agg and not any(c.report_date for c in cftc_cards):
        return PositioningExecutiveDiagnosis(
            headline_zh="尚未同步 CTA 与 CFTC 官方仓位数据",
            headline_en="CTA & CFTC Official Positioning Data Not Yet Synced",
            narrative_zh="点击右上角“同步实时数据”即可拉取 U.S. CFTC 官方 TFF 杠杆基金/Disaggregated 管理基金 5 年周频持仓、Yahoo 实时期货 CTA 趋势仓位模型及 Simplify CTA 官方实盘持仓。",
            narrative_en="Click 'Sync Live Data' to fetch 5-year official U.S. CFTC TFF Leveraged Funds & Disaggregated Managed Money reports, live Yahoo Futures CTA positioning, and Simplify CTA official daily holdings.",
        )

    # Watchpoints: CTA near trigger pivots (<2.5%) & CFTC crowded extremes
    watch_zh: List[str] = []
    watch_en: List[str] = []
    sig_zh: List[str] = []
    sig_en: List[str] = []

    for c in cta_cards:
        if c.nearest_pivot_dist_pct is not None and abs(c.nearest_pivot_dist_pct) <= 2.5 and c.cta_position_pct is not None:
            hz_zh = {"short": "短周期", "med": "中周期", "long": "长周期"}.get(c.nearest_pivot_horizon or "", "")
            watch_zh.append(
                f"{c.symbol} 距 CTA {hz_zh}翻转触发位 ({c.nearest_pivot_price:g}) 仅 {c.nearest_pivot_dist_pct:+.2f}%（当前仓位 {c.cta_position_pct:+.1f}%）"
            )
            watch_en.append(
                f"{c.symbol} sits {c.nearest_pivot_dist_pct:+.2f}% from {c.nearest_pivot_horizon} CTA pivot ({c.nearest_pivot_price:g}; pos {c.cta_position_pct:+.1f}%)"
            )

    for c in cftc_cards:
        if (c.stat_unit == "contracts" and c.regime in ("crowded_long", "crowded_short")
                and c.percentile_3y is not None and c.focus_net is not None):
            watch_zh.append(f"CFTC {c.symbol} 净合约 {c.focus_net:+,.0f} 张，3年分位 {c.percentile_3y:.0f}%")
            watch_en.append(f"CFTC {c.symbol} net {c.focus_net:+,.0f} contracts, 3Y percentile {c.percentile_3y:.0f}%")
        elif c.regime == "crowded_long" and c.percentile_3y is not None and c.focus_pct_oi_net is not None:
            tag_zh = "空头极度回补" if (c.focus_net is not None and c.focus_net <= 0) else "拥挤做多"
            tag_en = "Short-Covering High" if (c.focus_net is not None and c.focus_net <= 0) else "Crowded Long"
            watch_zh.append(f"CFTC {c.symbol} ({c.focus_group_label_zh.split(' ')[0]}) {tag_zh}：3年分位 {c.percentile_3y:.0f}%（净占比 {c.focus_pct_oi_net:+.1f}% OI）")
            watch_en.append(f"CFTC {c.symbol} ({c.focus_group_label_en}) {tag_en}: {c.percentile_3y:.0f}th 3Y pct ({c.focus_pct_oi_net:+.1f}% OI)")
        elif c.regime == "crowded_short" and c.percentile_3y is not None and c.focus_pct_oi_net is not None:
            tag_zh = "多头显著减仓" if (c.focus_net is not None and c.focus_net >= 0) else "拥挤做空"
            tag_en = "Long Liquidation Low" if (c.focus_net is not None and c.focus_net >= 0) else "Crowded Short"
            watch_zh.append(f"CFTC {c.symbol} ({c.focus_group_label_zh.split(' ')[0]}) {tag_zh}：3年分位 {c.percentile_3y:.0f}%（净占比 {c.focus_pct_oi_net:+.1f}% OI）")
            watch_en.append(f"CFTC {c.symbol} ({c.focus_group_label_en}) {tag_en}: {c.percentile_3y:.0f}th 3Y pct ({c.focus_pct_oi_net:+.1f}% OI)")

    # Key directional signals
    for c in cta_cards:
        if c.cta_position_pct is not None and abs(c.cta_position_pct) >= 65.0:
            dir_zh = "强多" if c.cta_position_pct > 0 else "强空"
            dir_en = "Strong Long" if c.cta_position_pct > 0 else "Strong Short"
            sig_zh.append(f"CTA {c.symbol} {dir_zh} {c.cta_position_pct:+.0f}%")
            sig_en.append(f"CTA {c.symbol} {dir_en} {c.cta_position_pct:+.0f}%")

    # Dynamic narrative synthesis
    cta_desc_zh = (
        f"美股综合 CTA 模型仓位为 {eq_cta_pos:+.1f}%（{eq_cta_zh}，3年分位 {eq_cta_pct:.0f}%，近5日变动 {eq_cta_5d:+.1f}%）"
        if (eq_cta_pos is not None and eq_cta_pct is not None and eq_cta_5d is not None)
        else "美股 CTA 模型仓位待更新"
    )
    cta_desc_en = (
        f"US Equity Composite CTA exposure stands at {eq_cta_pos:+.1f}% ({eq_cta_en}, {eq_cta_pct:.0f}th 3Y pct, 5D Δ {eq_cta_5d:+.1f}%)"
        if (eq_cta_pos is not None and eq_cta_pct is not None and eq_cta_5d is not None)
        else "US Equity CTA model awaiting sync"
    )

    if eq_lev_notl is not None:
        wow_str_zh = f"，周环比变动 {eq_lev_wow:+.2f}B 美元" if eq_lev_wow is not None else ""
        wow_str_en = f" (WoW {eq_lev_wow:+.2f}B)" if eq_lev_wow is not None else ""
        pct_str_zh = f"，处于近3年 {eq_lev_pct:.0f}% 分位" if eq_lev_pct is not None else ""
        pct_str_en = f", at the {eq_lev_pct:.0f}th 3Y percentile" if eq_lev_pct is not None else ""
        lev_desc_zh = f"CFTC TFF 官方数据显示，杠杆基金在美股四大指期货 (ES+NQ+RTY+YM) 合计净名义敞口为 {eq_lev_notl:+.2f}B 美元{wow_str_zh}{pct_str_zh}。"
        lev_desc_en = f"Official CFTC TFF data shows Leveraged Funds hold {eq_lev_notl:+.2f}B USD aggregate net equity index futures exposure (ES+NQ+RTY+YM){wow_str_en}{pct_str_en}."
    elif eq_agg:
        missing = ", ".join(current.lev_missing)
        coverage = f"{len(EQUITY_FUTURES) - len(current.lev_missing)}/{len(EQUITY_FUTURES)}"
        lev_desc_zh = f"CFTC 四大股指净敞口 N/A（{coverage}，缺少 {missing}）。"
        lev_desc_en = f"CFTC equity net exposure N/A ({coverage}, missing {missing})."
    else:
        lev_desc_zh = "CFTC TFF 美股杠杆基金数据待同步。"
        lev_desc_en = "CFTC TFF Leveraged Funds equity positioning awaiting sync."

    # Check CTA vs Leveraged Funds divergence
    div_zh = ""
    div_en = ""
    if eq_cta_pos is not None and eq_lev_notl is not None:
        if eq_cta_pos >= 35.0 and eq_lev_notl < -10.0:
            div_zh = " 值得关注：趋势系统盘（CTA）维持偏多，但对冲杠杆基金在股指期货上呈净空头对冲/空头结构，若触发 CTA 止损位可能放大下行共振，反之若逼空则形成杠杆基金回补动力。"
            div_en = " Notable divergence: Systematic CTA trend models remain net long while Leveraged Funds hold net short futures hedges — upside continuation risks short-covering squeeze, while breaching CTA triggers risks mechanical de-leveraging."
        elif eq_cta_pos >= 60.0 and eq_lev_pct is not None and eq_lev_pct >= 75.0:
            div_zh = " 风险提示：CTA 与杠杆基金仓位同步偏向拥挤多头，后续增量买盘弹性受限，需密切跟踪 CTA 下行 -1σ/-2σ 场景的潜在机械抛压。"
            div_en = " Crowding alert: Both systematic CTAs and Leveraged Funds are stretched long, leaving asymmetric mechanical selling flow under -1σ/-2σ downside scenarios."
        elif eq_cta_pos <= -30.0 and eq_lev_pct is not None and eq_lev_pct <= 25.0:
            div_zh = " 仓位结构偏空且出清较充分：CTA 与杠杆基金均处于低配/净空区间，若基本面或流动性企稳，右侧回补空间显著。"
            div_en = " Positioning is washed-out/defensive across both CTAs and Leveraged Funds, creating meaningful asymmetric right-tail re-leveraging fuel on stabilization."

    headline_zh = f"CTA {eq_cta_zh} ({eq_cta_pos:+.1f}%) · 杠杆基金美股净敞口 {eq_lev_notl:+.1f}B" if (eq_cta_pos is not None and eq_lev_notl is not None) else "跨资产 CTA 与杠杆基金仓位监控"
    headline_en = f"CTA {eq_cta_en} ({eq_cta_pos:+.1f}%) · Lev Funds Equity Net {eq_lev_notl:+.1f}B" if (eq_cta_pos is not None and eq_lev_notl is not None) else "Cross-Asset CTA & Leveraged Funds Positioning"

    return PositioningExecutiveDiagnosis(
        equity_cta_position_pct=eq_cta_pos,
        equity_cta_change_1d=eq_cta_1d,
        equity_cta_change_5d=eq_cta_5d,
        equity_cta_percentile_3y=eq_cta_pct,
        equity_cta_regime=eq_cta_reg,
        equity_cta_regime_zh=eq_cta_zh,
        equity_cta_regime_en=eq_cta_en,
        equity_lev_missing=current.lev_missing if eq_agg else None,
        equity_lev_notional_b=eq_lev_notl,
        equity_lev_wow_b=eq_lev_wow,
        equity_lev_percentile_3y=eq_lev_pct,
        equity_lev_zscore_3y=eq_lev_z,
        equity_lev_regime=eq_lev_reg,
        equity_lev_regime_zh=eq_lev_zh,
        equity_lev_regime_en=eq_lev_en,
        headline_zh=headline_zh,
        headline_en=headline_en,
        narrative_zh=f"{cta_desc_zh}；{lev_desc_zh}{div_zh}",
        narrative_en=f"{cta_desc_en}. {lev_desc_en}{div_en}",
        watchpoints_zh=watch_zh[:6],
        watchpoints_en=watch_en[:6],
        signals_zh=sig_zh[:8],
        signals_en=sig_en[:8],
    )


def build_benchmark_etf_cards(
    etf_payload: Optional[Dict[str, Any]],
    cta_rows_by_symbol: Dict[str, List[Any]],
) -> List[BenchmarkCtaEtfCard]:
    if not etf_payload:
        return []
    cards: List[BenchmarkCtaEtfCard] = []
    for meta in BENCHMARK_CTA_ETFS:
        tk = meta["ticker"]
        info = etf_payload.get(tk)
        if not info or not info.get("bars"):
            cards.append(BenchmarkCtaEtfCard(ticker=tk, name_zh=meta["name_zh"], name_en=meta["name_en"]))
            continue
        bars = info["bars"]
        latest_c = float(bars[-1]["close"])
        as_of = str(bars[-1]["obs_date"])
        chg_1d = round((latest_c / float(bars[-2]["close"]) - 1.0) * 100.0, 2) if len(bars) >= 2 and str(bars[-2]["obs_date"]) == lag_day(as_of, 1) and bars[-2]["close"] > 0 else None
        ret_1m = round((latest_c / float(bars[-22]["close"]) - 1.0) * 100.0, 2) if len(bars) >= 22 and bars[-22]["close"] > 0 else None
        ret_3m = round((latest_c / float(bars[-64]["close"]) - 1.0) * 100.0, 2) if len(bars) >= 64 and bars[-64]["close"] > 0 else None

        # YTD return from last bar of previous calendar year
        cur_yr = as_of[:4]
        prev_yr_bars = [b for b in bars if str(b["obs_date"])[:4] < cur_yr]
        ret_ytd = (
            round((latest_c / float(prev_yr_bars[-1]["close"]) - 1.0) * 100.0, 2)
            if prev_yr_bars and prev_yr_bars[-1]["close"] > 0
            else None
        )
        corr = compute_empirical_model_etf_correlation(cta_rows_by_symbol, bars, lookback_days=252)
        cards.append(
            BenchmarkCtaEtfCard(
                ticker=tk,
                name_zh=meta["name_zh"],
                name_en=meta["name_en"],
                price=round(latest_c, 2),
                change_1d_pct=chg_1d,
                return_1m_pct=ret_1m,
                return_3m_pct=ret_3m,
                return_ytd_pct=ret_ytd,
                corr_to_cta_model_1y=corr,
                as_of_date=as_of,
            )
        )
    return cards
