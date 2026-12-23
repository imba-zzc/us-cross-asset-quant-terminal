"""Closed route table and bounded per-call HTTP session. Only validated models enter."""

import asyncio
from dataclasses import dataclass
from datetime import datetime
import json
import re
import zlib

import httpx

from . import inputs as i
from .discovery import discover
from .errors import Fault, StrategyDetail, require

MAX_BYTES = 16 * 1024 * 1024
TIMEOUT = 30
DEMO = "DEMO DATA"
DELAY = "THETADATA FREE EOD · 1-DAY DELAYED"
MOCK = "MockProvider (DEMO DATA)"
REAL = "ThetaData"
HEALTH = "/api/health"
TICKER = "/api/ticker/{symbol}"
STRATEGY = TICKER + "/strategy/evaluate"
BACKTEST = "/api/analytics/backtest"
ROUTES = {
    i.Health: ("/api/analytics/data-health", ()),
    i.Screen: ("/api/dashboard", ("valuation_date",)),
    i.Ticker: (TICKER, ("valuation_date",)),
    i.Compare: ("/api/analytics/compare", ("symbols", "lookback_days")),
    i.Cross: ("/api/analytics/cross-asset", ("symbol", "as_of_date", "lookback_days")),
    i.Macro: ("/api/analytics/tri-pillar", ("as_of_date", "lookback_days")),
    i.Backtest: (BACKTEST, ("symbol", "as_of_date", "lookback_days", "cooldown_days", "liquidity_filter")),
    i.Valuation: ("/api/valuation/dashboard", ("years", "basis", "mode")),
    i.Position: ("/api/positioning/dashboard", ("report_mode", "lookback_days")),
    i.Strategy: (STRATEGY, ("valuation_date", "template_id", "days_elapsed")),
}


@dataclass(frozen=True)
class Response:
    endpoint: str
    version: str
    provider: str
    body: dict | None


def route(request: i.Input):
    template, keys = ROUTES[type(request)]
    if isinstance(request, i.Backtest):
        if request.study == "custom":
            template += "/custom"
            keys += ("direction", "horizon", *i.Ranges.model_fields)
        else:
            keys += ("horizons", "transitions_only")
    params = request.model_dump(include=set(keys), exclude_none=True)
    for k in ("symbols", "horizons"):
        if k in params:
            params[k] = ",".join(map(str, params[k]))
    if isinstance(request, i.Snapshot) and request.data_mode == "demo":
        params["force_mock"] = True
    return template, params


def check_source(raw: dict, demo: bool, *, mandatory=False):
    """Reject contradictory evidence even when the requested label looks correct."""
    expected = MOCK if demo else REAL
    provider = raw.get("provider")
    if isinstance(provider, dict):
        labels = (
            ("Demo", "Synthetic", DEMO, "SYNTHETIC", DEMO)
            if demo
            else ("Free", "EOD", "THETADATA FREE EOD", "1-DAY DELAYED", "1_day")
        )
        for key, value in zip(("plan", "feed", "source_label", "delay_label", "delay"), labels):
            require(provider.get(key, value) == value, "SOURCE_MISMATCH")
        require(
            provider.get("realtime", False) is False
            and provider.get("iv_source", "locally_derived") == "locally_derived",
            "SOURCE_MISMATCH",
        )
        provider = provider.get("name")
    if mandatory or "provider" in raw:
        require(provider == expected or (not demo and provider == "thetadata"), "SOURCE_MISMATCH")
    for key, value in (
        ("iv_method", "local_bsm"),
        ("delta_method", "local_bsm"),
        ("carry_method", "put_call_parity"),
    ):
        require(raw.get(key, value) == value, "SOURCE_MISMATCH")
    if "data_label" in raw:
        require(raw["data_label"] == (DEMO if demo else DELAY), "SOURCE_MISMATCH")
    if "status_message" in raw:
        message = raw["status_message"]
        require(
            isinstance(message, str)
            and (
                message == "DEMO_MODE"
                if demo
                else message == "OK"
                or (
                    raw.get("items") == []
                    and raw.get("valuation_date") is None
                    and message.startswith(("No THETADATA FREE EOD", "ThetaData API key not configured."))
                )
            ),
            "SOURCE_MISMATCH",
        )


def _health(info, instance):
    require(
        isinstance(info, dict)
        and info.get("status") == "healthy"
        and type(info.get("provider_configured")) is bool
        and info.get("provider_name") in (REAL, MOCK)
        and isinstance(info.get("version"), str)
        and re.fullmatch(r"0\.2\.[0-9]{1,4}", info["version"]),
        "BACKEND_MISMATCH",
    )
    if "application" in info:
        require(info["application"] == "us-cross-asset-quant-terminal", "BACKEND_MISMATCH")
    else:  # Legacy manual-port builds
        require(
            isinstance(info.get("auto_sync"), dict) and isinstance(info.get("timestamp"), str),
            "BACKEND_MISMATCH",
        )
        try:
            datetime.fromisoformat(info["timestamp"])
        except ValueError:
            raise Fault("BACKEND_MISMATCH") from None
    if instance:
        require(info.get("desktop_instance") == instance, "INSTANCE_EXPIRED")


