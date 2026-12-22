from datetime import date

import pytest

from app.analytics.advanced_vol import StrategyUnavailable, build_strategy_template, evaluate_option_strategy
from app.analytics.pricing import bsm_price
from app.analytics.volatility_surface import resolve
from app.db.repository import upsert_records
from app.services.refresh_service import refresh_service


@pytest.mark.parametrize("template,sides,quantities", [
    ("put_spread", "pp", [1, -1]), ("put_backspread", "pp", [-1, 2]),
    ("risk_reversal", "pc", [-1, 1]), ("short_strangle", "pc", [-1, -1]),
    ("iron_condor", "ppcc", [1, -1, -1, 1]), ("calendar_spread", "pp", [-1, 1]),
])
def test_contract_identity_and_scenarios(quoted_terms, template, sides, quantities):
    rec = quoted_terms()
    legs = build_strategy_template(template, rec)
    assert "".join(l["option_type"][0] for l in legs) == sides
    assert [l["quantity"] for l in legs] == quantities
    ks = [l["strike"] for l in legs]
    if template == "calendar_spread":
        assert ks == [150, 150]
        assert [l["dte"] for l in legs] == [30, 90]
        assert [l["carry"] for l in legs] == [0, .023]
    elif sides == "pp":
        assert ks[0] == 150 > ks[1]
    else:
        assert ks == sorted(set(ks))
    for l in legs:
        mark = resolve(rec, l["strike"], l["expiration"], l["option_type"], date.fromisoformat(rec.valuation_date))
        assert mark["mark_method"] == l["mark_method"] == "market_quote"
        assert mark["mark_price"] == l["entry_price"] == (l["bid"] + l["ask"]) / 2
        assert mark["iv_used"] == l["iv"]
    net = sum(l["entry_price"]*l["quantity"] for l in legs)
    out = evaluate_option_strategy(150., .04, 0., legs, days_elapsed=7, contract_multiplier=50)
    assert out["net_entry_usd"] == round(net*50, 2)
    def pnl(elapsed):
        value = sum(l["quantity"] * bsm_price(150., l["strike"], (l["dte"]-elapsed)/365,
                    .04, l["carry"], l["iv"], l["option_type"]) for l in legs)
        return round((value-net)*50, 2)
    assert out["pnl_matrix"][2]["cells"][4]["pnl_usd"] == pnl(7)
    at_spot = next(p for p in out["payoff_curve"] if p["spot"] == 150.)
    assert at_spot["pnl_expiry_usd"] == pnl(30)
    assert at_spot["pnl_t_usd"] == pnl(7)


def test_half_cent_legacy_and_duplicate_quotes():
    _, records = refresh_service.get_or_build_mock_snapshot("2025-04-01")
    rec = next(r for r in records if r.symbol == "NVDA").model_copy(deep=True)
    legs = build_strategy_template("short_strangle", rec)
    put = legs[0]
    assert (put["strike"], put["bid"], put["ask"], put["entry_price"]) == (165, 3.54, 3.73, 3.635)
    assert put["actual_delta"] == pytest.approx(-.245953815)
    quotes = rec.chains[0].quotes
    src = next(q for q in quotes if q.option_type == "put" and q.strike == 165)
    quotes.extend([src.model_copy(update={"bid": 3.50, "ask": 3.77}),
                   src.model_copy(update={"bid": 5., "ask": 2.})])
    quotes.reverse()
    rec.chains.reverse()
    assert build_strategy_template("short_strangle", rec) == legs
    rec.chains = []
    legacy = build_strategy_template("short_strangle", rec)
    assert legacy[0]["quote_quality"] == "legacy_verified_quotes"
    assert legacy[0]["entry_price"] == put["entry_price"]
    rec.put_contract_details = None
    rec.smile_points = [p for p in rec.smile_points if p.bucket == "atm"]
    with pytest.raises(StrategyUnavailable, match="no_valid_quote"):
        build_strategy_template("short_strangle", rec)


def test_delta_ties_and_no_automatic_fallback(quoted_terms, monkeypatch):
    rec = quoted_terms()
    # An equal absolute Delta distance still needs deterministic spread/strike tie breaks.
    from app.analytics import advanced_vol as av
    monkeypatch.setattr(av, "bsm_delta", lambda *args: -.25 if args[-1] == "put" else .25)
    from app.analytics.volatility_surface import verified_slices
    _, chain, _, exact = next(verified_slices(rec, date.fromisoformat(rec.valuation_date)))
    for order in [list(exact), list(reversed(exact))]:
        candidates = {key: ((.02 if key[0] < 140 else .01), *exact[key][1:]) for key in order}
        assert av._quoted_leg(rec, chain, candidates, "put", -.25, 1, "test", 30)["strike"] == 140
    with pytest.raises(StrategyUnavailable, match="unknown_template"):
        build_strategy_template("typo", rec)


@pytest.mark.parametrize("side", ["put", "call"])
def test_missing_wing_rejects_entire_condor(quoted_terms, side):
    rec = quoted_terms()
    chain = rec.chains[0]
    chain.quotes = [q for q in chain.quotes if q.option_type != side or abs(q.strike-150) < 12]
    with pytest.raises(StrategyUnavailable, match="delta_too_far"):
        build_strategy_template("iron_condor", rec)
    assert len(build_strategy_template("short_strangle", rec)) == 2


