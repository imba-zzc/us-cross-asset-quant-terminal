"""Derive both skew scores from raw observations, including legacy and partial snapshots.

A transaction-local projection avoids rewriting history on a settings change. No
persisted, unversioned score or classification is used as an input.
"""
from __future__ import annotations

import math
from bisect import bisect_left, insort
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from ..analytics.scoring import (
    calculate_cross_sectional_percentiles, calculate_skew_rank, classify_iv_rank, classify_skew_score,
)
from ..analytics.volatility_metrics import classify_joint_regime
from ..config import settings
from ..models.dashboard import TickerSkewRecord
from .models import OptionSkewRecordDB as Row

MOCK_PROVIDER_PREFIX = "MockProvider"


@dataclass(frozen=True)
class ScorePolicy:
    method: str
    low: float
    high: float
    iv_low: float
    iv_high: float
    min_history: int
    limit: float
    padding: float

    @classmethod
    def current(cls):
        snapshot = settings.model_copy()
        return cls(snapshot.SKEW_SCORE_METHOD, snapshot.SCORE_LOW_MAX, snapshot.SCORE_HIGH_MIN,
                   snapshot.IV_RANK_LOW_MAX, snapshot.IV_RANK_HIGH_MIN,
                   snapshot.MIN_HISTORY_FOR_ROLLING_52W, snapshot.SKEW_HISTORY_LIMIT_VOL,
                   snapshot.SKEW_BASELINE_PADDING_VOL)


@dataclass(frozen=True)
class SkewScores:
    percentile: Optional[float] = None
    rank: Optional[float] = None
    low: Optional[float] = None
    high: Optional[float] = None
    source: Optional[str] = None


EMPTY = SkewScores()


def _pair(sym, raw, percentile, history, policy):
    if len(history) >= policy.min_history:
        lo = min(round(history[0], 2), raw)
        hi = max(round(history[-1], 2), raw)
        source = "db_rolling_52w"
    else:
        baseline = settings.skew_ranges.get(sym, {})
        if "low" not in baseline or "high" not in baseline:
            return SkewScores(percentile)
        lo, hi = float(baseline["low"]), float(baseline["high"])
        if raw < lo:
            lo = round(raw - policy.padding, 1)
        if raw > hi:
            hi = round(raw + policy.padding, 1)
        source = "config_baseline"
    return SkewScores(percentile, calculate_skew_rank(raw, lo, hi), round(lo, 2), round(hi, 2), source)


class ScoreBook:
    def __init__(self, policy: ScorePolicy, rows, only_date=None):
        self.policy = policy
        self.pairs = {}
        # Build the cross-section before filtering for a single ticker or sector.
        daily = defaultdict(dict)
        for day, sym, raw in rows:
            if raw is not None and math.isfinite(raw):
                daily[day][sym] = raw
        queues, ordered = defaultdict(deque), defaultdict(list)
        for day in sorted(daily):
            ordinal = date.fromisoformat(day).toordinal()
            values = daily[day]
            emit = only_date is None or day == only_date
            percentiles = calculate_cross_sectional_percentiles(values) if emit else {}
            for sym, raw in values.items():
                window, history = queues[sym], ordered[sym]
                while window and window[0][0] < ordinal - 365:
                    _, old = window.popleft()
                    history.pop(bisect_left(history, old))
                if abs(raw) <= policy.limit:
                    window.append((ordinal, raw))
                    insort(history, raw)
                if emit:
                    self.pairs[day, sym] = _pair(sym, raw, percentiles[sym], history, policy)

    def score(self, day, symbol):
        pair = self.pairs.get((day, symbol), EMPTY)
        return pair.percentile if self.policy.method == "cross_sectional_percentile" else pair.rank

    def apply(self, record: TickerSkewRecord):
        p = self.policy
        key = (record.valuation_date, record.symbol)
        pair = self.pairs.get(key, EMPTY) if record.status == "valid" else EMPTY
        record.skew_score_method = p.method
        record.cross_sectional_percentile = pair.percentile
        record.skew_rank_52w = pair.rank
        record.skew_52w_low, record.skew_52w_high = pair.low, pair.high
        record.skew_range_source = pair.source
        record.historical_percentile_1y = pair.rank if pair.source == "db_rolling_52w" else None
        record.skew_score = self.score(*key) if record.status == "valid" else None
        if record.status != "valid":
            record.iv_rank = None
        record.classification = classify_skew_score(record.skew_score, p.low, p.high)
        record.iv_classification = classify_iv_rank(record.iv_rank, p.iv_low, p.iv_high)
        record.regime_key = classify_joint_regime(record.skew_score, record.iv_rank,
                                                  p.low, p.high, p.iv_low, p.iv_high)
        warning = "insufficient_history_for_skew_rank"
        record.warnings = [w for w in record.warnings if w != warning]
        if record.status == "valid" and p.method == "52w_rank" and pair.rank is None:
            record.warnings.append(warning)
        return record


def _raw(db):
    return db.query(Row.valuation_date, Row.symbol, Row.raw_put_skew_vol_points).filter(
        Row.status == "valid", ~Row.provider.startswith(MOCK_PROVIDER_PREFIX)
    )


def score_book(db: Session) -> ScoreBook:
    # SessionLocal is request-scoped. A commit/rollback (including upsert_records)
    # changes the transaction and therefore invalidates this memoized projection.
    policy = ScorePolicy.current()
    cached = db.info.get("skew_book")
    if cached and cached[0] is db.get_transaction() and cached[1].policy == policy:
        return cached[1]
    book = ScoreBook(policy, _raw(db))
    db.info["skew_book"] = (db.get_transaction(), book)
    return book


def score_incoming(db: Optional[Session], records, day: str, merge_existing: bool) -> ScoreBook:
    """Overlay pending observations before ranking, replacing any previous same-day rows."""
    incoming = {r.symbol for r in records}
    rows = []
    if db is not None:
        start = (date.fromisoformat(day) - timedelta(days=365)).isoformat()
        query = _raw(db).filter(Row.valuation_date.between(start, day))
        if merge_existing:
            query = query.filter((Row.symbol.in_(incoming)) | (Row.valuation_date == day))
        else:
            query = query.filter(Row.symbol.in_(incoming))
        rows = [(d, sym, raw) for d, sym, raw in query if d != day or sym not in incoming]
    rows.extend((day, r.symbol, r.raw_put_skew_vol_points) for r in records if r.status == "valid")
    return ScoreBook(ScorePolicy.current(), rows, only_date=day)
