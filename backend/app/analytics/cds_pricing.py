from __future__ import annotations
import datetime
import math
from dataclasses import dataclass
from functools import lru_cache
from typing import List, Optional, Tuple


from .market_calendar import add_us_business_days, adjust_modified_following


def adjust_imm_business_day(d: datetime.date) -> datetime.date:
    """Modified Following adjustment for IMM weekend and US bank holiday dates."""
    return adjust_modified_following(d, bond_calendar=True)


def add_business_days(d: datetime.date, n: int) -> datetime.date:
    """Adds n US bond/bank business days (skipping weekends and US bank holidays)."""
    return add_us_business_days(d, n, bond_calendar=True)


def prev_imm_date(step_in_date: datetime.date) -> datetime.date:
    """
    Returns the most recent ISDA IMM coupon date (Mar/Jun/Sep/Dec 20, adjusted for weekends)
    on or before step_in_date.
    """
    imm_months = (3, 6, 9, 12)
    candidates: List[datetime.date] = []
    for yr in (step_in_date.year - 1, step_in_date.year):
        for m in imm_months:
            d_adj = adjust_imm_business_day(datetime.date(yr, m, 20))
            if d_adj <= step_in_date:
                candidates.append(d_adj)
    return max(candidates)


def imm_coupon_schedule(step_in_date: datetime.date, maturity_date: datetime.date) -> List[datetime.date]:
    """
    Generates quarterly ISDA IMM coupon dates strictly after step_in_date up to maturity_date.
    """
    imm_months = (3, 6, 9, 12)
    dates_out: List[datetime.date] = []
    start_year = step_in_date.year
    end_year = maturity_date.year + 1

    for yr in range(start_year, end_year + 1):
        for m in imm_months:
            raw_d = datetime.date(yr, m, 20)
            if raw_d >= maturity_date:
                if maturity_date > step_in_date and (not dates_out or dates_out[-1] < maturity_date):
                    dates_out.append(maturity_date)
                return dates_out
            adj_d = adjust_imm_business_day(raw_d)
            if adj_d > step_in_date:
                dates_out.append(adj_d)

    if maturity_date > step_in_date and (not dates_out or dates_out[-1] < maturity_date):
        dates_out.append(maturity_date)
    return dates_out


@dataclass(frozen=True)
class _ScheduleGeom:
    # Each tuple: (t_start, t_end, dt_acc_df_end, acc_mid_df_mid)
    periods: Tuple[Tuple[float, float, float, float], ...]
    accrued_unit: float
    df_settle: float
    t_prot_start: float
    t_prot_end: float


@lru_cache(maxsize=8192)
def _build_schedule_geom(
    trade_date: datetime.date, maturity_date: datetime.date, r_rounded: float
) -> _ScheduleGeom:
    step_in = trade_date + datetime.timedelta(days=1)
    cash_settle = add_business_days(trade_date, 3)
    prev_cpn = prev_imm_date(step_in)
    sched = imm_coupon_schedule(step_in, maturity_date)

    t_settle = (cash_settle - trade_date).days / 365.0
    df_settle = math.exp(-r_rounded * t_settle)
    accrued_unit = max(0, (step_in - prev_cpn).days) / 360.0

    t_step_in = (step_in - trade_date).days / 365.0
    periods: List[Tuple[float, float, float, float]] = []
    last_cpn = prev_cpn

    for c_dt in sched:
        t_start = max(t_step_in, (last_cpn - trade_date).days / 365.0)
        t_end = (c_dt - trade_date).days / 365.0
        extra_day = 1 if c_dt == maturity_date else 0
        dt_acc = ((c_dt - last_cpn).days + extra_day) / 360.0
        df_end = math.exp(-r_rounded * t_end)
        dt_acc_df_end = dt_acc * df_end

        if t_end > t_start:
            t_mid = 0.5 * (t_start + t_end)
            df_mid = math.exp(-r_rounded * t_mid)
            start_day_offset = max(step_in, last_cpn)
            acc_mid_days = 0.5 * ((start_day_offset - last_cpn).days + (c_dt - last_cpn).days)
            acc_mid_df_mid = (acc_mid_days / 360.0) * df_mid
        else:
            acc_mid_df_mid = 0.0

        periods.append((t_start, t_end, dt_acc_df_end, acc_mid_df_mid))
        last_cpn = c_dt

    t_prot_end = ((maturity_date - trade_date).days + 1) / 365.0
    return _ScheduleGeom(
        periods=tuple(periods),
        accrued_unit=accrued_unit,
        df_settle=df_settle,
        t_prot_start=t_step_in,
        t_prot_end=t_prot_end,
    )