@pytest.mark.parametrize("case,expected", [
    ("missing", "missing_term_structure"), ("summary_only", "no_valid_quote"),
    ("date", "invalid_expiration"), ("wrong_days", "invalid_expiration"),
    ("no_match", "no_common_strike"), ("bad_carry", "no_valid_quote"),
    ("expired", "invalid_expiration"), ("chain_only", None), ("both", None),
])
def test_calendar_api(api_client, db_session, quoted_terms, case, expected):
    rec = quoted_terms()
    far = rec.chains[-1]
    if case in {"missing", "chain_only"}:
        rec.term_dte = rec.term_expiration = rec.iv_90d = rec.term_slope_30_90 = None
    if case in {"missing", "summary_only"}:
        rec.chains = rec.chains[:1]
    if case == "date":
        rec.term_expiration = "2025-06-29"
    if case == "expired":
        rec.term_expiration = "2025-01-01"
    if case == "wrong_days":
        rec.term_dte = 91
    if case == "no_match":
        for q in far.quotes:
            q.strike += .01
    if case == "bad_carry":
        far.carry += .01
    upsert_records(db_session, [rec])
    url = "/api/ticker/TEST/strategy/evaluate"
    res = api_client.post(url, json={"template_id": "calendar_spread"})
    body = res.json()
    if expected:
        assert res.status_code == 422
        assert body["detail"]["code"] == expected
        assert "net_entry_usd" not in body and "pnl_matrix" not in body
    else:
        assert res.status_code == 200
        first, last = body["legs"]
        assert first["strike"] == last["strike"] == 150
        assert last["expiration"] == far.expiration
        assert ("term_from_verified_chain" in last["warnings"]) == (case == "chain_only")
    assert api_client.post(url, json={"template_id": "put_spread"}).status_code == 200


def test_user_scenario_is_explicit_and_validated(api_client, db_session, quoted_terms):
    rec = quoted_terms()
    rec.atm_iv, rec.chains = None, []
    upsert_records(db_session, [rec])
    url = "/api/ticker/TEST/strategy/evaluate"
    leg = dict(strike=150, option_type="put", quantity=-2, dte=30, iv=.4, entry_price=0)
    body = api_client.post(url, json={"legs": [dict(leg, bid=1, ask=2, rate=9)]}).json()
    assert body["mode"] == "user_scenario" and body["net_entry_usd"] == 0
    actual = body["legs"][0]
    assert actual["price_source"] == actual["iv_source"] == "user_scenario"
    assert actual["bid"] is actual["ask"] is None
    assert actual["rate"] == .04 and actual["entry_price"] == 0
    theory = api_client.post(url, json={"legs": [dict(leg, entry_price=None)]}).json()["legs"][0]
    assert theory["price_source"] == "theoretical_bsm"
    assert theory["entry_price"] == bsm_price(150, 150, 30/365, .04, 0., .4, "put")
    for key, bad in [("strike", 0), ("strike", "150"), ("option_type", "swap"), ("iv", -1),
                     ("iv", True), ("iv", 1e300), ("dte", 1.1), ("dte", 0), ("quantity", 0),
                     ("quantity", False), ("quantity", 1.1), ("entry_price", -1), ("entry_price", "0")]:
        res = api_client.post(url, json={"legs": [{**leg, key: bad}]})
        assert res.status_code == 422 and res.json()["detail"]["field"] == key
    assert api_client.post(url, json={"legs": []}).status_code == 422
    assert api_client.post(url, json={"template_id": "typo"}).json()["detail"]["code"] == "unknown_template"
    from app.api.ticker import _scenario_legs
    for key in ("strike", "iv", "entry_price"):
        for bad in (float("nan"), float("inf")):
            with pytest.raises(StrategyUnavailable):
                _scenario_legs([{**leg, key: bad}], rec.valuation_date)


def test_strict_only_requires_its_own_legs_and_dates(quoted_terms):
    rec = quoted_terms()
    rec.atm_iv = rec.term_expiration = rec.term_dte = rec.iv_90d = None
    rec.chains = rec.chains[:1]
    rec.chains[0].quotes = [q for q in rec.chains[0].quotes if q.option_type == "put"]
    rec.status = "missing_25d_call"
    assert len(build_strategy_template("put_spread", rec)) == 2
    with pytest.raises(StrategyUnavailable, match="no_valid_quote"):
        build_strategy_template("risk_reversal", rec)
    rec.dte += 1
    with pytest.raises(StrategyUnavailable, match="invalid_expiration"):
        build_strategy_template("put_spread", rec)


def test_signed_greeks_and_half_cent_breakevens():
    _, records = refresh_service.get_or_build_mock_snapshot("2025-04-01")
    rec = next(r for r in records if r.symbol == "NVDA")
    legs = build_strategy_template("short_strangle", rec)
    def evaluate(legs):
        return evaluate_option_strategy(rec.underlying_price, rec.risk_free_rate, rec.implied_carry, legs)
    short = evaluate(legs)
    long = evaluate([{**l, "quantity": 1} for l in legs])
    assert short["net_entry_usd"] == -long["net_entry_usd"]
    assert short["greeks_position"] == {k: -v for k, v in long["greeks_position"].items()}
    assert short["greeks"] == {k: -v for k, v in long["greeks"].items()}
    assert short["greeks_position"]["delta_dollars"] == round(
        -sum(l["actual_delta"] for l in legs) * rec.underlying_price * 100, 2)
    credit = sum(l["entry_price"] for l in legs)
    assert short["breakevens"] == [round(legs[0]["strike"]-credit, 2), round(legs[1]["strike"]+credit, 2)]
    for s, l in zip(short["payoff_curve"], long["payoff_curve"]):
        assert s["pnl_expiry_usd"] == -l["pnl_expiry_usd"]
        assert s["pnl_t_usd"] == -l["pnl_t_usd"]
