from __future__ import annotations
import json
import logging
import os
import subprocess
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from .. import __version__
from ..config import settings
from .analytics_service import get_cross_asset_divergence
from .cds_service import cds_service
from .dashboard_service import get_dashboard_data
from .liquidity_service import liquidity_service
from .workspace_service import evaluate_alert_rules, get_all_watchlisted_symbols
from http.client import HTTPException

logger = logging.getLogger(__name__)


def build_daily_eod_brief(db: Session, persist_alert_hits: bool = False) -> Dict[str, Any]:
    """
    Builds an auditable Three-Pillar Daily EOD Quantitative Brief combining:
      - Pillar 1 (Options): Extreme Skew / IV / Backwardation alerts, 3x3 Regime Shifts, Watchlist highlights
      - Pillar 2 (Credit): 5Y CDS Widening, Credit Curve Inversion & Equity-Credit Divergence warnings
      - Pillar 3 (Macro Liquidity): Composite Liquidity Stress, SOFR-IORB, SRF Usage, RDE & MOVE alerts
      - Custom User Alert Rules hits from SQLite
    """
    dash = get_dashboard_data(db, force_mock=False)
    cds_dash = cds_service.get_dashboard(db, lookback_days=90)
    liq_dash = liquidity_service.get_dashboard(db, lookback_days=365)
    cross = get_cross_asset_divergence(db, lookback_days=120)
    watchlist_syms = get_all_watchlisted_symbols(db)
    custom_rule_hits = evaluate_alert_rules(
        db,
        dash=dash,
        cds_dash=cds_dash,
        liq_dash=liq_dash,
        persist_history=persist_alert_hits,
    )

    valid_items = [r for r in dash.items if r.status == "valid"]

    extreme_skew = [
        {
            "symbol": r.symbol,
            "skew_score": r.skew_score,
            "raw_skew_vol": r.raw_put_skew_vol_points,
            "iv_rank": r.iv_rank,
            "term_slope": r.term_slope_30_90,
        }
        for r in valid_items
        if (
            (r.skew_score is not None and (r.skew_score >= settings.ALERT_SKEW_HIGH or r.skew_score <= settings.ALERT_SKEW_LOW))
            or (r.iv_rank is not None and r.iv_rank >= settings.ALERT_IV_HIGH)
            or (r.term_slope_30_90 is not None and r.term_slope_30_90 >= 5.0)
        )
    ]
    extreme_skew.sort(key=lambda x: -(x["skew_score"] or 0.0))

    regime_shifts = [
        {
            "symbol": r.symbol,
            "from_regime": r.prev_regime_key,
            "to_regime": r.regime_key,
            "skew_score": r.skew_score,
            "iv_rank": r.iv_rank,
            "skew_chg_1d": r.skew_score_chg_1d,
            "iv_chg_1d": r.iv_rank_chg_1d,
        }
        for r in valid_items
        if r.regime_shifted
    ]
    regime_shifts.sort(key=lambda x: -(abs(x["skew_chg_1d"] or 0.0) + abs(x["iv_chg_1d"] or 0.0)))

    top_movers = sorted(
        [
            {
                "symbol": r.symbol,
                "skew_score": r.skew_score,
                "skew_chg_1d": r.skew_score_chg_1d,
                "iv_rank": r.iv_rank,
                "iv_chg_1d": r.iv_rank_chg_1d,
                "vrp_vol": r.vrp_vol_points,
            }
            for r in valid_items
            if r.skew_score_chg_1d is not None
        ],
        key=lambda x: -abs(x["skew_chg_1d"] or 0.0),
    )[:8]

    cds_alerts = [
        {
            "symbol": e.symbol,
            "par_spread_bps": e.par_spread_bps,
            "change_5d_bps": e.change_5d_bps,
            "change_30d_bps": e.change_30d_bps,
            "is_curve_inverted": e.is_curve_inverted,
            "slope_1s5s_bps": e.slope_1s5s_bps,
        }
        for e in cds_dash.entities
        if e.category != "benchmark"
        and not e.is_stale and e.status != "unavailable"
        and (
            (e.change_5d_bps is not None and e.change_5d_bps >= settings.ALERT_CDS_WIDENING_BPS)
            or (e.change_30d_bps is not None and e.change_30d_bps >= 25.0)
            or e.is_curve_inverted
        )
    ]

    divergences = [
        {
            "option_symbol": p["option_symbol"],
            "cds_symbol": p["cds_symbol"],
            "cds_5y_bps": p["cds_5y_bps"],
            "iv_rank": p["iv_rank"],
            "divergence_z": p["divergence_z"],
            "signal": p["divergence_signal"],
        }
        for p in cross.get("pairs", [])
        if p.get("divergence_signal") in ("credit_leading_stress", "options_leading_stress")
    ]

    # Pillar 3: Macro Liquidity Summary & Threshold Alerts
    liq_by_id = {c.id: c for c in liq_dash.indicators}
    sofr_iorb_c = liq_by_id.get("sofr_iorb")
    srf_c = liq_by_id.get("srf_usage")
    rde_c = liq_by_id.get("rde")
    move_c = liq_by_id.get("move_index")
    net_liq_c = liq_by_id.get("fed_net_liquidity")
    comp_stress = liq_dash.diagnosis.composite_stress_score

    liquidity_alerts: List[Dict[str, Any]] = []
    if comp_stress is not None and comp_stress >= settings.ALERT_LIQUIDITY_STRESS:
        liquidity_alerts.append(
            {
                "id": "composite_stress",
                "label": "Composite Liquidity Stress",
                "label_zh": "综合流动性压力",
                "value_display": f"{comp_stress:.1f}/100",
                "status": liq_dash.diagnosis.regime,
            }
        )
    if sofr_iorb_c and sofr_iorb_c.latest_value is not None and sofr_iorb_c.latest_value >= settings.ALERT_SOFR_IORB_BPS:
        liquidity_alerts.append(
            {
                "id": "sofr_iorb",
                "label": "SOFR-IORB",
                "label_zh": "SOFR-IORB 利差",
                "value_display": sofr_iorb_c.display_value,
                "status": sofr_iorb_c.status,
            }
        )
    if srf_c and srf_c.latest_value is not None and srf_c.latest_value >= settings.ALERT_SRF_BILLIONS:
        liquidity_alerts.append(
            {
                "id": "srf_usage",
                "label": "SRF Usage",
                "label_zh": "SRF 启用规模",
                "value_display": srf_c.display_value,
                "status": srf_c.status,
            }
        )
    for c in liq_dash.indicators:
        if c.status == "stress" and not any(a["id"] == c.id for a in liquidity_alerts):
            liquidity_alerts.append(
                {
                    "id": c.id,
                    "label": c.short_label_en or c.short_label,
                    "label_zh": c.short_label,
                    "value_display": c.display_value,
                    "status": c.status,
                }
            )

    liquidity_snapshot = {
        "as_of_date": liq_dash.as_of_date,
        "composite_stress_score": comp_stress,
        "regime": liq_dash.diagnosis.regime,
        "regime_label_en": liq_dash.diagnosis.regime_label_en,
        "regime_label_zh": liq_dash.diagnosis.regime_label_zh,
        "sofr_iorb": sofr_iorb_c.display_value if sofr_iorb_c else "N/A",
        "srf_usage": srf_c.display_value if srf_c else "N/A",
        "rde": rde_c.display_value if rde_c else "N/A",
        "move_index": move_c.display_value if move_c else "N/A",
        "fed_net_liquidity": net_liq_c.display_value if net_liq_c else "N/A",
    }

    watchlist_alerts = [
        x for x in extreme_skew if x["symbol"] in watchlist_syms
    ] + [
        {"symbol": x["symbol"], "shift": f"{x['from_regime']}->{x['to_regime']}"}
        for x in regime_shifts
        if x["symbol"] in watchlist_syms
    ]

    # Render concise human-readable markdown/plain brief
    lines: List[str] = [
        f"US Cross-Asset Quant Terminal — Daily EOD Brief ({dash.valuation_date or 'N/A'})",
        f"Source: THETADATA FREE EOD (1-DAY DELAYED, Local BSM IV) & DTCC SEC/CFTC Tape",
        f"Options Summary: High Skew {dash.summary.high} | Balanced {dash.summary.balanced} | Low {dash.summary.low} | High IV {dash.summary.iv_high}",
    ]
    if extreme_skew:
        top_ext = ", ".join(
            f"{x['symbol']}(Sk {round(x['skew_score']) if x['skew_score'] is not None else 'N/A'}/IVR {round(x['iv_rank']) if x['iv_rank'] is not None else 'N/A'})"
            for x in extreme_skew[:6]
        )
        lines.append(f"Extreme Regimes ({len(extreme_skew)}): {top_ext}")
    if regime_shifts:
        top_sh = ", ".join(
            f"{x['symbol']}({x['from_regime']}->{x['to_regime']})"
            for x in regime_shifts[:6]
        )
        lines.append(f"Regime Shifts ({len(regime_shifts)}): {top_sh}")
    if cds_alerts:
        top_cds = ", ".join(
            f"{x['symbol']}({x['par_spread_bps']:.0f}bp, 5D {x['change_5d_bps']:+.0f}bp)"
            if x["change_5d_bps"] is not None
            else f"{x['symbol']}({x['par_spread_bps']:.0f}bp)"
            for x in cds_alerts[:5]
        )
        lines.append(f"CDS Widening / Curve Alerts ({len(cds_alerts)}): {top_cds}")
    if divergences:
        top_div = ", ".join(
            f"{x['option_symbol']}/{x['cds_symbol']}(Z {x['divergence_z']:+.2f}, {x['signal']})"
            if x["divergence_z"] is not None
            else f"{x['option_symbol']}({x['signal']})"
            for x in divergences[:4]
        )
        lines.append(f"Equity-Credit Divergences ({len(divergences)}): {top_div}")
    if comp_stress is not None:
        lines.append(
            f"Macro Liquidity ({liq_dash.as_of_date or 'N/A'}): Stress {comp_stress:.0f}/100 ({liq_dash.diagnosis.regime_label_en}) | "
            f"SOFR-IORB {liquidity_snapshot['sofr_iorb']} | SRF {liquidity_snapshot['srf_usage']} | Net Liq {liquidity_snapshot['fed_net_liquidity']} | MOVE {liquidity_snapshot['move_index']}"
        )
    if liquidity_alerts:
        top_liq = ", ".join(f"{a['label']}={a['value_display']}" for a in liquidity_alerts[:5])
        lines.append(f"Liquidity Stress Alerts ({len(liquidity_alerts)}): {top_liq}")
    if custom_rule_hits:
        top_hits = ", ".join(f"{h['rule_name']}[{h['target']}]" for h in custom_rule_hits[:5])
        lines.append(f"Custom Alert Rules Triggered ({len(custom_rule_hits)}): {top_hits}")

    summary_text = "\n".join(lines)

    # Also build Chinese daily brief for bilingual UI display
    lines_zh: List[str] = [
        f"美股跨资产量化终端 — 每日收盘简报 ({dash.valuation_date or 'N/A'})",
        "数据来源: THETADATA FREE EOD (1-DAY DELAYED, 本地 BSM 模型 IV) & DTCC SEC/CFTC 成交记录",
        f"期权概况: 高看跌偏度 {dash.summary.high} | 平衡 {dash.summary.balanced} | 低偏度 {dash.summary.low} | 高波动 IV {dash.summary.iv_high}",
    ]
    if extreme_skew:
        top_ext_zh = ", ".join(
            f"{x['symbol']}(偏度 {round(x['skew_score']) if x['skew_score'] is not None else 'N/A'}/IVR {round(x['iv_rank']) if x['iv_rank'] is not None else 'N/A'})"
            for x in extreme_skew[:6]
        )
        lines_zh.append(f"极端状态 ({len(extreme_skew)}): {top_ext_zh}")
    if regime_shifts:
        top_sh_zh = ", ".join(
            f"{x['symbol']}({x['from_regime']}->{x['to_regime']})"
            for x in regime_shifts[:6]
        )
        lines_zh.append(f"象限跃迁 ({len(regime_shifts)}): {top_sh_zh}")
    if cds_alerts:
        top_cds_zh = ", ".join(
            f"{x['symbol']}({x['par_spread_bps']:.0f}bp, 5日 {x['change_5d_bps']:+.0f}bp)"
            if x["change_5d_bps"] is not None
            else f"{x['symbol']}({x['par_spread_bps']:.0f}bp)"
            for x in cds_alerts[:5]
        )
        lines_zh.append(f"CDS 走阔 / 曲线倒挂预警 ({len(cds_alerts)}): {top_cds_zh}")
    if divergences:
        sig_zh_map = {
            "credit_leading_stress": "信用领先承压",
            "options_leading_stress": "期权领先承压",
        }
        top_div_zh = ", ".join(
            f"{x['option_symbol']}/{x['cds_symbol']}(Z {x['divergence_z']:+.2f}, {sig_zh_map.get(x['signal'], x['signal'])})"
            if x["divergence_z"] is not None
            else f"{x['option_symbol']}({sig_zh_map.get(x['signal'], x['signal'])})"
            for x in divergences[:4]
        )
        lines_zh.append(f"股债背离信号 ({len(divergences)}): {top_div_zh}")
    if comp_stress is not None:
        lines_zh.append(
            f"宏观流动性 ({liq_dash.as_of_date or 'N/A'}): 综合压力 {comp_stress:.0f}/100 ({liq_dash.diagnosis.regime_label_zh}) | "
            f"SOFR-IORB {liquidity_snapshot['sofr_iorb']} | SRF {liquidity_snapshot['srf_usage']} | 净流动性 {liquidity_snapshot['fed_net_liquidity']} | MOVE {liquidity_snapshot['move_index']}"
        )
    if liquidity_alerts:
        top_liq_zh = ", ".join(f"{a['label_zh']}={a['value_display']}" for a in liquidity_alerts[:5])
        lines_zh.append(f"流动性压力预警 ({len(liquidity_alerts)}): {top_liq_zh}")
    if custom_rule_hits:
        top_hits_zh = ", ".join(f"{h['rule_name']}[{h['target']}]" for h in custom_rule_hits[:5])
        lines_zh.append(f"自定义规则命中 ({len(custom_rule_hits)}): {top_hits_zh}")

    from .analytics_service import get_tri_pillar_overview
    tri = get_tri_pillar_overview(db)
    clock = tri["regime_clock"]
    lines_zh.insert(1, clock["label_zh"] + " · " + clock["summary_zh"])
    summary_text += "\n" + clock["label_en"] + " · " + clock["summary_en"]
    summary_text_zh = "\n".join(lines_zh)

    return {
        "valuation_date": dash.valuation_date,
        "cds_as_of_date": cds_dash.as_of_date,
        "liquidity_as_of_date": liq_dash.as_of_date,
        "counts": {
            "extreme_regimes": len(extreme_skew),
            "regime_shifts": len(regime_shifts),
            "cds_alerts": len(cds_alerts),
            "divergences": len(divergences),
            "liquidity_alerts": len(liquidity_alerts),
            "custom_rule_hits": len(custom_rule_hits),
            "watchlist_alerts": len(watchlist_alerts),
        },
        "extreme_regimes": extreme_skew[:15],
        "regime_shifts": regime_shifts[:15],
        "top_movers": top_movers,
        "cds_alerts": cds_alerts,
        "divergences": divergences,
        "liquidity_snapshot": liquidity_snapshot,
        "liquidity_alerts": liquidity_alerts,
        "watchlist_alerts": watchlist_alerts[:10],
        "custom_rule_hits": custom_rule_hits[:20],
        "tri_pillar": {k:v for k,v in tri.items() if k not in {"series","lead_lag"}},
        "summary_text": summary_text,
        "summary_text_zh": summary_text_zh,
    }


