from __future__ import annotations
import math
import statistics
from datetime import date, timedelta
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence
from .market_calendar import is_us_equity_trading_day
from .volatility_metrics import classify_joint_regime


REGIME_ORDER = [
    ("high_low", "Gamma Squeeze", "狂热投机 / 轧空"),
    ("high_balanced", "Binary Event Shock", "事件驱动 / 双向高波"),
    ("high_high", "Panic Tail Hedging", "恐慌挤兑 / 暴跌防御"),
    ("neutral_low", "Mild Bullish Tilt", "温和乐观 / 偏多"),
    ("neutral_balanced", "Equilibrium Baseline", "稳健均衡 / 常态"),
    ("neutral_high", "Downside Bias", "结构性防守 / 警惕"),
    ("low_low", "Compressed Vol", "极度自满 / 洼地"),
    ("low_balanced", "Quiet Consolidation", "良性低噪 / 蓄势"),
    ("low_high", "Silent Tail Hedging", "潜伏防守 / 对冲窗口"),
]


@dataclass(frozen=True)
class BacktestObs:
    symbol: str
    valuation_date: str
    underlying_price: Optional[float]
    skew_score: Optional[float]
    iv_rank: Optional[float]
    atm_iv: Optional[float]
    raw_put_skew_vol_points: Optional[float]
    vrp_vol_points: Optional[float] = None
    term_slope_30_90: Optional[float] = None
    cds_change_5d_bps: Optional[float] = None
    divergence_z: Optional[float] = None
    # A rejected option chain may still have a perfectly usable underlying EOD mark.
    signal_valid: bool = True
    # Only the first visible session may use an exact, pre-window comparison.
    prev_regime_key: Optional[str] = None


def _sessions(observations: Dict[str, List[BacktestObs]]) -> List[str]:
    dates = [o.valuation_date for series in observations.values() for o in series]
    if not dates:
        return []
    first, last = date.fromisoformat(min(dates)), date.fromisoformat(max(dates))
    days = (first + timedelta(days=i) for i in range((last - first).days + 1))
    return [d.isoformat() for d in days if is_us_equity_trading_day(d)]


def _price(obs: Optional[BacktestObs]) -> Optional[float]:
    px = obs.underlying_price if obs else None
    return px if px is not None and math.isfinite(px) and px > 0 else None


def _change(entry: BacktestObs, exit_obs: BacktestObs, field: str, scale: float = 1.0):
    a, b = getattr(entry, field), getattr(exit_obs, field)
    if not entry.signal_valid or not exit_obs.signal_valid or a is None or b is None:
        return None
    return (b - a) * scale


def _max_drawdown(prices: List[float]) -> float:
    peak = prices[0]
    worst = 0.0
    for px in prices:
        peak = max(peak, px)
        worst = min(worst, px / peak - 1.0)
    return 100.0 * worst


def _matches_liquidity_filter(
    liq_regime: Optional[str],
    liquidity_filter: Optional[str],
) -> bool:
    if not liquidity_filter or liquidity_filter == "all":
        return True
    if not liq_regime:
        return False
    if liquidity_filter == "loose_normal":
        return liq_regime in ("loose", "normal")
    if liquidity_filter == "caution_stress":
        return liq_regime in ("caution", "stress")
    return liq_regime == liquidity_filter


