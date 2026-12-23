from __future__ import annotations
import datetime
import json
from pydantic import TypeAdapter
from ..models.dashboard import TermInput

import logging
from typing import Dict, List, Optional
from sqlalchemy.orm import Session, defer
from sqlalchemy import desc, tuple_
from .models import OptionSkewRecordDB
from .score_projection import MOCK_PROVIDER_PREFIX, WINDOW_DAYS, ScorePolicy, score_book
from ..config import settings
from ..analytics.quality import finite_or_none, parse_smile, smile_source as classify_smile, valid_term, source_check
from ..models.dashboard import TickerSkewRecord, OptionContractSummary
from ..analytics.volatility_surface import verified_term_cache
from ..analytics.volatility_metrics import (
    calculate_butterfly_25d,
    calculate_implied_move,
    calculate_normalized_skew,
)

logger = logging.getLogger(__name__)
_TERM_INPUTS = TypeAdapter(list[TermInput])



def _is_not_mock_filter():
    return ~OptionSkewRecordDB.provider.startswith(MOCK_PROVIDER_PREFIX)


def encode_chains(chains):
    import zlib
    return zlib.compress(json.dumps([c.model_dump() for c in chains], allow_nan=False,
                                    separators=(",", ":")).encode()) if chains else None


def decode_chains(blob):
    import zlib
    from ..models.dashboard import Chain
    if not blob:
        return []
    try:
        payload = json.loads(zlib.decompress(blob))
        if not isinstance(payload, list):
            raise ValueError("Expected a list of expiration slices")
    except (ValueError, TypeError, zlib.error):
        logger.warning("Unreadable option chain cache, repair needed")
        return []
    # One malformed maturity must not downgrade an independently readable one.
    chains = []
    for item in payload:
        try:
            chains.append(Chain.model_validate(item))
        except (ValueError, TypeError):
            logger.warning("Unreadable option chain slice, repair needed")
    return chains


def record_to_db(r: TickerSkewRecord) -> OptionSkewRecordDB:
    return OptionSkewRecordDB(
        symbol=r.symbol,
        valuation_date=r.valuation_date,
        underlying_price=r.underlying_price,
        underlying_price_source=r.underlying_price_source,
        term_method=r.term_method,
        term_inputs_json=_TERM_INPUTS.dump_json(r.term_inputs).decode() if r.term_inputs else None,
        expiration=r.expiration,
        dte=r.dte,
        risk_free_rate=r.risk_free_rate,
        rate_source=r.rate_source,
        implied_forward=r.implied_forward,
        implied_carry=r.implied_carry,
        put_25d_iv=r.put_25d_iv,
        put_25d_delta=r.put_25d_delta,
        call_25d_iv=r.call_25d_iv,
        call_25d_delta=r.call_25d_delta,
        atm_iv=r.atm_iv,
        atm_method=r.atm_method,
        raw_put_skew=r.raw_put_skew,
        raw_put_skew_vol_points=r.raw_put_skew_vol_points,
        skew_score=r.skew_score,
        historical_percentile_1y=r.historical_percentile_1y,
        classification=r.classification,
        skew_52w_low=r.skew_52w_low,
        skew_52w_high=r.skew_52w_high,
        iv_rank=r.iv_rank,
        iv_classification=r.iv_classification,
        iv_52w_low=r.iv_52w_low,
        iv_52w_high=r.iv_52w_high,
        iv_90d=r.iv_90d,
        term_slope_30_90=r.term_slope_30_90,
        term_expiration=r.term_expiration,
        term_dte=r.term_dte,
        range_source=r.range_source,
        butterfly_25d_vol_points=r.butterfly_25d_vol_points,
        normalized_skew=r.normalized_skew,
        put_volume=r.put_volume,
        call_volume=r.call_volume,
        put_call_volume_ratio=r.put_call_volume_ratio,
        chains_v2=encode_chains(r.chains) if not r.provider.startswith(MOCK_PROVIDER_PREFIX) else None,
        smile_points_json=json.dumps([p.model_dump() for p in r.smile_points]) if r.smile_points and r.smile_source != "3pt_anchor" else None,
        iv_method=r.iv_method,
        delta_method=r.delta_method,
        carry_method=r.carry_method,
        status=r.status,
        warnings=json.dumps(r.warnings),
        forward_sample_count=r.forward_sample_count,
        forward_dispersion=r.forward_dispersion,
        put_contract_details_json=r.put_contract_details.model_dump_json(exclude={"term_inputs"}) if r.put_contract_details else None,
        call_contract_details_json=r.call_contract_details.model_dump_json(exclude={"term_inputs"}) if r.call_contract_details else None,
        provider=r.provider,
    )


