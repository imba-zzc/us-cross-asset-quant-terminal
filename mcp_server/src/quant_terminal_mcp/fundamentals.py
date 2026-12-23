"""Independent cached valuation and futures reporting sources."""

from typing import Literal

from . import inputs as i
from .client import Response
from .errors import require
from .schemas import Record, result


class Metric(Record):
    latest: float | None
    percentile: i.Score | None
    sample_count: int


class Card(Record):
    index_id: i.Index
    as_of_date: i.Day | None
    constituent_count: int
    covered_pe: int
    covered_ps: int
    covered_pb: int
    covered_pcf: int
    covered_fcf: int
    pe: Metric
    ps: Metric
    pb: Metric
    pcf: Metric
    p_fcf: Metric
    fcf_yield_pct: Metric


class Metadata(Record):
    mode: i.Vintage
    method_version: Literal["filings-v2.1"]
    survivorship_bias: bool
    is_stale: bool
    basis: i.Basis
    years: int


class ValuationData(Record):
    index: Card | None
    metadata: Metadata


def valuation(q: i.Valuation, r: Response):
    raw = r.body
    meta = Metadata.model_validate(raw["metadata"])
    require(
        meta.mode == q.mode
        and meta.basis == raw["basis"] == q.basis
        and meta.years == raw["years"] == q.years,
        "SOURCE_MISMATCH",
    )
    require(isinstance(raw["indices"], list))
    cards = [item for item in raw["indices"] if item["index_id"] == q.index_id]
    require(len(cards) <= 1)
    card = Card.model_validate(cards[0]) if cards else None
    metrics = ("pe", "ps", "pb", "pcf", "p_fcf", "fcf_yield_pct")
    available = [key for key in metrics if card and getattr(card, key).latest is not None]
    warnings = [
        "Current constituents introduce survivorship bias. Prices and corporate actions can be revised."
    ]
    if q.mode == "restated":
        warnings.append("RESTATED uses later revisions. Exclude from point-in-time backtests.")
    if len(available) < len(metrics):
        warnings.append("Missing valuation metrics: " + ", ".join(k for k in metrics if k not in available))
    if meta.is_stale:
        warnings.append("Valuation cache is stale.")
    day = card.as_of_date if card else None
    require(not available or day)
    incomplete = (
        len(available) != len(metrics)
        or meta.is_stale
        or any(getattr(card, k).percentile is None for k in metrics)
        or min(card.covered_pe, card.covered_ps, card.covered_pb, card.covered_pcf, card.covered_fcf)
        < card.constituent_count
    )
    return result(
        q,
        r,
        ValuationData(index=card, metadata=meta),
        time="Latest weekly index observation within selected years. No historical cutoff.",
        dates={"index": day},
        source="SEC filings + ETF constituents + cached market prices and FX",
        version=meta.method_version,
        units={
            "multiples": "x",
            "fcf_yield_pct": "percent",
            "percentile": "0-100",
            "covered": "constituents",
        },
        coverage={
            "available_metrics": len(available),
            "total_metrics": len(metrics),
            "constituents": card.constituent_count if card else None,
        },
        warnings=warnings,
        count=int(bool(available)),
        status="no_data" if not available else "partial" if incomplete else "ok",
    )


class CTA(Record):
    symbol: i.Contract
    as_of_date: i.Day
    cta_position_pct: float
    samples_1y: int | None = None
    samples_3y: int | None = None
    change_5d_pos: float | None
    percentile_1y: i.Score | None
    percentile_3y: i.Score | None


class CFTC(Record):
    symbol: i.Contract
    report_date: i.Day
    report_mode: i.Report
    focus_group: Literal["leveraged_funds", "managed_money"]
    report_type: Literal["tff", "disaggregated"]
    is_stale: bool
    focus_net: float | None
    focus_pct_oi_net: float | None
    open_interest: float | None
    wow_change_net: float | None
    est_notional_b: float | None
    stat_unit: Literal["pct_oi", "contracts"] | None
    samples_1y: int
    samples_3y: int
    zscore_3y: float | None
    percentile_3y: i.Score | None
    percentile_1y: i.Score | None


Equity = Literal["ES", "NQ", "RTY", "YM"]


class Aggregate(Record):
    report_date: i.Day
    report_mode: i.Report
    lev_missing: list[Equity]
    asset_mgr_missing: list[Equity]
    dealer_missing: list[Equity]
    lev_funds_net_notional_b: float | None
    asset_mgr_net_notional_b: float | None
    dealer_net_notional_b: float | None
    equity_lev_wow_b: float | None = None


class PositionData(Record):
    cta_estimates: list[CTA]
    cftc_reports: list[CFTC]
    cftc_equity_aggregate: Aggregate | None
    is_cta_stale: bool
    is_cftc_stale: bool
    missing_cta: list[i.Contract]
    missing_cftc: list[i.Contract]