def _detect_webhook_format(url: str, configured_format: str) -> str:
    fmt = (configured_format or "auto").strip().lower()
    if fmt != "auto":
        return fmt
    lower_u = url.lower()
    if "discord.com/api/webhooks" in lower_u or "discordapp.com/api/webhooks" in lower_u:
        return "discord"
    if "hooks.slack.com" in lower_u:
        return "slack"
    if "open.feishu.cn" in lower_u or "open.larksuite.com" in lower_u:
        return "feishu"
    if "oapi.dingtalk.com" in lower_u:
        return "dingtalk"
    return "generic"


def send_webhook_notification(
    brief: Dict[str, Any],
    webhook_url: Optional[str] = None,
    webhook_format: Optional[str] = None,
) -> Dict[str, Any]:
    url = (webhook_url or settings.NOTIFICATION_WEBHOOK_URL or "").strip()
    if not url:
        return {"sent": False, "channel": "webhook", "detail": "No webhook URL configured."}
    if not (url.startswith("https://") or url.startswith("http://")):
        return {"sent": False, "channel": "webhook", "detail": "Invalid webhook URL scheme."}

    fmt = _detect_webhook_format(url, webhook_format or settings.NOTIFICATION_WEBHOOK_FORMAT)
    text = brief.get("summary_text", "US Cross-Asset Quant Terminal — Daily EOD Brief")

    if fmt == "discord":
        payload: Dict[str, Any] = {"content": text[:1950]}
    elif fmt == "slack":
        payload = {"text": text}
    elif fmt == "feishu":
        payload = {"msg_type": "text", "content": {"text": text}}
    elif fmt == "dingtalk":
        payload = {"msgtype": "text", "text": {"content": text}}
    else:
        payload = {"title": "US Cross-Asset Quant Terminal — Daily EOD Brief", "text": text, "brief": brief}

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": f"USQuantTerminal/{__version__}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return {
                "sent": 200 <= resp.status < 300,
                "channel": f"webhook:{fmt}",
                "status_code": resp.status,
                "detail": f"Webhook delivered ({resp.status}).",
            }
    except urllib.error.HTTPError as e:
        return {
            "sent": False,
            "channel": f"webhook:{fmt}",
            "status_code": e.code,
            "detail": f"Webhook HTTP error {e.code}",
        }
    except (OSError, ValueError, HTTPException) as e:
        logger.debug("send_webhook_notification_failed: %s", type(e).__name__)
        return {"sent": False, "channel": f"webhook:{fmt}", "detail": f"Webhook delivery error: {type(e).__name__}"}