def run_regime_forward_backtest(
    observations_by_symbol: Dict[str, List[BacktestObs]],
    horizons: Sequence[int] = (5, 10, 20),
    skew_low_max: float = 25.0,
    skew_high_min: float = 80.0,
    iv_low_max: float = 30.0,
    iv_high_min: float = 60.0,
    cooldown_days: int = 0,
    transitions_only: bool = False,
    liquidity_regime_by_date: Optional[Dict[str, str]] = None,
    liquidity_filter: Optional[str] = None,
) -> Dict[str, Dict[str, object]]:
    """Signal at T, entry at the next session EOD, exit h sessions after entry."""
    sessions = _sessions(observations_by_symbol)
    horizon_list = sorted({int(h) for h in horizons if int(h) > 0})
    stats_acc = {
        key: {h: {"ret": [], "mdd": [], "iv_chg": [], "skew_chg": []} for h in horizon_list}
        for key, _, _ in REGIME_ORDER
    }
    skipped = defaultdict(int)
    for series in observations_by_symbol.values():
        marks = {o.valuation_date: o for o in series}
        prices = [_price(marks.get(d)) for d in sessions]
        last_entry = {}
        prev_regime = None
        for i, day in enumerate(sessions[:-1]):
            obs = marks.get(day)
            if i == 0 and obs is not None:
                prev_regime = obs.prev_regime_key
            regime = (
                classify_joint_regime(obs.skew_score, obs.iv_rank, skew_low_max, skew_high_min,
                                      iv_low_max, iv_high_min)
                if obs and obs.signal_valid and prices[i] is not None else None
            )
            transition = prev_regime is not None and prev_regime != regime
            prev_regime = regime  # A missing prior session cannot establish a transition.
            if regime is None or (transitions_only and not transition):
                continue
            if not _matches_liquidity_filter((liquidity_regime_by_date or {}).get(day), liquidity_filter):
                continue
            entry = i + 1
            if regime in last_entry and entry - last_entry[regime] < cooldown_days:
                continue
            # Decide cooldown before inspecting any future exit or intermediate price.
            if prices[entry] is not None:
                last_entry[regime] = entry
            for h in horizon_list:
                end = entry + h
                if end >= len(sessions):
                    continue
                path = prices[entry:end + 1]
                if None in path:
                    skipped[regime, h] += 1
                    continue
                bucket = stats_acc[regime][h]
                bucket["ret"].append((path[-1] / path[0] - 1.0) * 100.0)
                bucket["mdd"].append(_max_drawdown(path))
                start_obs, end_obs = marks[sessions[entry]], marks[sessions[end]]
                iv = _change(start_obs, end_obs, "atm_iv", 100.0)
                skew = _change(start_obs, end_obs, "raw_put_skew_vol_points")
                if iv is not None:
                    bucket["iv_chg"].append(iv)
                if skew is not None:
                    bucket["skew_chg"].append(skew)

    result: Dict[str, Dict[str, object]] = {}
    for key, title, zh_title in REGIME_ORDER:
        h_out: Dict[str, Dict[str, Optional[float] | int]] = {}
        for h in horizon_list:
            b = stats_acc[key][h]
            rets = b["ret"]
            cnt = len(rets)
            if cnt == 0:
                h_out[f"{h}d"] = {
                    "samples": 0,
                    "avg_return_pct": None,
                    "median_return_pct": None,
                    "win_rate_pct": None,
                    "avg_max_drawdown_pct": None,
                    "avg_iv_change_vol": None,
                    "avg_skew_change_vol": None,
                }
            else:
                wins = sum(1 for r in rets if r > 0)
                h_out[f"{h}d"] = {
                    "samples": cnt,
                    "avg_return_pct": round(sum(rets) / cnt, 2),
                    "median_return_pct": round(statistics.median(rets), 2),
                    "win_rate_pct": round((wins / cnt) * 100.0, 1),
                    "avg_max_drawdown_pct": round(sum(b["mdd"]) / len(b["mdd"]), 2) if b["mdd"] else None,
                    "avg_iv_change_vol": round(sum(b["iv_chg"]) / len(b["iv_chg"]), 2) if b["iv_chg"] else None,
                    "avg_skew_change_vol": round(sum(b["skew_chg"]) / len(b["skew_chg"]), 2) if b["skew_chg"] else None,
                }
            h_out[f"{h}d"]["skipped_missing_prices"] = skipped[key, h]
            h_out[f"{h}d"]["iv_samples"] = len(b["iv_chg"])
            h_out[f"{h}d"]["skew_samples"] = len(b["skew_chg"])
        result[key] = {
            "regime_key": key,
            "title": title,
            "zh_title": zh_title,
            "horizons": h_out,
        }
    return result