def positioning(q: i.Position, r: Response):
    raw = r.body
    meta = raw["metadata"]
    require(meta["cftc_report_mode"] == q.report_mode, "SOURCE_MISMATCH")
    cta_day, report_day = meta["cta_as_of_date"], meta["cftc_as_of_date"]
    require(
        all(isinstance(raw[k], list) for k in ("cta_contracts", "cftc_contracts", "cftc_equity_aggregate"))
    )
    cta, cftc = {}, {}
    for card in raw["cta_contracts"]:
        sym = card["symbol"]
        if sym in q.symbols and card["as_of_date"] and card["cta_position_pct"] is not None:
            require(sym not in cta)
            cta[sym] = CTA.model_validate(card)
    for card in raw["cftc_contracts"]:
        sym = card["symbol"]
        if sym not in q.symbols or card["report_mode"] != q.report_mode:
            continue
        if not card["report_date"] or card["focus_net"] is None and card["focus_pct_oi_net"] is None:
            continue
        require(sym not in cftc)
        cftc[sym] = CFTC.model_validate(card)

    # The dashboard may contain older weeks. Never borrow a group total from them.
    equities = {"ES", "NQ", "RTY", "YM"}
    rows = [
        row
        for row in raw["cftc_equity_aggregate"]
        if row["report_mode"] == q.report_mode
        and row["report_date"] == report_day
        and equities.intersection(q.symbols)
    ]
    require(len(rows) <= 1)
    aggregate = None
    if rows:
        aggregate = Aggregate.model_validate({**rows[0], "equity_lev_wow_b": None})
        if aggregate.lev_missing:
            aggregate.lev_funds_net_notional_b = None
        elif aggregate.lev_funds_net_notional_b is not None:
            diag = raw["diagnosis"]
            if diag.get("equity_lev_notional_b") == aggregate.lev_funds_net_notional_b:
                aggregate = Aggregate.model_validate(
                    {**aggregate.model_dump(), "equity_lev_wow_b": diag["equity_lev_wow_b"]}
                )
        if aggregate.asset_mgr_missing:
            aggregate.asset_mgr_net_notional_b = None
        if aggregate.dealer_missing:
            aggregate.dealer_net_notional_b = None
    data = PositionData(
        cta_estimates=[cta[s] for s in q.symbols if s in cta],
        cftc_reports=[cftc[s] for s in q.symbols if s in cftc],
        cftc_equity_aggregate=aggregate,
        is_cta_stale=meta["is_cta_stale"],
        is_cftc_stale=meta["is_cftc_stale"],
        missing_cta=[s for s in q.symbols if s not in cta],
        missing_cftc=[s for s in q.symbols if s not in cftc],
    )
    warnings = [
        "CTA is a local trend estimate. Only CFTC cards supply Z. Report dates describe positions before publication.",
        "CFTC statistics use each card's stat_unit. Dashboard lookback limits charts, not the 52/156-week windows.",
    ]
    diagnostics = []
    if data.missing_cta or data.missing_cftc:
        diagnostics.append("Some requested contracts lack a usable model estimate or report.")
    if data.is_cta_stale or data.is_cftc_stale or any(c.is_stale for c in cftc.values()):
        diagnostics.append("Stale futures data. Check the dates on individual cards.")
    if any(c.report_date != report_day for c in cftc.values()):
        diagnostics.append("Individual report dates differ. Older cards cannot fill the latest week.")
    if equities.intersection(q.symbols) and (
        not aggregate or aggregate.lev_missing or aggregate.asset_mgr_missing or aggregate.dealer_missing
    ):
        diagnostics.append(
            "Incomplete same-date ES/NQ/RTY/YM group. Affected totals and changes are unavailable."
        )
    if any(c.zscore_3y is None or c.focus_pct_oi_net is None for c in cftc.values()):
        diagnostics.append("Missing Z or net %OI. Check sample counts, open interest and units.")
    found = len(set(cta) | set(cftc))
    return result(
        q,
        r,
        data,
        time="Latest CTA observation and CFTC weekly report, independently dated",
        dates={"cta_dashboard": cta_day, "cftc_dashboard": report_day},
        source="Yahoo futures · local CTA estimates + US CFTC TFF/Disaggregated reports",
        units={
            "cta_position_pct": "percent",
            "focus_net": "contracts",
            "focus_pct_oi_net": "percent",
            "percentile": "0-100",
            "zscore": "standard deviations",
            "notional_b": "USD billions",
        },
        coverage=dict(requested=len(q.symbols), cta=len(cta), cftc=len(cftc), equity_denominator=4),
        warnings=warnings + diagnostics,
        count=found,
        status="no_data" if not found else "partial" if diagnostics else "ok",
    )