def db_to_record(row: OptionSkewRecordDB) -> TickerSkewRecord:
    warnings: List[str] = []
    if row.warnings:
        try:
            saved = json.loads(row.warnings)
            if not isinstance(saved, list) or not all(isinstance(w, str) for w in saved):
                raise ValueError("Expected a warning list")
            warnings = saved
        except (ValueError, TypeError):
            warnings.append("unreadable_snapshot_warnings")

    try:
        inputs = _TERM_INPUTS.validate_json(row.term_inputs_json or "[]")
    except ValueError:
        inputs = []
        warnings.append("unreadable_term_inputs")

    put_details = None
    if row.put_contract_details_json:
        try:
            put_details = OptionContractSummary.model_validate_json(row.put_contract_details_json)
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            warnings.append("invalid_put_evidence")
            logger.debug("Could not parse put_contract_details for %s: %s", row.symbol, type(e).__name__)

    call_details = None
    if row.call_contract_details_json:
        try:
            call_details = OptionContractSummary.model_validate_json(row.call_contract_details_json)
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            warnings.append("invalid_call_evidence")
            logger.debug("Could not parse call_contract_details for %s: %s", row.symbol, type(e).__name__)

    for wing in (put_details, call_details):
        if wing:
            wing.term_inputs = inputs

    if row.status == "valid":
        anomaly, _ = source_check(row)
        if anomaly and anomaly not in warnings:
            warnings.append(anomaly)
    term_ok = row.status == "valid" and valid_term(row)
    if row.status == "valid" and not term_ok:
        code = "inconsistent_term" if row.iv_90d is not None else "term_90d_unavailable"
        if code not in warnings:
            warnings.append(code)
    smile_points = parse_smile(row.smile_points_json)
    smile_source = classify_smile(smile_points)
    if row.status == "valid" and smile_source != "full_chain_smile" and "incomplete_smile" not in warnings:
        warnings.append("incomplete_smile")
    if term_ok and "term_90d_unavailable" in warnings:
        warnings.remove("term_90d_unavailable")
    if smile_source == "full_chain_smile" and "incomplete_smile" in warnings:
        warnings.remove("incomplete_smile")
    # Historical anchors still have dedicated ATM/25Δ fields. Never invent
    # strikes/deltas, or persist a display approximation as a traded smile.

    # Compute derived metrics on-the-fly for existing historical DB rows when not yet stored
    atm_iv = finite_or_none(row.atm_iv)
    raw_skew = finite_or_none(row.raw_put_skew)
    bf_25d = finite_or_none(row.butterfly_25d_vol_points)
    if bf_25d is None:
        bf_25d = calculate_butterfly_25d(row.put_25d_iv, row.call_25d_iv, atm_iv)

    norm_skew = finite_or_none(row.normalized_skew)
    if norm_skew is None:
        norm_skew = calculate_normalized_skew(raw_skew, atm_iv)

    spot = finite_or_none(row.underlying_price)
    imp_pct, imp_usd = calculate_implied_move(spot, atm_iv, row.dte)
    meta = settings.ticker_metadata.get(row.symbol, {})

    return TickerSkewRecord(
        symbol=row.symbol,
        valuation_date=row.valuation_date,
        underlying_price=spot,
        underlying_price_source=row.underlying_price_source,
        term_method=row.term_method or "single_expiry",
        term_inputs=inputs,
        expiration=row.expiration,
        dte=row.dte,
        risk_free_rate=row.risk_free_rate,
        rate_source=row.rate_source,
        implied_forward=row.implied_forward,
        implied_carry=row.implied_carry,
        put_25d_iv=row.put_25d_iv,
        put_25d_delta=row.put_25d_delta,
        call_25d_iv=row.call_25d_iv,
        call_25d_delta=row.call_25d_delta,
        atm_iv=atm_iv,
        atm_method=row.atm_method,
        raw_put_skew=raw_skew,
        raw_put_skew_vol_points=finite_or_none(row.raw_put_skew_vol_points),
        iv_90d=row.iv_90d if term_ok else None,
        term_slope_30_90=row.term_slope_30_90 if term_ok else None,
        term_expiration=row.term_expiration if term_ok else None,
        term_dte=row.term_dte if term_ok else None,
        butterfly_25d_vol_points=bf_25d,
        normalized_skew=norm_skew,
        implied_move_pct=imp_pct,
        implied_move_usd=imp_usd,
        put_volume=getattr(row, "put_volume", None),
        call_volume=getattr(row, "call_volume", None),
        put_call_volume_ratio=getattr(row, "put_call_volume_ratio", None),
        smile_points=smile_points,
        smile_source=smile_source,
        sector=meta.get("sector"),
        iv_method=row.iv_method,
        delta_method=row.delta_method,
        carry_method=row.carry_method,
        status=row.status,
        warnings=warnings,
        put_contract_details=put_details,
        call_contract_details=call_details,
        forward_sample_count=row.forward_sample_count,
        forward_dispersion=row.forward_dispersion,
        provider=row.provider,
    )


