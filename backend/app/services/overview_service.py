"""Read-only command center. No refresh, demo provider or external requests."""

from datetime import date, timedelta

from sqlalchemy.orm import Session

from ..analytics.advanced_vol import calculate_implied_correlation_and_dispersion
from ..analytics.command_center import assess_five
from ..analytics.market_calendar import add_us_business_days
from ..analytics.overview_signals import (
    OPTION_SOURCE,
    divergence_signals,
    macro_signals,
    option_signals,
    rank_signals,
)
from ..analytics.quality import finite_or_none, positive
from ..config import settings
from ..db.repository import get_records_for_date
from .analytics_service import get_cross_asset_divergence, get_tri_pillar_overview
from .calendar_service import list_calendar_events
from .dashboard_service import _enrich_records_from_history
from .liquidity_service import liquidity_service
from .positioning_service import positioning_service
from .valuation_service import valuation_service
from .workspace_service import compute_portfolio_risk_summary, list_watchlist_groups


def _options(db, day):
    # Use the exact delayed breadth session, even when DATA_PROVIDER is configured for demo.
    if not day:
        return {}
    universe = set(settings.tickers)
    records = [
        r
        for r in get_records_for_date(db, day, exclude_mock=True)
        if r.status == "valid" and r.symbol in universe
    ]
    _enrich_records_from_history(db, records, day, include_calendar=False)
    return {r.symbol: r for r in records}


def _pulse(tri, pillars, records, liquidity, today):
    options = pillars["options"]["metrics"]
    for sym in ("SPY", "QQQ"):
        key = sym.lower()
        rec = records.get(sym)
        options[f"{key}_atm_iv_pct"] = round(rec.atm_iv * 100, 2) if rec and positive(rec.atm_iv) else None
        options[f"{key}_vrp_vol"] = finite_or_none(rec.vrp_vol_points) if rec else None
        options[f"{key}_term_slope_30_90"] = finite_or_none(rec.term_slope_30_90) if rec else None
    metadata = settings.ticker_metadata
    basket = calculate_implied_correlation_and_dispersion(
        records["SPY"].atm_iv if "SPY" in records else None,
        [r.atm_iv for s, r in records.items() if metadata.get(s, {}).get("sector") != "broad_etf"],
    )
    options.update(
        implied_correlation_pct=basket["implied_correlation_pct"],
        dispersion_vol_points=basket["dispersion_vol_points"],
    )
    liq = pillars["liquidity"]
    # Supplemental readings have their own dates. Do not silently align them to the composite.
    cards = {c.id: c for c in liquidity.indicators}
    dates = {key: pillars["options"]["date"] for key in options}
    for key, source in (("fed_net_liquidity_t", "fed_net_liquidity"), ("move_index", "move_index")):
        card = cards.get(source)
        dates[key] = card.latest_date if card else None
        liq["metrics"][key] = finite_or_none(card.latest_value) if card and not card.is_stale else None
    credit = pillars["credit"]
    hy = next((r for r in reversed(tri["series"]) if r["cdx_hy_bps"] is not None), {})
    dates["cdx_hy_bps"] = hy.get("date")
    hy_fresh = hy and today < add_us_business_days(
        date.fromisoformat(hy["date"]), settings.CREDIT_MAX_SESSIONS + 1, bond_calendar=True
    )
    credit["metrics"]["cdx_hy_bps"] = finite_or_none(hy["cdx_hy_bps"]) if hy_fresh else None
    dates.update({m["metric"]: m["date"] for p in pillars.values() for m in p["indicators"]})
    dates["spx_pe"] = dates["spx_pe_percentile"]
    pulse = dict(
        **options,
        **credit["metrics"],
        **liq["metrics"],
        spx_pe=pillars["valuation"]["metrics"]["spx_pe"],
        cta_position_pct=pillars["positioning"]["metrics"]["cta_position_pct"],
    )
    return pulse, {key: dates[key] for key in pulse}


