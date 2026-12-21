from __future__ import annotations
import datetime
from pathlib import Path
import pytest

from app.providers.treasury import TreasuryRateProvider
from app.providers.thetadata import ThetaDataMarketDataProvider

SAMPLE_TREASURY_CSV = """Date,"1 Mo","1.5 Month","2 Mo","3 Mo","4 Mo","6 Mo","1 Yr","2 Yr","3 Yr","5 Yr","7 Yr","10 Yr","20 Yr","30 Yr"
09/04/2026,3.79,3.83,3.90,3.91,4.00,3.98,4.13,4.37,4.45,4.54,4.65,4.78,5.25,5.24
09/03/2026,3.80,3.84,3.91,3.92,4.01,3.99,4.14,4.38,4.46,4.55,4.66,4.79,5.26,5.25
"""

SAMPLE_CSV_MISSING_1M = """Date,"1 Mo","2 Mo","3 Mo"
09/04/2026,ND,3.90,3.91
"""

def test_treasury_csv_parsing(tmp_path: Path):
    provider = TreasuryRateProvider(cache_dir=tmp_path)
    data = provider._parse_csv(SAMPLE_TREASURY_CSV)

    d = datetime.date(2026, 9, 4)
    assert d in data
    assert pytest.approx(data[d]["1mo"], rel=1e-4) == 0.0379
    assert pytest.approx(data[d]["3mo"], rel=1e-4) == 0.0391
    assert pytest.approx(data[d]["1yr"], rel=1e-4) == 0.0413

def test_treasury_tenor_selection(tmp_path: Path):
    provider = TreasuryRateProvider(cache_dir=tmp_path)
    # Pre-populate memory cache
    data = provider._parse_csv(SAMPLE_TREASURY_CSV)
    provider._memory_cache[2026] = (9999999999.0, data)

    # 1M tenor
    obs_1m = provider.get_rate("2026-09-04", tenor="1M")
    assert obs_1m is not None
    assert obs_1m.source == "US_TREASURY_1M"
    assert pytest.approx(obs_1m.rate, rel=1e-4) == 0.0379

    # 3M tenor
    obs_3m = provider.get_rate("2026-09-04", tenor="3M")
    assert obs_3m is not None
    assert obs_3m.source == "US_TREASURY_3M"
    assert pytest.approx(obs_3m.rate, rel=1e-4) == 0.0391

def test_treasury_weekend_walkback(tmp_path: Path):
    provider = TreasuryRateProvider(cache_dir=tmp_path)
    data = provider._parse_csv(SAMPLE_TREASURY_CSV)
    provider._memory_cache[2026] = (9999999999.0, data)

    # 2026-09-06 is Sunday, should walk back to 2026-09-04
    obs_weekend = provider.get_rate("2026-09-06", tenor="1M")
    assert obs_weekend is not None
    assert pytest.approx(obs_weekend.rate, rel=1e-4) == 0.0379
    assert obs_weekend.valuation_date == "2026-09-06"

def test_treasury_fallback_when_1m_missing(tmp_path: Path):
    provider = TreasuryRateProvider(cache_dir=tmp_path)
    data = provider._parse_csv(SAMPLE_CSV_MISSING_1M)
    provider._memory_cache[2026] = (9999999999.0, data)

    obs = provider.get_rate("2026-09-04", tenor="1M")
    assert obs is not None
    # Falls back to 2mo (3.90) or 3mo (3.91)
    assert obs.rate in (0.039, 0.0391)


def test_treasury_low_rate_not_misread_as_decimal(tmp_path: Path):
    """Low yields <= 0.30% (e.g. 0.15% in ZIRP regimes) MUST be divided by 100 -> 0.0015, never 0.15 (15%)."""
    low_csv = 'Date,"1 Mo","3 Mo","5 Yr"\n06/15/2020,0.12,0.16,0.30\n'
    provider = TreasuryRateProvider(cache_dir=tmp_path)
    data = provider._parse_csv(low_csv)
    d = datetime.date(2020, 6, 15)
    assert pytest.approx(data[d]["1mo"], rel=1e-4) == 0.0012
    assert pytest.approx(data[d]["3mo"], rel=1e-4) == 0.0016
    assert pytest.approx(data[d]["5yr"], rel=1e-4) == 0.0030


def test_treasury_january_cross_year_walkback_does_not_mutate_cache(tmp_path: Path):
    """When 2026 CSV already has later Jan dates (e.g. Jan 5), Jan 1-2 must still walk back to Dec 31, 2025."""
    csv_2025 = 'Date,"1 Mo"\n12/31/2025,4.10\n'
    csv_2026 = 'Date,"1 Mo"\n01/05/2026,4.05\n'
    provider = TreasuryRateProvider(cache_dir=tmp_path)
    data_2025 = provider._parse_csv(csv_2025)
    data_2026 = provider._parse_csv(csv_2026)
    provider._memory_cache[2025] = (9999999999.0, data_2025)
    provider._memory_cache[2026] = (9999999999.0, data_2026)

    obs = provider.get_rate("2026-01-02", tenor="1M")
    assert obs is not None
    assert pytest.approx(obs.rate, rel=1e-4) == 0.0410
    # Ensure 2026 memory cache was NOT mutated with 2025 dates
    assert datetime.date(2025, 12, 31) not in provider._memory_cache[2026][1]
