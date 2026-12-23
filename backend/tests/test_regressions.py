from __future__ import annotations
import datetime
import pandas as pd
import pytest

from app.analytics.forward import estimate_implied_forward_and_carry
from app.analytics.implied_vol import solve_implied_vol
from app.analytics.market_calendar import is_us_equity_trading_day, us_equity_holidays
from app.analytics.option_selection import (
    filter_valid_quotes,
    order_expiration_candidates_for_fetch,
    select_25delta_iv,
    select_target_expiration_candidates,
)
from app.analytics.pricing import bsm_price_bounds
from app.config import Settings
from app.db.cds_repository import upsert_cds_observations
from app.models.cds import CdsDailyObservation, CdsEntityConfig
from app.models.dashboard import ContractDetail
from app.models.market_data import InterestRateObservation, OptionEODObservation
from app.providers.dtcc_cds import DtccCdsProvider
from app.providers.mock import MockMarketDataProvider
from app.providers.thetadata import ThetaDataMarketDataProvider
from app.services.cds_service import CdsService
from app.services.refresh_service import RefreshService


def test_bid_zero_never_falls_back_to_stale_close():
    """Regression test for NOK 2026-07-07: bid=0, ask=0.33, close=0.84 must NEVER produce mid=0.84."""
    provider = ThetaDataMarketDataProvider(api_key="dummy_key")

    class _FakeClient:
        def option_history_eod(self, **_kwargs):
            return pd.DataFrame(
                [
                    {"strike": 24.0, "right": "C", "bid": 0.0, "ask": 0.33, "close": 0.84, "volume": 1},
                    {"strike": 14.0, "right": "C", "bid": 0.45, "ask": 0.50, "close": 0.48, "volume": 50},
                ]
            )

    provider._client = _FakeClient()
    provider.rate_limiter.interval = 0.0

    obs = provider.get_option_chain_eod("NOK", "2026-08-07", "2026-07-07")
    assert len(obs) == 2

    strike_24 = next(o for o in obs if o.strike == 24.0)
    # Mid must strictly equal (0.0 + 0.33) / 2 = 0.165, NOT 0.84
    assert pytest.approx(strike_24.mid, abs=1e-6) == 0.165
    assert strike_24.mid <= strike_24.ask

    # Quality filter must reject strike 24 (rel_spread = 0.33 / 0.165 = 2.0 > 0.50) and keep strike 14
    valid = filter_valid_quotes(obs, min_mid=0.10, max_relative_spread=0.50)
    assert [v.strike for v in valid] == [14.0]


def test_filter_valid_quotes_rejects_mid_outside_nbbo():
    bad = OptionEODObservation(
        underlying="NOK",
        valuation_date="2026-07-07",
        expiration="2026-08-07",
        dte=31,
        strike=24.0,
        option_type="call",
        bid=0.0,
        ask=0.33,
        mid=0.84,
        close=0.84,
    )
    assert filter_valid_quotes([bad]) == []


def test_spy_monday_prioritizes_friday_expirations():
    """On Monday 2026-08-24, SPY daily Tue/Wed/Thu 29-31D may be unlisted; Friday 32D must be tried first."""
    val_date = "2026-08-24"  # Monday
    expirations = [
        "2026-09-21",  # Mon 28D
        "2026-09-22",  # Tue 29D
        "2026-09-23",  # Wed 30D
        "2026-09-24",  # Thu 31D
        "2026-09-25",  # Fri 32D (standard weekly!)
        "2026-09-18",  # Fri 25D (monthly!)
    ]
    cands = select_target_expiration_candidates(expirations, val_date, target_dte=30, min_dte=21, max_dte=45)
    ordered = order_expiration_candidates_for_fetch(cands, prefer_fridays=True)
    assert ordered[0][0] == "2026-09-25"
    assert ordered[1][0] == "2026-09-18"


def test_wide_delta_bracket_rejected():
    """Interpolation must NOT blindly bridge across a huge 0.50 delta gap."""
    contracts = [
        ContractDetail(strike=130.0, option_type="call", bid=0.5, ask=0.6, mid=0.55, iv=0.40, delta=0.05),
        ContractDetail(strike=100.0, option_type="call", bid=6.0, ask=6.2, mid=6.10, iv=0.30, delta=0.55),
    ]
    iv, eff_delta, summary, err = select_25delta_iv(
        contracts, "call", target_delta=0.25, max_delta_distance=0.08, max_bracket_width=0.25
    )
    assert iv is None
    assert err == "delta_too_far"
    assert summary.selection_method == "none"


def test_implied_vol_no_fake_iv_min_at_intrinsic():
    S, K, T, r, q = 100.0, 90.0, 30.0 / 365.0, 0.04, 0.0
    lower, _ = bsm_price_bounds(S, K, T, r, q, "call")
    # Price sitting right on intrinsic lower bound must return None, NOT fake 0.0001 IV
    assert solve_implied_vol(lower, S, K, T, r, q, "call") is None