def send_windows_toast(title: str, message: str) -> Dict[str, Any]:
    """
    Best-effort Windows desktop toast notification without requiring third-party Python packages.
    """
    if os.name != "nt":
        return {"sent": False, "channel": "desktop_toast", "detail": "Desktop toast only supported on Windows."}

    safe_title = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "")[:120]
    safe_msg = message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "").replace("\n", " | ")[:220]
    ps_script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; "
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null; "
        f"$xml = New-Object Windows.Data.Xml.Dom.XmlDocument; "
        f"$xml.LoadXml('<toast><visual><binding template=\"ToastGeneric\"><text>{safe_title}</text><text>{safe_msg}</text></binding></visual></toast>'); "
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml); "
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Antigravity.USQuantTerminal.1').Show($toast)"
    )
    try:
        CREATE_NO_WINDOW = 0x08000000
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=CREATE_NO_WINDOW,
        )
        if proc.returncode == 0:
            return {"sent": True, "channel": "desktop_toast", "detail": "Windows toast dispatched."}
        return {"sent": False, "channel": "desktop_toast", "detail": "toast_command_failed"}
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        logger.debug("send_windows_toast_failed: %s", type(e).__name__)
        return {"sent": False, "channel": "desktop_toast", "detail": type(e).__name__}


