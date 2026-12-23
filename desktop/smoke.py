"""Offline probes shared by native bundles. Reports contain no response bodies."""

import http.client
import json
import math
import re
import sys
from datetime import date

from .exports import PAGES, download

FIXED = "?force_mock=true&valuation_date=2025-04-01"


def require(ok, name):
    if not ok:
        raise ValueError(name)


def check_nvda(item, day):
    require(
        item["provider"].startswith("MockProvider")
        and item["symbol"] == "NVDA"
        and item["valuation_date"] == day
        and item["status"] == "valid",
        "demo",
    )
    require((date.fromisoformat(item["expiration"]) - date.fromisoformat(day)).days == item["dte"] > 0, "expiry")
    for side, delta in (("put", -0.25), ("call", 0.25)):
        wing = item[side + "_contract_details"]
        require(
            wing["effective_delta"] == item[side + "_25d_delta"] == delta
            and wing["iv"] == item[side + "_25d_iv"] > 0,
            "wing",
        )
        quotes = wing["source_contracts"]
        deltas = [q["delta"] for q in quotes]
        require(min(deltas) <= delta <= max(deltas), "bracket")
        for q in quotes:
            require(
                q["option_type"] == side
                and 0 <= q["bid"] <= q["mid"] <= q["ask"]
                and q["ask"] > 0
                and q["strike"] > 0
                and 0 < q["iv"] < math.inf
                and 0 < q["delta"] / delta <= 4,
                "quote",
            )
    diff = item["put_25d_iv"] - item["call_25d_iv"]
    require(
        math.isclose(diff, item["raw_put_skew"], abs_tol=1e-10)
        and round(100 * diff, 4) == item["raw_put_skew_vol_points"],
        "skew",
    )


def request(port, path, method="GET"):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request(method, path)
        response = conn.getresponse()
        body = response.read()
        require(response.status == 200 and body, "http")
        return response.headers.get_content_type(), body
    finally:
        conn.close()


def assets(html):
    sources = set(re.findall(r'(?:src|href)="(/_next/static/[^"?]+\.(?:css|js|woff2))', html))
    for ext in (".js", ".css"):
        require(any(path.endswith(ext) for path in sources), "static references")
    return sources


def dependencies():
    import webview

    if sys.platform == "darwin":
        import AppKit, WebKit, objc, UserNotifications
        import scipy.optimize, pandas, numpy, grpc, zstandard, certifi, tzdata, polars
        from importlib.metadata import version
        from pathlib import Path
        from thetadata import ThetaClient

        require(
            version("thetadata")
            and Path(certifi.where()).is_file()
            and grpc.__version__
            and objc.__version__
            and pandas.__version__
            and numpy.__version__
            and tzdata.__version__
            and scipy.optimize.brentq
            and zstandard.ZstdCompressor,
            "native",
        )
        from app.providers import thetadata

        require(ThetaClient is thetadata.ThetaClient and polars.Series([1]).sum() == 1, "provider")
        require(
            WebKit.WKWebView and AppKit.NSApplication and UserNotifications.UNUserNotificationCenter,
            "frameworks",
        )
    elif sys.platform == "win32":
        import clr  # noqa: F401
    return bool(webview)


