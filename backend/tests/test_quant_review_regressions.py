"""针对 ce3f3b0 的两组离线回归测试。所有价格与时间序列均为合成数据。

将本文件放入 backend/tests，在 backend 下运行
    python -m pytest -q -s tests/test_quant_review_regressions.py

使用项目自带的 conftest.py 和内存 SQLite，不需要行情账户。
在该提交上预期两项对照通过，另两项复现缺陷。修复后应全部通过。
"""

from collections import Counter
from datetime import date
import random

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.analytics.market_calendar import add_us_business_days
from app.config import settings
from app.db.database import Base
from app.db.models import PortfolioPositionDB
from app.db.repository import get_record_for_symbol_date, get_symbol_history, upsert_records
from app.models.dashboard import SmilePoint, TickerSkewRecord
from app.providers.mock import MockMarketDataProvider
from app.services.analytics_service import get_custom_signal_backtest
from app.services.refresh_service import apply_universe_scoring, refresh_service
from app.services.workspace_service import compute_portfolio_risk_summary


DAY = "2025-04-01"
FIXTURE = "SYNTHETIC_OFFLINE_TEST_ONLY"


@pytest.mark.parametrize("legacy", [False, True], ids=["full_chain", "legacy_smile"])
def test_strict_market_quote_matches_the_actual_call(db_session, legacy):
    """旧版 ATM 图形点可能混合了看涨与看跌报价，严格估值须区分来源。"""
    assert db_session.get_bind().url.database == ":memory:"
    provider = MockMarketDataProvider()
    expected = {}
    batch = []
    for sym in settings.tickers:
        rec = refresh_service.process_symbol(
            provider, sym, DAY, provider.get_risk_free_rate(DAY), True
        )
        chain = next(c for c in rec.chains if c.expiration == rec.expiration)
        strike = min(chain.quotes, key=lambda q: abs(q.strike - chain.forward)).strike
        call = next(q for q in chain.quotes if q.strike == strike and q.option_type == "call")
        expected[sym] = (strike, call.bid, call.ask)
        # 模拟旧库只保留图形数据与两翼合约，保留原始报价作独立对照。
        update = {"provider": FIXTURE}
        if legacy:
            # 固定旧版的展示口径。即使今后改变图表生成方式，旧记录仍需正确读取。
            put = next(q for q in chain.quotes if q.strike == strike and q.option_type == "put")
            display = SmilePoint(
                strike=strike, option_type="call", bucket="atm", delta=0.5,
                moneyness_pct=round(100 * (strike / chain.forward - 1), 2),
                iv=round((put.iv + call.iv) / 2, 6),
                bid=round((put.bid + call.bid) / 2, 2),
                ask=round((put.ask + call.ask) / 2, 2),
            )
            other = [q for q in rec.smile_points if q.bucket != "atm"]
            update.update(chains=[], smile_points=[*other, display])
        batch.append(rec.model_copy(update=update))
        db_session.add(PortfolioPositionDB(
            symbol=sym, asset_type="option", option_type="call", strike=strike,
            expiration=rec.expiration, quantity=1,
        ))
    upsert_records(db_session, batch)
    db_session.expire_all()
    summary = compute_portfolio_risk_summary(db_session, strict=True)
    rows = summary["positions"]
    counts = Counter(r["mark_method"] for r in rows)
    print("methods", dict(counts))
    assert summary["priced_count"] > 0
    if not legacy:
        assert counts["market_quote"] == len(expected)
    print("NVDA mark", [(r["mark_method"], r["mark_price"]) for r in rows if r["symbol"] == "NVDA"])
    assert {r["symbol"] for r in rows} == set(expected)
    wrong, outside, over_cent = [], [], []
    for row in rows:
        sym = row["symbol"]
        strike, bid, ask = expected[sym]
        if row["mark_method"] != "market_quote":
            # 无法直接核实的旧记录可以明确标为插值或不可用。
            assert legacy and row["confidence"] != "high", (sym, row["mark_method"])
            assert row["mark_method"] != "local_bsm_atm_proxy"
            assert row["mark_method"] in ("smile_interpolation", "surface_interpolation", "unavailable")
            assert row.get("quote_bid") is row.get("quote_ask") is None
            assert (row["mark_price"] is None) == (row["mark_method"] == "unavailable")
            continue
        price = row["mark_price"]
        actual = (bid + ask) / 2
        if price < bid - 1e-8 or price > ask + 1e-8:
            outside.append(sym)
        if abs(price - actual) > 0.0100001:
            over_cent.append(sym)
        if (price != pytest.approx(actual, abs=1e-8)
                or row["quote_bid"] != bid or row["quote_ask"] != ask):
            wrong.append((sym, strike, bid, ask, actual, price, row["confidence"]))
    print(f"legacy={legacy}, n={len(rows)}, wrong={len(wrong)}, "
          f"over_one_cent={len(over_cent)}, outside={len(outside)}")
    print("NVDA", [x for x in wrong if x[0] == "NVDA"])
    assert not wrong, f"Incorrect direct quotes (symbol, K, bid, ask, mid, mark, confidence): {wrong[:6]}"


