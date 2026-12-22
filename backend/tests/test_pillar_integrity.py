import pytest
from datetime import date
from app.services.analytics_service import get_tri_pillar_overview, _lead_lag_correlation

TODAY = date(2025, 5, 6)
D = "2025-05-05"


def test_empty(db_session):
    r = get_tri_pillar_overview(db_session)
    assert r["valid_pillar_count"] == 0 and r["regime_clock"]["regime"] == "unavailable"


def judge(liq, opt, credit, d=D, iv=None):
    from app.analytics.pillars import assess

    return assess(
        TODAY, (D, liq, 1), (d, opt, 1), (d, opt if iv is None else iv, 1), (D, credit, 1), (D, credit, 1)
    )


@pytest.mark.parametrize(
    "liq,opt,credit,regime,count",
    [
        (0, 0, 0, "risk_on_abundant", 3),
        (0, None, None, "insufficient_data", 1),
        (None, 0, None, "insufficient_data", 1),
        (0, 0, None, "partial", 2),
        (75, None, None, "partial_stress", 1),
        (70, 0, 0, "liquidity_leading_warning", 3),
        (70, 90, 120, "systemic_stress", 3),
        (None, None, None, "unavailable", 0),
        (None, 90, None, "partial_stress", 1),
        (None, None, 110, "partial_stress", 1),
        (0, float("nan"), 0, "partial", 2),
    ],
)
def test_clock(liq, opt, credit, regime, count):
    r = judge(liq, opt, credit)
    assert r["valid_pillar_count"] == count and r["regime_clock"]["regime"] == regime


def test_stale_partial_and_asynchronous():
    assert judge(0, 0, 0, "2024-01-05")["stale_pillars"] == ["options"]
    assert judge(0, None, 0, iv=50)["pillars"]["options"]["state"] == "stressed"
    assert judge(0, None, 0, iv=0)["pillars"]["options"]["state"] == "insufficient_data"
    assert judge(0, 0, 0, "2025-05-06")["regime_clock"]["regime"] != "risk_on_abundant"


def test_session_gap_does_not_become_one_lag():
    assert (
        _lead_lag_correlation(["2025-05-02", "2025-05-06"], {"2025-05-02": 1}, {"2025-05-06": 2}, [1])[0][
            "samples"
        ]
        == 0
    )


def test_thin_coverage_can_warn_but_cannot_clear():
    from app.analytics.pillars import assess

    def run(x):
        return assess(TODAY, (D, 0, 1), (D, 0, 1), (D, 0, 1), (D, x, 0.05), (D, 0, 1))

    assert run(20)["pillars"]["credit"]["state"] == "insufficient_data"
    assert run(110)["pillars"]["credit"]["state"] == "stressed"


def test_invalid_nonfinite_pair_not_counted():
    result = _lead_lag_correlation([D], {D: float("nan")}, {D: 0}, [0])[0]
    assert result == dict(lag_days=0, corr=None, samples=0)


def test_no_safe_text_in_exports_or_summary(db_session):
    from app.services.notification_service import (
        build_quant_tearsheet_markdown,
        build_quant_tearsheet_html,
        generate_grounded_ai_brief,
    )

    for text in (
        build_quant_tearsheet_html(db_session),
        build_quant_tearsheet_markdown(db_session),
        generate_grounded_ai_brief(db_session)["content"],
    ):
        assert "等待数据同步" in text and "三支柱共振宽松" not in text


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_macro_data_cannot_score(value):
    from app.analytics.liquidity_metrics import classify_and_score, _to_date_map
    from types import SimpleNamespace
    assert classify_and_score("srf_usage", value, "higher_is_worse")[:2] == ("unavailable", None)
    assert not _to_date_map([SimpleNamespace(value=value, obs_date=D)])
    assert classify_and_score("srf_usage", 0, "higher_is_worse")[1] == 0
