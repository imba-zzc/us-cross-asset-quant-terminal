import pytest
from app.analytics.scoring import calculate_cross_sectional_percentiles, classify_skew_score

def test_percentile_scoring_basic():
    # 5 tickers with skews 2.0, 4.0, 6.0, 8.0, 10.0
    skew_dict = {
        "A": 2.0,
        "B": 4.0,
        "C": 6.0,
        "D": 8.0,
        "E": 10.0,
    }
    pcts = calculate_cross_sectional_percentiles(skew_dict)
    assert pcts["A"] == 0.0
    assert pcts["C"] == 50.0
    assert pcts["E"] == 100.0

def test_percentile_duplicates_get_same_score():
    skew_dict = {
        "A": 2.0,
        "B": 5.0,
        "C": 5.0,
        "D": 8.0,
    }
    pcts = calculate_cross_sectional_percentiles(skew_dict)
    assert pcts["B"] == pcts["C"]
    assert pcts["A"] < pcts["B"] < pcts["D"]

def test_all_same_values():
    skew_dict = {"A": 5.0, "B": 5.0, "C": 5.0}
    pcts = calculate_cross_sectional_percentiles(skew_dict)
    assert pcts["A"] == 50.0
    assert pcts["B"] == 50.0
    assert pcts["C"] == 50.0

def test_single_ticker_gets_50():
    skew_dict = {"A": 6.4}
    pcts = calculate_cross_sectional_percentiles(skew_dict)
    assert pcts["A"] == 50.0

def test_na_ticker_excluded():
    skew_dict = {"A": 3.0, "B": None, "C": 9.0}
    pcts = calculate_cross_sectional_percentiles(skew_dict)
    assert pcts["B"] is None
    assert pcts["A"] == 0.0
    assert pcts["C"] == 100.0

def test_classification():
    assert classify_skew_score(15.0, 25.0, 80.0) == "low"
    assert classify_skew_score(25.0, 25.0, 80.0) == "low"
    assert classify_skew_score(50.0, 25.0, 80.0) == "balanced"
    assert classify_skew_score(79.9, 25.0, 80.0) == "balanced"
    assert classify_skew_score(80.0, 25.0, 80.0) == "high"
    assert classify_skew_score(95.0, 25.0, 80.0) == "high"
    assert classify_skew_score(None, 25.0, 80.0) == "unavailable"

def test_calculate_iv_rank():
    from app.analytics.scoring import calculate_iv_rank
    # Middle of range [0.20, 0.40] with atm_iv 0.30 -> 50.0
    assert calculate_iv_rank(0.30, 0.20, 0.40) == 50.0
    # At bottom
    assert calculate_iv_rank(0.20, 0.20, 0.40) == 0.0
    # At top
    assert calculate_iv_rank(0.40, 0.20, 0.40) == 100.0
    # Beyond top clamps to 100
    assert calculate_iv_rank(0.50, 0.20, 0.40) == 100.0
    # Beyond bottom clamps to 0
    assert calculate_iv_rank(0.10, 0.20, 0.40) == 0.0
    # None or 0 iv
    assert calculate_iv_rank(None, 0.20, 0.40) is None
    assert calculate_iv_rank(0.0, 0.20, 0.40) is None

def test_classify_iv_rank():
    from app.analytics.scoring import classify_iv_rank
    assert classify_iv_rank(15.0, 30.0, 60.0) == "low"
    assert classify_iv_rank(29.9, 30.0, 60.0) == "low"
    assert classify_iv_rank(30.0, 30.0, 60.0) == "neutral"
    assert classify_iv_rank(59.9, 30.0, 60.0) == "neutral"
    assert classify_iv_rank(60.0, 30.0, 60.0) == "high"
    assert classify_iv_rank(85.0, 30.0, 60.0) == "high"
    assert classify_iv_rank(None, 30.0, 60.0) == "unavailable"

def test_calculate_skew_rank():
    from app.analytics.scoring import calculate_skew_rank
    # Middle of range [-5.0, 15.0] with skew 5.0 -> (5 - (-5)) / 20 = 10 / 20 = 50.0
    assert calculate_skew_rank(5.0, -5.0, 15.0) == 50.0
    # At bottom
    assert calculate_skew_rank(-5.0, -5.0, 15.0) == 0.0
    # At top
    assert calculate_skew_rank(15.0, -5.0, 15.0) == 100.0
    # Beyond top clamps to 100
    assert calculate_skew_rank(20.0, -5.0, 15.0) == 100.0
    # Beyond bottom clamps to 0
    assert calculate_skew_rank(-10.0, -5.0, 15.0) == 0.0
    # None inputs
    assert calculate_skew_rank(None, -5.0, 15.0) is None
    assert calculate_skew_rank(5.0, None, 15.0) is None
    assert calculate_skew_rank(5.0, -5.0, None) is None
    # Invalid range (min >= max) yields 50.0 neutral rank
    assert calculate_skew_rank(5.0, 15.0, 15.0) == 50.0
    assert calculate_skew_rank(5.0, 20.0, 15.0) == 50.0
