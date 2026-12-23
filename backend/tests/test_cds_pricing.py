import datetime
import pytest

from app.analytics.cds_pricing import (
    clean_upfront_to_par_spread,
    dirty_upfront_to_par_spread,
    implied_cumulative_default_prob,
    par_spread_to_upfront,
)
from app.models.cds import CdsEntityConfig
from app.providers.dtcc_cds import DtccCdsProvider


class _StubTreasuryProvider:
    """Offline stub for TreasuryRateProvider to keep tests 100% network-free."""

    def __init__(self, rate: float = 0.041):
        self.rate = rate

    def get_rate(self, valuation_date: str, tenor: str = "5Y"):
        from app.models.market_data import InterestRateObservation

        return InterestRateObservation(
            valuation_date=valuation_date, rate=self.rate, source="STUB_TREASURY_5Y"
        )


@pytest.mark.parametrize(
    "spread_bps,coupon_bps",
    [
        (42.0, 100.0),
        (99.0, 100.0),
        (100.0, 100.0),
        (148.0, 100.0),
        (370.0, 100.0),
        (157.5, 500.0),
        (1250.0, 500.0),
    ],
)
def test_isda_roundtrip_par_spread_and_upfront(spread_bps, coupon_bps):
    td = datetime.date(2026, 11, 25)
    mat = datetime.date(2031, 12, 20)
    sp_dec = spread_bps / 10000.0
    cpn_dec = coupon_bps / 10000.0

    du, cu, acc = par_spread_to_upfront(sp_dec, cpn_dec, td, mat, r=0.041, recovery=0.40)
    assert acc > 0
    assert abs((cu - du) - acc) < 1e-9

    inv_from_dirty = dirty_upfront_to_par_spread(du, cpn_dec, td, mat, r=0.041, recovery=0.40)
    inv_from_clean = clean_upfront_to_par_spread(cu, cpn_dec, td, mat, r=0.041, recovery=0.40)

    assert inv_from_dirty is not None
    assert inv_from_clean is not None
    assert abs(inv_from_dirty * 10000.0 - spread_bps) < 0.05
    assert abs(inv_from_clean * 10000.0 - spread_bps) < 0.05


@pytest.mark.parametrize(
    "symbol,td_s,mat_s,cpn,true_bps,obs_du",
    [
        ("AMZN", "2026-11-25", "2031-12-20", 0.01, 99.0, -0.0022734),
        ("NVDA", "2026-11-25", "2031-12-20", 0.01, 148.0, 0.018875),
        ("AMD", "2026-11-25", "2031-12-20", 0.05, 157.5, -0.1563684),
        ("GOOGL", "2026-11-24", "2031-12-20", 0.01, 97.0, -0.003127),
        ("MSFT", "2026-11-24", "2031-12-20", 0.01, 51.5, -0.0235668),
        ("ORCL", "2026-11-24", "2031-12-20", 0.01, 370.0, 0.1049333),
        ("AVGO", "2026-11-24", "2031-12-20", 0.01, 190.0, 0.0363846),
        ("META", "2026-11-23", "2031-12-20", 0.01, 114.5, 0.004573),
    ],
)
def test_isda_calibration_against_real_dtcc_prints(symbol, td_s, mat_s, cpn, true_bps, obs_du):
    """Validates < 0.6 bps calibration accuracy against actual dual-reported DTCC SEC trades."""
    td = datetime.date.fromisoformat(td_s)
    mat = datetime.date.fromisoformat(mat_s)
    # Nov 2026 5Y USD SOFR swap benchmark (~4.45%, ~20 bps below 4.65% 5Y US Treasury)
    inv_dec = dirty_upfront_to_par_spread(obs_du, cpn, td, mat, r=0.0445, recovery=0.40)
    assert inv_dec is not None
    assert abs(inv_dec * 10000.0 - true_bps) < 0.6, f"{symbol} error too high: {inv_dec*10000:.2f} vs {true_bps}"


def test_impossible_negative_spread_returns_none():
    td = datetime.date(2026, 11, 25)
    mat = datetime.date(2031, 12, 20)
    # -10% dirty upfront on a 100 bps coupon would require a strongly negative credit spread
    assert dirty_upfront_to_par_spread(-0.10, 0.01, td, mat, r=0.041, recovery=0.40) is None


