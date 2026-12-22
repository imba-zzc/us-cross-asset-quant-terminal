import pytest
from app.models.valuation import (
    CompanyFundamentals,
    FundamentalObservation,
    ShareObservation,
    IndexConstituentHolding,
    StockPriceHistory,
    PricePoint,
)
from app.providers.index_valuation import IndexValuationProvider as Provider
from app.analytics.index_valuation import compute_index_valuation_history

DATES = ["2025-03-28", "2025-04-04", "2025-04-25", "2025-05-02"]
FY = FundamentalObservation(end_date="2024-12-31", filed_date="2025-02-01", value=500e6)
Q = FundamentalObservation(end_date="2025-03-31", filed_date="2025-04-30", value=1e9)


def index_history(income, extra_shares=()):
    names = list(map(str, range(10)))
    holdings = [
        IndexConstituentHolding(index_id="SPX", ticker=n, cik=n, company_name=n, etf_weight_pct=10)
        for n in names
    ]
    prices = StockPriceHistory(ticker="test", prices=[PricePoint(date=d, close=100) for d in DATES])
    facts = {
        n: CompanyFundamentals(
            cik=n,
            net_income_ttm=income,
            shares=[
                ShareObservation(end_date=FY.end_date, filed_date=FY.filed_date, shares=1e8),
                *extra_shares,
            ],
        )
        for n in names
    }
    points, _ = compute_index_valuation_history(
        "SPX", holdings, prices, facts, dict.fromkeys(names, prices), {}, {}
    )
    return [p.pe for p in points if p.basis == "all"]


def test_ten_company_future_invariance():
    assert index_history([FY, Q]) == [20, 20, 20, 10]
    assert index_history([FY])[:3] == index_history([Q, FY])[:3]
    assert index_history([FY, Q.model_copy(update={"filed_date": None, "available_date": None})]) == [20] * 4
    assert index_history(
        [FY, Q], [ShareObservation(end_date="2025-03-31", filed_date="2025-05-30", shares=2e8)]
    ) == [20, 20, 20, 10]


def sec(rows):
    return Provider._extract_duration_ttm(
        {"us-gaap": {"NetIncomeLoss": {"units": {"USD": rows}}}}, [("us-gaap", "NetIncomeLoss")]
    )


def row(start, end, value, filed, form="10-Q", **kw):
    return dict(start=start, end=end, val=value, filed=filed, form=form, **kw)


def test_delayed_component_and_amendment():
    annual = row("2024-01-01", FY.end_date, FY.value, FY.filed_date, "10-K", accn="a")
    rows = [
        annual,
        row("2025-01-01", Q.end_date, 600e6, Q.filed_date),
        row("2024-01-01", "2024-03-31", 100e6, "2025-05-06", "10-Q/A"),
        dict(annual, val=800e6, filed="2025-06-10", form="10-K/A", accn="b"),
    ]
    obs = sec(rows[::-1])
    assert index_history(obs) == [20] * 4
    assert [(o.value, o.available_date) for o in obs if o.end_date == Q.end_date] == [
        (1e9, "2025-05-07"),
        (1.3e9, "2025-06-11"),
    ]
    assert {o.accession_number for o in obs if o.end_date == FY.end_date} == {"a", "b"}


@pytest.mark.parametrize(
    "stamp,expected",
    [
        ("2025-07-03T16:59:00Z", "2025-07-03"),
        ("2025-07-03T17:01:00Z", "2025-07-07"),
        ("2025-07-11T20:01:00Z", "2025-07-14"),
    ],
)
def test_eastern_close(stamp, expected):
    assert (
        sec([row("2024-01-01", FY.end_date, 1, stamp[:10], "20-F", accepted=stamp)])[0].available_date
        == expected
    )


def test_four_quarters_require_last_release():
    rows = [
        row(f"2024-{m:02d}-01", e, 5, f, "40-F")
        for m, e, f in [
            (1, "2024-03-31", "2024-04-20"),
            (4, "2024-06-30", "2025-04-01"),
            (7, "2024-09-30", "2024-10-20"),
            (10, "2024-12-31", "2025-02-01"),
        ]
    ]
    assert sec(rows)[0].available_date == "2025-04-02"
    rows[1]["filed"] = None
    assert not sec(rows)


def test_latest_missing_does_not_inherit_previous_pe():
    from app.analytics.index_valuation import compute_metric_summary_stats
    from app.models.valuation import IndexValuationPoint

    items = [
        IndexValuationPoint(index_id="SPX", basis="all", obs_date=d, pe=x)
        for d, x in zip(DATES, [10, 20, 15, None])
    ]
    assert compute_metric_summary_stats(items, "pe", "pe").latest is None