CODES = {
    "missing_term_structure",
    "invalid_expiration",
    "no_common_strike",
    "no_valid_quote",
    "delta_too_far",
    "invalid_strike_order",
    "inconsistent_chain",
    "missing_pricing_inputs",
    "snapshot_mismatch",
    "unknown_template",
    "invalid_scenario",
}
REASONS = CODES | {
    "missing_call_put_pair_for_forward",
    "forward_estimation_failed",
    "carry_calculation_error",
    "carry_clamped_fallback",
    "invalid_spot_or_maturity",
    "inconsistent_forward",
    "unreadable_snapshot_warnings",
    "missing_carry",
    "invalid_forward",
    "missing_rate",
}


def _business_error(status, raw, request):
    detail = raw.get("detail")
    if status == 404:
        if isinstance(request, i.Ticker):
            sym = request.symbol
            if request.data_mode == "demo":
                return detail == f"Ticker {sym} not found in demo snapshot."
            return isinstance(detail, str) and (
                detail == "No valuation data available in database."
                or bool(
                    re.fullmatch(
                        rf"Ticker {re.escape(sym)} not found for valuation date [0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}\.",
                        detail,
                    )
                )
            )
        if (
            isinstance(request, i.Strategy)
            and detail == f"EOD option snapshot not available for {request.symbol}."
        ):
            raise Fault("STRATEGY_UNAVAILABLE", StrategyDetail(http_status=404, code="missing_snapshot"))
    if (
        status == 422
        and isinstance(request, i.Strategy)
        and isinstance(detail, dict)
        and detail.get("code") in CODES
    ):
        leg = detail.get("leg")
        if not (
            type(leg) is int
            and 1 <= leg <= 4
            or isinstance(leg, str)
            and re.fullmatch(
                r"front|far|(?:Long|Short) (?:ATM|[0-9]{1,2}(?:\.[0-9]{1,4})?Δ) (?:Put|Call)", leg
            )
        ):
            leg = None
        reason = detail.get("reason")
        raise Fault(
            "STRATEGY_UNAVAILABLE",
            StrategyDetail(
                http_status=422,
                code=detail["code"],
                leg=leg,
                reason=reason if reason in REASONS else None,
                option_type=detail.get("option_type")
                if detail.get("option_type") in ("put", "call")
                else None,
            ),
        )
    return False


async def _read(res: httpx.Response, limit: int):
    # Ask for identity. Bound gzip *during* decompression if a server ignores it.
    encoding = res.headers.get("content-encoding", "identity").lower()
    require(encoding in ("identity", "gzip"))
    require(res.headers.get("content-type", "").split(";")[0].strip() == "application/json")
    if res.is_stream_consumed:  # In-memory HTTPX transport
        content = res.content
    else:
        content = bytearray()
        inflater = zlib.decompressobj(31) if encoding == "gzip" else None
        received = 0
        async for chunk in res.aiter_raw():
            received += len(chunk)
            require(received <= limit, "RESPONSE_TOO_LARGE")
            content.extend(inflater.decompress(chunk, limit + 1 - len(content)) if inflater else chunk)
            require(len(content) <= limit, "RESPONSE_TOO_LARGE")
        require(not inflater or inflater.eof and not inflater.unused_data)
    require(len(content) <= limit, "RESPONSE_TOO_LARGE")
    data = json.loads(content)
    require(isinstance(data, dict))
    return data


class Terminal:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        self.transport = transport
        self.slots = asyncio.Semaphore(4)

    async def fetch(self, request: i.Input) -> Response:
        try:
            async with asyncio.timeout(TIMEOUT), self.slots:
                return await self._fetch(request)
        except httpx.ConnectTimeout:
            # On Windows the loopback connect deadline can precede connection refusal.
            # No session was established, so reducing the research window won't help.
            raise Fault("BACKEND_UNAVAILABLE") from None
        except (TimeoutError, httpx.TimeoutException):
            raise Fault("TIMEOUT") from None
        except (httpx.NetworkError, httpx.RemoteProtocolError):
            raise Fault("BACKEND_UNAVAILABLE") from None
        except (httpx.HTTPError, ValueError, zlib.error, RecursionError):
            raise Fault("INVALID_RESPONSE") from None

    async def _fetch(self, request: i.Input):
        template, params = route(request)
        target = discover()
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{target.port}",
            trust_env=False,
            follow_redirects=False,
            transport=self.transport,
            timeout=httpx.Timeout(25, connect=2),
            limits=httpx.Limits(max_connections=1),
            headers={"Accept-Encoding": "identity", "X-UQT-Research": "1"},
        ) as client:
            async with client.stream("GET", HEALTH) as res:
                require(res.status_code == 200, "BACKEND_MISMATCH")
                info = await _read(res, 65536)
                _health(info, target.instance)
            demo = isinstance(request, i.Snapshot) and request.data_mode == "demo"
            options = not isinstance(request, (i.Health, i.Position, i.Valuation))
            if options and not demo:
                require(info["provider_name"] == REAL, "SOURCE_MISMATCH")
            client.cookies.clear()
            path = template.format(symbol=getattr(request, "symbol", None))
            post = template == STRATEGY
            kwargs = {"json": params} if post else {"params": params}
            async with client.stream("POST" if post else "GET", path, **kwargs) as res:
                require(res.status_code in (200, 404, 422))
                body = await _read(res, MAX_BYTES)
                if res.status_code != 200:
                    require(_business_error(res.status_code, body, request))
                    body = None
                elif options:
                    check_source(body, demo, mandatory=isinstance(request, i.Snapshot))
            return Response(template, info["version"], info["provider_name"], body)
