"""Alignment and derived liquidity series. Inputs are normalized raw observations."""
from __future__ import annotations

import datetime
import math
from typing import Any, Dict, List, Optional, Sequence

from ..models.liquidity import LiquidityRawPoint

SeriesMap = Dict[str, List[LiquidityRawPoint]]


def _to_date_map(points: Sequence[LiquidityRawPoint]) -> Dict[str, LiquidityRawPoint]:
    out: Dict[str, LiquidityRawPoint] = {}
    for p in points:
        if p.value is not None and math.isfinite(p.value):
            out[p.obs_date] = p
    return out


def _find_nearest_prior(
    target_date: str,
    sorted_dates: List[str],
    date_map: Dict[str, LiquidityRawPoint],
    max_gap_days: int = 7,
) -> Optional[LiquidityRawPoint]:
    if target_date in date_map:
        return date_map[target_date]
    if not sorted_dates:
        return None
    try:
        t_dt = datetime.date.fromisoformat(target_date)
    except ValueError:
        return None

    # Binary search for rightmost date <= target_date
    lo, hi = 0, len(sorted_dates) - 1
    best_idx = -1
    while lo <= hi:
        mid = (lo + hi) // 2
        if sorted_dates[mid] <= target_date:
            best_idx = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if best_idx == -1:
        return None
    cand_date = sorted_dates[best_idx]
    try:
        gap = (t_dt - datetime.date.fromisoformat(cand_date)).days
    except ValueError:
        return None
    if 0 <= gap <= max_gap_days:
        return date_map[cand_date]
    return None


def compute_derived_series_map(
    raw_map: Dict[str, List[LiquidityRawPoint]]
) -> Dict[str, List[LiquidityRawPoint]]:
    """
    Constructs all 22 normalized indicator time series strictly from raw stored series.
    Missing upstream data produces empty lists (never fabricated values).
    """
    derived: Dict[str, List[LiquidityRawPoint]] = {}

    _overnight_spreads(raw_map, derived)
    _reserve_indicators(raw_map, derived)
    _fed_balance_sheet(raw_map, derived)
    tb_map = _to_date_map(raw_map.get("fred_dtb3", []))
    tb_dates = sorted(tb_map.keys())
    _credit_spreads(raw_map, derived, tb_map, tb_dates)
    _treasury_depth(raw_map, derived)
    _dealer_activity(raw_map, derived)
    _financial_conditions(raw_map, derived)
    _yield_curves(raw_map, derived, tb_map, tb_dates)
    _inflation_and_dollar(raw_map, derived)
    return derived


def _overnight_spreads(raw_map: SeriesMap, derived: SeriesMap) -> None:
    sofr_map = _to_date_map(raw_map.get("fred_sofr", []))
    iorb_map = _to_date_map(raw_map.get("fred_iorb", []))
    iorb_dates = sorted(iorb_map.keys())
    effr_map = _to_date_map(raw_map.get("fred_effr", []))

    # 1. SOFR - IORB (bps)
    pts: List[LiquidityRawPoint] = []
    for d in sorted(sofr_map.keys()):
        iorb = _find_nearest_prior(d, iorb_dates, iorb_map, max_gap_days=7)
        if iorb is not None and iorb.value is not None and sofr_map[d].value is not None:
            spread_bps = (sofr_map[d].value - iorb.value) * 100.0
            pts.append(
                LiquidityRawPoint(
                    series_id="sofr_iorb",
                    obs_date=d,
                    value=round(spread_bps, 2),
                    meta={"sofr_pct": round(sofr_map[d].value, 3), "iorb_pct": round(iorb.value, 3), "iorb_date": iorb.obs_date},
                    source="FRED:SOFR-IORB",
                )
            )
    derived["sofr_iorb"] = pts

    # 2. EFFR - IORB (bps)
    pts = []
    for d in sorted(effr_map.keys()):
        iorb = _find_nearest_prior(d, iorb_dates, iorb_map, max_gap_days=7)
        if iorb is not None and iorb.value is not None and effr_map[d].value is not None:
            spread_bps = (effr_map[d].value - iorb.value) * 100.0
            pts.append(
                LiquidityRawPoint(
                    series_id="effr_iorb",
                    obs_date=d,
                    value=round(spread_bps, 2),
                    meta={"effr_pct": round(effr_map[d].value, 3), "iorb_pct": round(iorb.value, 3), "iorb_date": iorb.obs_date},
                    source="FRED:EFFR-IORB",
                )
            )
    derived["effr_iorb"] = pts

    # 3. SOFR - EFFR (bps)
    pts = []
    for d in sorted(sofr_map.keys()):
        if d in effr_map and sofr_map[d].value is not None and effr_map[d].value is not None:
            spread_bps = (sofr_map[d].value - effr_map[d].value) * 100.0
            pts.append(
                LiquidityRawPoint(
                    series_id="sofr_effr",
                    obs_date=d,
                    value=round(spread_bps, 2),
                    meta={"sofr_pct": round(sofr_map[d].value, 3), "effr_pct": round(effr_map[d].value, 3)},
                    source="FRED:SOFR-EFFR",
                )
            )
    derived["sofr_effr"] = pts