def _replay(order):
    # 60 个历史交易日，随后一个信号日、一个入场日和一个退出日。
    days = [add_us_business_days(date(2025, 1, 2), i).isoformat() for i in range(63)]
    engine = create_engine("sqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            for i in order:
                iv = 0.20 + 0.002 * i if i < 60 else (0.40, 0.25, 0.27)[i - 60]
                rec = TickerSkewRecord(
                    valuation_date=days[i], symbol="NVDA", provider=FIXTURE,
                    status="valid", underlying_price=100 + i, atm_iv=iv,
                    raw_put_skew_vol_points=2.0,
                )
                apply_universe_scoring(db, [rec], days[i], merge_existing_for_cross_sectional=True)
                upsert_records(db, [rec])
        # 用新会话模拟重启，确保检查的是持久化之后的读取与策略结果。
        with Session(engine) as db:
            signal = get_record_for_symbol_date(db, "NVDA", days[60])
            result = get_custom_signal_backtest(
                db, symbol="NVDA", horizon=1, min_iv_rank=80, lookback_days=2
            )
            history = [
                (r.valuation_date, r.iv_rank, r.iv_52w_low, r.iv_52w_high, r.range_source,
                 r.iv_classification, r.regime_key)
                for r in get_symbol_history(db, "NVDA")
            ]
            return signal.iv_rank, result["samples"], history, result["recent_trades"]
    finally:
        engine.dispose()


@pytest.mark.parametrize("recent_first", [False, True], ids=["chronological", "backfill_older"])
def test_snapshot_and_strategy_are_independent_of_ingest_order(monkeypatch, recent_first):
    """历史数据补齐后，同一日的 IV Rank 和回测交易数应一致。"""
    monkeypatch.setattr(settings, "MIN_HISTORY_FOR_ROLLING_52W", 60)
    order = [60, 61, 62, *range(60)] if recent_first else list(range(63))
    rank, trades, history, completed = _replay(order)
    print(f"recent_first={recent_first}, rank={rank}, trades={trades}")
    # 信号日 40% 高于历史最高 31.8%，因此满足 80 分阈值。
    assert (rank, trades) == (100.0, 1)
    assert history[60][:6] == (DAY, 100, .20, .40, "db_rolling_52w", "high")
    assert [point[1] for point in history[61:]] == [25, 35]
    assert [(t["signal_date"], t["entry_date"], t["exit_date"]) for t in completed] == [
        (DAY, "2025-04-02", "2025-04-03")]


def test_every_rank_and_trade_survives_reverse_shuffle_and_repeat(monkeypatch):
    monkeypatch.setattr(settings, "MIN_HISTORY_FOR_ROLLING_52W", 60)
    chronological = list(range(63))
    expected = _replay(chronological)
    shuffled = random.Random(83).sample(chronological, 63)
    for label, order in (
        ("reverse", chronological[::-1]),
        ("shuffled", shuffled),
        ("repeated", [*shuffled, 60, 61, 0, 60, 62]),
        ("backfill", [60, 61, 62, *range(30, 60), *range(30)]),
    ):
        actual = _replay(order)
        print(label, "rank / trades", actual[:2])
        assert actual == expected