def upsert_records(db: Session, records: List[TickerSkewRecord], *, only_missing: bool = False) -> None:
    if not records:
        return
    # With autoflush disabled, duplicate keys in one batch could otherwise be
    # inserted twice. Match the last-version overlay used for scoring.
    pending = {(r.symbol, r.valuation_date): r for r in records}
    keys = list(pending)
    # Two bind parameters per key, below even the older SQLite limit of 999.
    batch_size = 400
    key_columns = tuple_(OptionSkewRecordDB.symbol, OptionSkewRecordDB.valuation_date)
    for offset in range(0, len(keys), batch_size):
        batch = keys[offset:offset + batch_size]
        existing = db.query(OptionSkewRecordDB).filter(key_columns.in_(batch))
        by_key = {(r.symbol, r.valuation_date): r for r in existing}
        _merge_records(db, ((pending[k], by_key.get(k)) for k in batch), only_missing)
    db.commit()


def _merge_records(db, pairs, only_missing):
    for rec, existing in pairs:
        db_item = record_to_db(rec)
        if existing:
            # Another writer may have filled the gap while the provider was busy.
            # A failed retry must not erase a usable mark or a completed chain.
            if only_missing and not existing.provider.startswith(MOCK_PROVIDER_PREFIX):
                if existing.status == "valid" or (db_item.status != "valid" and existing.underlying_price is not None):
                    continue
            # A lightweight refresh or an offline rescore must not erase a
            # previously observed surface for the same pricing inputs.
            if (existing.status == db_item.status == "valid" and existing.provider == db_item.provider
                    and all(getattr(existing, k) == getattr(db_item, k) for k in (
                        "term_method", "term_inputs_json", "expiration", "underlying_price", "risk_free_rate", "implied_carry", "atm_iv"))):
                if existing.chains_v2:
                    incoming = [c for c in rec.chains if c.quotes]
                    replaced = {c.expiration for c in incoming}
                    retained = [c for c in decode_chains(existing.chains_v2) if c.expiration not in replaced]
                    db_item.chains_v2 = encode_chains(retained + incoming)
                if valid_term(existing) and not valid_term(db_item):
                    # A lightweight refresh preserves the term. After a failed
                    # fetch, only retain a benchmark backed by verified pairs.
                    prior = db_to_record(existing)
                    prior.chains = decode_chains(db_item.chains_v2)
                    if "term_90d_unavailable" not in rec.warnings or verified_term_cache(prior):
                        for k in ("iv_90d", "term_slope_30_90", "term_expiration", "term_dte"):
                            setattr(db_item, k, getattr(existing, k))
                if (classify_smile(parse_smile(existing.smile_points_json)) == "full_chain_smile"
                        and classify_smile(parse_smile(db_item.smile_points_json)) != "full_chain_smile"):
                    db_item.smile_points_json = existing.smile_points_json
            existing.underlying_price = db_item.underlying_price
            existing.underlying_price_source = db_item.underlying_price_source
            existing.term_method = db_item.term_method
            existing.term_inputs_json = db_item.term_inputs_json
            existing.expiration = db_item.expiration
            existing.dte = db_item.dte
            existing.risk_free_rate = db_item.risk_free_rate
            existing.rate_source = db_item.rate_source
            existing.implied_forward = db_item.implied_forward
            existing.implied_carry = db_item.implied_carry
            existing.carry_method = db_item.carry_method
            existing.put_25d_iv = db_item.put_25d_iv
            existing.put_25d_delta = db_item.put_25d_delta
            existing.call_25d_iv = db_item.call_25d_iv
            existing.call_25d_delta = db_item.call_25d_delta
            existing.atm_iv = db_item.atm_iv
            existing.atm_method = db_item.atm_method
            existing.raw_put_skew = db_item.raw_put_skew
            existing.raw_put_skew_vol_points = db_item.raw_put_skew_vol_points
            existing.skew_score = db_item.skew_score
            existing.historical_percentile_1y = db_item.historical_percentile_1y
            existing.classification = db_item.classification
            existing.skew_52w_low = db_item.skew_52w_low
            existing.skew_52w_high = db_item.skew_52w_high
            existing.iv_rank = db_item.iv_rank
            existing.iv_classification = db_item.iv_classification
            existing.iv_52w_low = db_item.iv_52w_low
            existing.iv_52w_high = db_item.iv_52w_high
            existing.iv_90d = db_item.iv_90d
            existing.term_slope_30_90 = db_item.term_slope_30_90
            existing.term_expiration = db_item.term_expiration
            existing.term_dte = db_item.term_dte
            existing.range_source = db_item.range_source
            existing.butterfly_25d_vol_points = db_item.butterfly_25d_vol_points
            existing.normalized_skew = db_item.normalized_skew
            existing.put_volume = db_item.put_volume
            existing.call_volume = db_item.call_volume
            existing.put_call_volume_ratio = db_item.put_call_volume_ratio
            existing.chains_v2 = db_item.chains_v2
            existing.smile_points_json = db_item.smile_points_json
            existing.status = db_item.status
            existing.warnings = db_item.warnings
            existing.forward_sample_count = db_item.forward_sample_count
            existing.forward_dispersion = db_item.forward_dispersion
            existing.put_contract_details_json = db_item.put_contract_details_json
            existing.call_contract_details_json = db_item.call_contract_details_json
            existing.provider = db_item.provider
        else:
            db.add(db_item)