def test_restatement_after_release_and_unverified_shares():
    first = row("2024-01-01", "2024-12-31", 500e6, "2025-02-01", "10-K", accn="one")
    amended = dict(first, form="10-K/A", filed="2025-04-25", val=800e6, accn="two")
    assert index_history(sec([amended, first])) == [20, 20, 20, 12.5]
    future = [
        ShareObservation(end_date="2025-03-31", filed_date=f"2025-05-0{i}", shares=1e12) for i in range(3, 9)
    ]
    assert index_history([FY], future) == [20] * 4


def test_nominal_split_and_fx_causality():
    from app.analytics.index_valuation import _build_fx_lookup, _convert_to_usd

    e = FundamentalObservation(period_end="2024-12-31", value=100, currency="EUR", filed_date="2025-02-01")
    hist = StockPriceHistory(
        ticker="EURUSD",
        prices=[PricePoint(date="2024-12-30", close=1.1), PricePoint(date="2025-04-30", close=3)],
    )
    assert _convert_to_usd(e, _build_fx_lookup({"EUR": hist})) == pytest.approx(110)
    assert _convert_to_usd(e, {}) is None
    assert e.model_dump()["period_end"] == e.end_date


def test_nonfinite_and_malformed_sec_rows_do_not_enter_archive():
    entries = [
        row("2024-01-01", FY.end_date, x, FY.filed_date, "10-K")
        for x in (float("inf"), float("-inf"), float("nan"), 0)
    ]
    facts = {"us-gaap": {"NetIncomeLoss": {"units": {"USD": entries}}}}
    comp = Provider.parse_sec_companyfacts({"facts": facts}, "1")
    assert [e.value for e in comp.raw_facts["ni"]] == [0]
    assert [e.value for e in comp.net_income_ttm] == [0]


def test_share_scale_recovery_requires_separate_releases_and_periods():
    from app.analytics.index_valuation import clean_share_series

    def report(end, filed, amount, accession):
        return ShareObservation(end_date=end, filed_date=filed, shares=amount, accession_number=accession)

    # Early XBRL values in thousands, then two filings reporting individual shares.
    early = [
        report("2023-09-30", "2023-10-30", 500_000, "a"),
        report("2023-12-31", "2024-02-01", 510_000, "b"),
    ]
    first = report("2024-03-31", "2024-05-01", 510_000_000, "c")
    repeat = report("2024-03-31", "2024-05-06", 510_000_000, "c-amend")
    second = report("2024-06-30", "2024-08-01", 520_000_000, "d")
    later = report("2024-09-30", "2024-10-29", 530_000_000, "e")
    all_rows = [later, second, first, first, repeat, *early]
    assert clean_share_series(all_rows, [], "2024-08-01") == early
    assert clean_share_series(all_rows, [], "2024-08-02") == early + [second]
    assert clean_share_series(all_rows, [], "2024-11-01") == early + [second, later]
    same_filing = second.model_copy(update={"accession_number": "c"})
    assert clean_share_series(early + [first, same_filing], [], "2024-09-01") == early
    same_day = report("2024-03-30", "2024-05-01", 505_000_000, "x")
    assert clean_share_series(early + [first, same_day], [], "2024-05-20") == early


def test_share_filter_ignores_old_comparatives_and_resets_on_an_inlier():
    from app.analytics.index_valuation import clean_share_series

    rows = [ShareObservation(end_date=f"2024-{i:02d}-01", filed_date=f"2024-{i:02d}-14", shares=x)
            for i, x in enumerate([1e8, 1e8, 1e11, 1e8, 1e11], 1)]
    comparative = ShareObservation(end_date="2023-01-01", filed_date="2024-05-15", shares=1e11)
    assert clean_share_series(rows + [comparative], [], "2024-06-03") == [rows[0], rows[1], rows[3]]


def test_repeated_cover_page_scale_error_does_not_override_consistent_share_facts():
    from app.analytics.index_valuation import clean_share_series

    rows = []
    expected = []
    for i in range(1, 6):
        display = ShareObservation(
            end_date=f"2024-{i:02d}-10", filed_date=f"2024-{i:02d}-12",
            shares=1e8 * (1e6 if i in (3, 4) else 1), priority=0, accession_number=str(i),
        )
        common = ShareObservation(
            end_date=f"2024-{i:02d}-01", filed_date=display.filed_date,
            shares=1.01e8, priority=1, accession_number=str(i),
        )
        rows.extend([display, common])
        expected.append(common if i in (3, 4) else display)
    assert clean_share_series(rows[::-1], [], "2024-06-01") == expected


def test_interim_weighted_average_only_cannot_confirm_scale_change():
    from app.analytics.index_valuation import clean_share_series

    rows = [ShareObservation(end_date=f"2024-{i:02d}-28", filed_date=f"2024-{i+1:02d}-14",
                             period_start="2024-01-01", statement_type="10-Q", shares=x)
            for i, x in [(3, 1e8), (6, 1e5), (9, 1e5)]]
    assert clean_share_series(rows, [], "2024-12-15") == rows[:1]