def _cds_legs_for_hazard_rate(
    lam: float,
    trade_date: datetime.date,
    maturity_date: datetime.date,
    r: float,
    recovery: float,
) -> Tuple[float, float, float, float]:
    """
    Computes ISDA flat-hazard-rate CDS components for a unit notional (1.0):
      - pv_prot: protection leg PV at trade_date
      - rpv01_dirty: full premium leg PV per unit coupon (includes first full coupon)
      - accrued_unit: accrued coupon fraction from prev IMM to step_in (ACT/360)
      - df_settle: discount factor from cash settlement date (T+3 bus days) to trade_date
    """
    r_key = round(r, 6)
    geom = _build_schedule_geom(trade_date, maturity_date, r_key)
    lgd = 1.0 - recovery
    exp = math.exp

    rpv01_dirty = 0.0
    for t_start, t_end, dt_acc_df_end, acc_mid_df_mid in geom.periods:
        surv_end = exp(-lam * t_end)
        rpv01_dirty += dt_acc_df_end * surv_end
        if acc_mid_df_mid > 0.0:
            rpv01_dirty += acc_mid_df_mid * (exp(-lam * t_start) - surv_end)

    if geom.t_prot_end <= geom.t_prot_start:
        return 0.0, 0.0, geom.accrued_unit, geom.df_settle

    denom = r_key + lam
    if denom <= 1e-12:
        pv_prot = lgd * lam * (geom.t_prot_end - geom.t_prot_start)
    else:
        pv_prot = lgd * (lam / denom) * (
            exp(-denom * geom.t_prot_start) - exp(-denom * geom.t_prot_end)
        )

    return pv_prot, rpv01_dirty, geom.accrued_unit, geom.df_settle


def par_spread_from_hazard_rate(
    lam: float,
    trade_date: datetime.date,
    maturity_date: datetime.date,
    r: float = 0.041,
    recovery: float = 0.40,
) -> float:
    """
    Returns exact par CDS spread (decimal, e.g. 0.0150 = 150 bps) that produces
    zero clean upfront under the ISDA CDS Standard Model:
        PV_prot(lam) = s * (RPV01_dirty(lam) - accrued_unit * df_settle)
    """
    pv_prot, rpv01_dirty, accrued_unit, df_settle = _cds_legs_for_hazard_rate(
        lam, trade_date, maturity_date, r, recovery
    )
    rpv01_clean = rpv01_dirty - accrued_unit * df_settle
    if rpv01_clean <= 1e-12:
        return 0.0
    return pv_prot / rpv01_clean


def solve_hazard_rate_for_par_spread(
    par_spread: float,
    trade_date: datetime.date,
    maturity_date: datetime.date,
    r: float = 0.041,
    recovery: float = 0.40,
) -> float:
    """Inverts par_spread (decimal) -> constant flat hazard rate lambda (per year)."""
    if par_spread <= 0:
        return 0.0
    lo, hi = 0.0, max(5.0, par_spread / max(1.0 - recovery, 0.05) * 3.0)
    for _ in range(48):
        mid = 0.5 * (lo + hi)
        s_mid = par_spread_from_hazard_rate(mid, trade_date, maturity_date, r, recovery)
        if s_mid < par_spread:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def par_spread_to_upfront(
    par_spread: float,
    coupon: float,
    trade_date: datetime.date,
    maturity_date: datetime.date,
    r: float = 0.041,
    recovery: float = 0.40,
) -> Tuple[float, float, float]:
    """
    Converts a par CDS spread (decimal) and standard coupon (decimal, e.g. 0.01 or 0.05)
    into (dirty_upfront, clean_upfront, accrued_amount) as fractions of notional.
    Positive upfront means protection buyer pays protection seller at T+3 cash settle.
    """
    lam = solve_hazard_rate_for_par_spread(par_spread, trade_date, maturity_date, r, recovery)
    pv_prot, rpv01_dirty, accrued_unit, df_settle = _cds_legs_for_hazard_rate(
        lam, trade_date, maturity_date, r, recovery
    )
    accrued = accrued_unit * coupon
    dirty_upfront = (pv_prot - coupon * rpv01_dirty) / df_settle
    clean_upfront = dirty_upfront + accrued
    return dirty_upfront, clean_upfront, accrued


