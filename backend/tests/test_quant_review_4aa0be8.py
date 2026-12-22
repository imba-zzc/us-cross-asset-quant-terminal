"""美股跨资产终端离线复核 · main 4aa0be84bfd7320c1e65e233154625e0a5dbb767

把本文件放入 backend/tests 目录。在已安装项目依赖的环境中，从 backend 目录运行
    python -m pytest -q tests/test_quant_review_4aa0be8.py
沿用仓库的 conftest.py 隔离本地设置和数据库。仅使用内置 Demo 和构造数据。
两项对照测试应通过。其余六项写成修复后的预期行为，在评审版本上应失败。
这些例子检验计算逻辑，不代表真实行情或问题发生的频率。
"""

from datetime import date, timedelta
from statistics import mean, stdev
from unittest import TestCase

from app.analytics.advanced_vol import (
    StrategyUnavailable,
    build_strategy_template,
    evaluate_option_strategy,
)
from app.analytics.backtest import BacktestObs, run_custom_signal_backtest
from app.analytics.liquidity_metrics import compute_daily_liquidity_stress_history
from app.analytics.positioning_engine import (
    CONTRACT_BY_SYMBOL,
    build_cftc_contract_card,
    build_equity_aggregate_cftc_series,
    build_executive_diagnosis,
)
from app.models.liquidity import LiquidityRawPoint
from app.providers.mock import MockMarketDataProvider
from app.services.refresh_service import RefreshService


DAY = "2025-04-01"
WEEKS = [(date.fromisoformat(DAY) + timedelta(weeks=i)).isoformat() for i in range(12)]


class QuoteFixture(MockMarketDataProvider):
    """仅改变重复报价的顺序，或删除远月的配对合约。"""

    def __init__(self, variant):
        super().__init__()
        self.variant = variant

    def get_option_chain_eod(self, symbol, expiration, valuation_date):
        quotes = super().get_option_chain_eod(symbol, expiration, valuation_date)
        if self.variant == "far_put_only" and quotes[0].dte == 91:
            return [q for q in quotes if q.option_type == "put" and q.strike == 180]
        if self.variant in {"first", "last"} and quotes[0].dte == 29:
            ref = next(q for q in quotes if q.option_type == "call" and q.strike == 180)
            bid, ask = ref.bid + 2.0, ref.ask + 3.0
            extra = ref.model_copy(update={"bid": bid, "ask": ask, "mid": (bid + ask) / 2})
            return [extra, *quotes] if self.variant == "first" else [*quotes, extra]
        return quotes


def snapshot(variant="base"):
    provider = QuoteFixture(variant)
    return RefreshService().process_symbol(
        provider, "NVDA", DAY, provider.get_risk_free_rate(DAY), fetch_term_structure=True
    )


class TestControls(TestCase):
    def test_demo_skew_and_leg_midpoints(self):
        rec = snapshot()
        self.assertEqual(rec.status, "valid")
        self.assertAlmostEqual(rec.raw_put_skew_vol_points, 6.8358, places=3)
        legs = build_strategy_template("calendar_spread", rec)
        self.assertEqual([leg["strike"] for leg in legs], [180, 180])
        for leg in legs:
            self.assertAlmostEqual(leg["entry_price"], (leg["bid"] + leg["ask"]) / 2)

    def test_signal_uses_next_session_close(self):
        # 4 月 18 日休市。信号日价格刻意设为 50，避免同日入场也能通过。
        path = [("2025-04-17", 50), ("2025-04-21", 100),
                ("2025-04-22", 110), ("2025-04-23", 120)]
        rows = [BacktestObs("XYZ", day, px, 90, 60, 0.20, 5) for day, px in path]
        result = run_custom_signal_backtest({"XYZ": rows}, horizon=2, cooldown_days=5)
        trade, = result["recent_trades"]
        self.assertEqual((trade["entry_date"], trade["exit_date"]), (path[1][0], path[3][0]))
        self.assertAlmostEqual(trade["return_pct"], 20)


