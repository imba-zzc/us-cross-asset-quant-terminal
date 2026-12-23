"""Never import the application before these process boundaries are in place."""

import os
from pathlib import Path
import shutil
import sys
import tempfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
TEMP = tempfile.TemporaryDirectory(prefix="uqt 测试 ")
HOME = Path(TEMP.name).resolve()
for name in ("tickers", "ticker_metadata", "thresholds", "cds_entities", "iv_ranges", "skew_ranges"):
    (HOME / "config").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "config" / f"{name}.json", HOME / "config" / f"{name}.json")
os.environ.update(
    APP_ROOT_DIR=str(HOME),
    DATABASE_URL="sqlite:///:memory:",
    DATA_PROVIDER="thetadata",
    AUTO_SYNC_ON_OPEN="false",
    AUTO_SYNC_ENABLED="false",
    NOTIFICATION_ON_AUTO_SYNC="false",
    THETADATA_API_KEY="",
    THETADATA_EMAIL="",
    THETADATA_PASSWORD="",
    NOTIFICATION_WEBHOOK_URL="",
    LLM_API_KEY="",
    SERVE_FRONTEND="false",
)
for key in ("UQT_MCP_PORT", "UQT_MCP_DISCOVERY_FILE", "FRONTEND_DIST_DIR"):
    os.environ.pop(key, None)
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))


def _offline(event, args):
    if event in ("socket.connect", "socket.getaddrinfo"):
        address = args[1] if event == "socket.connect" else (args[0],)
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", None):
            raise AssertionError("External network disabled")


sys.addaudithook(_offline)


@pytest.fixture
def anyio_backend():
    return "asyncio"


# Test application imported only after setting the isolated environment.
import httpx  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402
from app.main import app  # noqa: E402
from app.db.database import Base, get_db  # noqa: E402
from quant_terminal_mcp.client import Terminal  # noqa: E402


@pytest.fixture
def db():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)

    def local():
        with sessions() as s:
            yield s

    app.dependency_overrides[get_db] = local
    try:
        with sessions() as s:
            yield s
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


@pytest.fixture
def terminal(db):
    return Terminal(httpx.ASGITransport(app=app))


@pytest.fixture
def readonly(db, monkeypatch):
    # Monitor SQL even if a route swallows errors. Include forbidden auxiliary reads.
    forbidden = []

    def configuration():
        return {p.name: p.read_bytes() for p in (HOME / "config").iterdir() if p.is_file()}

    before = configuration()

    def monitor(conn, cursor, statement, parameters, context, executemany):
        text = statement.lower().strip()
        if not text.startswith(("select", "pragma")) or any(
            s in text for s in ("calendar_events", "annotation", "watchlist", "portfolio", "alert_rules")
        ):
            forbidden.append(text.split()[0])

    def deny(*args, **kwargs):
        forbidden.append("side effect")
        raise AssertionError("unexpected side effect")

    for name in (
        "app.services.option_health.repair_status",
        "app.services.dashboard_service.get_upcoming_earnings_map",
        "app.services.refresh_service.trigger_refresh_async",
        "app.services.notification_service.dispatch_post_sync_notifications",
        "app.services.scheduler_service.start",
        "app.providers.thetadata.ThetaDataMarketDataProvider.get_option_chain_eod",
    ):
        monkeypatch.setattr(name, deny)

    def start():
        event.listen(db.get_bind(), "before_cursor_execute", monitor)

    yield start
    assert not forbidden
    assert before == configuration()


@pytest.fixture
def history(db, readonly):
    from synthetic import seed

    seed(db)
    readonly()
