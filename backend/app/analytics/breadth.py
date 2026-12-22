"""Historical risk measures use only the symbol's strictly prior observations."""

import math
from collections import Counter, defaultdict, deque
from datetime import date
from statistics import median
import numpy as np

from ..config import settings
from .market_calendar import is_us_equity_trading_day
from .quality import valid_term


def historical(value, history):
    if value is None or not math.isfinite(value) or len(history) < settings.BREADTH_MIN_HISTORY:
        return None
    a = np.asarray(history, dtype=float)
    a = a[np.isfinite(a)]
    if len(a) < settings.BREADTH_MIN_HISTORY:
        return None
    center = float(np.median(a))
    mad = float(np.median(np.abs(a - center)))
    std = float(a.std(ddof=1))
    lo, hi = float(a.min()), float(a.max())
    return dict(
        # Keep downstream shift counts and comparisons JSON-native.
        percentile=float(100 * (np.count_nonzero(a < value) + 0.5 * np.count_nonzero(a == value)) / len(a)),
        minmax=min(100, max(0, 100 * (value - lo) / (hi - lo))) if hi > lo else None,
        z=(value - float(a.mean())) / std if std else None,
        robust_z=(value - center) / (1.4826 * mad) if mad else None,
        samples=len(a),
    )


def historical_panel(rows, start):
    windows = defaultdict(deque)
    panel = defaultdict(dict)
    for row in rows:
        d, sym = row.valuation_date, row.symbol
        day = date.fromisoformat(d)
        if not is_us_equity_trading_day(day):
            continue
        emit = not start or d >= start
        if emit:
            panel[d]  # Include rejected days, even if no symbol qualifies.
        if row.status != "valid":
            continue
        sk, iv = row.raw_put_skew_vol_points, row.atm_iv
        if sk is not None and (not math.isfinite(sk) or abs(sk) > settings.SKEW_HISTORY_LIMIT_VOL):
            sk = None
        if iv is not None and (not math.isfinite(iv) or iv <= 0):
            iv = None
        item = dict(
            raw=sk, atm=iv, price=row.underlying_price, term=row.term_slope_30_90 if valid_term(row) else None
        )
        for key, value in (("skew", sk), ("iv", iv)):
            queue = windows[sym, key]
            while queue and (day - queue[0][0]).days > settings.BREADTH_WINDOW_DAYS:
                queue.popleft()
            if emit:
                item[key] = historical(value, [x for _, x in queue])
            if value is not None:
                queue.append((day, value))
        if emit:
            panel[d][sym] = item
    return panel


def aggregate(day, universe, data):
    names = sorted(set(universe))
    size = len(names)
    items = [data[s] for s in names if s in data]

    def values(key, field=None):
        return [
            i[key][field] if field else i[key]
            for i in items
            if i[key] is not None and (not field or i[key][field] is not None)
        ]

    def mid(xs, scale=1):
        return round(median(xs) * scale, 2) if xs else None

    def pct(xs, threshold, high=True):
        if not xs or len(xs) / size < settings.BREADTH_MIN_COVERAGE:
            return None
        return round(100 * sum((x >= threshold if high else x <= threshold) for x in xs) / len(xs), 1)

    skew, iv = values("skew", "percentile"), values("iv", "percentile")
    z, robust, terms = values("skew", "z"), values("skew", "robust_z"), values("term")

    def coverage(key, raw_key, eligible, field=None):
        reasons = Counter()
        for name in names:
            if name not in data:
                reasons["missing"] += 1
            elif data[name][raw_key] is None:
                reasons["invalid_or_missing_metric"] += 1
            elif key and data[name][key] is None:
                reasons["insufficient_history"] += 1
            elif field and data[name][key][field] is None:
                reasons["zero_dispersion"] += 1
        return dict(
            universe_size=size,
            valid_count=len(values(raw_key)),
            eligible_count=len(eligible),
            coverage_ratio=len(eligible) / size if size else None,
            excluded_count=size - len(eligible),
            exclusion_reasons=dict(reasons),
        )

    counts = dict(
        skew=coverage("skew", "raw", skew),
        iv=coverage("iv", "atm", iv),
        term=coverage(None, "term", terms),
        z=coverage("skew", "raw", z, "z"),
        robust_z=coverage("skew", "raw", robust, "robust_z"),
    )
    return dict(
        date=day,
        **counts["skew"],
        metrics=counts,
        iv_coverage_ratio=counts["iv"]["coverage_ratio"],
        high_skew_pct=pct(skew, settings.BREADTH_SKEW_HIGH),
        low_skew_pct=pct(skew, settings.BREADTH_SKEW_LOW, False),
        high_iv_pct=pct(iv, settings.BREADTH_IV_HIGH),
        low_iv_pct=pct(iv, settings.BREADTH_IV_LOW, False),
        skew_z_pct=pct(z, settings.BREADTH_Z_HIGH),
        robust_z_pct=pct(robust, settings.BREADTH_Z_HIGH),
        backwardation_pct=pct([int(t > 0) for t in terms], 1),
        median_skew_vol=mid(values("raw")),
        median_atm_iv_pct=mid(values("atm"), 100),
        median_historical_skew_percentile=mid(skew),
        median_historical_iv_percentile=mid(iv),
        median_minmax_rank=mid(values("skew", "minmax")),
        spy_price=data.get("SPY", {}).get("price")
    )
