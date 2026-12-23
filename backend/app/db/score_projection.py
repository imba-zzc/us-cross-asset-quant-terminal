"""Derive skew scores and IV Rank from raw observations, including partial snapshots.

A transaction-local projection avoids rewriting history on a settings change. No
persisted, unversioned score or classification is used as an input.
"""
from __future__ import annotations

import json
import logging
import math
from bisect import bisect_left, insort
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from sqlalchemy import event
from sqlalchemy.orm import Session, load_only

from ..analytics.scoring import (
    calculate_cross_sectional_percentiles, calculate_iv_rank, calculate_skew_rank, classify_iv_rank, classify_skew_score,
)
from ..analytics.volatility_metrics import classify_joint_regime
from ..config import settings
from ..models.dashboard import TickerSkewRecord
from .models import OptionSkewRecordDB as Row

MOCK_PROVIDER_PREFIX = "MockProvider"
WINDOW_DAYS = 365
logger = logging.getLogger(__name__)


def _ranges(config):
    """Capture the actual inputs so in-place edits invalidate a cached policy."""
    ranges = {}
    if not isinstance(config, dict):
        return ranges
    for sym, bounds in config.items():
        try:
            low, high = float(bounds["low"]), float(bounds["high"])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if math.isfinite(low) and math.isfinite(high):
            ranges[sym] = (low, high)
    return ranges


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
    iv_min: float
    iv_max: float
    iv_padding: float
    iv_ranges: dict[str, tuple[float, float]]
    skew_ranges: dict[str, tuple[float, float]]

    def valid_iv(self, iv):
        return iv is not None and math.isfinite(iv) and self.iv_min <= iv <= self.iv_max

    @classmethod
    def current(cls):
        snapshot = settings.model_copy()
        return cls(snapshot.SKEW_SCORE_METHOD, snapshot.SCORE_LOW_MAX, snapshot.SCORE_HIGH_MIN,
                   snapshot.IV_RANK_LOW_MAX, snapshot.IV_RANK_HIGH_MIN,
                   snapshot.MIN_HISTORY_FOR_ROLLING_52W, snapshot.SKEW_HISTORY_LIMIT_VOL,
                   snapshot.SKEW_BASELINE_PADDING_VOL, snapshot.IV_HISTORY_MIN,
                   snapshot.IV_HISTORY_MAX, snapshot.IV_BASELINE_PADDING,
                   _ranges(snapshot.iv_ranges), _ranges(snapshot.skew_ranges))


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
        baseline = policy.skew_ranges.get(sym)
        if not baseline:
            return SkewScores(percentile)
        lo, hi = baseline
        if raw < lo:
            lo = round(raw - policy.padding, 1)
        if raw > hi:
            hi = round(raw + policy.padding, 1)
        source = "config_baseline"
    return SkewScores(percentile, calculate_skew_rank(raw, lo, hi), round(lo, 2), round(hi, 2), source)


@dataclass(frozen=True, slots=True)
class IVScore:
    rank: Optional[float] = None
    low: Optional[float] = None
    high: Optional[float] = None
    source: Optional[str] = None


NO_IV = IVScore()


def _iv_score(sym, iv, history, policy):
    if len(history) >= policy.min_history:
        lo, hi = history[0], history[-1]
        source = "db_rolling_52w"
    else:
        baseline = policy.iv_ranges.get(sym)
        if not baseline or not 0 < baseline[0] < baseline[1]:
            return NO_IV
        lo, hi = baseline
        if iv < lo:
            lo = round(iv * (1 - policy.iv_padding), 4)
        if iv > hi:
            hi = round(iv * (1 + policy.iv_padding), 4)
        source = "config_baseline"
    # Use raw extrema for the rank (including flat windows), round only the reported bounds.
    return IVScore(calculate_iv_rank(iv, lo, hi), round(lo, 4), round(hi, 4), source)