def send_desktop_notification(title: str, message: str, *, interactive=False) -> Dict[str, Any]:
    import sys
    if sys.platform == "darwin":
        from .desktop_notifications import mac_notification
        return mac_notification(title, message, interactive=interactive)
    if os.name == "nt":
        return send_windows_toast(title, message)
    return {"sent": False, "channel": "desktop", "detail": "当前平台不支持桌面通知 / Desktop notifications unavailable."}


def dispatch_post_sync_notifications(db: Session, force: bool = False) -> Dict[str, Any]:
    """
    Dispatches Daily EOD Brief to configured notification channels (Webhook and/or native desktop)
    and logs triggered custom alert rules into SQLite AlertHistoryDB.
    """
    brief = build_daily_eod_brief(db, persist_alert_hits=True)
    results: List[Dict[str, Any]] = []

    if settings.NOTIFICATION_WEBHOOK_URL and (force or settings.NOTIFICATION_ON_AUTO_SYNC):
        results.append(send_webhook_notification(brief))
    if settings.NOTIFICATION_DESKTOP_ENABLED and (force or settings.NOTIFICATION_ON_AUTO_SYNC):
        c = brief["counts"]
        short_msg = (
            f"Date {brief['valuation_date'] or 'N/A'}: "
            f"{c['extreme_regimes']} Extreme, {c['regime_shifts']} Shifts, "
            f"{c['cds_alerts']} CDS, {c['liquidity_alerts']} Liq, {c['custom_rule_hits']} Rules"
        )
        results.append(send_desktop_notification("US Cross-Asset Quant Terminal — EOD Brief", short_msg))

    return {"brief": brief, "deliveries": results}


