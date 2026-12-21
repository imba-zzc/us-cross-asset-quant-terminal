import pytest
from app.analytics.skew import calculate_raw_put_skew

def test_calculate_raw_put_skew():
    # Put IV 47.2%, Call IV 40.8%
    skew_dec, skew_vol = calculate_raw_put_skew(0.472, 0.408)
    assert skew_dec is not None
    assert abs(skew_dec - 0.064) < 1e-5
    assert skew_vol == 6.4

def test_calculate_raw_put_skew_none():
    assert calculate_raw_put_skew(None, 0.40) == (None, None)
    assert calculate_raw_put_skew(0.45, None) == (None, None)
