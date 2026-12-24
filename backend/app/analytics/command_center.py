"""Five-pillar clock. Reuse the three assessed pillars without mutating them."""

from datetime import date

from ..config import settings
from ..models.positioning import PositioningDashboardResponse
from ..models.valuation import ValuationDashboardResponse
from .pillars import summarize
from .positioning_engine import EQUITY_FUTURES
from .quality import finite_or_none

NAMES = {
    "liquidity": "流动性",
    "options": "期权",
    "credit": "信用",
    "valuation": "估值",
    "positioning": "仓位",
}
VALID = ("normal", "stressed")


def dated_metric(today, name, day, limit, value, coverage, sufficient, stress, **details):
    age = (today - date.fromisoformat(day)).days if day else None
    if age is None:
        state = "unavailable"
    elif age > limit:
        state = "stale"
    elif age < 0 or value is None:
        state = "insufficient_data"
    elif stress:
        state = "stressed"
    elif sufficient:
        state = "normal"
    else:
        state = "insufficient_data"
    return dict(
        metric=name,
        date=day,
        age_days=age,
        max_days=limit,
        value=value,
        state=state,
        coverage=coverage if age is not None and 0 <= age <= limit else 0.0,
        sufficient=sufficient,
        **details,
    )


def valuation_pillar(today, dashboard: ValuationDashboardResponse):
    cards = {card.index_id: card for card in dashboard.indices}
    indicators, metrics = [], {}
    for symbol in ("SPX", "NDX", "DJI"):
        card = cards.get(symbol)
        pe = finite_or_none(card.pe.latest) if card else None
        pct = finite_or_none(card.pe.percentile) if card and pe is not None else None
        fcf = finite_or_none(card.fcf_yield_pct.latest) if card else None
        coverage = (
            min(card.covered_pe, card.covered_fcf, card.constituent_count) / card.constituent_count
            if card and card.constituent_count > 0
            else 0.0
        )
        history = card.pe.sample_count if card else 0
        sufficient = (
            coverage >= settings.PILLAR_VALUATION_MIN_COVERAGE
            and history >= settings.PILLAR_VALUATION_MIN_WEEKS
            and fcf is not None
        )
        key = symbol.lower()
        metrics.update({f"{key}_pe": pe, f"{key}_pe_percentile": pct, f"{key}_fcf_yield_pct": fcf})
        indicators.append(
            dated_metric(
                today,
                f"{key}_pe_percentile",
                card.as_of_date if card else None,
                settings.VALUATION_STALE_DAYS,
                pct,
                coverage,
                sufficient,
                pct is not None and pct >= settings.PILLAR_PE_HIGH,
                threshold=settings.PILLAR_PE_HIGH,
                sample_count=history,
                symbol=symbol,
                min_coverage=settings.PILLAR_VALUATION_MIN_COVERAGE,
                min_weeks=settings.PILLAR_VALUATION_MIN_WEEKS,
            )
        )
    return dict(**summarize(*indicators), metrics=metrics)


def positioning_pillar(today, dashboard: PositioningDashboardResponse):
    card = dashboard.cta_composite_card
    pos = finite_or_none(card.cta_position_pct)
    symbols = {
        c.symbol
        for c in dashboard.cta_contracts
        if c.symbol in EQUITY_FUTURES
        and c.as_of_date == card.as_of_date
        and finite_or_none(c.cta_position_pct) is not None
    }
    coverage = len(symbols) / len(EQUITY_FUTURES)
    cta = dated_metric(
        today,
        "cta_position_pct",
        card.as_of_date,
        settings.POSITIONING_CTA_STALE_DAYS,
        pos,
        coverage,
        coverage >= settings.PILLAR_CTA_MIN_COVERAGE and card.regime != "unavailable",
        pos is not None and abs(pos) >= settings.PILLAR_CTA_ABS_HIGH,
        threshold=settings.PILLAR_CTA_ABS_HIGH,
        min_coverage=settings.PILLAR_CTA_MIN_COVERAGE,
        missing=sorted(set(EQUITY_FUTURES) - symbols),
    )
    week = dashboard.cftc_equity_aggregate[-1] if dashboard.cftc_equity_aggregate else None
    # A newer futures-only report with no equity components must not revive last week's total.
    reported = dashboard.metadata.cftc_as_of_date
    current = week and (not reported or week.report_date >= reported)
    missing = week.lev_missing if current else list(EQUITY_FUTURES)
    net = finite_or_none(week.lev_funds_net_notional_b) if week and not missing else None
    pct = finite_or_none(dashboard.diagnosis.equity_lev_percentile_3y) if net is not None else None
    cftc = dated_metric(
        today,
        "cftc_percentile_3y",
        week.report_date if current else reported,
        settings.POSITIONING_CFTC_STALE_DAYS,
        pct,
        1 - len(missing) / len(EQUITY_FUTURES),
        not missing and net is not None,
        pct is not None and (pct <= settings.PILLAR_CFTC_LOW or pct >= settings.PILLAR_CFTC_HIGH),
        threshold=settings.PILLAR_CFTC_HIGH,
        lower_threshold=settings.PILLAR_CFTC_LOW,
        missing=missing,
    )
    return dict(
        **summarize(cta, cftc),
        cta_regime=card.regime,
        metrics=dict(cta_position_pct=pos, cftc_net_notional_b=net, cftc_percentile_3y=pct),
    )