def _reserve_indicators(raw_map: SeriesMap, derived: SeriesMap) -> None:
    # 4. RDE (NY Fed official)
    derived["rde"] = [
        LiquidityRawPoint(
            series_id="rde",
            obs_date=p.obs_date,
            value=round(p.value, 4),
            meta=dict(p.meta),
            source=p.source,
        )
        for p in raw_map.get("nyfed_rde", [])
        if p.value is not None
    ]

    # 5. SRF Usage ($B): Prefer NY Fed Repo API, fallback to FRED RPONTSYD
    # Prefer NY Fed on the same observation date only. Zero is an observation.
    srf = _to_date_map(raw_map.get("fred_rpontsyd", []))
    srf.update(_to_date_map(raw_map.get("nyfed_srf", [])))
    derived["srf_usage"] = [
        LiquidityRawPoint(
            series_id="srf_usage",
            obs_date=p.obs_date,
            value=round(p.value, 4),
            meta={**p.meta, "source_series": p.series_id, "source_date": p.obs_date,
                  "fallback": p.series_id == "fred_rpontsyd"},
            source=p.source,
        )
        for _, p in sorted(srf.items())
    ]

    # 6. Bank Reserves ($T)
    derived["bank_reserves"] = [
        LiquidityRawPoint(
            series_id="bank_reserves",
            obs_date=p.obs_date,
            value=round(p.value / 1_000_000.0, 4),
            meta={"millions_usd": round(p.value, 1)},
            source=p.source,
        )
        for p in raw_map.get("fred_wresbal", [])
        if p.value is not None
    ]


def _fed_balance_sheet(raw_map: SeriesMap, derived: SeriesMap) -> None:
    # 7. Fed Net Liquidity ($T) = (WALCL - WTREGEN - RRPONTSYD*1000) / 1e6
    walcl_map = _to_date_map(raw_map.get("fred_walcl", []))
    tga_map = _to_date_map(raw_map.get("fred_wtregen", []))
    tga_dates = sorted(tga_map.keys())
    rrp_map = _to_date_map(raw_map.get("fred_rrpontsyd", []))
    rrp_dates = sorted(rrp_map.keys())
    net_liq_pts: List[LiquidityRawPoint] = []
    for d in sorted(walcl_map.keys()):
        w_pt = walcl_map[d]
        t_pt = _find_nearest_prior(d, tga_dates, tga_map, max_gap_days=7)
        r_pt = _find_nearest_prior(d, rrp_dates, rrp_map, max_gap_days=7)
        if w_pt.value is not None and t_pt is not None and t_pt.value is not None and r_pt is not None and r_pt.value is not None:
            net_millions = w_pt.value - t_pt.value - (r_pt.value * 1000.0)
            net_liq_pts.append(
                LiquidityRawPoint(
                    series_id="fed_net_liquidity",
                    obs_date=d,
                    value=round(net_millions / 1_000_000.0, 4),
                    meta={
                        "walcl_t": round(w_pt.value / 1_000_000.0, 4),
                        "tga_b": round(t_pt.value / 1_000.0, 2),
                        "rrp_b": round(r_pt.value, 3),
                        "rrp_date": r_pt.obs_date,
                    },
                    source="FRED:WALCL-WTREGEN-RRPONTSYD",
                )
            )
    derived["fed_net_liquidity"] = net_liq_pts

    # 8-10. Fed Total Assets ($T), TGA ($B), ON RRP ($B)
    derived["fed_total_assets"] = [
        LiquidityRawPoint(
            series_id="fed_total_assets",
            obs_date=p.obs_date,
            value=round(p.value / 1_000_000.0, 4),
            meta={"millions_usd": round(p.value, 1)},
            source=p.source,
        )
        for p in raw_map.get("fred_walcl", [])
        if p.value is not None
    ]
    derived["tga_balance"] = [
        LiquidityRawPoint(
            series_id="tga_balance",
            obs_date=p.obs_date,
            value=round(p.value / 1_000.0, 2),
            meta={"millions_usd": round(p.value, 1)},
            source=p.source,
        )
        for p in raw_map.get("fred_wtregen", [])
        if p.value is not None
    ]
    derived["on_rrp"] = [
        LiquidityRawPoint(
            series_id="on_rrp",
            obs_date=p.obs_date,
            value=round(p.value, 3),
            meta={},
            source=p.source,
        )
        for p in raw_map.get("fred_rrpontsyd", [])
        if p.value is not None
    ]


