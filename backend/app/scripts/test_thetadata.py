from __future__ import annotations
import sys
import argparse
from ..config import settings
from ..providers.thetadata import ThetaDataMarketDataProvider
from ..analytics.forward import estimate_implied_forward_and_carry
from ..analytics.option_selection import (
    select_target_expiration,
    filter_valid_quotes,
    calculate_chain_iv_and_deltas,
    select_25delta_iv,
)
from ..analytics.skew import calculate_raw_put_skew
import logging

logger = logging.getLogger(__name__)

def test_symbol(symbol: str = "NVDA"):
    provider = ThetaDataMarketDataProvider(
        api_key=settings.THETADATA_API_KEY,
        email=settings.THETADATA_EMAIL,
        password=settings.THETADATA_PASSWORD,
        requests_per_minute=settings.THETADATA_REQUESTS_PER_MINUTE,
        rate_fallback_enabled=settings.RATE_FALLBACK_ENABLED,
        rate_fallback_value=settings.RATE_FALLBACK_VALUE,
    )

    print("========================================")
    print("THETADATA FREE EOD · 1-DAY DELAYED · LOCAL BSM IV / DELTA")
    print("========================================")

    if not provider.is_configured():
        print("ThetaData authentication: NOT CONFIGURED (Neither THETADATA_API_KEY nor THETADATA_EMAIL/PASSWORD set)")
        print("Plan: Free")
        print("Please set THETADATA_API_KEY (or THETADATA_EMAIL and THETADATA_PASSWORD) in your .env file.")
        return

    try:
        # Test basic connection by requesting latest date
        val_date = provider.get_latest_available_date()
        print("ThetaData authentication: OK")
        print("Plan: Free")
        print(f"Latest EOD: {val_date}")
    except Exception as e:
        logger.warning("eod_probe_failed: %s", type(e).__name__)
        print("ThetaData authentication: FAILED")
        print(f"eod_probe_failed: {type(e).__name__}")
        return

    print(f"\nProcessing {symbol}...")
    try:
        underlying = provider.get_underlying_eod(symbol, val_date)
        print(f"Underlying: {symbol} @ ${underlying.price:.2f} ({underlying.price_source})")
    except Exception as e:
        logger.warning("eod_probe_failed: %s", type(e).__name__)
        print(f"Underlying: FAILED (eod_probe_failed, {type(e).__name__})")
        return

    try:
        rate_obs = provider.get_risk_free_rate(val_date)
        if not rate_obs or rate_obs.source in ("MISSING_RATE", "FALLBACK_RATE"):
            print("Risk-Free Rate: N/A (no observed rate)")
            return
        rate = rate_obs.rate
        print(f"Risk-Free Rate: {rate * 100:.2f}% ({rate_obs.source})")
    except Exception as e:
        logger.warning("eod_probe_failed: %s", type(e).__name__)
        print(f"Risk-Free Rate: FAILED (eod_probe_failed, {type(e).__name__})")
        return

    try:
        expirations = provider.get_expirations(symbol, val_date)
        exp, dte, status = select_target_expiration(
            expirations, val_date, target_dte=30, min_dte=21, max_dte=45
        )
        if status != "valid" or not exp:
            print(f"Expiration: NO VALID EXPIRATION (Status: {status})")
            return
        print(f"Expiration: {exp} (DTE: {dte})")
    except Exception as e:
        logger.warning("eod_probe_failed: %s", type(e).__name__)
        print(f"Expiration: FAILED (eod_probe_failed, {type(e).__name__})")
        return

    try:
        chain = provider.get_option_chain_eod(symbol, exp, val_date)
        print(f"Raw Chain Quotes: {len(chain)} contracts")
    except Exception as e:
        logger.warning("eod_probe_failed: %s", type(e).__name__)
        print(f"Option Chain: FAILED (eod_probe_failed, {type(e).__name__})")
        return

    valid_quotes = filter_valid_quotes(
        chain,
        min_mid=settings.MIN_OPTION_MID,
        max_relative_spread=settings.MAX_RELATIVE_SPREAD
    )
    print(f"Quality Filtered Quotes: {len(valid_quotes)} contracts")

    T = dte / 365.0
    f_val, carry_q, _, _, _ = estimate_implied_forward_and_carry(
        valid_quotes, spot=underlying.price, T=T, r=rate
    )
    if carry_q is None:
        print("Implied carry: N/A (no usable carry estimate)")
        return
    effective_q = carry_q
    print(f"Implied Forward: ${f_val:.2f}" if f_val else "Implied Forward: N/A")
    print(f"Implied Carry: {effective_q * 100:.2f}%")

    contracts = calculate_chain_iv_and_deltas(
        valid_quotes,
        spot=underlying.price,
        T=T,
        r=rate,
        q=effective_q,
        iv_min=settings.IV_MIN,
        iv_max=settings.IV_MAX
    )
    print(f"Solved BSM Contracts: {len(contracts)}")

    put_iv, put_delta, put_sum, _ = select_25delta_iv(contracts, "put", -0.25)
    call_iv, call_delta, call_sum, _ = select_25delta_iv(contracts, "call", 0.25)

    if put_iv is not None:
        print(f"25Δ Put IV: {put_iv * 100:.1f}% (Δ {put_delta:.3f}, {put_sum.selection_method})")
    else:
        print("25Δ Put IV: N/A")

    if call_iv is not None:
        print(f"25Δ Call IV: {call_iv * 100:.1f}% (Δ {call_delta:.3f}, {call_sum.selection_method})")
    else:
        print("25Δ Call IV: N/A")

    skew_dec, skew_vol = calculate_raw_put_skew(put_iv, call_iv)
    if skew_vol is not None:
        sign = "+" if skew_vol >= 0 else ""
        print(f"Raw Skew: {sign}{skew_vol:.1f} vol ({skew_dec:.4f} decimal)")
    else:
        print("Raw Skew: N/A")
    print("========================================")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Test ThetaData integration for a single symbol.")
    parser.add_argument("symbol", nargs="?", default="NVDA", help="Ticker symbol to test (default: NVDA)")
    args = parser.parse_args()
    test_symbol(args.symbol.upper())