def test_extreme_carry_clamped_fallback():
    """Corrupted parity pair yielding |q| > 50% must reject both estimates and emit warnings."""
    spot = 25.0
    T = 30.0 / 365.0
    r = 0.04
    # C - P = +6.0 on K=25, S=25 implies F=31 -> q ~ -2.60 (-260%)
    quotes = [
        OptionEODObservation(
            underlying="INTC", valuation_date="2026-10-29", expiration="2026-11-28",
            dte=30, strike=25.0, option_type="call", bid=7.9, ask=8.1, mid=8.0,
        ),
        OptionEODObservation(
            underlying="INTC", valuation_date="2026-10-29", expiration="2026-11-28",
            dte=30, strike=25.0, option_type="put", bid=1.9, ask=2.1, mid=2.0,
        ),
    ]
    f_val, q_val, samples, dispersion, warnings = estimate_implied_forward_and_carry(quotes, spot, T, r)
    assert "wide_implied_carry" in warnings
    assert "carry_clamped_fallback" in warnings
    assert (f_val, q_val, samples, dispersion) == (None, None, 0, None)


def test_market_calendar_us_holidays():
    h2026 = us_equity_holidays(2026)
    assert datetime.date(2026, 1, 1) in h2026      # New Year's Day
    assert datetime.date(2026, 7, 3) in h2026      # July 4 observed (Sat -> Fri)
    assert datetime.date(2026, 11, 26) in h2026    # Thanksgiving
    assert datetime.date(2026, 12, 25) in h2026    # Christmas
    assert not is_us_equity_trading_day(datetime.date(2026, 11, 26))
    assert is_us_equity_trading_day(datetime.date(2026, 11, 25))


def test_config_env_overrides_thresholds_json(monkeypatch):
    """Environment variables must NOT be clobbered by config/thresholds.json."""
    monkeypatch.setenv("TARGET_DTE", "45")
    monkeypatch.setenv("THETADATA_REQUESTS_PER_MINUTE", "12")
    s = Settings()
    s.load_configs()
    assert s.TARGET_DTE == 45
    assert s.THETADATA_REQUESTS_PER_MINUTE == 12


def test_term_structure_computed_in_mock_mode():
    provider = MockMarketDataProvider()
    svc = RefreshService()
    rate_obs = InterestRateObservation(valuation_date="2026-11-25", rate=0.038, source="US_TREASURY_1M")
    rec = svc.process_symbol(provider, "NVDA", "2026-11-25", rate_obs, fetch_term_structure=True)
    assert rec.status == "valid"
    assert rec.atm_iv is not None
    assert rec.iv_90d is not None
    assert rec.term_slope_30_90 is not None
    assert rec.term_dte is not None and 60 <= rec.term_dte <= 120


def test_cds_staleness_and_sparse_1d_delta_and_csv_export(api_client, db_session):
    upsert_cds_observations(
        db_session,
        [
            # Sparse entity with a 20-day gap -> change_1d_bps must be None, and stale vs 2026-11-25
            CdsDailyObservation(
                symbol="EQIX",
                entity_name="Equinix, Inc.",
                category="neocloud",
                trade_date="2026-10-08",
                par_spread_bps=120.0,
                trade_count=2,
                status="valid",
            ),
            CdsDailyObservation(
                symbol="EQIX",
                entity_name="Equinix, Inc.",
                category="neocloud",
                trade_date="2026-10-28",
                par_spread_bps=135.0,
                trade_count=3,
                status="valid",
            ),
            # Fresh entity on 2026-11-25
            CdsDailyObservation(
                symbol="ORCL",
                entity_name="Oracle Corporation",
                category="big_tech",
                trade_date="2026-11-25",
                par_spread_bps=365.0,
                trade_count=10,
                direct_spread_count=3,
                status="valid",
            ),
        ],
    )

    svc = CdsService()
    dash = svc.get_dashboard(db_session, lookback_days=90)
    by_sym = {e.symbol: e for e in dash.entities}
    assert by_sym["EQIX"].change_1d_bps is None
    assert by_sym["EQIX"].is_stale is True
    assert by_sym["EQIX"].stale_days == 28
    assert by_sym["ORCL"].is_stale is False

    # CSV export endpoint
    csv_res = api_client.get("/api/cds/export?lookback_days=90")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "par_spread_bps" in csv_res.text
    assert "ORCL" in csv_res.text


def test_cds_historical_anchors_disambiguate_incremental_ufro():
    """Incremental single-day UFRO batch with no direct prints must use historical DB anchors."""
    from app.analytics.cds_pricing import par_spread_to_upfront

    class _StubTreasury:
        def get_rate(self, valuation_date: str, tenor: str = "5Y"):
            return InterestRateObservation(valuation_date=valuation_date, rate=0.041, source="STUB")

    ent = CdsEntityConfig(
        symbol="INTC",
        name="Intel Corporation",
        category="big_tech",
        subsector="Semis",
        red_code="49D954",
        standard_coupon_bps=100,
        default_regime="above_coupon",  # Prior says above coupon, but real anchor is BELOW coupon (92 bps)
        is_points_upfront=False,
        match_patterns=["intel corporation", "49d954"],
    )
    prov = DtccCdsProvider(entities=[ent], cache_dir=None, treasury_provider=_StubTreasury())

    td = datetime.date(2026, 11, 25)
    mat = datetime.date(2031, 12, 20)
    du_92, _, _ = par_spread_to_upfront(0.0092, 0.01, td, mat, r=0.041)

    rows = [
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
            "Other payment amount": f"{abs(du_92) * 2_000_000:.2f}",
            "Package indicator": "FALSE",
        }
    ]
    raw = prov.parse_sec_rows(rows, td)
    hist_anchors = {"INTC": [(datetime.date(2026, 11, 19), 93.0)]}
    obs = prov.resolve_daily_observations(raw, historical_anchors=hist_anchors)
    assert len(obs) == 1
    assert obs[0].par_spread_bps is not None
    assert abs(obs[0].par_spread_bps - 92.0) < 0.3