def _credit_spreads(raw_map: SeriesMap, derived: SeriesMap, tb_map: Dict[str, LiquidityRawPoint], tb_dates: List[str]) -> None:
    # 11. HY OAS (bps) & 12. IG OAS (bps)
    derived["hy_oas"] = [
        LiquidityRawPoint(
            series_id="hy_oas",
            obs_date=p.obs_date,
            value=round(p.value * 100.0, 1),
            meta={"pct": round(p.value, 3)},
            source=p.source,
        )
        for p in raw_map.get("fred_hy_oas", [])
        if p.value is not None
    ]
    derived["ig_oas"] = [
        LiquidityRawPoint(
            series_id="ig_oas",
            obs_date=p.obs_date,
            value=round(p.value * 100.0, 1),
            meta={"pct": round(p.value, 3)},
            source=p.source,
        )
        for p in raw_map.get("fred_ig_oas", [])
        if p.value is not None
    ]

    # 13. CP - T-Bill Spread (bps): DCPF3M - DTB3
    cp_map = _to_date_map(raw_map.get("fred_dcpf3m", []))
    cp_pts: List[LiquidityRawPoint] = []
    for d in sorted(cp_map.keys()):
        tb = _find_nearest_prior(d, tb_dates, tb_map, max_gap_days=3)
        if tb is not None and tb.value is not None and cp_map[d].value is not None:
            cp_pts.append(
                LiquidityRawPoint(
                    series_id="cp_tbill_spread",
                    obs_date=d,
                    value=round((cp_map[d].value - tb.value) * 100.0, 2),
                    meta={"cp_3m_pct": round(cp_map[d].value, 3), "tbill_3m_pct": round(tb.value, 3)},
                    source="FRED:DCPF3M-DTB3",
                )
            )
    derived["cp_tbill_spread"] = cp_pts


