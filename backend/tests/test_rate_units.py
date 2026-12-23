from unittest.mock import Mock

import pandas as pd
import pytest

from app.config import settings
from app.providers import treasury
from app.providers.thetadata import ThetaDataMarketDataProvider


@pytest.fixture
def fetch(monkeypatch, caplog):
    caplog.set_level("WARNING")
    monkeypatch.setattr(settings, "RISK_FREE_RATE_SOURCE", "treasury")
    primary = Mock()
    primary.get_rate.side_effect = RuntimeError("opaque provider detail")
    monkeypatch.setattr(treasury, "get_treasury_provider", lambda **kwargs: primary)
    client = Mock()
    provider = ThetaDataMarketDataProvider(rate_fallback_value=.04)
    monkeypatch.setattr(provider, "_execute_with_retry", lambda fn: fn(client))

    def run(value, fallback=False):
        client.interest_rate_history_eod.return_value = pd.DataFrame({
            "created": ["2021-01-05", "2021-01-08", "2021-01-04"],
            "rate": [value, 1., 2.],
        })
        provider.rate_fallback_enabled = fallback
        result = provider.get_risk_free_rate("2021-01-06")
        primary.get_rate.assert_called()
        client.interest_rate_history_eod.assert_called()
        return result
    return run


@pytest.mark.parametrize("raw", [.03, 5.3, 0., -1., 25.])
def test_as_of_sofr_after_treasury_failure(fetch, raw, caplog):
    obs = fetch(raw)
    assert (obs.valuation_date, obs.rate, obs.source) == ("2021-01-05", raw / 100, "SOFR")
    assert "opaque provider detail" not in caplog.text


@pytest.mark.parametrize("raw", [-1.01, 25.01, float("nan"), float("inf")])
def test_reject_outlier_without_clipping(fetch, raw, caplog):
    assert fetch(raw) is None
    assert "sofr_rate_out_of_range" in caplog.text
    assert fetch(raw, True).source == "FALLBACK_RATE"


def test_explicit_decimal_unit_and_bounds(fetch, monkeypatch):
    monkeypatch.setattr(settings, "THETADATA_SOFR_UNIT", "decimal")
    assert fetch(.03).rate == .03
    monkeypatch.setattr(settings, "RISK_FREE_RATE_MAX", .02)
    assert fetch(.03) is None