def _pillar_line(brief, zh):
    tri = brief["tri_pillar"]
    clock = tri["regime_clock"]
    label = clock["label_zh" if zh else "label_en"]
    subtitle = clock["summary_zh" if zh else "summary_en"]
    return f"{label} · {subtitle} · {tri['overall_coverage']:.0%} · {tri['confidence']}"


def build_quant_tearsheet_markdown(db: Session, lang: str = "zh") -> str:
    """Builds an auditable institutional Daily Cross-Asset Quant Tearsheet in Markdown."""
    brief = build_daily_eod_brief(db, persist_alert_hits=False)
    is_zh = lang.lower().startswith("zh")
    liq = brief.get("liquidity_snapshot") or {}
    c = brief["counts"]

    if is_zh:
        md = [
            f"# 美股跨资产量化每日研报 (Daily Quant Tearsheet)",
            f"- **估值日期**：期权 `{brief.get('valuation_date') or 'N/A'}` · CDS `{brief.get('cds_as_of_date') or 'N/A'}` · 宏观流动性 `{brief.get('liquidity_as_of_date') or 'N/A'}`",
            f"- **数据声明**：THETADATA FREE EOD (1-DAY DELAYED, 本地 BSM 模型推导 IV/Greeks) · DTCC SEC/CFTC 5Y CDS · FRED / NY Fed / OFR 官方公开数据。缺失指标严格标注 `N/A`。",
            "",
            "## 1. 三支柱核心摘要",
            f"- **宏观流动性压力**：`{liq.get('composite_stress_score') if liq.get('composite_stress_score') is not None else 'N/A'}/100`（{liq.get('regime_label_zh') or 'N/A'}）| SOFR-IORB `{liq.get('sofr_iorb', 'N/A')}` | SRF `{liq.get('srf_usage', 'N/A')}` | 净流动性 `{liq.get('fed_net_liquidity', 'N/A')}` | MOVE `{liq.get('move_index', 'N/A')}`",
            f"- **期权异动统计**：极端状态 `{c['extreme_regimes']}` 只 · 象限跃迁 `{c['regime_shifts']}` 只 · 自选异动 `{c['watchlist_alerts']}` 只",
            f"- **信用与背离预警**：CDS 预警 `{c['cds_alerts']}` 笔 · 股债背离 `{c['divergences']}` 对 · 自定义规则命中 `{c['custom_rule_hits']}` 条",
            "",
        ]
    else:
        md = [
            f"# US Cross-Asset Quant Terminal — Daily EOD Tearsheet",
            f"- **As-Of Dates**: Options `{brief.get('valuation_date') or 'N/A'}` · CDS `{brief.get('cds_as_of_date') or 'N/A'}` · Liquidity `{brief.get('liquidity_as_of_date') or 'N/A'}`",
            f"- **Provenance**: THETADATA FREE EOD (1-DAY DELAYED, Locally Model-Derived BSM IV/Greeks) · DTCC SEC/CFTC 5Y CDS · FRED / NY Fed / OFR Official Feeds. Missing data strictly shown as `N/A`.",
            "",
            "## 1. Three-Pillar Executive Summary",
            f"- **Macro Liquidity Stress**: `{liq.get('composite_stress_score') if liq.get('composite_stress_score') is not None else 'N/A'}/100` ({liq.get('regime_label_en') or 'N/A'}) | SOFR-IORB `{liq.get('sofr_iorb', 'N/A')}` | SRF `{liq.get('srf_usage', 'N/A')}` | Net Liq `{liq.get('fed_net_liquidity', 'N/A')}` | MOVE `{liq.get('move_index', 'N/A')}`",
            f"- **Options Signals**: Extreme Regimes `{c['extreme_regimes']}` · 1D Regime Shifts `{c['regime_shifts']}` · Watchlist Alerts `{c['watchlist_alerts']}`",
            f"- **Credit & Cross-Asset**: CDS Alerts `{c['cds_alerts']}` · Equity-Credit Divergences `{c['divergences']}` · Custom Rules Hit `{c['custom_rule_hits']}`",
            "",
        ]

    md.append("## 2. " + ("极端偏度与波动率标的" if is_zh else "Extreme Skew & Volatility Regimes"))
    if brief["extreme_regimes"]:
        md.append("| Symbol | Skew Rank | Raw Skew (vol) | IV Rank | Term Slope (30-90D) |")
        md.append("| :--- | ---: | ---: | ---: | ---: |")
        for x in brief["extreme_regimes"][:12]:
            sk = f"{x['skew_score']:.1f}" if x.get("skew_score") is not None else "N/A"
            rsk = f"{x['raw_skew_vol']:+.2f}v" if x.get("raw_skew_vol") is not None else "N/A"
            ivr = f"{x['iv_rank']:.1f}" if x.get("iv_rank") is not None else "N/A"
            ts = f"{x['term_slope']:+.2f}v" if x.get("term_slope") is not None else "N/A"
            md.append(f"| **{x['symbol']}** | {sk} | {rsk} | {ivr} | {ts} |")
    else:
        md.append("_None / 暂无_")
    md.append("")

    md.append("## 3. " + ("3×3 象限跃迁 (1D Regime Shifts)" if is_zh else "3×3 Regime Shifts (1D)"))
    if brief["regime_shifts"]:
        md.append("| Symbol | Transition | Skew Rank (1D Δ) | IV Rank (1D Δ) |")
        md.append("| :--- | :--- | ---: | ---: |")
        for x in brief["regime_shifts"][:12]:
            md.append(
                f"| **{x['symbol']}** | `{x['from_regime']} -> {x['to_regime']}` | "
                f"{x['skew_score']} ({x['skew_chg_1d']:+.1f}) | {x['iv_rank']} ({x['iv_chg_1d']:+.1f}) |"
            )
    else:
        md.append("_None / 暂无_")
    md.append("")

    md.append("## 4. " + ("5Y CDS 走阔与股债背离" if is_zh else "5Y CDS Widening & Equity-Credit Divergence"))
    if brief["cds_alerts"]:
        for x in brief["cds_alerts"]:
            c5 = f"{x['change_5d_bps']:+.1f}bp" if x.get("change_5d_bps") is not None else "N/A"
            inv = " · **CURVE INVERTED**" if x.get("is_curve_inverted") else ""
            md.append(f"- **{x['symbol']}**: {x['par_spread_bps']:.1f} bps (5D {c5}){inv}")
    if brief["divergences"]:
        for d in brief["divergences"]:
            dz = f"{d['divergence_z']:+.2f}σ" if d.get("divergence_z") is not None else "N/A"
            md.append(f"- **{d['option_symbol']} / {d['cds_symbol']}**: Z={dz} ({d['signal']})")
    if not brief["cds_alerts"] and not brief["divergences"]:
        md.append("_None / 暂无_")
    md.append("")

    md.append("## 5. " + ("流动性预警与自定义规则命中" if is_zh else "Liquidity Alerts & Custom Rules"))
    for a in brief["liquidity_alerts"]:
        md.append(f"- [LIQUIDITY] **{a['label_zh'] if is_zh else a['label']}**: `{a['value_display']}` ({a['status']})")
    for h in brief["custom_rule_hits"]:
        md.append(f"- [RULE:{h['severity'].upper()}] **{h['rule_name']}** ({h['target']}): {h['metric_summary']}")
    if not brief["liquidity_alerts"] and not brief["custom_rule_hits"]:
        md.append("_None / 暂无_")

    md.insert(2, _pillar_line(brief, is_zh))
    return "\n".join(md)