def semantic_checks(data):
    dashboard = data["/api/dashboard" + FIXED]
    detail = data["/api/ticker/NVDA" + FIXED]
    require(
        dashboard["provider"]["source_label"] == "DEMO DATA" and dashboard["valuation_date"] == "2025-04-01",
        "source",
    )
    item = next(row for row in dashboard["items"] if row["symbol"] == "NVDA")
    for row in (detail, item):
        check_nvda(row, "2025-04-01")
    for field in ("put_contract_details", "call_contract_details", "expiration", "raw_put_skew_vol_points"):
        require(item[field] == detail[field], "agreement")
    for mode in ("restated", "point_in_time"):
        val = data["/api/valuation/dashboard?mode=" + mode]
        require(
            val["metadata"]["mode"] == mode
            and val["charts"]["pe"] == []
            and val["as_of_date"] is None
            and len(val["indices"]) == 3,
            "valuation",
        )
    tri = data["/api/analytics/tri-pillar"]
    require(
        tri["valid_pillar_count"] == 0
        and tri["regime_clock"]["regime"] == "unavailable"
        and len(tri["missing_pillars"]) == 3,
        "pillars",
    )
    pos = data["/api/positioning/dashboard"]
    require(
        pos["last_synced_at"] is None
        and pos["cftc_equity_aggregate"] == []
        and pos["diagnosis"]["equity_cta_position_pct"] is None,
        "positioning",
    )
    config = data["/api/config"]
    require(
        "NVDA" in config["tickers"]
        and config["provider"]["source_label"] == "THETADATA FREE EOD"
        and config["provider"]["delay_label"] == "1-DAY DELAYED"
        and not config["is_configured"]
        and not config["auto_sync"]["enabled"]
        and not config["auto_sync"]["on_open"],
        "config",
    )
    require(data["/api/dates"]["count"] == 0 and not data["/api/dashboard"]["items"], "demo isolation")
    require(all(job["status"] == "disabled" for job in data["/api/refresh/on-open"].values()), "sync")


def probe(port, report):
    report["pywebview_ready"] = dependencies()
    report["dependencies"] = "passed"
    endpoints = [
        ("/api/health", "application/json"),
        ("/api/calendar/sync-earnings/status", "application/json"),
        ("/api/config", "application/json"),
        ("/api/refresh/status", "application/json"),
        ("/api/dashboard", "application/json"),
        ("/api/dashboard?force_mock=true", "application/json"),
        ("/api/cds/dashboard", "application/json"),
        ("/api/liquidity/dashboard", "application/json"),
        ("/api/analytics/data-health", "application/json"),
        ("/api/valuation/dashboard?mode=point_in_time", "application/json"),
        ("/api/valuation/dashboard?mode=restated", "application/json"),
        ("/api/analytics/tri-pillar", "application/json"),
        ("/api/analytics/cross-asset", "application/json"),
        ("/api/analytics/breadth", "application/json"),
        ("/api/portfolio/risk?strict=true", "application/json"),
        ("/api/portfolio/risk?hedge_benchmark=SPY", "application/json"),
        ("/api/analytics/backtest?horizons=5,10,20", "application/json"),
        ("/api/analytics/backtest/custom?horizon=5", "application/json"),
        ("/", "text/html"),
        ("/cds/", "text/html"),
        ("/liquidity/", "text/html"),
        ("/positioning/", "text/html"),
        ("/valuation/", "text/html"),
        ("/analytics/", "text/html"),
        ("/favicon.ico", ""),
    ]

    if sys.platform == "darwin":
        endpoints += [
            (path, "application/json")
            for path in (
                "/api/dashboard" + FIXED,
                "/api/ticker/NVDA" + FIXED,
                "/api/positioning/dashboard",
                "/api/dates",
                "/api/refresh/on-open",
            )
        ]
    data, static = {}, set()
    for path, mime in endpoints:
        report["checks"][path] = {"ok": False}
        kind, body = request(port, path, "POST" if path.endswith("on-open") else "GET")
        require(not mime or kind == mime, "mime")
        if kind == "application/json":
            data[path] = json.loads(body)
        elif path in PAGES:
            static.update(assets(body.decode()))
        report["checks"][path] = {
            "status": 200,
            "content_type": kind,
            "bytes_sample": min(len(body), 2048),
            "ok": True,
        }
    for path in static:
        kind, _ = request(port, path)
        require(
            kind
            == {"js": "application/javascript", "css": "text/css", "woff2": "font/woff2"}[path.split(".")[-1]],
            "asset mime",
        )
    report["assets"] = len(static)
    if sys.platform == "darwin":
        semantic_checks(data)
        for path in (
            "dashboard/export" + FIXED,
            "cds/export",
            "liquidity/export",
            "positioning/export",
            "valuation/export",
            "reports/tearsheet?format=markdown",
            "reports/tearsheet?format=html",
        ):
            name, content = download(f"http://127.0.0.1:{port}/api/{path}", port)
            if path.startswith("dashboard"):
                require(b"NVDA" in content, "csv")
            elif name.endswith(".html"):
                require(b"<html" in content, "html")
        report["exports"] = 7
        report["demo"] = "passed"