def _module_dates(freshness, today, tri, liquidity, positioning):
    # Module sync dates can advance before the clock has enough inputs for a new assessment.
    meta = positioning.metadata
    updates = {
        "liquidity": (liquidity.as_of_date,),
        "credit": (tri["as_of_dates"]["cds"],),
        "positioning": (meta.cta_as_of_date, meta.cftc_as_of_date),
    }
    for key, dates in updates.items():
        entry = freshness[key]
        entry["date"] = max((d for d in (*dates, entry["date"]) if d), default=None)

    if meta.cta_as_of_date and today - date.fromisoformat(meta.cta_as_of_date) > timedelta(
        days=settings.POSITIONING_CTA_STALE_DAYS
    ):
        freshness["positioning"]["is_stale"] = True
    if tri["as_of_dates"]["cds"] and today >= add_us_business_days(
        date.fromisoformat(tri["as_of_dates"]["cds"]), settings.CREDIT_MAX_SESSIONS + 1, bond_calendar=True
    ):
        freshness["credit"]["is_stale"] = True


def _portfolio(db):
    risk = compute_portfolio_risk_summary(db, strict=True)
    count = risk["position_count"]
    totals = {
        k: risk["totals"][k] if count else None
        for k in ("market_value_usd", "net_delta_usd", "vega_usd", "implied_30d_var95_usd")
    }
    return dict(
        position_count=count,
        priced_count=risk["priced_count"],
        valuation_date=risk["valuation_date"],
        strict=risk["strict"],
        totals=totals,
        warnings=risk["warnings"],
        warning_count=len(risk["warnings"]) + len(risk["cds_warnings"]),
    )


def _catalysts(db):
    symbols = set(settings.tickers)
    for group in list_watchlist_groups(db, read_only=True):
        symbols.update(group["symbols"] or [])
    calendar = list_calendar_events(db, days_ahead=14, days_back=0, read_only=True)
    return [
        dict(e, scheduled=e["source"] in ("official_macro_schedule", "local_macro_schedule"))
        for e in calendar["items"]
        if e["event_type"] != "earnings" or e["symbol"] in symbols
    ]


def get_command_center(db: Session, *, lookback_days=180, pillar=None, severity=None, limit=18):
    # A short output series keeps the full rolling breadth history but avoids building a year of unused charts.
    tri = get_tri_pillar_overview(db, lookback_days=30)
    today = date.fromisoformat(tri["evaluated_on"])
    valuation = valuation_service.get_dashboard(db, years=5, basis="ex_financials", mode="point_in_time")
    positioning = positioning_service.get_dashboard(db, lookback_days=730, report_mode="futures_only")
    liquidity = liquidity_service.get_dashboard(db)
    result = assess_five(tri, valuation, positioning)
    _module_dates(result["data_freshness"], today, tri, liquidity, positioning)
    pillars = result["pillars"]
    records = _options(db, pillars["options"]["date"])
    pulse, dates = _pulse(tri, pillars, records, liquidity, today)
    signals = list(macro_signals(today, liquidity, pillars["valuation"], pillars["positioning"], positioning))
    if records and "options" not in result["stale_pillars"]:
        signals.extend(option_signals(records.values()))
    if pillar in (None, "credit") and tri["as_of_dates"]["options"] and tri["as_of_dates"]["cds"]:
        cross = get_cross_asset_divergence(db, lookback_days=lookback_days, as_of_date=today.isoformat())
        signals.extend(divergence_signals(today, cross["pairs"], lookback_days))
    return dict(
        **result,
        lookback_days=lookback_days,
        option_source=OPTION_SOURCE,
        market_pulse=pulse,
        market_pulse_dates=dates,
        signals=rank_signals(signals, pillar, severity, limit),
        portfolio_summary=_portfolio(db),
        upcoming_catalysts=_catalysts(db),
    )