def build_quant_tearsheet_html(db: Session, lang: str = "zh") -> str:
    """Renders a clean print-to-PDF ready HTML tearsheet from the real Daily EOD Brief."""
    import html as html_lib

    md_text = build_quant_tearsheet_markdown(db, lang=lang)
    brief = build_daily_eod_brief(db, persist_alert_hits=False)
    is_zh = lang.lower().startswith("zh")
    liq = brief.get("liquidity_snapshot") or {}

    def _rows_html(items: List[Dict[str, Any]], cols: List[tuple[str, str]]) -> str:
        if not items:
            return f"<tr><td colspan='{len(cols)}' style='color:#64748b;text-align:center'>{'暂无记录' if is_zh else 'No active alerts'}</td></tr>"
        out = []
        for it in items:
            tds = "".join(f"<td>{html_lib.escape(str(it.get(k, 'N/A')))}</td>" for k, _ in cols)
            out.append(f"<tr>{tds}</tr>")
        return "\n".join(out)

    ext_rows = _rows_html(
        [
            {
                "symbol": x["symbol"],
                "skew": f"{x['skew_score']:.1f}" if x.get("skew_score") is not None else "N/A",
                "raw": f"{x['raw_skew_vol']:+.2f}v" if x.get("raw_skew_vol") is not None else "N/A",
                "ivr": f"{x['iv_rank']:.1f}" if x.get("iv_rank") is not None else "N/A",
                "ts": f"{x['term_slope']:+.2f}v" if x.get("term_slope") is not None else "N/A",
            }
            for x in brief["extreme_regimes"][:12]
        ],
        [("symbol", "Ticker"), ("skew", "Skew"), ("raw", "Raw"), ("ivr", "IVR"), ("ts", "30-90D")],
    )
    shift_rows = _rows_html(
        [
            {
                "symbol": x["symbol"],
                "trans": f"{x['from_regime']} -> {x['to_regime']}",
                "sk": f"{x['skew_score']} ({x['skew_chg_1d']:+.1f})",
                "iv": f"{x['iv_rank']} ({x['iv_chg_1d']:+.1f})",
            }
            for x in brief["regime_shifts"][:12]
        ],
        [("symbol", "Ticker"), ("trans", "Shift"), ("sk", "Skew"), ("iv", "IVR")],
    )

    title = "美股跨资产量化每日研报" if is_zh else "US Cross-Asset Quant Daily Tearsheet"
    return f"""<!DOCTYPE html>
<html lang="{'zh-CN' if is_zh else 'en'}">
<head>
<meta charset="utf-8" />
<title>{html_lib.escape(title)} · {html_lib.escape(str(brief.get('valuation_date') or 'N/A'))}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, monospace; background: #0b1120; color: #e2e8f0; margin: 0; padding: 28px; }}
  .wrap {{ max-width: 960px; margin: 0 auto; }}
  .header {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid #1e293b; padding-bottom: 14px; margin-bottom: 18px; }}
  .badge {{ font-size: 11px; padding: 3px 8px; border-radius: 4px; background: #0f172a; border: 1px solid #334155; color: #38bdf8; display: inline-block; margin-right: 6px; }}
  .grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 20px; }}
  .card {{ background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 12px; }}
  .card .k {{ font-size: 11px; color: #94a3b8; text-transform: uppercase; }}
  .card .v {{ font-size: 20px; font-weight: 700; margin-top: 4px; color: #f8fafc; }}
  h2 {{ font-size: 14px; text-transform: uppercase; letter-spacing: 0.08em; color: #38bdf8; margin-top: 22px; border-left: 3px solid #38bdf8; padding-left: 8px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 8px; }}
  th, td {{ padding: 7px 10px; border-bottom: 1px solid #1e293b; text-align: left; }}
  th {{ color: #94a3b8; background: #0f172a; }}
  pre {{ background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 12px; font-size: 11px; white-space: pre-wrap; color: #cbd5e1; }}
  .print-btn {{ background: #0284c7; color: #fff; border: none; padding: 8px 14px; border-radius: 6px; cursor: pointer; font-weight: 600; }}
  @media print {{
    body {{ background: #fff; color: #0f172a; padding: 12px; }}
    .card, th, pre {{ background: #f8fafc; color: #0f172a; border-color: #cbd5e1; }}
    .card .v {{ color: #0f172a; }}
    .print-btn {{ display: none; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <div>
      <p>{html_lib.escape(_pillar_line(brief, is_zh))}</p>
      <h1 style="margin:0 0 6px 0;font-size:20px;">{html_lib.escape(title)}</h1>
      <div>
        <span class="badge">THETADATA FREE EOD · 1-DAY DELAYED · LOCAL BSM</span>
        <span class="badge">DTCC 5Y CDS</span>
        <span class="badge">FRED / NY FED / OFR LIQUIDITY</span>
      </div>
    </div>
    <button class="print-btn" onclick="window.print()">{'打印 / 导出 PDF' if is_zh else 'Print / Save PDF'}</button>
  </div>
  <div class="grid">
    <div class="card"><div class="k">{'估值日期' if is_zh else 'Options Date'}</div><div class="v">{html_lib.escape(str(brief.get('valuation_date') or 'N/A'))}</div></div>
    <div class="card"><div class="k">{'流动性综合压力' if is_zh else 'Liquidity Stress'}</div><div class="v">{html_lib.escape(str(liq.get('composite_stress_score') if liq.get('composite_stress_score') is not None else 'N/A'))}/100</div></div>
    <div class="card"><div class="k">{'极端 / 象限跃迁' if is_zh else 'Extreme / Shifts'}</div><div class="v">{brief['counts']['extreme_regimes']} / {brief['counts']['regime_shifts']}</div></div>
    <div class="card"><div class="k">{'CDS / 股债背离' if is_zh else 'CDS / Div Alerts'}</div><div class="v">{brief['counts']['cds_alerts']} / {brief['counts']['divergences']}</div></div>
  </div>
  <h2>{'极端偏度与高波标的' if is_zh else 'Extreme Skew & Volatility Regimes'}</h2>
  <table><thead><tr><th>Symbol</th><th>Skew Rank</th><th>Raw Skew</th><th>IV Rank</th><th>30D-90D Slope</th></tr></thead><tbody>{ext_rows}</tbody></table>
  <h2>{'3×3 象限跃迁 (1D)' if is_zh else '3x3 Regime Shifts (1D)'}</h2>
  <table><thead><tr><th>Symbol</th><th>Transition</th><th>Skew Rank (1D)</th><th>IV Rank (1D)</th></tr></thead><tbody>{shift_rows}</tbody></table>
  <h2>{'完整结构化收盘简报' if is_zh else 'Full Structured EOD Brief'}</h2>
  <pre>{html_lib.escape(md_text)}</pre>
</div>
</body>
</html>"""