class _Window:
    def __init__(self):
        self.queue = deque()
        self.ordered = []

    def advance(self, ordinal, value):
        while self.queue and self.queue[0][0] < ordinal - WINDOW_DAYS:
            _, old = self.queue.popleft()
            self.ordered.pop(bisect_left(self.ordered, old))
        if value is not None:
            self.queue.append((ordinal, value))
            insort(self.ordered, value)
        return self.ordered


class ScoreBook:
    def __init__(self, policy: ScorePolicy, rows, only_date=None):
        self.policy = policy
        self.pairs = {}
        self.iv_scores = {}
        # Build the cross-section before filtering for a single ticker or sector.
        daily = defaultdict(dict)
        self.mixed = set()
        last_seen = defaultdict(dict)
        for day, sym, raw, iv, method in rows:
            daily[day][sym] = (raw, iv, method)
        skew_windows, iv_windows = defaultdict(_Window), defaultdict(_Window)
        for day in sorted(daily):
            ordinal = date.fromisoformat(day).toordinal()
            emit = only_date is None or day == only_date
            values = {sym: raw for sym, (raw, _, _) in daily[day].items()
                      if raw is not None and math.isfinite(raw)}
            percentiles = calculate_cross_sectional_percentiles(values) if emit else {}
            for sym, (raw, iv, method) in daily[day].items():
                last_seen[sym][method] = ordinal
                mixed = any(other != method and when >= ordinal - WINDOW_DAYS
                            for other, when in last_seen[sym].items())
                if emit and mixed:
                    self.mixed.add((day, sym))
                # Config baselines predate constant maturity and only describe single expiries.
                single = method == "single_expiry"
                key = sym, method
                if sym in values:
                    history = skew_windows[key].advance(ordinal, raw if abs(raw) <= policy.limit else None)
                    if emit:
                        self.pairs[day, sym] = (
                            SkewScores(percentiles[sym]) if mixed or (not single and len(history) < policy.min_history)
                            else _pair(sym, raw, percentiles[sym], history, policy))
                if policy.valid_iv(iv):
                    history = iv_windows[key].advance(ordinal, iv)
                    if emit and not mixed and (single or len(history) >= policy.min_history):
                        self.iv_scores[day, sym] = _iv_score(sym, iv, history, policy)

    def iv_rank(self, day, symbol):
        return self.iv_scores.get((day, symbol), NO_IV).rank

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
        iv = self.iv_scores.get(key, NO_IV) if record.status == "valid" else NO_IV
        record.iv_rank, record.iv_52w_low, record.iv_52w_high = iv.rank, iv.low, iv.high
        record.range_source = iv.source
        record.classification = classify_skew_score(record.skew_score, p.low, p.high)
        record.iv_classification = classify_iv_rank(record.iv_rank, p.iv_low, p.iv_high)
        record.regime_key = classify_joint_regime(record.skew_score, record.iv_rank,
                                                  p.low, p.high, p.iv_low, p.iv_high)
        warning = "insufficient_history_for_skew_rank"
        record.warnings = [w for w in record.warnings if w not in (
            warning, "insufficient_history_for_iv_rank", "invalid_atm_iv", "mixed_term_methods")]
        if key in self.mixed:
            record.warnings.append("mixed_term_methods")
        if record.status == "valid" and iv.rank is None:
            record.warnings.append("insufficient_history_for_iv_rank" if p.valid_iv(record.atm_iv)
                                   else "invalid_atm_iv")
        if record.status == "valid" and p.method == "52w_rank" and pair.rank is None:
            record.warnings.append(warning)
        return record


def _raw(db):
    return db.query(Row.valuation_date, Row.symbol, Row.raw_put_skew_vol_points, Row.atm_iv, Row.term_method).filter(
        Row.status == "valid", ~Row.provider.startswith(MOCK_PROVIDER_PREFIX)
    )


