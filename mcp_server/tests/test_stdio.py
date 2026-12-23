"""Exercise installed entry points, SDK discovery, wire parsing and orderly EOF."""

import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import socket
import sys
import sysconfig
import threading

from jsonschema import Draft202012Validator
from mcp import types
from mcp.client import Client, stdio
import pytest
import uvicorn

from app.main import app
from synthetic import seed, END, EVALUATION, DAY
from test_contract import DEMO, direct

NAMES = {
    "get_data_health",
    "screen_options",
    "get_ticker_analysis",
    "compare_tickers",
    "get_cross_asset_divergence",
    "get_macro_regime",
    "run_signal_backtest",
    "get_index_valuation",
    "get_positioning",
    "evaluate_option_strategy",
}
MARKER = "PRIVATE_SENTINEL_DO_NOT_ECHO"


@asynccontextmanager
async def backend(sock):
    # Only the test owns this server. Use the actual application with the isolated DB override.
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=sock.getsockname()[1],
            access_log=False,
            log_config=None,
            lifespan="off",
            ws="none",
            loop="asyncio",
        )
    )
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        async with asyncio.timeout(10):
            while not server.started:
                assert thread.is_alive()
                await asyncio.sleep(0.02)
        yield
    finally:
        server.should_exit = True
        await asyncio.to_thread(thread.join, 10)
        assert not thread.is_alive()


