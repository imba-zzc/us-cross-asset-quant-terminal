"""SDK-owned stdio framing, lifecycle, capabilities and cancellation."""

import asyncio
from dataclasses import dataclass
import logging
from typing import Callable

from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server
from pydantic import TypeAdapter, ValidationError

from . import analytics as a, inputs as i, options as o
from . import fundamentals as f, strategy as s
from .client import Terminal
from .errors import Fault
from .schemas import Envelope, ToolError, Record

MAX_OUTPUT = 64 * 1024


@dataclass(frozen=True)
class Tool:
    request: type[i.Input]
    data: type[Record]
    project: Callable
    description: str

    @property
    def envelope(self):
        return Envelope[self.request, self.data]

    def declare(self, name):
        schema = TypeAdapter(self.envelope | ToolError).json_schema()
        return types.Tool(
            name=name,
            description=self.description,
            input_schema=self.request.model_json_schema(),
            output_schema={"type": "object", **schema},
            annotations=types.ToolAnnotations(
                read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
            ),
        )


TOOLS = {
    "get_data_health": Tool(
        i.Health,
        o.HealthData,
        o.health,
        "Check persistent cache dates, US session lag, counts and percent coverage before research. "
        "Up to eight ticker details. Excludes Demo, valuation and positioning freshness.",
    ),
    "screen_options": Tool(
        i.Screen,
        o.ScreenData,
        o.screen,
        "Filter one EOD session after checking health. Local IV decimal, rank and skew score 0-100, VRP and slope in vol points. "
        "Explicit synthetic demo only. Verify CDS separately.",
    ),
    "get_ticker_analysis": Tool(
        i.Ticker,
        o.TickerData,
        o.ticker,
        "Audit one EOD snapshot and optional 25-delta quotes. Local IV decimal, put minus call in decimal and vol points. "
        "Check health for missing dates or request synthetic demo.",
    ),
    "compare_tickers": Tool(
        i.Compare,
        a.Comparison,
        a.compare,
        "Compare latest cached EOD per ticker over calendar days. Local ATM IV percent, VRP and skew in vol points. "
        "Check health first. Dates can differ.",
    ),
    "get_cross_asset_divergence": Tool(
        i.Cross,
        a.CrossData,
        a.cross,
        "Check health then review DTCC 5Y CDS bps vs local IV percent, exact pairs and divergence Z. "
        "Eastern evaluation includes credit through that date and delayed options through the prior session.",
    ),
    "get_macro_regime": Tool(
        i.Macro,
        a.MacroData,
        a.macro,
        "Read the Eastern three-pillar clock, 0-1 coverage and indicator ages after checking health. "
        "Options end at the previous session. Missing inputs cannot establish risk relief.",
    ),
    "run_signal_backtest": Tool(
        i.Backtest,
        a.BacktestData,
        a.backtest,
        "After checking cache, test custom option filters or joint regimes through an inclusive date. "
        "Underlying price returns in percent from next close, calendar lookback and session holds. "
        "Excludes costs, option premiums and joint CDS filters. Specify a symbol or explicit ALL.",
    ),
    "get_index_valuation": Tool(
        i.Valuation,
        f.ValuationData,
        f.valuation,
        "Read latest cached index multiples, FCF yield percent and window percentiles. Check card dates and coverage. "
        "Current constituents have survivorship bias. Restated data excludes point-in-time use.",
    ),
    "get_positioning": Tool(
        i.Position,
        f.PositionData,
        f.positioning,
        "Compare cached local CTA estimates in percent with CFTC reports in contracts or %OI. "
        "Check independent observation and weekly report dates and missing equity groups.",
    ),
    "evaluate_option_strategy": Tool(
        i.Strategy,
        s.StrategyData,
        s.strategy,
        "Check health then price one strict EOD template at quoted midpoints in USD. "
        "Local IV decimal. Signed grid extrema only. Synthetic demo must be explicit. No orders.",
    ),
}


def _render(obj, *, error=False):
    text = obj.model_dump_json()
    if len(text.encode()) > MAX_OUTPUT:
        raise Fault("RESPONSE_TOO_LARGE")
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=text)],
        structured_content=obj.model_dump(mode="json"),
        is_error=error,
    )


async def invoke(terminal, name, arguments):
    try:
        spec = TOOLS.get(name)
        if spec is None:
            raise Fault("INVALID_INPUT")
        try:
            request = spec.request.model_validate(arguments if arguments is not None else {})
        except ValidationError:
            raise Fault("INVALID_INPUT") from None
        response = await terminal.fetch(request)
        projected = spec.project(request, response)
        return _render(spec.envelope(tool=name, **projected))
    except Fault as exc:
        error = exc.error
    except Exception:
        # Do not let SDK logging or exception formatting expose local upstream data.
        error = Fault("INVALID_RESPONSE").error
    return _render(ToolError(error=error), error=True)


def build_server(terminal):
    declared = [spec.declare(name) for name, spec in TOOLS.items()]

    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=declared)

    async def call_tool(ctx, params):
        return await invoke(terminal, params.name, params.arguments)

    return Server("quant-terminal", version="0.2.0", on_list_tools=list_tools, on_call_tool=call_tool)


async def serve():
    app = build_server(Terminal())
    async with stdio_server() as (reader, writer):
        await app.run(reader, writer, app.create_initialization_options())


def main():
    # SDK/HTTP diagnostics may contain raw arguments or URLs. Errors are reported in-band.
    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(serve())
    except KeyboardInterrupt:
        pass