def _treasury_depth(raw_map: SeriesMap, derived: SeriesMap) -> None:
    # 14. Treasury Market Depth Proxy: Curve Fitting Noise RMSE (bps) = RMSE(CMT - SVENPY)
    sven_map = _to_date_map(raw_map.get("fed_svenpy", []))
    cmt_maps = {
        "02": _to_date_map(raw_map.get("fred_dgs2", [])),
        "05": _to_date_map(raw_map.get("fred_dgs5", [])),
        "10": _to_date_map(raw_map.get("fred_dgs10", [])),
        "20": _to_date_map(raw_map.get("fred_dgs20", [])),
        "30": _to_date_map(raw_map.get("fred_dgs30", [])),
    }
    depth_pts: List[LiquidityRawPoint] = []
    for d in sorted(sven_map.keys()):
        sv_meta = sven_map[d].meta or {}
        diffs: List[float] = []
        residuals: Dict[str, float] = {}
        for tenor in ("02", "05", "10", "20", "30"):
            sv = sv_meta.get(tenor)
            cmt_pt = cmt_maps[tenor].get(d)
            if sv is not None and cmt_pt is not None and cmt_pt.value is not None:
                diff_bps = (cmt_pt.value - float(sv)) * 100.0
                diffs.append(diff_bps)
                residuals[f"r{tenor}_bps"] = round(diff_bps, 2)
        if len(diffs) >= 4:
            rmse = math.sqrt(sum(x * x for x in diffs) / len(diffs))
            depth_pts.append(
                LiquidityRawPoint(
                    series_id="treasury_market_depth",
                    obs_date=d,
                    value=round(rmse, 3),
                    meta=residuals,
                    source="FED_BOARD:SVENPY_VS_FRED_CMT",
                )
            )
    derived["treasury_market_depth"] = depth_pts


def _dealer_activity(raw_map: SeriesMap, derived: SeriesMap) -> None:
    # 15. MOVE Index
    derived["move_index"] = [
        LiquidityRawPoint(
            series_id="move_index",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta=dict(p.meta),
            source=p.source,
        )
        for p in raw_map.get("yahoo_move", [])
        if p.value is not None
    ]

    # 16-17. Primary Dealer Treasury Fails ($B) & Turnover ($B)
    derived["treasury_fails"] = [
        LiquidityRawPoint(
            series_id="treasury_fails",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta={},
            source=p.source,
        )
        for p in raw_map.get("nyfed_pd_treasury_fails", [])
        if p.value is not None
    ]

    pos_map = _to_date_map(raw_map.get("nyfed_pd_treasury_positions", []))
    pos_dates = sorted(pos_map.keys())
    turnover_pts: List[LiquidityRawPoint] = []
    for p in raw_map.get("nyfed_pd_treasury_volume", []):
        if p.value is None:
            continue
        pos_pt = _find_nearest_prior(p.obs_date, pos_dates, pos_map, max_gap_days=7)
        meta: Dict[str, Any] = {}
        if pos_pt is not None and pos_pt.value is not None:
            meta["net_position_b"] = round(pos_pt.value, 2)
        turnover_pts.append(
            LiquidityRawPoint(
                series_id="dealer_treasury_turnover",
                obs_date=p.obs_date,
                value=round(p.value, 2),
                meta=meta,
                source=p.source,
            )
        )
    derived["dealer_treasury_turnover"] = turnover_pts


def _financial_conditions(raw_map: SeriesMap, derived: SeriesMap) -> None:
    # 18. OFR FSI
    derived["ofr_fsi"] = [
        LiquidityRawPoint(
            series_id="ofr_fsi",
            obs_date=p.obs_date,
            value=round(p.value, 3),
            meta=dict(p.meta),
            source=p.source,
        )
        for p in raw_map.get("ofr_fsi", [])
        if p.value is not None
    ]

    # 19. NFCI (with ANFCI audit)
    anfci_map = _to_date_map(raw_map.get("fred_anfci", []))
    nfci_pts: List[LiquidityRawPoint] = []
    for p in raw_map.get("fred_nfci", []):
        if p.value is None:
            continue
        meta = {}
        ap = anfci_map.get(p.obs_date)
        if ap is not None and ap.value is not None:
            meta["anfci"] = round(ap.value, 3)
        nfci_pts.append(
            LiquidityRawPoint(
                series_id="nfci",
                obs_date=p.obs_date,
                value=round(p.value, 3),
                meta=meta,
                source=p.source,
            )
        )
    derived["nfci"] = nfci_pts

    # 20. STLFSI4
    derived["stlfsi4"] = [
        LiquidityRawPoint(series_id="stlfsi4", obs_date=p.obs_date, value=round(p.value, 3), meta={}, source=p.source)
        for p in raw_map.get("fred_stlfsi4", [])
        if p.value is not None
    ]

    # 21. VIX
    derived["vix"] = [
        LiquidityRawPoint(series_id="vix", obs_date=p.obs_date, value=round(p.value, 2), meta={}, source=p.source)
        for p in raw_map.get("fred_vixcls", [])
        if p.value is not None
    ]


