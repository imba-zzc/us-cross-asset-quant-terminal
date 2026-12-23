import os
import shutil
import sys
import tempfile
from pathlib import Path
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# No external DNS or outgoing network, including background provider threads.
def _offline(event, args):
    if event in ("socket.connect", "socket.getaddrinfo"):
        address = args[1] if event == "socket.connect" else (args[0],)
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", "localhost", None):
            raise AssertionError("External network disabled during offline tests")


sys.addaudithook(_offline)

# Ensure backend root is in sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

# TestClient also runs lifespan/init_db outside the get_db dependency override.
# Keep the scheduler, local credentials, and runtime settings out of all tests.
_test_root = tempfile.TemporaryDirectory(prefix="quant-pytest-")
shutil.copytree(backend_dir.parent / "config", Path(_test_root.name) / "config",
                ignore=shutil.ignore_patterns("*.local.json", ".thresholds-*"))
os.environ.update(APP_ROOT_DIR=_test_root.name, DATABASE_URL="sqlite:///:memory:",
                  AUTO_SYNC_ENABLED="false", DATA_PROVIDER="thetadata",
                  THETADATA_API_KEY="", THETADATA_EMAIL="", THETADATA_PASSWORD="")

os.environ.pop("NOTIFICATION_WEBHOOK_URL", None)
os.environ.pop("LLM_API_KEY", None)

from app.db.database import Base, get_db
from app.main import app


@pytest.fixture(scope="session")
def test_engine():
    """Isolated in-memory SQLite engine so pytest NEVER touches production data/options_skew.db."""
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=eng)
    yield eng
    eng.dispose()


@pytest.fixture(scope="function")
def db_session(test_engine):
    """Provides a clean isolated DB session per test and resets tables after each test."""
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        with test_engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                conn.execute(table.delete())


@pytest.fixture(scope="function")
def api_client(test_engine):
    """FastAPI TestClient wired strictly to the isolated in-memory test database."""
    from fastapi.testclient import TestClient

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db():
        s = TestingSessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    with test_engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())


@pytest.fixture
def quoted_terms():
    """Independent two-expiry evidence for sandbox tests, never persisted outside pytest."""
    from datetime import date, timedelta
    from math import exp
    from app.analytics.pricing import bsm_price
    from app.models.dashboard import TickerSkewRecord, Chain, ContractDetail

    def build(spot=150., day="2025-04-01", symbol="TEST"):
        chains = []
        for days, carry, iv in [(30, 0., .35), (90, .023, .31)]:
            expiry = (date.fromisoformat(day) + timedelta(days=days)).isoformat()
            quotes = []
            for k in [spot + i for i in range(-24, 30)]:
                for side in ("put", "call"):
                    px = bsm_price(spot, k, days / 365, .04, carry, iv, side)
                    if px > .2:
                        quotes.append(ContractDetail(
                            strike=k, option_type=side, bid=px-.025, ask=px+.025,
                            mid=round(px, 2), iv=iv, delta=0.,
                        ))
            chains.append(Chain(expiration=expiry, rate=.04, carry=carry,
                                forward=spot*exp((.04-carry)*days/365), quotes=quotes))
        return TickerSkewRecord(
            symbol=symbol, provider="SYNTHETIC_OFFLINE_AUDIT", valuation_date=day,
            underlying_price=spot, expiration=chains[0].expiration, dte=30, risk_free_rate=.04,
            implied_forward=chains[0].forward, implied_carry=0., atm_iv=.35, chains=chains,
            term_expiration=chains[1].expiration, term_dte=90, iv_90d=.31, term_slope_30_90=4.,
        )
    return build
