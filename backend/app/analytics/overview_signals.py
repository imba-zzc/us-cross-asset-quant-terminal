"""Deterministic radar over normalized, dated observations only."""

from datetime import date
from urllib.parse import quote

from ..config import settings
from .market_calendar import add_us_business_days, is_us_equity_trading_day
from .quality import finite_or_none, positive

OPTION_SOURCE = "THETADATA FREE EOD · 1-DAY DELAYED · Local BSM IV / Δ"
SEVERITY = {"critical": 0, "warning": 1, "info": 2}


def signal(pillar, symbol, kind, titles, label, value, reference, day, source, href, severity, deviation):
    return dict(
        id=f"{pillar}:{symbol}:{kind}:{day}",
        pillar=pillar,
        symbol=symbol,
        signal_type=kind,
        severity=severity,
        title_zh=titles[0],
        title_en=titles[1],
        metric_label=label,
        metric_value=value,
        reference_note=reference,
        as_of_date=day,
        source_label=source,
        href=href,
        deviation=round(deviation, 6) if deviation is not None else None,
    )


def option_signals(records):
    for r in records:
        href = "/options?inspect=" + quote(r.symbol, safe="")
        for kind, label, value, low, high in (
            ("skew", "Skew Score", r.skew_score, settings.ALERT_SKEW_LOW, settings.ALERT_SKEW_HIGH),
            ("iv", "IV Rank", r.iv_rank, settings.ALERT_IV_LOW, settings.ALERT_IV_HIGH),
        ):
            if finite_or_none(value) is None or low < value < high:
                continue
            upper = value >= high
            title = (label + (" 极高" if upper else " 极低"), ("High " if upper else "Low ") + label)
            yield signal(
                "options",
                r.symbol,
                kind + ("_high" if upper else "_low"),
                title,
                label,
                value,
                f"≥ {high:g}" if upper else f"≤ {low:g}",
                r.valuation_date,
                OPTION_SOURCE,
                href,
                "warning" if upper else "info",
                abs(value - 50) / 50,
            )
        if positive(r.term_slope_30_90):
            yield signal(
                "options",
                r.symbol,
                "backwardation",
                ("期限结构倒挂", "IV backwardation"),
                "30D − 90D · vol",
                r.term_slope_30_90,
                "> 0",
                r.valuation_date,
                OPTION_SOURCE,
                href,
                "warning",
                r.term_slope_30_90 / settings.RADAR_TERM_SCALE_VOL,
            )
        vrp = finite_or_none(r.vrp_vol_points)
        if vrp is not None and abs(vrp) >= settings.ALERT_VRP_ABS_VOL:
            yield signal(
                "options",
                r.symbol,
                "vrp",
                ("波动率风险溢价异动", "Extreme volatility risk premium"),
                "VRP · vol",
                vrp,
                f"|VRP| ≥ {settings.ALERT_VRP_ABS_VOL:g}",
                r.valuation_date,
                OPTION_SOURCE,
                href,
                "warning",
                abs(vrp) / settings.ALERT_VRP_ABS_VOL,
            )


def divergence_signals(today, pairs, days):
    for p in pairs:
        day = p["latest_option_date"]
        if not day or day != p["latest_cds_date"] or p["cds_stale"]:
            continue
        observed = date.fromisoformat(day)
        if observed >= today or not is_us_equity_trading_day(observed):
            continue
        # Expiry is the first business session over the limit, even on a holiday weekend.
        if today >= add_us_business_days(
            observed, settings.OPTIONS_MAX_SESSIONS + 1
        ) or today >= add_us_business_days(observed, settings.CREDIT_MAX_SESSIONS + 1, bond_calendar=True):
            continue
        symbol = p["option_symbol"]
        href = "/analytics?tab=cross-asset&symbol=" + quote(symbol, safe="")
        if days != 180:
            href += f"&lookback={days}"
        source = "DTCC × " + OPTION_SOURCE
        kind = p["divergence_signal"]
        z = finite_or_none(p["divergence_z"])
        leading = kind in ("credit_leading_stress", "options_leading_stress")
        extreme = z is not None and abs(z) >= settings.ALERT_DIVERGENCE_Z
        if positive(p["put_25d_iv_pct"]) and (leading or extreme):
            titles = {
                "credit_leading_stress": ("信用压力领先", "Credit leads stress"),
                "options_leading_stress": ("期权压力领先", "Options lead stress"),
            }
            label, value, ref = "CDS − Put IV · Z", z, f"{days}D · Z(CDS) − Z(25Δ IV)"
            if z is None:
                label, value, ref = (
                    "CDS 5D · bp",
                    finite_or_none(p["cds_change_5d_bps"]),
                    f"≥ {settings.ALERT_CDS_WIDENING_BPS:g} bp",
                )
            if value is not None:
                yield signal(
                    "credit",
                    symbol,
                    kind if leading else "divergence_z",
                    titles.get(kind, ("股债背离", "Equity–credit divergence")),
                    label,
                    value,
                    ref,
                    day,
                    source,
                    href,
                    "critical" if extreme else "warning",
                    abs(z) / settings.ALERT_DIVERGENCE_Z
                    if z is not None
                    else abs(value) / settings.ALERT_CDS_WIDENING_BPS
                    if settings.ALERT_CDS_WIDENING_BPS > 0
                    else None,
                )
        resid = finite_or_none(p["merton_residual_bps"])
        if positive(p["atm_iv_pct"]) and resid is not None and abs(resid) >= settings.ALERT_MERTON_ABS_BPS:
            yield signal(
                "credit",
                symbol,
                "merton_residual",
                ("Merton 残差异常", "Large Merton residual"),
                "CDS − Merton · bp",
                resid,
                f"{days}D · |Δ| ≥ {settings.ALERT_MERTON_ABS_BPS:g} bp",
                day,
                source,
                href,
                "warning",
                abs(resid) / settings.ALERT_MERTON_ABS_BPS,
            )