@event.listens_for(Session, "after_flush")
def _invalidate_flushed(db, _context):
    if "skew_book" in db.info and any(isinstance(r, Row) for group in (db.new, db.dirty, db.deleted) for r in group):
        db.info.pop("skew_book", None)


@event.listens_for(Session, "do_orm_execute")
def _invalidate_bulk_write(state):
    if "skew_book" in state.session.info and not state.is_select:
        state.session.info.pop("skew_book", None)


def score_book(db: Session) -> ScoreBook:
    # SessionLocal is request-scoped. A commit/rollback (including upsert_records)
    # changes the transaction and therefore invalidates this memoized projection.
    policy = ScorePolicy.current()
    cached = db.info.get("skew_book")
    transaction = db.get_nested_transaction() or db.get_transaction()
    pending_flush = db.autoflush and bool(db.new or db.dirty or db.deleted)
    if cached and not pending_flush and cached[0] is transaction and cached[1].policy == policy:
        return cached[1]
    book = ScoreBook(policy, _raw(db))
    db.info["skew_book"] = (db.get_nested_transaction() or db.get_transaction(), book)
    return book


def score_incoming(db: Optional[Session], records, day: str, merge_existing: bool) -> ScoreBook:
    """Overlay pending observations before ranking, replacing any previous same-day rows."""
    if any(r.valuation_date != day for r in records):
        raise ValueError("Scoring requires one valuation date per batch")
    incoming = {r.symbol: r for r in records}
    rows = []
    if db is not None:
        start = (date.fromisoformat(day) - timedelta(days=WINDOW_DAYS)).isoformat()
        query = _raw(db).filter(Row.valuation_date.between(start, day))
        if merge_existing:
            query = query.filter((Row.symbol.in_(list(incoming))) | (Row.valuation_date == day))
        else:
            query = query.filter(Row.symbol.in_(list(incoming)))
        rows = [r for r in query if r.valuation_date != day or r.symbol not in incoming]
    rows.extend((day, r.symbol, r.raw_put_skew_vol_points, r.atm_iv, r.term_method)
                for r in incoming.values() if r.status == "valid"
                and (db is None or not r.provider.startswith(MOCK_PROVIDER_PREFIX)))
    return ScoreBook(ScorePolicy.current(), rows, only_date=day)


def rescore_diagnostics(db: Session, start=None, end=None, *, dry_run=False) -> int:
    """Explicit offline maintenance only. Never round-trip option evidence through a DTO."""
    query = db.query(Row).filter(~Row.provider.startswith(MOCK_PROVIDER_PREFIX))
    if start:
        query = query.filter(Row.valuation_date >= start)
    if end:
        query = query.filter(Row.valuation_date <= end)
    if dry_run:
        return query.count()
    book = score_book(db)
    count = 0
    for row in query.options(load_only(Row.valuation_date, Row.symbol, Row.atm_iv, Row.status, Row.warnings)):
        # A damaged legacy warning payload is independent of the scalar inputs.
        # Keep the original text intact if it cannot be updated safely.
        try:
            warnings = json.loads(row.warnings or "[]")
        except (ValueError, TypeError):
            warnings = None
        intact = isinstance(warnings, list) and all(isinstance(w, str) for w in warnings)
        rec = book.apply(TickerSkewRecord(
            valuation_date=row.valuation_date, symbol=row.symbol, atm_iv=row.atm_iv,
            status=row.status, warnings=warnings if intact else [],
        ))
        for name in ("skew_52w_low", "skew_52w_high", "skew_score", "historical_percentile_1y",
                     "classification", "iv_rank", "iv_classification", "iv_52w_low", "iv_52w_high",
                     "range_source"):
            setattr(row, name, getattr(rec, name))
        if intact:
            if rec.warnings != warnings:
                row.warnings = json.dumps(rec.warnings)
        else:
            logger.warning("Preserving malformed warnings for %s %s", row.symbol, row.valuation_date)
        count += 1
    return count