@pytest.mark.anyio
@pytest.mark.parametrize("entry", ["module", "console"])
async def test_stdio(entry, db, readonly, tmp_path, monkeypatch):
    cwd = tmp_path.resolve() / "终端 smoke client"
    cwd.mkdir()
    # Also deny external network in the spawned process, before package import.
    (cwd / "sitecustomize.py").write_text(
        "import sys\ndef check(e,a):\n"
        '    if e in ("socket.connect","socket.getaddrinfo"):\n'
        '        addr = a[1] if e=="socket.connect" else (a[0],)\n'
        '        if isinstance(addr,tuple) and addr[0] != "127.0.0.1": raise OSError("offline")\n'
        "sys.addaudithook(check)\n",
        encoding="utf-8",
    )
    lines, processes = [], []
    parse, launch = stdio._parse_line, stdio._create_platform_compatible_process

    def capture(line):
        lines.append(line)
        return parse(line)

    async def record(*args, **kwargs):
        process = await launch(*args, **kwargs)
        processes.append(process)
        return process

    monkeypatch.setattr(stdio, "_parse_line", capture)
    monkeypatch.setattr(stdio, "_create_platform_compatible_process", record)
    seed(db)
    readonly()
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    sock = socket.socket()
    exe = Path(sys.executable)
    # Windows places console scripts in Scripts/ even when python.exe is in the install root.
    console = Path(sysconfig.get_path("scripts")) / ("quant-terminal-mcp.exe" if os.name == "nt" else "quant-terminal-mcp")
    params = stdio.StdioServerParameters(
        command=str(exe if entry == "module" else console),
        args=["-m", "quant_terminal_mcp"] if entry == "module" else [],
        cwd=cwd,
        env={"UQT_MCP_PORT": str(port), "PYTHONPATH": str(cwd), "PYTHONUTF8": "1"},
        encoding_error_handler="strict",
    )
    err = cwd / "stderr.txt"
    with sock, err.open("w", encoding="utf-8") as log:
        async with Client(
            stdio.stdio_client(params, errlog=log),
            read_timeout_seconds=45,
            mode="auto" if entry == "module" else "legacy",
        ) as client:
            tools = (await client.list_tools()).tools
            assert len(tools) == 10 and {t.name for t in tools} == NAMES
            validators = {}
            for tool in tools:
                assert tool.description and tool.input_schema["additionalProperties"] is False
                assert tool.annotations.read_only_hint and not tool.annotations.destructive_hint
                Draft202012Validator.check_schema(tool.input_schema)
                Draft202012Validator.check_schema(tool.output_schema)
                validators[tool.name] = Draft202012Validator(tool.output_schema)
            print(f"SDK {client.protocol_version}, {entry}, {len(tools)} tools")

            async def run(name, args=None, error=None):
                response = await client.call_tool(name, args or {})
                obj = response.structured_content
                assert obj == json.loads(response.content[0].text)
                validators[name].validate(obj)
                if error:
                    assert response.is_error and obj["error"]["code"] == error
                else:
                    assert not response.is_error, obj
                return obj

            await run("get_data_health", error="BACKEND_UNAVAILABLE")
            await run("get_ticker_analysis", {"symbol": "NVDA", "secret": MARKER}, "INVALID_INPUT")
            sock.bind(("127.0.0.1", port))
            async with backend(sock):
                # A. Audit the very same in-memory demo via direct API and stdio.
                demo = await run("get_ticker_analysis", {**DEMO, "include_evidence": True})
                assert "DEMO DATA" in demo["provenance"]["source"]
                card = demo["data"]
                api = await direct("ticker/NVDA", valuation_date=DAY, force_mock=True)
                for side in ("put", "call"):
                    wing = side + "_contract_details"
                    assert card["evidence"][wing]["source_contracts"] == api[wing]["source_contracts"]
                    assert card[side + "_25d_iv"] == api[side + "_25d_iv"]
                assert card["raw_put_skew_vol_points"] == pytest.approx(
                    100 * (card["put_25d_iv"] - card["call_25d_iv"]), abs=0.0051
                )
                print(
                    "A · DEMO DATA",
                    DAY,
                    "NVDA",
                    json.dumps(
                        {
                            k: card[k]
                            for k in ("put_25d_iv", "call_25d_iv", "raw_put_skew_vol_points", "evidence")
                        }
                    ),
                )
                price = await client.call_tool("evaluate_option_strategy", DEMO)
                actual = await direct("ticker/NVDA/strategy/evaluate", valuation_date=DAY, force_mock=True)
                if price.is_error:
                    assert price.structured_content["error"]["detail"]["code"] == actual["detail"]["code"]
                    print("Demo pricing unavailable", price.structured_content["error"]["detail"]["code"])
                else:
                    assert price.structured_content["data"]["net_entry_usd"] == actual["net_entry_usd"]
                    print("DEMO DATA strict put_spread USD", actual["net_entry_usd"])
                strict = await run("evaluate_option_strategy", {"symbol": "NVDA", "valuation_date": DAY})
                assert strict["data"]["mode"] == "strict"
                # B. Use the returned observation date for replay and a separate Eastern evaluation.
                health = await run("get_data_health")
                day = health["data"]["options"]["latest_date"]
                assert day == END
                screen = await run(
                    "screen_options",
                    dict(valuation_date=day, min_iv_rank=70, symbols=["MSFT", "NVDA", "ORCL"]),
                )
                assert screen["returned_count"] == 2
                for row in screen["data"]["items"]:
                    sym = row["symbol"]
                    credit = await run("get_cross_asset_divergence", dict(symbol=sym, as_of_date=EVALUATION))
                    pair = credit["data"]["pairs"][0]
                    assert pair["latest_option_date"] == row["valuation_date"]
                    assert (pair["cds_5y_bps"] is None) == (sym == "ORCL")
                    study = await run(
                        "run_signal_backtest",
                        dict(
                            symbol=sym,
                            as_of_date=row["valuation_date"],
                            study="custom",
                            min_iv_rank=70,
                            horizon=20,
                        ),
                    )
                    stats = study["data"]["custom"]
                    assert stats["samples"] > 0
                    print(
                        "B · SYNTHETIC",
                        sym,
                        day,
                        "CDS date",
                        pair["latest_cds_date"],
                        "underlying samples",
                        stats["samples"],
                        "mean %",
                        stats["avg_return_pct"],
                    )
                await run("compare_tickers", {"symbols": ["MSFT", "NVDA"]})
                await run("run_signal_backtest", {"symbol": "ALL", "study": "regime"})
                # C. Independent module dates, incomplete equity report.
                macro = await run("get_macro_regime", {"as_of_date": EVALUATION})
                val = await run("get_index_valuation", {"index_id": "NDX"})
                pos = await run("get_positioning")
                agg = pos["data"]["cftc_equity_aggregate"]
                assert agg["lev_missing"] == ["NQ"] and agg["lev_funds_net_notional_b"] is None
                print(
                    "C · SYNTHETIC",
                    [obj["provenance"]["dates"] for obj in (macro, val, pos)],
                    "NQ missing, total null",
                )
            await run("get_data_health", error="BACKEND_UNAVAILABLE")
    assert len(processes) == 1 and processes[0].returncode == 0
    assert len(lines) >= 16
    for line in lines:
        types.jsonrpc_message_adapter.validate_json(line, by_name=False)
        assert MARKER not in line
    assert MARKER not in err.read_text(encoding="utf-8")
    print("SDK parsed", len(lines), "stdout messages, EOF exit 0")
