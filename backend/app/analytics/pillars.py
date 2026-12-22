"""An incomplete pillar can warn, but cannot establish normal conditions."""

import math
from datetime import date, timedelta

from ..config import settings
from .market_calendar import is_us_equity_trading_day, is_us_bond_business_day


def indicator(name, obs, threshold, today, calendar, limit, delayed=False):
    day, value, coverage = obs
    finite = value is not None and math.isfinite(value)
    age = None
    state = "unavailable"
    if day:
        observed = date.fromisoformat(day)
        age = sum(calendar(observed + timedelta(days=i)) for i in range(1, (today - observed).days + 1))
        if observed > today or (delayed and observed == today):
            state = "insufficient_data"
        elif age > limit:
            state = "stale"
        elif finite:
            required = {
                "big_tech_cds_median_bps": settings.PILLAR_CREDIT_MIN_COVERAGE,
                "liquidity_stress": settings.PILLAR_LIQUIDITY_MIN_COVERAGE,
            }.get(name, 0)
            state = (
                "stressed" if value >= threshold else ("insufficient_data" if coverage < required else "normal")
            )
        elif coverage < 1:
            state = "insufficient_data"
    return dict(
        metric=name,
        date=day,
        age_sessions=age,
        max_sessions=limit,
        value=value if finite else None,
        threshold=threshold,
        state=state,
        coverage=coverage if state not in ("stale", "unavailable") else 0.0,
    )


def summarize(*metrics):
    states = [m["state"] for m in metrics]
    if "stressed" in states:
        state = "stressed"
    elif all(x == "normal" for x in states):
        state = "normal"
    elif "stale" in states:
        state = "stale"
    elif all(x == "unavailable" for x in states):
        state = "unavailable"
    else:
        state = "insufficient_data"
    return dict(
        state=state,
        indicators=metrics,
        coverage=sum(m["coverage"] for m in metrics) / len(metrics),
        date=max((m["date"] for m in metrics if m["date"]), default=None),
    )


def assess(today, liquidity, skew, iv, big_tech, ig):
    s = settings

    def equity(name, value, limit):
        return indicator(name, value, limit, today, is_us_equity_trading_day, s.OPTIONS_MAX_SESSIONS, True)

    def credit(name, value, limit):
        return indicator(name, value, limit, today, is_us_bond_business_day, s.CREDIT_MAX_SESSIONS)

    pillars = {
        "liquidity": summarize(
            indicator(
                "liquidity_stress",
                liquidity,
                s.PILLAR_LIQUIDITY_HIGH,
                today,
                is_us_equity_trading_day,
                s.LIQUIDITY_MAX_SESSIONS,
            )
        ),
        "options": summarize(
            equity("high_skew_pct", skew, s.PILLAR_SKEW_HIGH), equity("high_iv_pct", iv, s.PILLAR_IV_HIGH)
        ),
        "credit": summarize(
            credit("big_tech_cds_median_bps", big_tech, s.PILLAR_CDS_HIGH),
            credit("cdx_ig_bps", ig, s.PILLAR_IG_HIGH),
        ),
    }
    missing = [k for k, p in pillars.items() if p["state"] not in ("normal", "stressed")]
    stale = [k for k, p in pillars.items() if any(m["state"] == "stale" for m in p["indicators"])]
    stressed = [k for k, p in pillars.items() if p["state"] == "stressed"]
    count = 3 - len(missing)
    complete = all(m["state"] in ("normal", "stressed") for p in pillars.values() for m in p["indicators"])
    zh = {"liquidity": "流动性", "options": "期权", "credit": "信用"}
    if len(stressed) == 3:
        key, cn, en = "systemic_stress", "三支柱同步承压 · 系统性压力", "Systemic stress"
    elif stressed and missing:
        key = "partial_stress"
        cn = "、".join(zh[k] for k in stressed) + "承压，" + "、".join(zh[k] for k in missing) + "未知"
        en = ", ".join(stressed).title() + " stress · unknown " + ", ".join(missing)
    elif stressed == ["liquidity"]:
        key, cn, en = "liquidity_leading_warning", "流动性先行预警", "Liquidity leading warning"
    elif stressed:
        key, cn, en = (
            "divergent_transition",
            "、".join(zh[k] for k in stressed) + "承压",
            "Stress in " + ", ".join(stressed),
        )
    elif complete:
        key, cn, en = "risk_on_abundant", "三支柱共振宽松", "Broad risk-on"
    elif all(p["state"] == "unavailable" for p in pillars.values()):
        key, cn, en = "unavailable", "等待数据同步", "Awaiting data"
    elif count < 2:
        key, cn, en = "insufficient_data", "数据不足", "Insufficient data"
    else:
        key, cn, en = "partial", "部分数据可用", "Partial coverage"
    coverage = sum(p["coverage"] for p in pillars.values()) / 3
    confidence = "high" if complete and coverage >= s.PILLAR_HIGH_COVERAGE else "medium" if complete else "low"
    return dict(
        pillars=pillars,
        valid_pillar_count=count,
        missing_pillars=missing,
        stale_pillars=stale,
        overall_coverage=coverage,
        evaluated_on=today.isoformat(),
        confidence=confidence,
        regime_clock=dict(
            regime=key,
            label_zh=cn,
            label_en=en,
            summary_zh=f"有效支柱 {count}/3。仅全部必要指标新鲜、充分且正常时可判断宽松。",
            summary_en=f"{count}/3 valid pillars. Risk-on requires every required input to be fresh and normal.",
        ),
    )