def get_latest_valuation_date(db: Session, exclude_mock: bool = True) -> Optional[str]:
    """A rejected snapshot must never silently roll the portfolio back a session."""
    q_any = db.query(OptionSkewRecordDB.valuation_date)
    if exclude_mock:
        q_any = q_any.filter(_is_not_mock_filter())
    row = q_any.order_by(desc(OptionSkewRecordDB.valuation_date)).first()
    return row[0] if row else None


def pending_eod_symbols(db: Session, valuation_date: str, symbols: List[str]) -> List[str]:
    """Retry missing observations and fetch failures, never re-fetch a valid or rejected quote."""
    rows = db.query(OptionSkewRecordDB.symbol, OptionSkewRecordDB.status).filter(
        OptionSkewRecordDB.valuation_date == valuation_date,
        OptionSkewRecordDB.symbol.in_(symbols),
        _is_not_mock_filter(),
    )
    retryable = {"missing_underlying", "missing_rate", "processing_error", "no_option_data"}
    covered = {symbol for symbol, status in rows if status not in retryable}
    return [symbol for symbol in symbols if symbol not in covered]


def get_records_for_date(
    db: Session,
    valuation_date: str,
    exclude_mock: bool = True,
) -> List[TickerSkewRecord]:
    q = db.query(OptionSkewRecordDB).options(defer(OptionSkewRecordDB.chains_v2)).filter(
        OptionSkewRecordDB.valuation_date == valuation_date)
    if exclude_mock:
        q = q.filter(_is_not_mock_filter())
    rows = q.all()
    if not rows:
        return []
    book = score_book(db)
    return [book.apply(db_to_record(r)) for r in rows]


def get_record_for_symbol_date(
    db: Session,
    symbol: str,
    valuation_date: str,
    exclude_mock: bool = True,
    *,
    keep_term_dates: bool = False,
) -> Optional[TickerSkewRecord]:
    q = db.query(OptionSkewRecordDB).filter(
        OptionSkewRecordDB.symbol == symbol.upper(),
        OptionSkewRecordDB.valuation_date == valuation_date,
    )
    if exclude_mock:
        q = q.filter(_is_not_mock_filter())
    row = q.first()
    if not row:
        return None
    record = score_book(db).apply(db_to_record(row))
    # A rejected ATM summary must not hide contradictory expiry metadata from strict pricing.
    if keep_term_dates:
        record.term_expiration, record.term_dte = row.term_expiration, row.term_dte
    record.chains = decode_chains(row.chains_v2)
    return record