class TestResearchIntegrity(TestCase):
    def test_future_srf_must_not_rewrite_prior_regime(self):
        def row(key, value, day=DAY):
            return [LiquidityRawPoint(series_id=key, obs_date=day, value=value)]

        raw = {k: row(k, v) for k, v in (
            ("fred_rpontsyd", 20), ("fred_hy_oas", 4), ("yahoo_move", 100)
        )}
        later = {**raw, "nyfed_srf": row("nyfed_srf", 0, "2025-04-02")}

        def state(data):
            history = compute_daily_liquidity_stress_history(data)
            point = next(item for item in history if item["date"] == DAY)
            return point["composite_stress"], point["regime"], point["coverage"]

        self.assertEqual(state(raw), state(later))

    def test_missing_nq_must_not_create_a_four_contract_flow(self):
        sizes = {"ES": -30, "NQ": 40, "RTY": 5, "YM": 5}  # USD billions
        series = {
            key: [dict(report_date=day, est_notional_b=value) for day in WEEKS]
            for key, value in sizes.items()
        }
        complete = build_equity_aggregate_cftc_series(series)
        self.assertEqual(complete[-1].lev_funds_net_notional_b, 20)
        series["NQ"].pop()
        partial = build_equity_aggregate_cftc_series(series)
        by_date = {p.report_date: p for p in partial}
        latest = by_date.get(WEEKS[-1])
        # 可以省略不完整周，也可以保留该周各品种的明细并将四品种合计设为空。
        if latest is not None:
            diagnosis = build_executive_diagnosis(None, [], [], partial)
            self.assertEqual(
                (latest.lev_funds_net_notional_b, diagnosis.equity_lev_wow_b),
                (None, None),
            )

    def test_cftc_zscore_never_mixes_percentages_and_contract_counts(self):
        # 第 5 周只知道净合约数 500，不能将其当作 500% 的持仓占比。
        rows = [dict(report_date=day, focus_net=100 * i, open_interest=10000,
                     focus_pct_oi_net=i) for i, day in enumerate(WEEKS, 1)]
        rows[4].update(open_interest=None, focus_pct_oi_net=None)
        card = build_cftc_contract_card(CONTRACT_BY_SYMBOL["ES"], rows, "futures_only")
        pct = [row["focus_pct_oi_net"] for row in rows if row["focus_pct_oi_net"] is not None]
        counts = [row["focus_net"] for row in rows]

        def z(values):
            return round((values[-1] - mean(values)) / stdev(values), 2)

        # 可选择只比较有效百分比、整段使用合约数，或因数据不全而暂缓发布。
        self.assertIn(card.zscore_3y, (z(pct), z(counts), None))

    def test_atm_iv_is_independent_of_duplicate_quote_order(self):
        left, right = snapshot("first"), snapshot("last")
        self.assertEqual(left.status, right.status)
        if left.status == "valid":
            self.assertIsNotNone(left.atm_iv)
            self.assertAlmostEqual(left.atm_iv, right.atm_iv, places=8)

    def test_strict_calendar_requires_supported_far_carry(self):
        rec = snapshot("far_put_only")
        self.assertEqual(rec.status, "valid")
        try:
            legs = build_strategy_template("calendar_spread", rec)
        except StrategyUnavailable as exc:
            # 拒绝没有远月配对依据的报价符合此处建议的严格模式。
            self.assertTrue(str(exc))
            return
        self.fail(f"Only one far put, no parity pair. Strict calendar returned "
                  f"carry={legs[-1]['carry']}, warnings={legs[-1]['warnings']}")

    def test_narrow_butterfly_includes_the_profit_region(self):
        # 同到期 500/501/502 看涨蝶式，每股净支出 0.10 美元，乘数 100。
        legs = [dict(option_type="call", strike=k, quantity=n, iv=0.2, dte=30, entry_price=p)
                for k, n, p in [(500, 1, 12.00), (501, -2, 11.50), (502, 1, 11.10)]]
        out = evaluate_option_strategy(500.0, 0.02, 0.0, legs)
        self.assertAlmostEqual(out["net_entry_usd"], 10)
        highest = max(row["pnl_expiry_usd"] for row in out["payoff_curve"])
        self.assertEqual((out["breakevens"], highest), ([500.10, 501.90], 90.0))