def dirty_upfront_to_par_spread(
    dirty_upfront: float,
    coupon: float,
    trade_date: datetime.date,
    maturity_date: datetime.date,
    r: float = 0.041,
    recovery: float = 0.40,
) -> Optional[float]:
    """
    Inverts signed dirty upfront fraction (cash exchanged at T+3 / Notional;
    positive = buyer pays seller) into exact ISDA par CDS spread (decimal).
    Returns None if the upfront implies a non-positive (arbitrage/impossible) spread.
    """
    if maturity_date <= trade_date + datetime.timedelta(days=30):
        return None

    pv_prot_0, rpv01_0, _, df_s = _cds_legs_for_hazard_rate(
        1e-9, trade_date, maturity_date, r, recovery
    )
    min_dirty = (pv_prot_0 - coupon * rpv01_0) / df_s
    if dirty_upfront <= min_dirty + 1e-6:
        return None

    hi_lam = 15.0  # ~90,000 bps
    pv_prot_hi, rpv01_hi, _, _ = _cds_legs_for_hazard_rate(
        hi_lam, trade_date, maturity_date, r, recovery
    )
    max_dirty = (pv_prot_hi - coupon * rpv01_hi) / df_s
    if dirty_upfront >= max_dirty:
        return None

    lo, hi = 1e-9, hi_lam
    for _ in range(48):
        mid = 0.5 * (lo + hi)
        pv_prot, rpv01_dirty, _, df_settle = _cds_legs_for_hazard_rate(
            mid, trade_date, maturity_date, r, recovery
        )
        du_mid = (pv_prot - coupon * rpv01_dirty) / df_settle
        if du_mid < dirty_upfront:
            lo = mid
        else:
            hi = mid

    lam_sol = 0.5 * (lo + hi)
    return par_spread_from_hazard_rate(lam_sol, trade_date, maturity_date, r, recovery)


def clean_upfront_to_par_spread(
    clean_upfront: float,
    coupon: float,
    trade_date: datetime.date,
    maturity_date: datetime.date,
    r: float = 0.041,
    recovery: float = 0.40,
) -> Optional[float]:
    """Converts signed clean upfront fraction (e.g. 0.16 = 16 pts upfront) to par CDS spread."""
    step_in = trade_date + datetime.timedelta(days=1)
    prev_cpn = prev_imm_date(step_in)
    accrued = (max(0, (step_in - prev_cpn).days) / 360.0) * coupon
    dirty_upfront = clean_upfront - accrued
    return dirty_upfront_to_par_spread(dirty_upfront, coupon, trade_date, maturity_date, r, recovery)


def implied_cumulative_default_prob(
    par_spread_bps: float,
    horizon_years: float = 5.0,
    recovery: float = 0.40,
) -> Optional[float]:
    """
    Computes risk-neutral cumulative probability of default over horizon_years (in %)
    under flat hazard rate approximation: PD(T) = 1 - exp(-(s / (1 - R)) * T).
    """
    if par_spread_bps is None or par_spread_bps < 0:
        return None
    lgd = max(1.0 - recovery, 0.05)
    lam = (par_spread_bps / 10000.0) / lgd
    pd_val = 1.0 - math.exp(-lam * horizon_years)
    return round(pd_val * 100.0, 2)


def calculate_forward_hazard_curve(
    spread_1y_bps: Optional[float] = None,
    spread_3y_bps: Optional[float] = None,
    spread_5y_bps: Optional[float] = None,
    spread_10y_bps: Optional[float] = None,
    recovery: float = 0.40,
) -> dict:
    """
    Bootstraps piecewise-constant forward hazard rates and conditional default probabilities
    across available multi-tenor CDS points (1Y / 3Y / 5Y / 10Y) using the standard
    credit-triangle survival approximation: S(T) = exp(-s(T)/(1-R) * T).

    Returns strictly None for missing segments; flags inverted/negative forward hazard
    rates when short-dated credit distress exceeds longer-dated par spreads.
    """
    lgd = max(1.0 - recovery, 0.05)
    raw_tenors = [
        (1.0, "1Y", spread_1y_bps),
        (3.0, "3Y", spread_3y_bps),
        (5.0, "5Y", spread_5y_bps),
        (10.0, "10Y", spread_10y_bps),
    ]
    available = [(t, lbl, float(sp)) for t, lbl, sp in raw_tenors if sp is not None and sp >= 0]
    if not available:
        return {"points": [], "segments": [], "has_negative_forward_hazard": False}

    points = []
    for t, lbl, sp in available:
        avg_lam = (sp / 10000.0) / lgd
        cum_pd = (1.0 - math.exp(-avg_lam * t)) * 100.0
        points.append(
            {
                "tenor_years": t,
                "tenor_label": lbl,
                "par_spread_bps": round(sp, 2),
                "avg_hazard_bps": round(avg_lam * 10000.0, 1),
                "cumulative_pd_pct": round(cum_pd, 2),
            }
        )

    segments = []
    has_negative = False
    prev_t = 0.0
    prev_cum_lam = 0.0
    prev_lbl = "0Y"
    for t, lbl, sp in available:
        cum_lam = ((sp / 10000.0) / lgd) * t
        dt = t - prev_t
        if dt > 0:
            fwd_lam = (cum_lam - prev_cum_lam) / dt
            if fwd_lam < 0:
                has_negative = True
            cond_pd = (1.0 - math.exp(-max(0.0, fwd_lam) * dt)) * 100.0 if fwd_lam >= 0 else None
            segments.append(
                {
                    "segment": f"{prev_lbl}-{lbl}",
                    "start_year": prev_t,
                    "end_year": t,
                    "forward_hazard_bps": round(fwd_lam * 10000.0, 1),
                    "forward_spread_bps": round(fwd_lam * lgd * 10000.0, 1),
                    "conditional_pd_pct": round(cond_pd, 2) if cond_pd is not None else None,
                    "is_inverted": fwd_lam < 0,
                }
            )
        prev_t = t
        prev_cum_lam = cum_lam
        prev_lbl = lbl

    return {
        "points": points,
        "segments": segments,
        "has_negative_forward_hazard": has_negative,
        "recovery_rate": recovery,
    }