def get_symbol_history(
    db: Session,
    symbol: str,
    limit: int = 365,
    exclude_mock: bool = True,
    as_of_date: Optional[str] = None,
) -> List[TickerSkewRecord]:
    """Returns the most recent `limit` observations in ascending chronological order."""
    q = db.query(OptionSkewRecordDB).options(defer(OptionSkewRecordDB.chains_v2)).filter(
        OptionSkewRecordDB.symbol == symbol.upper())
    if exclude_mock:
        q = q.filter(_is_not_mock_filter())
    if as_of_date:
        q = q.filter(OptionSkewRecordDB.valuation_date <= as_of_date)
    rows = (
        q.order_by(desc(OptionSkewRecordDB.valuation_date))
        .limit(limit)
        .all()
    )
    rows.reverse()
    if not rows:
        return []
    book = score_book(db)
    return [book.apply(db_to_record(r)) for r in rows]


def get_available_dates(db: Session, exclude_mock: bool = True, valid_only: bool = True) -> List[str]:
    q = db.query(OptionSkewRecordDB.valuation_date)
    if valid_only:
        q = q.filter(OptionSkewRecordDB.status == "valid")
    if exclude_mock:
        q = q.filter(_is_not_mock_filter())
    rows = q.distinct().order_by(desc(OptionSkewRecordDB.valuation_date)).all()
    return [r[0] for r in rows]


def get_rolling_52w_bounds(
    db: Session,
    symbols: List[str],
    as_of_date: str,
    lookback_days: int = WINDOW_DAYS,
    min_samples: Optional[int] = None,
    exclude_mock: bool = True,
) -> Dict[str, Dict[str, float]]:
    """
    Computes empirical rolling 52-week (trailing 365 calendar days up to as_of_date)
    min/max bounds for ATM IV and Raw Put Skew (vol points) from valid DB observations.
    Only returns entries for symbols with at least `min_samples` valid historical rows.
    """
    if not symbols:
        return {}
    try:
        end_d = datetime.date.fromisoformat(as_of_date)
    except ValueError:
        return {}
    start_str = (end_d - datetime.timedelta(days=lookback_days)).isoformat()

    q = (
        db.query(
            OptionSkewRecordDB.symbol,
            OptionSkewRecordDB.term_method,
            OptionSkewRecordDB.atm_iv,
            OptionSkewRecordDB.raw_put_skew_vol_points,
        )
        .filter(
            OptionSkewRecordDB.symbol.in_(symbols),
            OptionSkewRecordDB.status == "valid",
            OptionSkewRecordDB.valuation_date >= start_str,
            OptionSkewRecordDB.valuation_date <= as_of_date,
        )
    )
    if exclude_mock:
        q = q.filter(_is_not_mock_filter())

    by_sym_iv: Dict[str, List[float]] = {}
    by_sym_skew: Dict[str, List[float]] = {}
    policy = ScorePolicy.current()
    if min_samples is None:
        min_samples = policy.min_history
    methods = {}
    for sym, method, atm_iv, skew_vol in q.all():
        methods.setdefault(sym, set()).add(method)
        if policy.valid_iv(atm_iv):
            by_sym_iv.setdefault(sym, []).append(float(atm_iv))
        if skew_vol is not None and abs(skew_vol) <= policy.limit:
            by_sym_skew.setdefault(sym, []).append(float(skew_vol))

    bounds: Dict[str, Dict[str, float]] = {}
    for sym in symbols:
        if len(methods.get(sym, ())) > 1:
            continue
        ivs = by_sym_iv.get(sym, [])
        skews = by_sym_skew.get(sym, [])
        entry: Dict[str, float] = {}
        if len(ivs) >= min_samples:
            entry["iv_low"] = round(min(ivs), 4)
            entry["iv_high"] = round(max(ivs), 4)
            entry["iv_samples"] = float(len(ivs))
        if len(skews) >= min_samples:
            entry["skew_low"] = round(min(skews), 2)
            entry["skew_high"] = round(max(skews), 2)
            entry["skew_samples"] = float(len(skews))
        if entry:
            bounds[sym] = entry

    return bounds