def test_implied_cumulative_default_prob():
    # At 0 bps -> 0% PD
    assert implied_cumulative_default_prob(0.0) == 0.0
    # At 120 bps, 40% recovery -> lam = 0.02 -> PD(5Y) = 1 - exp(-0.10) = 9.52%
    pd_val = implied_cumulative_default_prob(120.0, horizon_years=5.0, recovery=0.40)
    assert pd_val is not None
    assert abs(pd_val - 9.52) < 0.05


def test_dtcc_provider_parsing_sign_anchoring_and_filtering():
    entities = [
        CdsEntityConfig(
            symbol="ORCL",
            name="Oracle Corporation",
            category="big_tech",
            subsector="Hyperscaler",
            red_code="6EC42L",
            standard_coupon_bps=100,
            default_regime="above_coupon",
            is_points_upfront=False,
            match_patterns=["oracle corporation", "6ec42l"],
        ),
        CdsEntityConfig(
            symbol="INTC",
            name="Intel Corporation",
            category="big_tech",
            subsector="Semis",
            red_code="49D954",
            standard_coupon_bps=100,
            default_regime="above_coupon",
            is_points_upfront=False,
            match_patterns=["intel corporation", "49d954"],
        ),
        CdsEntityConfig(
            symbol="CRWV",
            name="CoreWeave, Inc.",
            category="neocloud",
            subsector="Neocloud",
            red_code="239FAV",
            standard_coupon_bps=500,
            default_regime="above_coupon",
            is_points_upfront=True,
            match_patterns=["coreweave", "239fav"],
        ),
        CdsEntityConfig(
            symbol="NBIS",
            name="Nebius Group N.V.",
            category="neocloud",
            subsector="Neocloud",
            match_patterns=["nebius"],
        ),
        CdsEntityConfig(
            symbol="CDX_IG",
            name="CDX.NA.IG 5Y Index",
            category="benchmark",
            subsector="IG",
            standard_coupon_bps=100,
            match_patterns=["cdx.na.ig"],
        ),
        CdsEntityConfig(
            symbol="CDX_HY",
            name="CDX.NA.HY 5Y Index",
            category="benchmark",
            subsector="HY",
            standard_coupon_bps=500,
            is_points_upfront=True,
            match_patterns=["cdx.na.hy"],
        ),
    ]

    prov = DtccCdsProvider(
        entities=entities,
        cache_dir=None,
        treasury_provider=_StubTreasuryProvider(0.041),
    )

    d1 = datetime.date(2026, 11, 24)
    d2 = datetime.date(2026, 11, 25)

    # Synthetic realistic DTCC CSV rows (100% offline test fixture)
    sec_rows_d1 = [
        # INTC direct spread below coupon (95 bps) -> acts as sign anchor
        {
            "Action type": "NEWT",
            "Event type": "TRAD",
            "UPI FISN": "NA/CDS Corp SN Sr",
            "Notional currency-Leg 1": "USD",
            "Underlying Asset Name": "INTEL CORPORATION",
            "Underlier ID-Leg 1": "49D954",
            "Expiration Date": "2031-12-20",
            "Notional amount-Leg 1": "5,000,000+",
            "Fixed rate-Leg 1": "0.01",
            "Spread-Leg 1": "0.0095",
            "Package indicator": "FALSE",
            "Dissemination Identifier": "ID_INTC_1",
        },
        # CRWV points-upfront trade (should NOT misread 0.0024 as 24 bps!)
        {
            "Action type": "NEWT",
            "Event type": "TRAD",
            "UPI FISN": "NA/CDS Corp SN Sr",
            "Notional currency-Leg 1": "USD",
            "Underlying Asset Name": "COREWEAVE;INC.",
            "Underlier ID-Leg 1": "239FAV",
            "Expiration Date": "2031-12-20",
            "Notional amount-Leg 1": "2,000,000",
            "Fixed rate-Leg 1": "0.05",
            "Spread-Leg 1": "0.0024",
            "Other payment type": "UFRO",
            "Other payment amount": "462000.00",
            "Package indicator": "FALSE",
            "Dissemination Identifier": "ID_CRWV_1",
        },
        # NBIS convertible bond financing swap (non-Sr FISN + MODI -> MUST BE REJECTED!)
        {
            "Action type": "MODI",
            "Event type": "TRAD",
            "UPI FISN": "NA/CDS Corp SN",
            "Notional currency-Leg 1": "USD",
            "Underlying Asset Name": "NEBIUS GROUP NV 2.63 15Mar33",
            "Expiration Date": "2031-12-20",
            "Notional amount-Leg 1": "5,000,000+",
            "Spread-Leg 1": "0.01035",
            "Package indicator": "FALSE",
        },
    ]

    assert [t.coupon_dec for t in prov.parse_sec_rows(sec_rows_d1, d1)] == [0.01, 0.05]
    corrupted = {**sec_rows_d1[0], "Fixed rate-Leg 1": "5"}
    assert prov.parse_sec_rows([corrupted], d1)[0].coupon_dec == 0.01  # entity standard

    # Compute exact unsigned UFRO magnitude for INTC at 94 bps on d2
    du_intc_94, _, _ = par_spread_to_upfront(0.0094, 0.01, d2, datetime.date(2031, 12, 20), r=0.041)
    sec_rows_d2 = [
        # INTC UFRO-only row on d2 (unsigned positive amount, must resolve to ~94 bps using d1 anchor!)
        {
            "Action type": "NEWT",
            "Event type": "TRAD",
            "UPI FISN": "NA/CDS Corp SN Sr",
            "Notional currency-Leg 1": "USD",
            "Underlying Asset Name": "INTEL CORPORATION",
            "Underlier ID-Leg 1": "49D954",
            "Expiration Date": "2031-12-20",
            "Notional amount-Leg 1": "2,000,000",
            "Fixed rate-Leg 1": "0.01",
            "Other payment type": "UFRO",
            "Other payment amount": f"{abs(du_intc_94) * 2_000_000:.2f}",
            "Package indicator": "FALSE",
            "Dissemination Identifier": "ID_INTC_2",
        },
    ]

    cftc_rows_d2 = [
        {
            "Action type": "NEWT",
            "Event type": "TRAD",
            "Notional currency-Leg 1": "USD",
            "UPI Underlier Name": "CDX.NA.IG",
            "Expiration Date": "2031-12-20",
            "Notional amount-Leg 1": "50,000,000",
            "Fixed rate-Leg 1": "0.01",
            "Spread-Leg 1": "0.00616",
            "Package indicator": "FALSE",
        },
        {
            "Action type": "NEWT",
            "Event type": "TRAD",
            "Notional currency-Leg 1": "USD",
            "UPI Underlier Name": "CDX.NA.HY",
            "Expiration Date": "2031-12-20",
            "Notional amount-Leg 1": "10,000,000",
            "Fixed rate-Leg 1": "0.05",
            "Spread-Leg 1": "0.01052",  # Clean price 105.20 -> clean upfront -5.20%
            "Package indicator": "FALSE",
        },
    ]

    raw = (
        prov.parse_sec_rows(sec_rows_d1, d1)
        + prov.parse_sec_rows(sec_rows_d2, d2)
        + prov.parse_cftc_rows(cftc_rows_d2, d2)
    )
    obs = prov.resolve_daily_observations(raw)
    obs_map = {(o.symbol, o.trade_date): o for o in obs}

    # NBIS must NOT appear
    assert not any(o.symbol == "NBIS" for o in obs)

    # INTC on d2 must disambiguate unsigned UFRO to ~94 bps (NOT ~110 bps!)
    intc_d2 = obs_map[("INTC", "2026-11-25")]
    assert intc_d2.par_spread_bps is not None
    assert abs(intc_d2.par_spread_bps - 94.0) < 0.3

    # CRWV must resolve to high-yield spread > 1000 bps (NOT 24 bps!)
    crwv_d1 = obs_map[("CRWV", "2026-11-24")]
    assert crwv_d1.par_spread_bps is not None
    assert crwv_d1.par_spread_bps > 1100.0

    # CDX_IG and CDX_HY benchmarks
    assert abs(obs_map[("CDX_IG", "2026-11-25")].par_spread_bps - 61.6) < 0.1
    hy_spread = obs_map[("CDX_HY", "2026-11-25")].par_spread_bps
    assert hy_spread is not None
    assert 300.0 <= hy_spread <= 420.0