def merton_fair_cds_bps(
    equity_vol: Optional[float],
    leverage_ratio: float,
    risk_free_rate: float = 0.041,
    horizon_years: float = 5.0,
    recovery: float = 0.40,
) -> Optional[float]:
    """
    Structural Merton / CreditGrades-style theoretical fair-value 5Y CDS spread (bps)
    implied by equity implied volatility (decimal, e.g. 0.35) and effective default
    barrier / leverage ratio L in (0.01, 0.98):
        sigma_A = equity_vol * (1 - L * 0.65)
        d2 = (ln(1 / L) + (r - 0.5 * sigma_A^2) * T) / (sigma_A * sqrt(T))
        PD(T) = N(-d2)
        s_fair = -(1 - R) / T * ln(1 - PD(T)) * 10000

    Returns strictly None when inputs are missing or invalid.
    """
    if (
        equity_vol is None
        or equity_vol <= 0.005
        or leverage_ratio <= 0.01
        or leverage_ratio >= 0.99
        or horizon_years <= 0
    ):
        return None
    from scipy.stats import norm

    sigma_a = max(0.01, float(equity_vol) * (1.0 - 0.65 * float(leverage_ratio)))
    sqrt_t = math.sqrt(horizon_years)
    d2 = (math.log(1.0 / float(leverage_ratio)) + (risk_free_rate - 0.5 * sigma_a * sigma_a) * horizon_years) / (
        sigma_a * sqrt_t
    )
    pd_val = float(norm.cdf(-d2))
    pd_clamped = min(max(pd_val, 1e-9), 0.999999)
    lgd = max(1.0 - recovery, 0.05)
    fair_spread = -(lgd / horizon_years) * math.log(1.0 - pd_clamped) * 10000.0
    if not math.isfinite(fair_spread):
        return None
    return round(float(fair_spread), 2)


def calibrate_merton_leverage(
    target_cds_bps: Optional[float],
    ref_equity_vol: Optional[float],
    risk_free_rate: float = 0.041,
    horizon_years: float = 5.0,
    recovery: float = 0.40,
) -> Optional[float]:
    """
    Calibrates the effective Merton structural leverage/barrier ratio L* that matches
    an issuer's trailing median actual 5Y CDS spread and trailing median equity IV.
    Strictly empirical market-implied calibration (no fabricated balance-sheet debt).
    """
    if target_cds_bps is None or ref_equity_vol is None or target_cds_bps <= 0.5 or ref_equity_vol <= 0.02:
        return None

    lo, hi = 0.02, 0.96
    s_lo = merton_fair_cds_bps(ref_equity_vol, lo, risk_free_rate, horizon_years, recovery)
    s_hi = merton_fair_cds_bps(ref_equity_vol, hi, risk_free_rate, horizon_years, recovery)
    if s_lo is None or s_hi is None:
        return None
    if target_cds_bps <= s_lo:
        return round(lo, 4)
    if target_cds_bps >= s_hi:
        return round(hi, 4)

    for _ in range(42):
        mid = 0.5 * (lo + hi)
        s_mid = merton_fair_cds_bps(ref_equity_vol, mid, risk_free_rate, horizon_years, recovery)
        if s_mid is None:
            return None
        if s_mid < target_cds_bps:
            lo = mid
        else:
            hi = mid
    return round(0.5 * (lo + hi), 4)