def macro_signals(today, liquidity, valuation, positioning, dashboard):
    for c in liquidity.indicators:
        if (
            c.status not in ("stress", "caution")
            or c.is_stale
            or not c.latest_date
            or c.latest_date > today.isoformat()
            or finite_or_none(c.latest_value) is None
        ):
            continue
        # Classifications honor runtime threshold overrides. Static educational bands may differ.
        band = c.status
        if c.id not in settings.liquidity_thresholds:
            band = next((b.range_text for b in c.threshold_bands if b.regime == c.status), c.status)
        score = finite_or_none(c.stress_score)
        yield signal(
            "liquidity",
            c.id,
            c.status,
            (c.name_zh, c.name_en),
            c.unit or c.short_label_en,
            c.latest_value,
            band,
            c.latest_date,
            c.source_name or c.source_series,
            "/liquidity?indicator=" + quote(c.id, safe=""),
            "critical" if c.status == "stress" else "warning",
            score / 100 if score is not None else None,
        )
    for m in valuation["indicators"]:
        if m["state"] not in ("normal", "stressed"):
            continue
        high = m["state"] == "stressed"
        if high or m["value"] <= settings.PILLAR_PE_LOW:
            yield signal(
                "valuation",
                m["symbol"],
                "pe_high" if high else "pe_low",
                ("估值高位", "Elevated valuation") if high else ("估值低位", "Low valuation"),
                "P/E · 5Y %ile",
                m["value"],
                f"≥ {settings.PILLAR_PE_HIGH:g}" if high else f"≤ {settings.PILLAR_PE_LOW:g}",
                m["date"],
                "SEC · PIT · ex financials",
                "/valuation",
                "warning" if high else "info",
                abs(m["value"] - 50) / 50,
            )
    for c in (dashboard.cta_composite_card, *dashboard.cta_contracts):
        if (
            not c.as_of_date
            or not 0 <= (today - date.fromisoformat(c.as_of_date)).days <= settings.POSITIONING_CTA_STALE_DAYS
        ):
            continue
        pos = finite_or_none(c.cta_position_pct)
        if pos is not None and abs(pos) >= settings.PILLAR_CTA_ABS_HIGH:
            yield signal(
                "positioning",
                c.symbol,
                "cta_heavy",
                ("CTA 重仓", "Heavy CTA positioning"),
                "CTA %",
                pos,
                f"|CTA| ≥ {settings.PILLAR_CTA_ABS_HIGH:g}%",
                c.as_of_date,
                "CTA · local model",
                "/positioning",
                "warning",
                abs(pos) / settings.PILLAR_CTA_ABS_HIGH,
            )
        dist = finite_or_none(c.nearest_pivot_dist_pct)
        if (
            dist is not None
            and abs(dist) <= settings.ALERT_PIVOT_DISTANCE_PCT
            and positive(c.nearest_pivot_price)
            and positive(c.price)
        ):
            yield signal(
                "positioning",
                c.symbol,
                "cta_pivot",
                ("接近 5 日收敛触发位", "Near 5-day pivot"),
                "Δ %",
                dist,
                f"{c.price:g} → {c.nearest_pivot_price:g}",
                c.as_of_date,
                "CTA · local model",
                "/positioning",
                "info",
                1 - abs(dist) / settings.ALERT_PIVOT_DISTANCE_PCT,
            )
    for c in dashboard.cftc_contracts:
        pct = finite_or_none(c.percentile_3y)
        if (
            not c.report_date
            or pct is None
            or settings.PILLAR_CFTC_LOW < pct < settings.PILLAR_CFTC_HIGH
            or not 0
            <= (today - date.fromisoformat(c.report_date)).days
            <= settings.POSITIONING_CFTC_STALE_DAYS
        ):
            continue
        label = "Net %OI" if c.stat_unit == "pct_oi" else "Net contracts"
        yield signal(
            "positioning",
            c.symbol,
            "cftc_crowding",
            ("杠杆基金仓位极值", "Leveraged funds extreme")
            if c.report_type == "tff"
            else ("管理基金仓位极值", "Managed money extreme"),
            f"{label} · 3Y %ile",
            pct,
            f"≤ {settings.PILLAR_CFTC_LOW:g} / ≥ {settings.PILLAR_CFTC_HIGH:g}",
            c.report_date,
            f"CFTC · {c.report_type.upper()} futures",
            "/positioning",
            "warning",
            abs(pct - 50) / 50,
        )
    _, week = positioning["indicators"]
    if week["state"] == "stressed":
        yield signal(
            "positioning",
            "US EQ",
            "cftc_crowding",
            ("杠杆基金仓位极值", "Leveraged funds extreme"),
            "CFTC · 3Y %ile",
            week["value"],
            f"≤ {settings.PILLAR_CFTC_LOW:g} / ≥ {settings.PILLAR_CFTC_HIGH:g}",
            week["date"],
            "CFTC · TFF futures",
            "/positioning",
            "warning",
            abs(week["value"] - 50) / 50,
        )


def rank_signals(rows, pillar, severity, limit):
    selected = [
        r
        for r in rows
        if (not pillar or pillar == r["pillar"]) and (not severity or severity == r["severity"])
    ]
    selected.sort(
        key=lambda r: (
            SEVERITY[r["severity"]],
            -r["deviation"] if r["deviation"] is not None else float("inf"),
            r["id"],
        )
    )
    return selected[:limit]
