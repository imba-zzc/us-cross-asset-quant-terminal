from __future__ import annotations
import datetime
import json
import logging
import math
import threading
from collections import defaultdict
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from ..analytics.advanced_vol import calculate_forward_volatility
from ..analytics.market_calendar import is_us_equity_trading_day, previous_us_trading_day
from ..analytics.option_selection import (
    select_target_expiration_candidates, order_expiration_candidates_for_fetch,
    calculate_atm_iv,
    calculate_chain_iv_and_deltas,
    filter_valid_quotes,
)
from ..analytics.pricing import year_fraction
from ..analytics.portfolio import aligned_returns, beta_and_corr, empirical_beta, mark_position, portfolio_sigma, tail_hedge
from ..analytics.quality import parity_failure, positive
from ..analytics.forward import estimate_implied_forward_and_carry
from ..config import settings
from ..db.database import SessionLocal
from ..db.models import (
    AlertHistoryDB,
    AlertRuleDB,
    OptionSkewRecordDB,
    PortfolioPositionDB,
    WatchlistGroupDB,
)
from ..db.repository import MOCK_PROVIDER_PREFIX, get_latest_valuation_date, upsert_records
from ..providers.factory import get_market_data_provider

logger = logging.getLogger(__name__)


# ==============================================================================
# 1. SQLite Persisted Multi-Group Watchlists
# ==============================================================================
def list_watchlist_groups(db: Session, *, read_only: bool = False) -> List[Dict[str, Any]]:
    rows = (
        db.query(WatchlistGroupDB)
        .order_by(WatchlistGroupDB.sort_order.asc(), WatchlistGroupDB.id.asc())
        .all()
    )
    if not rows and not read_only:
        default_row = WatchlistGroupDB(
            group_id="default",
            name="Default",
            symbols_json="[]",
            sort_order=0,
        )
        db.add(default_row)
        db.commit()
        db.refresh(default_row)
        rows = [default_row]
    out: List[Dict[str, Any]] = []
    for r in rows:
        try:
            syms = json.loads(r.symbols_json) if r.symbols_json else []
            if not isinstance(syms, list):
                raise ValueError("invalid_watchlist")
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            logger.warning("list_watchlist_groups_failed: %s", type(e).__name__)
            syms = None
        out.append(
            {
                "id": r.group_id,
                "name": r.name,
                "symbols": [str(s).upper() for s in syms if s] if syms is not None else None,
                **({"warnings": ["unreadable_watchlist"]} if syms is None else {}),
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
        )
    return out


def save_watchlist_groups(db: Session, groups: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Replaces persisted watchlist groups atomically (ensuring a 'default' group always exists)."""
    clean_groups: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, g in enumerate(groups):
        gid = str(g.get("id") or f"grp_{idx}").strip()[:64]
        if not gid or gid in seen_ids:
            continue
        seen_ids.add(gid)
        name = str(g.get("name") or gid).strip()[:80]
        raw_syms = g.get("symbols") or []
        syms = sorted({str(s).strip().upper() for s in raw_syms if str(s).strip()})
        clean_groups.append({"id": gid, "name": name, "symbols": syms, "sort_order": idx})

    if not any(g["id"] == "default" for g in clean_groups):
        clean_groups.insert(0, {"id": "default", "name": "Default", "symbols": [], "sort_order": 0})

    db.query(WatchlistGroupDB).delete()
    now = datetime.datetime.now(datetime.timezone.utc)
    for idx, g in enumerate(clean_groups):
        db.add(
            WatchlistGroupDB(
                group_id=g["id"],
                name=g["name"],
                symbols_json=json.dumps(g["symbols"]),
                sort_order=idx,
                updated_at=now,
            )
        )
    db.commit()
    return list_watchlist_groups(db)


def get_all_watchlisted_symbols(db: Session, group_id: Optional[str] = None) -> set[str]:
    groups = list_watchlist_groups(db)
    out: set[str] = set()
    for g in groups:
        if group_id and g["id"] != group_id:
            continue
        out.update(g["symbols"])
    return out


# ==============================================================================
# 2. Custom Multi-Pillar Alert Rules Engine & History
# ==============================================================================
def _serialize_alert_rule(r: AlertRuleDB) -> Dict[str, Any]:
    return {
        "id": r.id,
        "name": r.name,
        "scope": r.scope,
        "target": r.target,
        "metric": r.metric,
        "operator": r.operator,
        "threshold": r.threshold,
        "secondary_metric": r.secondary_metric,
        "secondary_operator": r.secondary_operator,
        "secondary_threshold": r.secondary_threshold,
        "severity": r.severity,
        "enabled": bool(r.enabled),
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


def list_alert_rules(db: Session) -> List[Dict[str, Any]]:
    rows = db.query(AlertRuleDB).order_by(AlertRuleDB.id.desc()).all()
    return [_serialize_alert_rule(r) for r in rows]


def create_alert_rule(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    row = AlertRuleDB(
        name=str(data["name"]).strip()[:120],
        scope=str(data.get("scope") or "universe").strip().lower(),
        target=str(data["target"]).strip().upper()
        if (data.get("target") and str(data.get("scope")).lower() in ("symbol", "cds"))
        else (str(data["target"]).strip() if data.get("target") else None),
        metric=str(data["metric"]).strip(),
        operator=str(data.get("operator") or ">=").strip(),
        threshold=float(data["threshold"]),
        secondary_metric=str(data["secondary_metric"]).strip() if data.get("secondary_metric") else None,
        secondary_operator=str(data["secondary_operator"]).strip() if data.get("secondary_operator") else None,
        secondary_threshold=float(data["secondary_threshold"]) if data.get("secondary_threshold") is not None else None,
        severity=str(data.get("severity") or "warning").strip().lower(),
        enabled=1 if data.get("enabled", True) else 0,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize_alert_rule(row)


def toggle_alert_rule(db: Session, rule_id: int, enabled: bool) -> Optional[Dict[str, Any]]:
    row = db.query(AlertRuleDB).filter(AlertRuleDB.id == rule_id).first()
    if not row:
        return None
    row.enabled = 1 if enabled else 0
    db.commit()
    db.refresh(row)
    return _serialize_alert_rule(row)


def delete_alert_rule(db: Session, rule_id: int) -> bool:
    row = db.query(AlertRuleDB).filter(AlertRuleDB.id == rule_id).first()
    if not row:
        return False
    db.delete(row)
    db.commit()
    return True


def list_alert_history(db: Session, limit: int = 50) -> List[Dict[str, Any]]:
    rows = (
        db.query(AlertHistoryDB)
        .order_by(AlertHistoryDB.triggered_at.desc(), AlertHistoryDB.id.desc())
        .limit(max(1, min(limit, 200)))
        .all()
    )
    return [
        {
            "id": r.id,
            "rule_id": r.rule_id,
            "rule_name": r.rule_name,
            "scope": r.scope,
            "target": r.target,
            "valuation_date": r.valuation_date,
            "metric_summary": r.metric_summary,
            "severity": r.severity,
            "delivered_channels": json.loads(r.delivered_channels_json) if r.delivered_channels_json else [],
            "triggered_at": r.triggered_at.isoformat() if r.triggered_at else None,
        }
        for r in rows
    ]


def _compare(val: Optional[float], op: str, threshold: float) -> bool:
    if val is None or not math.isfinite(val):
        return False
    if op == ">=":
        return val >= threshold
    if op == ">":
        return val > threshold
    if op == "<=":
        return val <= threshold
    if op == "<":
        return val < threshold
    return False


def _extract_option_metric(rec: Any, metric: str) -> Optional[float]:
    mapping = {
        "skew_score": rec.skew_score,
        "iv_rank": rec.iv_rank,
        "raw_put_skew_vol_points": rec.raw_put_skew_vol_points,
        "atm_iv_pct": (rec.atm_iv * 100.0) if rec.atm_iv is not None else None,
        "vrp_vol_points": rec.vrp_vol_points,
        "term_slope_30_90": rec.term_slope_30_90,
        "butterfly_25d_vol_points": rec.butterfly_25d_vol_points,
        "skew_score_chg_1d": rec.skew_score_chg_1d,
        "iv_rank_chg_1d": rec.iv_rank_chg_1d,
        "volume_spike_ratio": rec.volume_spike_ratio,
        "cds_5y_bps": rec.cds_5y_bps,
        "cds_change_5d_bps": rec.cds_change_5d_bps,
    }
    v = mapping.get(metric)
    return float(v) if v is not None else None


def evaluate_alert_rules(
    db: Session,
    dash: Optional[Any] = None,
    cds_dash: Optional[Any] = None,
    liq_dash: Optional[Any] = None,
    persist_history: bool = False,
    delivered_channels: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Evaluates all enabled user-defined AlertRuleDB records across Options, Watchlist, CDS,
    and Macro Liquidity snapshots. Returns structured match objects and optionally logs to AlertHistoryDB.
    """
    rules = db.query(AlertRuleDB).filter(AlertRuleDB.enabled == 1).all()
    if not rules:
        return []

    from .dashboard_service import get_dashboard_data
    from .cds_service import cds_service
    from .liquidity_service import liquidity_service

    dash_obj = dash if dash is not None else get_dashboard_data(db, force_mock=False)
    cds_obj = cds_dash if cds_dash is not None else cds_service.get_dashboard(db, lookback_days=90)
    liq_obj = liq_dash if liq_dash is not None else liquidity_service.get_dashboard(db, lookback_days=365)

    valid_opt_items = [r for r in (dash_obj.items or []) if r.status == "valid"]
    opt_by_sym = {r.symbol.upper(): r for r in valid_opt_items}
    cds_by_sym = {e.symbol.upper(): e for e in (cds_obj.entities or []) if e.par_spread_bps is not None and not e.is_stale}
    liq_by_id = {c.id: c for c in (liq_obj.indicators or []) if c.latest_value is not None}

    hits: List[Dict[str, Any]] = []
    for rule in rules:
        scope = (rule.scope or "universe").lower()
        if scope in ("universe", "watchlist", "symbol"):
            if scope == "symbol" and rule.target:
                candidates = [opt_by_sym[rule.target.upper()]] if rule.target.upper() in opt_by_sym else []
            elif scope == "watchlist":
                wl_syms = get_all_watchlisted_symbols(db, group_id=rule.target or None)
                candidates = [r for r in valid_opt_items if r.symbol.upper() in wl_syms]
            else:
                candidates = valid_opt_items

            for rec in candidates:
                v1 = _extract_option_metric(rec, rule.metric)
                if not _compare(v1, rule.operator, rule.threshold):
                    continue
                summary = f"{rule.metric}={v1:.2f} ({rule.operator} {rule.threshold:g})"
                if rule.secondary_metric and rule.secondary_operator and rule.secondary_threshold is not None:
                    v2 = _extract_option_metric(rec, rule.secondary_metric)
                    if not _compare(v2, rule.secondary_operator, rule.secondary_threshold):
                        continue
                    summary += f" & {rule.secondary_metric}={v2:.2f} ({rule.secondary_operator} {rule.secondary_threshold:g})"

                hits.append(
                    {
                        "rule_id": rule.id,
                        "rule_name": rule.name,
                        "scope": scope,
                        "target": rec.symbol,
                        "valuation_date": dash_obj.valuation_date,
                        "metric_summary": summary,
                        "severity": rule.severity,
                    }
                )

        elif scope == "cds":
            cds_cands = (
                [cds_by_sym[rule.target.upper()]]
                if (rule.target and rule.target.upper() in cds_by_sym)
                else [e for e in cds_by_sym.values() if e.category != "benchmark"]
            )
            for ent in cds_cands:
                c_map = {
                    "cds_5y_bps": ent.par_spread_bps,
                    "cds_change_5d_bps": ent.change_5d_bps,
                    "cds_change_30d_bps": ent.change_30d_bps,
                    "slope_1s5s_bps": ent.slope_1s5s_bps,
                    "spread_vs_ig_bps": ent.spread_vs_ig_bps,
                    "merton_residual_bps": ent.merton_residual_bps,
                }
                v1 = c_map.get(rule.metric)
                if not _compare(float(v1) if v1 is not None else None, rule.operator, rule.threshold):
                    continue
                summary = f"{rule.metric}={float(v1):.2f} ({rule.operator} {rule.threshold:g})"
                hits.append(
                    {
                        "rule_id": rule.id,
                        "rule_name": rule.name,
                        "scope": "cds",
                        "target": ent.symbol,
                        "valuation_date": cds_obj.as_of_date,
                        "metric_summary": summary,
                        "severity": rule.severity,
                    }
                )

        elif scope == "liquidity":
            target_id = (rule.target or "composite_stress").strip().lower()
            if target_id == "composite_stress" or rule.metric == "composite_stress":
                v1 = liq_obj.diagnosis.composite_stress_score
                label = "composite_stress"
            else:
                card = liq_by_id.get(target_id)
                v1 = card.latest_value if card else None
                label = target_id
            if _compare(float(v1) if v1 is not None else None, rule.operator, rule.threshold):
                hits.append(
                    {
                        "rule_id": rule.id,
                        "rule_name": rule.name,
                        "scope": "liquidity",
                        "target": label,
                        "valuation_date": liq_obj.as_of_date,
                        "metric_summary": f"{label}={float(v1):.2f} ({rule.operator} {rule.threshold:g})",
                        "severity": rule.severity,
                    }
                )

    if persist_history and hits:
        ch_json = json.dumps(delivered_channels or [])
        for h in hits[:30]:
            db.add(
                AlertHistoryDB(
                    rule_id=h["rule_id"],
                    rule_name=h["rule_name"],
                    scope=h["scope"],
                    target=h["target"],
                    valuation_date=h["valuation_date"],
                    metric_summary=h["metric_summary"],
                    severity=h["severity"],
                    delivered_channels_json=ch_json,
                )
            )
        db.commit()

    return hits


# ==============================================================================
# 3. Local Portfolio Holdings & Cross-Asset Risk / Tail-Hedge Overlay
# ==============================================================================
def _serialize_position(row: PortfolioPositionDB) -> Dict[str, Any]:
    return {
        "id": row.id,
        "symbol": row.symbol,
        "asset_type": row.asset_type,
        "option_type": row.option_type,
        "strike": row.strike,
        "expiration": row.expiration,
        "quantity": row.quantity,
        "avg_cost": row.avg_cost,
        "notes": row.notes,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def list_portfolio_positions(db: Session) -> List[Dict[str, Any]]:
    rows = db.query(PortfolioPositionDB).order_by(PortfolioPositionDB.id.desc()).all()
    return [_serialize_position(r) for r in rows]


def create_portfolio_position(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    asset_type = str(data.get("asset_type") or "stock").lower()
    row = PortfolioPositionDB(
        symbol=str(data["symbol"]).strip().upper(),
        asset_type=asset_type,
        option_type=str(data["option_type"]).lower() if (asset_type == "option" and data.get("option_type")) else None,
        strike=float(data["strike"]) if (asset_type == "option" and data.get("strike") is not None) else None,
        expiration=str(data["expiration"]).strip() if (asset_type == "option" and data.get("expiration")) else None,
        quantity=float(data["quantity"]),
        avg_cost=float(data["avg_cost"]) if data.get("avg_cost") is not None else None,
        notes=str(data["notes"]).strip()[:240] if data.get("notes") else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize_position(row)


def delete_portfolio_position(db: Session, position_id: int) -> bool:
    row = db.query(PortfolioPositionDB).filter(PortfolioPositionDB.id == position_id).first()
    if not row:
        return False
    db.delete(row)
    db.commit()
    return True


def _empirical_beta_and_corr(sym_prices, spy_prices):
    """Compatibility helper for paired, already day-aligned series."""
    if len(sym_prices) != len(spy_prices) or not all(positive(x) for x in (*sym_prices, *spy_prices)):
        return None, None
    def changes(px):
        return [math.log(b / a) for a, b in zip(px, px[1:])]
    return beta_and_corr(changes(sym_prices), changes(spy_prices))


def compute_portfolio_risk_summary(db: Session, hedge_benchmark: str = "SPY", strict=None) -> Dict[str, Any]:
    """No external fetches or demo prices. Publish only complete per-metric totals."""
    from .dashboard_service import _enrich_records_from_history
    from ..db.repository import get_records_for_date
    positions = db.query(PortfolioPositionDB).order_by(PortfolioPositionDB.id).all()
    benchmark = hedge_benchmark.upper()
    symbols = {p.symbol for p in positions} | {benchmark}
    day = get_latest_valuation_date(db, exclude_mock=True)
    as_of = datetime.date.fromisoformat(day) if day else None
    records = {}
    prices = defaultdict(dict)
    if day and positions:
        current = [r for r in get_records_for_date(db, day) if r.symbol in symbols]
        _enrich_records_from_history(db, current, day)
        records = {r.symbol: r for r in current}
        from ..db.repository import decode_chains
        for sym,blob in db.query(OptionSkewRecordDB.symbol,OptionSkewRecordDB.chains_v2).filter(
                OptionSkewRecordDB.valuation_date == day, OptionSkewRecordDB.symbol.in_(records.keys()),
                ~OptionSkewRecordDB.provider.startswith(MOCK_PROVIDER_PREFIX)):
            records[sym].chains = decode_chains(blob)
        start = (as_of - datetime.timedelta(days=settings.PORTFOLIO_LOOKBACK_DAYS)).isoformat()
        row = OptionSkewRecordDB
        for sym, d, px in db.query(row.symbol, row.valuation_date, row.underlying_price).filter(
                row.symbol.in_(symbols), row.valuation_date.between(start, day),
                ~row.provider.startswith(MOCK_PROVIDER_PREFIX)):
            if positive(px):
                prices[sym][d] = px
    returns = {s: aligned_returns(series) for s, series in prices.items()}
    items, raw, buckets, cds = [], [], {}, {}
    risk = defaultdict(float)
    warnings = set()
    cds_covered = 0
    for pos in positions:
        sym = pos.symbol
        rec = records.get(sym)
        fields, issues = mark_position(pos, rec, as_of, strict)
        delta = fields["delta_usd"]
        beta, n = empirical_beta(sym, benchmark, returns)
        fields["beta_delta_usd"] = delta * beta if delta is not None and beta is not None else None
        if beta is None:
            issues.append("beta_unavailable")
        atm = rec.atm_iv if rec and rec.status == "valid" and positive(rec.atm_iv) else None
        iv = fields["iv_used"] if pos.asset_type == "option" else atm
        if iv is None and "missing_iv" not in issues:
            issues.append("missing_iv")
        if delta is not None:
            if iv is not None:
                risk[sym] += delta * iv * math.sqrt(30 / 365)
            bucket = buckets.setdefault((rec.regime_key if rec else None) or "unavailable",
                                        dict(delta_usd=0., abs_exposure_usd=0., symbols=[]))
            bucket["delta_usd"] += delta
            bucket["abs_exposure_usd"] += abs(delta)
            if sym not in bucket["symbols"]:
                bucket["symbols"].append(sym)
        if rec and rec.cds_5y_bps is not None:
            cds_covered += 1
            if ((rec.cds_change_5d_bps is not None and rec.cds_change_5d_bps >= settings.ALERT_CDS_WIDENING_BPS)
                    or rec.cds_5y_bps >= settings.PORTFOLIO_CDS_STRESS_BPS):
                cds[sym] = dict(symbol=sym, cds_symbol=rec.cds_symbol or sym, cds_5y_bps=rec.cds_5y_bps,
                                cds_change_5d_bps=rec.cds_change_5d_bps)
        warnings.update(issues)
        raw.append(fields)
        items.append({
            **_serialize_position(pos),
            **{k: round(v, 2) if k.endswith("_usd") and v is not None else v for k, v in fields.items()},
            "spot": rec.underlying_price if rec and positive(rec.underlying_price) else None,
            "beta": round(beta, 4) if beta is not None else None, "beta_samples": n,
            "warnings": issues, "pricing_status": "available" if delta is not None else "unavailable",
            "regime_key": rec.regime_key if rec else None, "skew_score": rec.skew_score if rec else None,
            "iv_rank": rec.iv_rank if rec else None, "atm_iv_pct": round(atm * 100, 1) if atm else None,
            "cds_5y_bps": rec.cds_5y_bps if rec else None,
            "next_earnings_date": rec.next_earnings_date if rec else None,
            "days_to_earnings": rec.days_to_earnings if rec else None,
        })

    def total(key, absolute=False):
        if any(r[key] is None for r in raw):
            return None
        return math.fsum(abs(r[key]) if absolute else r[key] for r in raw)

    gross, weighted = total("delta_usd", True), total("beta_delta_usd")
    priced = sum(r["delta_usd"] is not None for r in raw)
    sigma = corr_samples = None
    if positions and gross is not None and "missing_iv" not in warnings:
        sigma, corr_samples = portfolio_sigma(risk, returns)
        if sigma is None:
            warnings.add("correlation_unavailable")
    var = sigma * 1.6449 if sigma is not None else None
    totals = dict(market_value_usd=total("market_value_usd"), unrealized_pnl_usd=total("unrealized_pnl_usd"),
                  gross_exposure_usd=gross, net_delta_usd=total("delta_usd"),
                  beta_weighted_delta_usd=weighted, gamma_1pct_usd=total("gamma_1pct_usd"),
                  vega_usd=total("vega_usd"), theta_daily_usd=total("theta_daily_usd"),
                  implied_30d_1sigma_usd=sigma, implied_30d_var95_usd=var,
                  implied_30d_var95_pct=100 * var / gross if var is not None and gross else None)
    hedge, reason = tail_hedge(records.get(benchmark), weighted, gross, as_of)
    return dict(strict=settings.PORTFOLIO_STRICT if strict is None else strict, method_version="surface-v2",
                var_method="delta_normal_30d_linear_only", iv_method="local_bsm",
                feed="THETADATA FREE EOD · 1-DAY DELAYED", valuation_date=day, position_count=len(items), positions=items, benchmark=benchmark,
                totals={k: round(v, 2) if v is not None else None for k, v in totals.items()},
                warnings=sorted(warnings), priced_count=priced, cds_covered_count=cds_covered,
                beta_covered_count=sum(p["beta"] is not None for p in items),
                min_returns=settings.PORTFOLIO_MIN_RETURNS, correlation_samples=corr_samples,
                regime_exposure=buckets if gross is not None else {}, cds_warnings=list(cds.values()),
                tail_hedge=hedge, tail_hedge_status=reason or "available")


# ==============================================================================
# 4. Targeted Single-Symbol Historical Backfill (for newly added Universe tickers)
# ==============================================================================
class SingleSymbolBackfillManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: Dict[str, Dict[str, Any]] = {}

    def get_status(self, symbol: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            if symbol:
                return dict(self._jobs.get(symbol.upper(), {"symbol": symbol.upper(), "status": "idle"}))
            return {k: dict(v) for k, v in self._jobs.items()}

    def trigger(self, symbol: str, days: int = 180) -> Dict[str, Any]:
        sym = symbol.strip().upper()
        days_clamped = max(10, min(int(days), 365))
        with self._lock:
            cur = self._jobs.get(sym)
            if cur and cur.get("status") == "running":
                return dict(cur)
            job = {
                "symbol": sym,
                "status": "running",
                "days_requested": days_clamped,
                "completed": 0,
                "total": 0,
                "saved": 0,
                "message": f"Starting targeted {days_clamped}D backfill for {sym}...",
                "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "finished_at": None,
                "error": None,
            }
            self._jobs[sym] = job

        threading.Thread(
            target=self._run,
            args=(sym, days_clamped),
            daemon=True,
            name=f"backfill-{sym}",
        ).start()
        return dict(job)

    def _run(self, sym: str, days: int) -> None:
        from .refresh_service import apply_universe_scoring, refresh_service
        from .option_repair import needs_surface, patch_surface, apply_patch

        db = SessionLocal()
        try:
            provider = get_market_data_provider(force_mock=False)
            if not provider.is_configured() or provider.get_provider_metadata().name.startswith(MOCK_PROVIDER_PREFIX):
                raise RuntimeError("Non-demo EOD provider unavailable.")

            ref_date_str = get_latest_valuation_date(db, exclude_mock=True) or provider.get_latest_available_date()
            end_dt = datetime.date.fromisoformat(ref_date_str)
            start_dt = end_dt - datetime.timedelta(days=days)

            observations = {r.valuation_date: r for r in db.query(OptionSkewRecordDB).filter(
                OptionSkewRecordDB.symbol == sym,
                OptionSkewRecordDB.valuation_date.between(start_dt.isoformat(), end_dt.isoformat()),
                ~OptionSkewRecordDB.provider.startswith(MOCK_PROVIDER_PREFIX))}
            db.expunge_all()
            db.rollback()
            existing = {d for d, r in observations.items()
                        if r.status == "valid" and not needs_surface(r, settings.ENABLE_TERM_STRUCTURE)}

            target_dates: List[str] = []
            cur = start_dt
            while cur <= end_dt:
                if is_us_equity_trading_day(cur) and cur.isoformat() not in existing:
                    target_dates.append(cur.isoformat())
                cur += datetime.timedelta(days=1)

            with self._lock:
                self._jobs[sym]["total"] = len(target_dates)
                self._jobs[sym]["message"] = f"Backfilling {len(target_dates)} missing trading days for {sym}..."

            saved = 0
            for idx, d_str in enumerate(target_dates, start=1):
                row = observations.get(d_str)
                if row and row.status == "valid":
                    patch = patch_surface(row, provider, settings.ENABLE_TERM_STRUCTURE)
                    if apply_patch(db, row, patch):
                        saved += 1
                    db.commit()
                else:
                    rate_obs = provider.get_risk_free_rate(d_str)
                    if rate_obs and rate_obs.source not in {"MISSING_RATE", "FALLBACK_RATE"}:
                        rec = refresh_service.process_symbol(provider, sym, d_str, rate_obs)
                        if rec.status == "valid" or (not row and positive(rec.underlying_price)):
                            apply_universe_scoring(db, [rec], d_str, is_mock=False, merge_existing_for_cross_sectional=True)
                            upsert_records(db, [rec])
                            saved += int(rec.status == "valid")
                with self._lock:
                    self._jobs[sym]["completed"] = idx
                    self._jobs[sym]["saved"] = saved
                    self._jobs[sym]["message"] = f"Backfilled {idx}/{len(target_dates)} days ({saved} valid)..."

            with self._lock:
                self._jobs[sym]["status"] = "completed"
                self._jobs[sym]["finished_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                self._jobs[sym]["message"] = f"Completed {sym} backfill: {saved} valid trading days saved."
        except Exception as e:
            logger.warning("Targeted backfill for %s failed: %s", sym, type(e).__name__)
            with self._lock:
                self._jobs[sym]["warnings"] = ["backfill_failed"]
                self._jobs[sym]["status"] = "error"
                self._jobs[sym]["error"] = type(e).__name__
                self._jobs[sym]["finished_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                self._jobs[sym]["message"] = f"Backfill error: {type(e).__name__}"
        finally:
            db.close()


symbol_backfill_manager = SingleSymbolBackfillManager()


# ==============================================================================
# 5. On-Demand Multi-Tenor Term Structure Fetcher (7D / 30D / 60D / 90D / 180D)
# ==============================================================================
def fetch_multi_tenor_term_structure(
    db: Session,
    symbol: str,
    valuation_date: Optional[str] = None,
    force_mock: bool = False,
) -> Dict[str, Any]:
    """
    Fetches an on-demand 5-bucket ATM IV term structure (7D, 30D, 60D, 90D, 180D)
    strictly via the Free EOD provider (explicitly triggered by user click so daily batch
    ThetaData rate budgets remain untouched).
    """
    sym = symbol.strip().upper()
    use_mock = force_mock or settings.DATA_PROVIDER.lower() == "mock"
    provider = get_market_data_provider(force_mock=use_mock)
    target_date = valuation_date or (
        get_latest_valuation_date(db, exclude_mock=True) if not use_mock else None
    ) or provider.get_latest_available_date()

    if not use_mock and not provider.is_configured():
        return {
            "symbol": sym,
            "valuation_date": target_date,
            "points": [],
            "error": "ThetaData API key not configured.",
            "source": "THETADATA FREE EOD (1-DAY DELAYED)",
        }

    source = "DEMO DATA" if use_mock else "THETADATA FREE EOD · 1-DAY DELAYED"
    result = dict(symbol=sym, valuation_date=target_date, points=[], source=source, method="local_bsm", warnings=[])
    if not use_mock and target_date > previous_us_trading_day().isoformat():
        return {**result, "error": "EOD date is not yet available"}
    try:
        spot_obs = provider.get_underlying_eod(sym, target_date)
        rate_obs = provider.get_risk_free_rate(target_date)
        exps = provider.get_expirations(sym, target_date)
    except Exception as e:
        logger.warning("fetch_multi_tenor_term_structure_failed: %s", type(e).__name__)
        return {**result, "error": "EOD inputs unavailable", "warnings": ["eod_inputs_failed"]}
    if not spot_obs or not positive(spot_obs.price) or spot_obs.valuation_date != target_date:
        return {**result, "error": "Missing EOD spot"}
    if not rate_obs or rate_obs.source in ("MISSING_RATE", "FALLBACK_RATE") or rate_obs.valuation_date > target_date:
        return {**result, "error": "Missing risk-free rate"}
    result.update(spot=spot_obs.price, risk_free_rate=rate_obs.rate, rate_source=rate_obs.source)
    buckets = {"7D": settings.TERM_BUCKET_7D, "30D": (settings.TARGET_DTE, settings.MIN_DTE, settings.MAX_DTE),
               "60D": settings.TERM_BUCKET_60D,
               "90D": (settings.TERM_TARGET_DTE, settings.TERM_MIN_DTE, settings.TERM_MAX_DTE),
               "180D": settings.TERM_BUCKET_180D}
    points = result["points"]
    used = set()
    # Resolve the 90D benchmark first to keep it independent of the optional 60D bucket.
    for label in ("30D", "90D", "7D", "60D", "180D"):
        candidates = select_target_expiration_candidates(exps, target_date, *buckets[label])
        order = order_expiration_candidates_for_fetch(candidates, prefer_fridays=True)
        for exp, dte in [c for c in order if c[0] not in used][:settings.TERM_MAX_CANDIDATES]:
            try:
                chain = provider.get_option_chain_eod(sym, exp, target_date)
            except Exception as e:
                result["warnings"].append(f"{label}:chain_fetch_failed")
                logger.warning("fetch_multi_tenor_term_structure_failed: %s", type(e).__name__)
                continue
            quotes = filter_valid_quotes(
                [o for o in chain if o.underlying == sym and o.valuation_date == target_date
                 and o.expiration == exp and o.dte == dte],
                settings.MIN_OPTION_MID, settings.MAX_RELATIVE_SPREAD)
            if not quotes:
                continue
            t = year_fraction(target_date, exp)
            fwd, q, samples, _, warnings = estimate_implied_forward_and_carry(
                quotes, spot=spot_obs.price, T=t, r=rate_obs.rate, min_mid=settings.MIN_OPTION_MID,
                max_relative_spread=settings.MAX_RELATIVE_SPREAD)
            if failure := parity_failure(spot_obs.price, t, rate_obs.rate, fwd, q, samples, warnings):
                result["warnings"].append(f"{label}:{exp}:{failure}")
                continue
            solved = calculate_chain_iv_and_deltas(quotes, spot_obs.price, t, rate_obs.rate, q,
                                                    settings.IV_MIN, settings.IV_MAX)
            atm_iv, _ = calculate_atm_iv(solved, fwd)
            if not positive(atm_iv):
                continue
            points.append(dict(bucket=label, expiration=exp, dte=dte, atm_iv_pct=round(atm_iv*100, 2),
                               atm_iv=round(atm_iv, 6), implied_forward=fwd, implied_carry=q,
                               contracts_solved=len(solved)))
            used.add(exp)
            break
        else:
            result["warnings"].append(f"{label}_unavailable")
    points.sort(key=lambda p: p["dte"])
    for a, b in zip(points, points[1:]):
        fv = calculate_forward_volatility(a["atm_iv"], a["dte"], b["atm_iv"], b["dte"])
        b.update(forward_vol_pct=fv["forward_vol_pct"], is_calendar_arb=fv["is_calendar_arb"])
    if not points:
        result["error"] = "No tenors with usable paired EOD quotes"
    return result