def generate_grounded_ai_brief(db: Session, lang: str = "zh") -> Dict[str, Any]:
    """
    Generates a grounded cross-asset research synthesis strictly from real persisted EOD metrics.
    When LLM_API_KEY (or local Ollama base URL) is configured in .env, calls the OpenAI-compatible
    chat completions endpoint with strict zero-fabrication grounding instructions.
    Otherwise returns a deterministic rule-based synthesis without requiring external LLM keys.
    """
    brief = build_daily_eod_brief(db, persist_alert_hits=False)
    is_zh = lang.lower().startswith("zh")
    liq = brief.get("liquidity_snapshot") or {}

    # Deterministic grounded synthesis always works 100% offline
    bullet_lines = [_pillar_line(brief, is_zh)]
    cs = liq.get("composite_stress_score")
    if cs is not None:
        if is_zh:
            bullet_lines.append(
                f"• 宏观流动性：{liq.get('regime_label_zh')}（综合压力 {cs:.0f}/100），SOFR-IORB {liq.get('sofr_iorb')}，SRF {liq.get('srf_usage')}，净流动性 {liq.get('fed_net_liquidity')}，债市波动 MOVE {liq.get('move_index')}。"
            )
        else:
            bullet_lines.append(
                f"• Macro Liquidity: {liq.get('regime_label_en')} (Composite Stress {cs:.0f}/100), SOFR-IORB {liq.get('sofr_iorb')}, SRF {liq.get('srf_usage')}, Fed Net Liquidity {liq.get('fed_net_liquidity')}, MOVE {liq.get('move_index')}."
            )
    if brief["extreme_regimes"]:
        syms = ", ".join(x["symbol"] for x in brief["extreme_regimes"][:6])
        bullet_lines.append(
            f"• 期权偏度/波动率极端信号（{len(brief['extreme_regimes'])}只）：重点关注 {syms}。"
            if is_zh
            else f"• Extreme Options Skew/IV ({len(brief['extreme_regimes'])} tickers): Watch {syms}."
        )
    if brief["regime_shifts"]:
        sh = ", ".join(f"{x['symbol']}({x['from_regime']}→{x['to_regime']})" for x in brief["regime_shifts"][:5])
        bullet_lines.append(
            f"• 3×3 象限日内跃迁：{sh}。" if is_zh else f"• 1D 3×3 Regime Transitions: {sh}."
        )
    if brief["cds_alerts"] or brief["divergences"]:
        cds_txt = ", ".join(x["symbol"] for x in brief["cds_alerts"][:4]) or "None"
        div_txt = ", ".join(f"{x['option_symbol']}/{x['cds_symbol']}(Z={x['divergence_z']})" for x in brief["divergences"][:4]) or "None"
        bullet_lines.append(
            f"• 信用与股债背离：CDS 异动 [{cds_txt}]；股债背离 [{div_txt}]。"
            if is_zh
            else f"• Credit & Equity-CDS Divergence: CDS alerts [{cds_txt}]; Divergences [{div_txt}]."
        )
    deterministic_text = "\n".join(bullet_lines) or (
        brief["summary_text_zh"] if is_zh else brief["summary_text"]
    )

    api_key = (settings.LLM_API_KEY or "").strip()
    base_url = (settings.LLM_BASE_URL or "https://api.openai.com/v1").rstrip("/")
    is_local_ollama = "localhost" in base_url or "127.0.0.1" in base_url
    if not api_key and not is_local_ollama:
        return {
            "mode": "deterministic_grounded",
            "model": "rule-based-synthesis",
            "llm_configured": False,
            "content": deterministic_text,
            "note": (
                "未配置 LLM_API_KEY，当前展示基于真实落库指标生成的确定性量化研判。如需启用 AI 深度总结，可在 .env 中配置 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL。"
                if is_zh
                else "LLM_API_KEY not set — showing deterministic rule-based synthesis grounded strictly in persisted EOD observations. Configure LLM_API_KEY / LLM_BASE_URL / LLM_MODEL in .env to enable LLM commentary."
            ),
            "valuation_date": brief.get("valuation_date"),
        }

    # Optional OpenAI-compatible grounded call (strictly fed real JSON snapshot)
    system_prompt = (
        "You are an institutional cross-asset quant analyst. Summarize ONLY the provided real EOD market metrics "
        "(Options ThetaData Free EOD 1-day delayed local BSM IV/Skew, DTCC 5Y CDS, and FRED/NY Fed/OFR Macro Liquidity). "
        "Follow tri_pillar.regime_clock. Missing, stale and insufficient inputs imply unknown risk. Only risk_on_abundant permits risk-on language. "
        "NEVER invent numbers, tickers, or claims not present in the JSON. Keep output concise, structured in 4 bullet points."
        + (" Respond in Simplified Chinese." if is_zh else " Respond in English.")
    )
    payload = {
        "model": settings.LLM_MODEL,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(brief, ensure_ascii=False)},
        ],
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"].strip()
            return {
                "mode": "llm_grounded",
                "model": settings.LLM_MODEL,
                "llm_configured": True,
                "content": content,
                "note": None,
                "valuation_date": brief.get("valuation_date"),
            }
    except (OSError, HTTPException, ValueError, TypeError, KeyError, IndexError, AttributeError) as e:
        logger.warning("Optional LLM brief call failed, falling back to deterministic brief: %s", type(e).__name__)
        return {
            "warnings": ["llm_brief_unavailable"],
            "mode": "deterministic_fallback",
            "model": "rule-based-synthesis",
            "llm_configured": True,
            "content": deterministic_text,
            "note": f"LLM endpoint unavailable ({type(e).__name__}); returned deterministic grounded synthesis.",
            "valuation_date": brief.get("valuation_date"),
        }
