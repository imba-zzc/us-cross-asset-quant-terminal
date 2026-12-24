"""Fixed DOM interactions for the isolated --ui-smoke-test process only."""

import json
import time
from .exports import PAGES
from .smoke import request, check_nvda, require


def exercise(window, runtime, report, exports, prefs):
    def wait(stage, condition):
        report["stage"] = stage
        end = time.monotonic() + 15
        while time.monotonic() < end and not runtime.stopping.is_set():
            if window.evaluate_js(f"Boolean({condition})"):
                report["checks"][stage] = {"ok": True}
                return
            time.sleep(0.15)
        raise TimeoutError(stage)

    def click(selector):
        window.evaluate_js(f"document.querySelector({json.dumps(selector)}).click()")

    def page(path):
        wait(
            path,
            f"location.pathname === '{path}' && document.body.innerText.includes('⌘K')"
            " && document.querySelector('button[aria-pressed]') && !window.uqtError",
        )

    page("/")
    wait("command center", "document.querySelectorAll('[data-uqt-pillar]').length === 5")
    click('[title="Switch to English"]')
    wait("language", "document.documentElement.lang === 'en'")
    click('[title="Light Mode"]')
    wait("theme", "document.documentElement.classList.contains('light')")
    window.evaluate_js("window.dispatchEvent(new KeyboardEvent('keydown',{key:'k',metaKey:true}))")
    wait("palette", "document.activeElement.tagName === 'INPUT'")
    window.evaluate_js("document.execCommand('insertText',false,'NVDA')")
    wait("search", """document.querySelector('[role=dialog]').innerText.includes('NVDA')""")
    window.evaluate_js("""document.activeElement.dispatchEvent(
        new KeyboardEvent('keydown', {key:'Enter',isComposing:true,bubbles:true}))""")
    wait("composing", "document.activeElement.tagName === 'INPUT'")
    window.evaluate_js("window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}))")
    wait("escape", "document.body.innerText.includes('⌘K')")
    click('nav a[href="/options/"]')
    page("/options/")
    wait("options", "document.querySelector('[data-uqt-demo]')")
    click("[data-uqt-demo]")
    wait(
        "gauge",
        """document.body.innerText.includes('DEMO DATA') &&
         [...document.querySelectorAll('[data-uqt-symbol="NVDA"] svg')].some(el=>el.getBoundingClientRect().width>50)""",
    )
    require(json.loads(prefs.file.read_bytes()) == {"theme": "light", "language": "en"}, "preference file")
    click('[aria-label="Add NVDA to watchlist"]')
    wait("watchlist", "document.querySelector('[aria-label=\"Remove NVDA from watchlist\"]')")
    report["stage"] = "save panel"
    for name, cancel, script in (
        ("dashboard.csv", True, """document.querySelector('a[download][href*="dashboard/export"]').click()"""),
        ("dashboard.csv", False, """document.querySelector('a[download][href*="dashboard/export"]').click()"""),
        ("每日量化研报.md", False, """location.href='/api/reports/tearsheet?format=markdown&lang=zh'"""),
        (
            "daily_quant_tearsheet.html",
            False,
            """void window.open('/api/reports/tearsheet?format=html&lang=en','_blank')""",
        ),
    ):
        exports.completed.clear()
        exports.cancel = cancel
        window.evaluate_js(script)
        require(exports.completed.wait(20), "save panel timed out " + name)
        path = exports.scratch / name
        if cancel:
            require(exports.result == "cancelled" and not path.exists(), "save cancellation")
        else:
            require(exports.result == "saved" and path.stat().st_size > 0, "export " + name)
            if name.endswith(".csv"):
                require(b"NVDA" in path.read_bytes(), "NVDA export")
        report["checks"]["cancel" if cancel else name] = {"ok": True}
    click('[data-uqt-symbol="NVDA"]')
    wait("drawer", "document.querySelectorAll('[data-uqt-detail=NVDA] [data-uqt-wing]').length === 2")
    day = window.evaluate_js("document.querySelector('[data-uqt-detail]').dataset.date")
    _, body = request(runtime.port, f"/api/ticker/NVDA?force_mock=true&valuation_date={day}")
    detail = json.loads(body)
    check_nvda(detail, day)
    for side in ("put", "call"):
        click(f'[data-uqt-wing="{side}"]')
    wait("evidence", "document.querySelector('[data-uqt-detail]').innerText.split('B/A:').length >= 5")
    text = window.evaluate_js("document.querySelector('[data-uqt-detail]').innerText")
    for side in ("put", "call"):
        require(f"{detail[side + '_25d_iv']*100:.1f}%" in text, "IV")
        for quote in detail[side + "_contract_details"]["source_contracts"]:
            require(f"${quote['bid']:.2f} / ${quote['ask']:.2f}" in text, "B/A")
    require(f"{detail['raw_put_skew_vol_points']:.1f} vol" in text, "skew")
    report["checks"]["NVDA"] = {"ok": True}
    for path in (*PAGES[1:], "/"):
        window.load_url(runtime.url + path)
        page(path)
        if path in ("/cds/", "/liquidity/", "/valuation/", "/positioning/"):
            selector = f'a[download][href*="{path.strip("/")}/export"]'
            wait("export link", f"document.querySelector({json.dumps(selector)})")
            exports.completed.clear()
            click(selector)
            require(exports.completed.wait(20) and exports.result == "saved", "module export")
            filename = path.strip("/") + ".csv"
            require((exports.scratch / filename).stat().st_size > 0, filename)
            report["checks"][filename] = {"ok": True}
        wait(
            "preferences",
            "document.documentElement.lang === 'en' && document.documentElement.classList.contains('light')",
        )
    wait("command menu", "document.querySelector('nav a[href*=cds]')")
    click("a[href*=cds]")
    page("/cds/")
    window.evaluate_js("history.back()")
    page("/")
    _, watches = request(runtime.port, "/api/watchlists")
    require("NVDA" in json.loads(watches)["groups"][0]["symbols"], "watchlist persistence")
    report["stage"] = "quit"