def _yield_curves(raw_map: SeriesMap, derived: SeriesMap, tb_map: Dict[str, LiquidityRawPoint], tb_dates: List[str]) -> None:
    # 22. 10Y-2Y Curve (%)
    derived["curve_10y2y"] = [
        LiquidityRawPoint(
            series_id="curve_10y2y",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta={"bps": round(p.value * 100.0, 1)},
            source=p.source,
        )
        for p in raw_map.get("fred_t10y2y", [])
        if p.value is not None
    ]

    # 23. SOFR 99th - 1st Percentile Tail Dispersion (bps)
    derived["sofr_dispersion"] = [
        LiquidityRawPoint(
            series_id="sofr_dispersion",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta=dict(p.meta),
            source=p.source,
        )
        for p in raw_map.get("nyfed_sofr_dist", [])
        if p.value is not None
    ]

    # 24. 10Y - 3M Treasury Spread (%) from DGS10 - DTB3
    dgs10_map = _to_date_map(raw_map.get("fred_dgs10", []))
    dgs2_map = _to_date_map(raw_map.get("fred_dgs2", []))
    dgs5_map = _to_date_map(raw_map.get("fred_dgs5", []))
    c3m10_pts: List[LiquidityRawPoint] = []
    for d in sorted(dgs10_map.keys()):
        tb = _find_nearest_prior(d, tb_dates, tb_map, max_gap_days=3)
        if tb is not None and tb.value is not None and dgs10_map[d].value is not None:
            sp = dgs10_map[d].value - tb.value
            c3m10_pts.append(
                LiquidityRawPoint(
                    series_id="curve_3m10y",
                    obs_date=d,
                    value=round(sp, 2),
                    meta={
                        "dgs10_pct": round(dgs10_map[d].value, 3),
                        "dtb3_pct": round(tb.value, 3),
                        "bps": round(sp * 100.0, 1),
                    },
                    source="FRED:DGS10-DTB3",
                )
            )
    derived["curve_3m10y"] = c3m10_pts

    # 25. 2s5s10s Treasury Butterfly Curvature (bps) = (2*DGS5 - DGS2 - DGS10)*100
    fly_pts: List[LiquidityRawPoint] = []
    for d in sorted(dgs5_map.keys()):
        if d in dgs2_map and d in dgs10_map:
            v2, v5, v10 = dgs2_map[d].value, dgs5_map[d].value, dgs10_map[d].value
            if v2 is not None and v5 is not None and v10 is not None:
                fly_bps = (2.0 * v5 - v2 - v10) * 100.0
                fly_pts.append(
                    LiquidityRawPoint(
                        series_id="curve_2s5s10s",
                        obs_date=d,
                        value=round(fly_bps, 1),
                        meta={"dgs2": round(v2, 3), "dgs5": round(v5, 3), "dgs10": round(v10, 3)},
                        source="FRED:2xDGS5-DGS2-DGS10",
                    )
                )
    derived["curve_2s5s10s"] = fly_pts


def _inflation_and_dollar(raw_map: SeriesMap, derived: SeriesMap) -> None:
    # 26. 10Y TIPS Real Yield (%)
    derived["real_yield_10y"] = [
        LiquidityRawPoint(
            series_id="real_yield_10y",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta={},
            source=p.source,
        )
        for p in raw_map.get("fred_dfii10", [])
        if p.value is not None
    ]

    # 27. 10Y Breakeven Inflation (%)
    derived["breakeven_10y"] = [
        LiquidityRawPoint(
            series_id="breakeven_10y",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta={},
            source=p.source,
        )
        for p in raw_map.get("fred_t10yie", [])
        if p.value is not None
    ]

    # 28. Trade-Weighted US Dollar Broad Index
    derived["usd_broad"] = [
        LiquidityRawPoint(
            series_id="usd_broad",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta={},
            source=p.source,
        )
        for p in raw_map.get("fred_dtwexbgs", [])
        if p.value is not None
    ]