def run_custom_signal_backtest(
    observations_by_symbol: Dict[str, List[BacktestObs]],
    horizon: int = 10,
    direction: str = "long",  # long | short
    min_skew_score: Optional[float] = None,
    max_skew_score: Optional[float] = None,
    min_iv_rank: Optional[float] = None,
    max_iv_rank: Optional[float] = None,
    min_vrp: Optional[float] = None,
    max_vrp: Optional[float] = None,
    min_term_slope: Optional[float] = None,
    max_term_slope: Optional[float] = None,
    cooldown_days: int = 5,
    liquidity_regime_by_date: Optional[Dict[str, str]] = None,
    liquidity_filter: Optional[str] = None,
) -> Dict[str, object]:
    """Closed-trade event stats and a separate, daily rebalanced equal-weight book."""
    h = max(1, min(int(horizon), 60))
    cd = max(0, int(cooldown_days))
    sign = -1.0 if direction.lower() == "short" else 1.0
    sessions = _sessions(observations_by_symbol)
    trades = []
    rets, iv_chgs = [], []
    daily = defaultdict(list)
    entries = defaultdict(int)
    skipped_entry = skipped_path = open_positions = 0
    first_gap = len(sessions)

    for sym, series in sorted(observations_by_symbol.items()):
        marks = {o.valuation_date: o for o in series}
        prices = [_price(marks.get(day)) for day in sessions]
        last_entry = None
        for i, day in enumerate(sessions[:-1]):
            obs = marks.get(day)
            if obs is None or not obs.signal_valid or prices[i] is None:
                continue
            entry = i + 1
            if last_entry is not None and entry - last_entry < cd:
                continue
            if min_skew_score is not None and (obs.skew_score is None or obs.skew_score < min_skew_score):
                continue
            if max_skew_score is not None and (obs.skew_score is None or obs.skew_score > max_skew_score):
                continue
            if min_iv_rank is not None and (obs.iv_rank is None or obs.iv_rank < min_iv_rank):
                continue
            if max_iv_rank is not None and (obs.iv_rank is None or obs.iv_rank > max_iv_rank):
                continue
            if min_vrp is not None and (obs.vrp_vol_points is None or obs.vrp_vol_points < min_vrp):
                continue
            if max_vrp is not None and (obs.vrp_vol_points is None or obs.vrp_vol_points > max_vrp):
                continue
            if min_term_slope is not None and (obs.term_slope_30_90 is None or obs.term_slope_30_90 < min_term_slope):
                continue
            if max_term_slope is not None and (obs.term_slope_30_90 is None or obs.term_slope_30_90 > max_term_slope):
                continue
            if liquidity_filter and liquidity_filter != "all":
                liq_reg = (liquidity_regime_by_date or {}).get(obs.valuation_date)
                if not _matches_liquidity_filter(liq_reg, liquidity_filter):
                    continue

            if prices[entry] is None:
                skipped_entry += 1
                continue
            last_entry = entry
            entries[entry] += 1
            end = entry + h
            # Each active lot contributes exactly one close-to-close return per session.
            # Do not discard earlier P&L or reweight other lots based on future missing data.
            for j in range(entry + 1, min(end + 1, len(sessions))):
                if prices[j] is None:
                    first_gap = min(first_gap, j)
                    skipped_path += 1
                    break
                daily[j].append(sign * (prices[j] / prices[j - 1] - 1.0))
            else:
                if end >= len(sessions):
                    open_positions += 1
                    continue
                ret = sign * (prices[end] / prices[entry] - 1.0) * 100.0
                rets.append(ret)
                iv = _change(marks[sessions[entry]], marks[sessions[end]], "atm_iv", 100.0)
                if iv is not None:
                    iv_chgs.append(iv)
                trades.append({
                    "symbol": sym, "signal_date": day, "entry_date": sessions[entry],
                    "exit_date": sessions[end], "entry_price": prices[entry], "exit_price": prices[end],
                    "return_pct": round(ret, 2), "iv_change_vol": round(iv, 2) if iv is not None else None,
                })

    curve, daily_returns = [], []
    equity = peak = 100.0
    max_dd = 0.0
    status = "no_entries" if not entries else "complete"
    for j in range(min(entries, default=len(sessions)), len(sessions)):
        if j == first_gap:
            status = "missing_mark"
            break
        active = daily.get(j, [])
        # Cash earns zero on idle sessions. The initial point is the entry mark.
        ret = statistics.fmean(active) if active else 0.0
        if curve:
            daily_returns.append(ret)
        equity *= 1.0 + ret
        peak = max(peak, equity)
        dd = (equity / peak - 1.0) * 100.0
        max_dd = min(max_dd, dd)
        curve.append({
            "date": sessions[j], "equity": round(equity, 4),
            "trade_return_pct": round(ret * 100.0, 6), "signals_count": entries.get(j, 0),
            "active_positions": len(active), "drawdown_pct": round(dd, 4),
        })
        if equity <= 0:
            status = "insolvent"
            break

    sharpe = None
    if status == "complete" and len(daily_returns) >= 5:
        vol = statistics.stdev(daily_returns)
        if vol > 1e-12:
            sharpe = round(statistics.fmean(daily_returns) / vol * math.sqrt(252.0), 2)
    wins = [r for r in rets if r > 0]
    gross_loss = -sum(r for r in rets if r < 0)
    return {
        "samples": len(rets), "signal_days": len(entries),
        "skipped_missing_entry": skipped_entry, "skipped_missing_path": skipped_path,
        "open_positions": open_positions, "equity_status": status,
        "equity_gap_date": sessions[first_gap] if status == "missing_mark" else None,
        "avg_return_pct": round(statistics.fmean(rets), 2) if rets else None,
        "median_return_pct": round(statistics.median(rets), 2) if rets else None,
        "win_rate_pct": round(len(wins) / len(rets) * 100, 1) if rets else None,
        "profit_factor": round(sum(wins) / gross_loss, 2) if gross_loss > 0 else None,
        "sharpe_approx": sharpe,
        "max_equity_drawdown_pct": round(max_dd, 2) if daily_returns and status == "complete" else None,
        "avg_iv_change_vol": round(statistics.fmean(iv_chgs), 2) if iv_chgs else None,
        "equity_curve": curve,
        "recent_trades": sorted(trades, key=lambda t: t["entry_date"], reverse=True)[:30],
    }