def assess_five(tri, valuation, positioning):
    today = date.fromisoformat(tri["evaluated_on"])
    pillars = {
        key: dict(p, metrics={m["metric"]: m["value"] for m in p["indicators"]})
        for key, p in tri["pillars"].items()
    }
    pillars["valuation"] = valuation_pillar(today, valuation)
    pillars["positioning"] = positioning_pillar(today, positioning)
    missing = [k for k, p in pillars.items() if p["state"] not in VALID]
    stale = [k for k, p in pillars.items() if any(m["state"] == "stale" for m in p["indicators"])]
    stressed = [k for k, p in pillars.items() if p["state"] == "stressed"]
    count = len(pillars) - len(missing)
    coverage = sum(p["coverage"] for p in pillars.values()) / len(pillars)
    required = {
        "liquidity_stress": settings.PILLAR_LIQUIDITY_MIN_COVERAGE,
        "big_tech_cds_median_bps": settings.PILLAR_CREDIT_MIN_COVERAGE,
        "high_skew_pct": settings.BREADTH_MIN_COVERAGE,
        "high_iv_pct": settings.BREADTH_MIN_COVERAGE,
    }
    complete = all(
        m["state"] in VALID and m.get("sufficient", True) and m["coverage"] >= required.get(m["metric"], 0)
        for p in pillars.values()
        for m in p["indicators"]
    )
    if stressed:
        key = (
            "systemic_stress"
            if len(stressed) == len(pillars)
            else "partial_stress"
            if not complete
            else "stress"
        )
        zh = "、".join(NAMES[k] for k in stressed) + "承压"
        en = "Stress in " + ", ".join(stressed)
    elif complete and count == len(NAMES):
        key, zh, en = "broad_risk_on", "五支柱共振宽松", "Broad risk-on"
    elif all(p["state"] == "unavailable" for p in pillars.values()):
        key, zh, en = "unavailable", "等待数据同步", "Awaiting data"
    else:
        key, zh, en = "insufficient_data", "数据不足", "Incomplete coverage"

    confidence = (
        "high" if complete and coverage >= settings.PILLAR_HIGH_COVERAGE else "medium" if complete else "low"
    )
    clock = dict(
        regime=key,
        label_zh=zh,
        label_en=en,
        summary_zh=f"有效支柱 {count}/5。"
        + ("所有必要指标均在有效期内。" if complete else "数据不完整，无法确认全面宽松。"),
        summary_en=f"{count}/5 valid pillars. "
        + (
            "All required inputs are current."
            if complete
            else "Incomplete inputs cannot confirm broad risk-on."
        ),
    )
    freshness = {}
    for name, p in pillars.items():
        # The card date/age describes the newest input. Keep each individual clock for mixed cadences.
        latest = next(m for m in p["indicators"] if m["date"] == p["date"])
        p.update(
            {k: v for k, v in latest.items() if k in ("age_days", "max_days", "age_sessions", "max_sessions")}
        )
        freshness[name] = dict(
            date=p["date"], coverage=p["coverage"], state=p["state"], is_stale=name in stale
        )
    return dict(
        pillars=pillars,
        valid_pillar_count=count,
        stressed_pillars=stressed,
        stale_pillars=stale,
        missing_pillars=missing,
        overall_coverage=coverage,
        confidence=confidence,
        evaluated_on=tri["evaluated_on"],
        regime_clock=clock,
        data_freshness=freshness,
    )
