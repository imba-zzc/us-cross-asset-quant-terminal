"""English localization layer for the provider-independent Market Liquidity Monitor.

Keeps all quantitative formulas and Chinese texts in `liquidity_metrics.py` intact while
providing matching institutional-grade English labels, interpretations, threshold guides,
audit component labels, and executive narratives.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..models.liquidity import (
    LiquidityAuditComponent,
    LiquidityIndicatorCard,
    LiquidityPillarSummary,
    LiquidityRawPoint,
    LiquidityThresholdBand,
)

STATUS_LABELS_EN: Dict[str, str] = {
    "loose": "Abundant / Loose",
    "normal": "Neutral / Normal",
    "caution": "Marginally Tight",
    "stress": "Stress Alert",
    "contextual": "Contextual",
    "unavailable": "Unavailable",
}

INDICATOR_EN_META: Dict[str, Dict[str, Any]] = {
    "sofr_iorb": {
        "short_label_en": "SOFR-IORB",
        "what_it_measures_en": (
            "Measures the spread of Treasury-collateralized overnight repo financing (SOFR) over the Federal Reserve's "
            "Interest on Reserve Balances (IORB) — the most sensitive daily barometer of collateral supply and money-market plumbing congestion."
        ),
        "how_to_read_en": (
            "Under abundant reserves, SOFR typically trades below IORB (negative spread). Rising above 0 bps signals "
            "elevated repo funding demand, heavy Treasury collateral supply around tax/month-end dates, or tightening reserves; "
            "sustained readings above +8 bps warn of acute repo friction."
        ),
        "bands": [
            ("Abundant / Loose", "Ample cash; secured repo rates trade well below IORB"),
            ("Neutral / Normal", "Balanced overnight repo supply and demand"),
            ("Marginally Tight", "Emerging repo friction or month-end / tax-date collateral squeeze"),
            ("Stress Alert", "Acute short-term funding tightness; SRF backstop risk elevated"),
        ],
    },
    "effr_iorb": {
        "short_label_en": "EFFR-IORB",
        "what_it_measures_en": (
            "Measures the spread between the unsecured Effective Federal Funds Rate (EFFR) and IORB, capturing bank "
            "borrowing appetite for reserves and Federal Home Loan Bank (FHLB) arbitrage dynamics."
        ),
        "how_to_read_en": (
            "When reserves are abundant, FHLBs lend cash below IORB, anchoring EFFR−IORB near -7 to -10 bps. "
            "Drifting toward or above 0 bps means banks are bidding up for reserves — a classic sign of transitioning from abundant to scarce reserves."
        ),
        "bands": [
            ("Abundant / Loose", "Highly abundant reserves with a stable arbitrage corridor"),
            ("Neutral / Normal", "Balanced interbank reserve supply and demand"),
            ("Marginally Tight", "EFFR approaching IORB as banks compete for marginal reserves"),
            ("Stress Alert", "EFFR breaching IORB — strong reserve scarcity warning"),
        ],
    },
    "rde": {
        "short_label_en": "RDE",
        "what_it_measures_en": (
            "Published by the NY Fed, Reserve Demand Elasticity estimates the slope of the bank reserve demand curve: "
            "how many basis points EFFR−IORB rises for each 1% drop in reserves relative to total bank assets."
        ),
        "how_to_read_en": (
            "Values near 0 indicate the flat (abundant) region of the reserve demand curve. More negative readings — "
            "especially when the 68% or 95% credible band sits entirely below 0 — signal a steeper slope approaching scarcity, "
            "historically prompting the Fed to slow or halt QT."
        ),
        "caveat_en": (
            "Updated monthly (typically the third Thursday) by the Federal Reserve Bank of New York with 68% and 95% credible intervals."
        ),
        "bands": [
            ("Abundant Reserves", "Flat segment of the demand curve; rates insensitive to reserve drains"),
            ("Ample Transition", "Mild slope emerging along the reserve demand curve"),
            ("Marginally Tight", "Significantly negative elasticity; heightened sensitivity to QT / TGA drains"),
            ("Scarcity Alert", "Steep segment where modest reserve outflows can trigger rate spikes"),
        ],
    },
    "srf_usage": {
        "short_label_en": "SRF Usage",
        "what_it_measures_en": (
            "Overnight cash borrowed by primary dealers and eligible banks via the Fed's Standing Repo Facility (SRF) "
            "against Treasury/agency collateral — acting as the policy ceiling safety valve for repo rates."
        ),
        "how_to_read_en": (
            "In calm conditions, SRF usage is $0.00B because private repo clears below the SRF minimum bid rate. "
            "Usage of $1B–$10B on settlement or quarter-end dates flags repo pressures near the ceiling; persistent usage above $10B signals material funding gaps."
        ),
        "bands": [
            ("Inactive / Loose", "Private repo clears below the policy ceiling; no Fed backstop needed"),
            ("Minimal / Test", "Occasional small take-up or localized settlement-date friction"),
            ("Elevated Take-Up", "Periodic repo tightness prompting dealers to tap the ceiling facility"),
            ("Heavy Backstop Use", "Material cash shortage requiring active Fed safety-valve liquidity"),
        ],
    },
    "bank_reserves": {
        "short_label_en": "Bank Reserves",
        "what_it_measures_en": (
            "Total reserve balances held by depository institutions at the Federal Reserve (H.4.1 weekly average) — "
            "the banking system's primary high-powered liquidity buffer."
        ),
        "how_to_read_en": (
            "Above $3.30T (~11%+ of nominal GDP), money markets typically run smoothly. Dropping into $2.75T–$3.00T "
            "approaches the market-estimated Lowest Comfortable Level of Reserves (LCLoR), amplifying quarter-end SOFR spikes and SRF take-up."
        ),
        "bands": [
            ("Abundant Buffer", "Comfortably above estimated LCLoR thresholds"),
            ("Moderate / Ample", "Generally sufficient, though sensitive to TGA rebuilds"),
            ("Near LCLoR", "Approaching bank comfort floor; rising money-market elasticity"),
            ("Low Reserve Alert", "Below traditional comfort zone; elevated funding shock risk"),
        ],
    },
    "sofr_effr": {
        "short_label_en": "SOFR-EFFR",
        "what_it_measures_en": (
            "Measures the premium of secured overnight repo (SOFR) over unsecured fed funds (EFFR), isolating "
            "Treasury collateral congestion from pure bank reserve scarcity."
        ),
        "how_to_read_en": (
            "Secured borrowing normally clears at or below unsecured borrowing (SOFR ≤ EFFR). Persistent spreads above +4 bps "
            "indicate congested primary dealer balance sheets digesting heavy Treasury issuance."
        ),
        "bands": [
            ("Clear Collateral", "Secured repo clears below unsecured fed funds; smooth intermediation"),
            ("Mild Premium", "Normal Treasury issuance absorption"),
            ("Collateral Congestion", "Dealer balance-sheet constraints pushing repo rates higher"),
            ("Severe Congestion", "Acute repo imbalance and collateral financing pressure"),
        ],
    },
    "fed_net_liquidity": {
        "short_label_en": "Fed Net Liquidity",
        "what_it_measures_en": (
            "A widely tracked macro base-liquidity gauge equal to Fed Total Assets (WALCL) minus the Treasury General Account "
            "(TGA) and Overnight Reverse Repo facility (ON RRP), reflecting dollar liquidity left circulating in markets."
        ),
        "how_to_read_en": (
            "Both level and 1M/3M momentum matter. QT or TGA rebuilds drain net liquidity and can pressure high-beta multiples, "
            "while TGA drawdowns inject cash. Once ON RRP nears zero, TGA swings transmit almost 1:1 into bank reserves."
        ),
        "bands": [
            ("Ample Liquidity", "Broad dollar base liquidity remains plentiful"),
            ("Neutral Level", "Within normal range; focus on 1M/3M directional slope"),
            ("Marginal Drain", "Tighter base liquidity; risk assets more rate-sensitive"),
            ("Notable Contraction", "Meaningful withdrawal of dollar base liquidity"),
        ],
    },
    "fed_total_assets": {
        "short_label_en": "Fed Total Assets",
        "what_it_measures_en": (
            "Total size of the Federal Reserve's balance sheet (Treasuries, MBS, and emergency facilities), setting the "
            "outer ceiling for base-money liquidity supply."
        ),
        "how_to_read_en": (
            "Steady decline reflects ongoing Quantitative Tightening (QT); flattening or expansion indicates QT taper/end, "
            "reserve-management purchases, or emergency liquidity injections. Always evaluate alongside TGA and ON RRP."
        ),
        "bands": [
            ("Trend Reference", "Track QT slope moderation or renewed balance-sheet expansion"),
        ],
    },
    "tga_balance": {
        "short_label_en": "TGA Balance",
        "what_it_measures_en": (
            "The U.S. Treasury's checking account at the Fed. Debt issuance and tax inflows raise TGA (draining liquidity "
            "from markets), whereas fiscal disbursements draw TGA down (injecting liquidity)."
        ),
        "how_to_read_en": (
            "Rapid TGA rebuilds above $800B–$950B absorb substantial bank reserves and weigh on short-term funding; "
            "drawdowns from elevated levels act as a liquidity tailwind."
        ),
        "bands": [
            ("Low / Supportive", "Minimal fiscal cash lock-up; low reserve drain"),
            ("Target Range", "Aligned with Treasury quarterly refunding cash policy"),
            ("Elevated Drain", "High Treasury cash balance pressuring bank reserves"),
            ("Heavy Cash Lock-Up", "Substantial liquidity sterilized at the Fed"),
        ],
    },
    "on_rrp": {
        "short_label_en": "ON RRP",
        "what_it_measures_en": (
            "Excess cash parked by money market funds at the Fed's Overnight Reverse Repo facility — historically the "
            "excess-liquidity shock absorber buffering QT and Treasury bill issuance."
        ),
        "how_to_read_en": (
            "Balances above $400B offer ample surplus cushion. Below $20B, the buffer is effectively exhausted, meaning "
            "subsequent QT or TGA increases flow directly out of bank reserves."
        ),
        "bands": [
            ("Ample Buffer", "Substantial surplus liquidity reservoir remaining"),
            ("Declining Buffer", "Cash gradually rotating back into T-bills and repo"),
            ("Thin Buffer", "Minimal cushion left before bank reserves absorb drains directly"),
            ("Depleted Buffer", "Excess reservoir largely exhausted; lower system shock tolerance"),
        ],
    },
    "hy_oas": {
        "short_label_en": "HY OAS",
        "what_it_measures_en": (
            "Option-Adjusted Spread of U.S. High Yield corporate bonds over maturity-matched Treasuries, pricing "
            "default risk, credit market access, and overall risk appetite."
        ),
        "how_to_read_en": (
            "Below 350 bps signals wide-open credit access and strong risk appetite; 350–450 bps is historical normal; "
            "450–600 bps reflects rising refinancing costs; above 600 bps typically marks credit crunch or recession pricing."
        ),
        "bands": [
            ("Loose Credit", "Easy high-yield access and strong risk appetite"),
            ("Historical Normal", "Credit risk premia near long-term equilibrium"),
            ("Widening Spreads", "Rising risk premia and tighter leveraged refinancing"),
            ("Credit Crunch", "Elevated default fears or broad liquidity selling"),
        ],
    },
    "cp_tbill_spread": {
        "short_label_en": "CP-T-Bill",
        "what_it_measures_en": (
            "3-Month AA Financial Commercial Paper rate (DCPF3M) minus 3-Month T-Bill yield (DTB3), directly capturing "
            "the short-term unsecured wholesale funding liquidity premium."
        ),
        "how_to_read_en": (
            "Typically 0–25 bps in calm markets (briefly negative when T-bill supply surges). Widening above 25–50 bps "
            "signals cautious MMF demand for bank paper; acute crises (2008/2020) exceeded 100 bps."
        ),
        "caveat_en": (
            "Computed from Fed H.15 matched 3-month discount-basis series (DCPF3M & DTB3); FRED publishes DCPF3M only on days with sufficient AA financial CP volume."
        ),
        "bands": [
            ("Smooth Funding", "Strong money-fund appetite for financial commercial paper"),
            ("Neutral / Normal", "Modest short-term credit and liquidity premium"),
            ("Tighter Wholesale", "Rising unsecured short-term institutional funding costs"),
            ("Funding Stress", "CP market strain; flight to safety into pure T-bills"),
        ],
    },
    "ig_oas": {
        "short_label_en": "IG OAS",
        "what_it_measures_en": (
            "Option-Adjusted Spread of U.S. Investment Grade corporate bonds over Treasuries, gauging blue-chip funding "
            "costs and institutional corporate bond liquidity."
        ),
        "how_to_read_en": (
            "Below 100 bps is historically tight/loose; 100–135 bps is normal; breaching 150–180 bps warns that systemic "
            "credit stress has spilled over from high yield into core investment-grade debt."
        ),
        "bands": [
            ("Very Tight", "Compressed blue-chip corporate spreads"),
            ("Neutral / Normal", "Stable investment-grade credit pricing"),
            ("Spread Expansion", "Rising institutional risk aversion"),
            ("Broad Credit Stress", "Credit shock affecting high-grade core issuers"),
        ],
    },
    "treasury_market_depth": {
        "short_label_en": "Treasury Depth",
        "what_it_measures_en": (
            "Following Hu, Pan & Wang (2013, Journal of Finance) and Bloomberg's GVLQ methodology, measures the RMSE "
            "fitting noise between actual U.S. Treasury CMT yields (2Y/5Y/10Y/20Y/30Y) and the Fed's smooth Svensson curve. "
            "Shallower dealer depth and constrained arbitrage widen pricing dispersion."
        ),
        "how_to_read_en": (
            "Lower readings signify deeper Treasury markets and efficient cross-tenor arbitrage (< 3.2 bps = deep); "
            "3.2–4.8 bps is normal; 4.8–6.5 bps signals thinning depth; > 6.5 bps flags notable Treasury liquidity friction "
            "(cross-check with Primary Dealer fails and MOVE)."
        ),
        "caveat_en": (
            "Note: BrokerTec / J.P. Morgan top-3 orderbook depth requires commercial licensing. Under our strict zero-fabrication policy, "
            "this monitor uses the Fed's official Svensson yield-curve fitting error (academically equivalent to Bloomberg GVLQ) paired with NY Fed Primary Dealer fails, turnover, and net positions."
        ),
        "bands": [
            ("Deep Market", "Smooth yield curve with ample dealer intermediation"),
            ("Normal Depth", "Treasury market depth within recent norms"),
            ("Thinning Depth", "Wider cross-tenor dispersion; softer dealer capacity"),
            ("Fragile Depth", "Significant Treasury pricing friction and liquidity strain"),
        ],
    },
    "move_index": {
        "short_label_en": "MOVE Index",
        "what_it_measures_en": (
            "The bond-market 'fear gauge' tracking 1-month implied yield volatility (in bps) across a weighted basket of "
            "2Y, 5Y, 10Y, and 30Y U.S. Treasury options."
        ),
        "how_to_read_en": (
            "Because Treasuries anchor global collateral, higher MOVE increases repo haircuts and shrinks dealer risk budgets, "
            "directly eroding market depth. < 85 is calm; 85–110 normal; 110–135 elevated collateral stress; > 135 turbulent bond deleveraging."
        ),
        "bands": [
            ("Calm Rates", "Low rate volatility; stable collateral valuations"),
            ("Normal Volatility", "Orderly repricing around macro releases"),
            ("Elevated Volatility", "Higher rate uncertainty compressing dealer depth & leverage"),
            ("Rate Turbulence", "Severe bond volatility raising cross-asset deleveraging risk"),
        ],
    },
    "treasury_fails": {
        "short_label_en": "Treasury Fails",
        "what_it_measures_en": (
            "NY Fed FR 2004 weekly Primary Dealer U.S. Treasury (ex-TIPS) fails-to-deliver, reflecting collateral scarcity "
            "(specialness) and settlement bottlenecks in the repo market."
        ),
        "how_to_read_en": (
            "Weekly fails typically remain below $25B–$60B. Surges above $60B–$120B point to on-the-run collateral squeezes "
            "or clearing congestion that often accompany thinner Treasury depth."
        ),
        "bands": [
            ("Smooth Settlement", "Efficient Treasury collateral circulation"),
            ("Routine Friction", "Normal refunding and settlement-cycle noise"),
            ("Collateral Tightness", "Specific Treasury issues trading special with higher fails"),
            ("Clearing Congestion", "Significant bottlenecks across Treasury collateral chains"),
        ],
    },
    "dealer_treasury_turnover": {
        "short_label_en": "Dealer UST Vol",
        "what_it_measures_en": (
            "Primary Dealer weekly daily-average outright Treasury volume alongside net Treasury inventory positions "
            "(PDPOSGST-TOT), gauging Wall Street market-making throughput and balance-sheet saturation."
        ),
        "how_to_read_en": (
            "Healthy volume with balanced net inventory indicates smooth intermediation. Persistently elevated net positions "
            "(> $400B–$500B) signal SLR and balance-sheet congestion that can cap secondary-market orderbook depth."
        ),
        "bands": [
            ("Contextual Metric", "Monitor alongside Primary Dealer net inventory capacity"),
        ],
    },
    "ofr_fsi": {
        "short_label_en": "OFR FSI",
        "what_it_measures_en": (
            "Daily systemic stress index from the U.S. Treasury Office of Financial Research combining 33 global market "
            "variables across 5 additive pillars: Credit, Equity Valuation, Safe Assets, Funding, and Volatility."
        ),
        "how_to_read_en": (
            "Zero represents historical average stress. Negative readings (< -0.5σ) indicate benign, liquid markets; "
            "+1.0σ to +3.5σ signals broad stress buildup; above +3.5σ reflects acute systemic stress."
        ),
        "bands": [
            ("Low Stress / Loose", "Global financial stress well below historical average"),
            ("Near Average", "Systemic stress within normal historical fluctuations"),
            ("Rising Stress", "Synchronized tightening across multiple asset classes"),
            ("Systemic Stress", "Approaching or entering acute crisis stress territory"),
        ],
    },
    "nfci": {
        "short_label_en": "NFCI",
        "what_it_measures_en": (
            "Weekly Chicago Fed composite of 105 U.S. money, debt, equity, and traditional/shadow banking indicators "
            "summarizing broad financial conditions."
        ),
        "how_to_read_en": (
            "Zero is the long-run average: negative values mean looser-than-average conditions, positive values mean tighter. "
            "Watch directional momentum as well — rapid upward moves even below zero signal marginal tightening."
        ),
        "bands": [
            ("Loose Conditions", "Broad cross-market financial conditions clearly accommodative"),
            ("Mild / Neutral", "Slightly looser than or near historical average"),
            ("Tightening", "Financial conditions tighter than long-run average"),
            ("Acute Tightening", "Broad funding and market liquidity under pronounced strain"),
        ],
    },
    "stlfsi4": {
        "short_label_en": "STLFSI4",
        "what_it_measures_en": (
            "Weekly St. Louis Fed principal-component stress index built from 18 interest-rate, credit-spread, and "
            "volatility series — ideal for cross-checking OFR FSI and NFCI."
        ),
        "how_to_read_en": (
            "Zero represents normal financial market stress. Negative readings reflect below-average stress; > +0.25σ "
            "signals emerging pressure; > +1.00σ flags elevated systemic stress."
        ),
        "bands": [
            ("Low Stress", "Stress materially below long-term baseline"),
            ("Normal Baseline", "Near historical average stress"),
            ("Rising Stress", "Risk premia and rate stress picking up"),
            ("High Stress", "Pronounced systemic financial stress"),
        ],
    },
    "vix": {
        "short_label_en": "VIX",
        "what_it_measures_en": (
            "CBOE 30-day model-free implied volatility of S&P 500 options, capturing equity hedging demand and dealer "
            "risk appetite — compare against MOVE to see whether bonds or equities lead stress."
        ),
        "how_to_read_en": (
            "Below 15 reflects calm/complacent equities; 15–22 is normal; 22–30 signals emerging deleveraging; above 30 "
            "typically coincides with rapid cross-asset liquidity withdrawal."
        ),
        "bands": [
            ("Calm Equities", "Subdued equity volatility and stable risk appetite"),
            ("Normal Volatility", "Typical equity volatility regime"),
            ("Cautious / Elevated", "Growing equity hedging demand"),
            ("Panic / Deleveraging", "Acute equity liquidity stress"),
        ],
    },
    "curve_10y2y": {
        "short_label_en": "10Y-2Y Curve",
        "what_it_measures_en": (
            "Spread between 10-Year and 2-Year U.S. Treasury yields, framing bank net-interest-margin incentives and "
            "the macro monetary cycle."
        ),
        "how_to_read_en": (
            "Inversion (< 0%) compresses bank credit creation and reflects restrictive policy; re-steepening (> 0%) "
            "should be distinguished between rate-cut bull steepening and inflation/deficit bear steepening."
        ),
        "bands": [
            ("Macro Cycle Context", "Influences bank credit creation and long-end term premia"),
        ],
    },
    "sofr_dispersion": {
        "short_label_en": "SOFR Tail Disp.",
        "what_it_measures_en": (
            "Spread between the 99th and 1st percentile overnight Treasury repo rates published by the NY Fed — "
            "an early-warning indicator of repo tail congestion before median SOFR spikes."
        ),
        "how_to_read_en": (
            "Normal dispersion sits between 5 and 12 bps. Widening above 16–30 bps around settlement or quarter-end "
            "dates signals acute funding tiering and dealer balance-sheet constraints."
        ),
        "bands": [
            ("Tight Distribution", "Uniform repo clearing across market participants"),
            ("Normal Dispersion", "Routine intraday collateral and counterparty tiering"),
            ("Widening Tails", "Elevated marginal repo borrowing costs at settlement dates"),
            ("Repo Squeeze Alert", "Severe dispersion signaling balance-sheet congestion"),
        ],
    },
    "curve_3m10y": {
        "short_label_en": "10Y-3M Curve",
        "what_it_measures_en": (
            "Spread between 10-Year Constant Maturity Treasuries and 3-Month T-Bills — the NY Fed's canonical "
            "monetary-restriction and recession-probability yield curve gauge."
        ),
        "how_to_read_en": (
            "Deep inversion (< 0%) reflects restrictive front-end policy relative to long-term growth; re-steepening "
            "signals easing expectations or rising fiscal term premia."
        ),
        "bands": [
            ("Yield Curve Context", "Measures policy-rate constraint vs long-term term premia"),
        ],
    },
    "curve_2s5s10s": {
        "short_label_en": "2s5s10s Fly",
        "what_it_measures_en": (
            "Treasury butterfly curvature (2×5Y − 2Y − 10Y in bps), capturing belly richness/cheapness sensitive "
            "to Federal Reserve policy-path repricing."
        ),
        "how_to_read_en": (
            "Rising positive values reflect belly cheapening (hawkish repricing or supply pressure in 5Y); "
            "negative readings signal belly richness as markets price forward rate cuts."
        ),
        "bands": [
            ("Curvature Context", "Captures 5Y belly sensitivity to policy-path inflections"),
        ],
    },
    "real_yield_10y": {
        "short_label_en": "10Y Real Yield",
        "what_it_measures_en": (
            "10-Year TIPS inflation-indexed real Treasury yield (DFII10) — the core risk-free real discount rate "
            "anchoring long-duration US growth equities (Mag 7 / AI) and gold."
        ),
        "how_to_read_en": (
            "Below 1.50% supports equity valuation multiples; sustained readings above 2.10% tighten financial "
            "conditions and pressure high-multiple tech equities; above 2.50% elevates cross-asset repricing risk."
        ),
        "bands": [
            ("Supportive Real Rate", "Accommodative real discount rate for equities and gold"),
            ("Neutral / Moderate", "Balanced positive real yield environment"),
            ("Valuation Headwind", "Elevated real yields pressuring long-duration multiples"),
            ("Restrictive Tightening", "Tight real financial conditions raising deleveraging risk"),
        ],
    },
    "breakeven_10y": {
        "short_label_en": "10Y Breakeven",
        "what_it_measures_en": (
            "Market-implied 10-year average CPI inflation expectation (10Y Nominal minus 10Y TIPS), decomposing "
            "nominal yield moves into real-rate tightening vs reflation."
        ),
        "how_to_read_en": (
            "Anchored near 2.0%–2.5% reflects stable Fed inflation credibility; breaking below 2.0% flags growth/disinflation "
            "concern, while > 2.6% limits monetary easing room."
        ),
        "bands": [
            ("Inflation Anchor Context", "Separates inflation expectations from real discount rate shifts"),
        ],
    },
    "usd_broad": {
        "short_label_en": "USD Broad Idx",
        "what_it_measures_en": (
            "Federal Reserve Nominal Broad Trade-Weighted U.S. Dollar Index (DTWEXBGS), tracking global offshore "
            "dollar funding conditions and FX translation pressure."
        ),
        "how_to_read_en": (
            "Rapid USD appreciation tightens global dollar liquidity and pressures multinational earnings; "
            "USD softening relieves global dollar credit constraints."
        ),
        "bands": [
            ("Global Dollar Context", "Strong USD tightens offshore funding; softer USD eases global conditions"),
        ],
    },
}


def get_short_label_en(indicator_id: str, fallback: str) -> str:
    return INDICATOR_EN_META.get(indicator_id, {}).get("short_label_en", fallback)


def enrich_threshold_bands_en(
    indicator_id: str,
    bands: Sequence[LiquidityThresholdBand],
) -> List[LiquidityThresholdBand]:
    en_bands = INDICATOR_EN_META.get(indicator_id, {}).get("bands", [])
    out: List[LiquidityThresholdBand] = []
    for idx, b in enumerate(bands):
        lbl_en, mean_en = en_bands[idx] if idx < len(en_bands) else (b.regime.title(), "")
        out.append(
            LiquidityThresholdBand(
                regime=b.regime,
                label_zh=b.label_zh,
                label_en=lbl_en,
                range_text=b.range_text,
                meaning_zh=b.meaning_zh,
                meaning_en=mean_en,
            )
        )
    return out


def score_to_regime_en(score: Optional[float]) -> str:
    if score is None:
        return "Not Synced"
    if score < 28.0:
        return "Abundant / Loose Liquidity"
    if score < 50.0:
        return "Neutral / Balanced Liquidity"
    if score < 72.0:
        return "Marginally Tight / Caution"
    return "Tight / Liquidity Stress Alert"


def build_dynamic_interpretation_en(
    indicator_id: str,
    name_en: str,
    short_label_en: str,
    source_name: str,
    latest: Optional[LiquidityRawPoint],
    status: str,
    display_val: str,
    change_1m: Optional[float],
    d1m_str: Optional[str],
    percentile_1y: Optional[float],
    all_points: Sequence[LiquidityRawPoint],
    derived_map: Dict[str, List[LiquidityRawPoint]],
    components: List[LiquidityAuditComponent],
) -> Tuple[str, str]:
    """Populates `label_en`/`note_en` on `components` in-place and returns `(headline_en, detail_en)`."""
    if latest is None or latest.value is None:
        return (
            "No Live Data Available",
            f"No official observations for {name_en} ({source_name}) are currently stored locally. "
            "Per strict zero-fabrication policy, missing readings display N/A — click 'Sync Live Data' to fetch official feeds.",
        )

    v = latest.value
    meta = latest.meta or {}
    pct_str = f"{percentile_1y:.0f}th 1Y pct" if percentile_1y is not None else ""
    trend_parts = [p for p in [pct_str, f"1M {d1m_str}" if d1m_str else ""] if p]
    ctx = f" ({', '.join(trend_parts)})" if trend_parts else ""
    ctx_inline = f", {', '.join(trend_parts)}" if trend_parts else ""
    status_en = STATUS_LABELS_EN.get(status, status)

    # Translate component labels/notes by matching existing component slots cleanly
    def _set_comp(idx: int, label_en: str, note_en: Optional[str] = None) -> None:
        if 0 <= idx < len(components):
            components[idx].label_en = label_en
            if note_en is not None:
                components[idx].note_en = note_en

    if indicator_id == "sofr_iorb":
        sofr = meta.get("sofr_pct")
        iorb = meta.get("iorb_pct")
        ci = 0
        if sofr is not None:
            _set_comp(ci, "SOFR Overnight Repo Rate")
            ci += 1
        if iorb is not None:
            _set_comp(ci, "IORB Reserve Rate")
        headline = f"Overnight Repo Spread {display_val} · {status_en}"
        if status == "loose":
            detail = f"SOFR ({sofr:.2f}%) trades well below IORB ({iorb:.2f}%) at {display_val}{ctx}, confirming ample repo cash and smooth Treasury collateral funding."
        elif status == "normal":
            detail = f"SOFR ({sofr:.2f}%) tracks closely with IORB ({iorb:.2f}%) at {display_val}{ctx}, indicating balanced overnight money-market supply and demand."
        elif status == "caution":
            detail = f"SOFR ({sofr:.2f}%) has risen above IORB ({iorb:.2f}%) to {display_val}{ctx}, pointing to brisk repo demand or heavy Treasury collateral supply — monitor SRF usage alongside."
        else:
            detail = f"SOFR ({sofr:.2f}%) is sharply above IORB ({iorb:.2f}%) at {display_val}{ctx}, signaling acute repo funding pressure and short-term liquidity strain."
        return headline, detail

    if indicator_id == "effr_iorb":
        effr = meta.get("effr_pct")
        iorb = meta.get("iorb_pct")
        ci = 0
        if effr is not None:
            _set_comp(ci, "Effective Fed Funds Rate (EFFR)")
            ci += 1
        if iorb is not None:
            _set_comp(ci, "IORB Reserve Rate")
        headline = f"Fed Funds Spread {display_val} · {status_en}"
        if status == "loose":
            detail = f"EFFR ({effr:.2f}%) sits {abs(v):.1f} bps below IORB ({iorb:.2f}%){ctx}, confirming healthy FHLB arbitrage and abundant banking reserves."
        elif status == "normal":
            detail = f"EFFR ({effr:.2f}%) is {abs(v):.1f} bps below IORB ({iorb:.2f}%){ctx}, balanced overall though narrower than the -7 to -10 bps ultra-abundant corridor."
        elif status == "caution":
            detail = f"EFFR ({effr:.2f}%) is converging toward IORB ({iorb:.2f}%) at {display_val}{ctx}, signaling higher marginal reserve costs as the system shifts from abundant toward ample/tight."
        else:
            detail = f"EFFR ({effr:.2f}%) has breached above IORB ({iorb:.2f}%) to {display_val}{ctx}, flashing a strong bank reserve scarcity warning."
        return headline, detail

    if indicator_id == "rde":
        p16, p84 = meta.get("p16"), meta.get("p84")
        p025, p975 = meta.get("p025"), meta.get("p975")
        ci = 0
        if p16 is not None and p84 is not None:
            _set_comp(ci, "68% Credible Band (16th–84th)")
            ci += 1
        if p025 is not None and p975 is not None:
            _set_comp(ci, "95% Credible Band (2.5th–97.5th)")
        ci68_neg = p84 is not None and p84 < 0
        ci95_neg = p975 is not None and p975 < 0
        sig_note = (
            "95% credible band lies entirely below zero (highly significant)"
            if ci95_neg
            else ("68% credible band sits below zero (statistically negative slope)" if ci68_neg else "credible band straddles zero")
        )
        headline = f"Reserve Demand Slope {display_val} · {status_en}"
        if status == "loose":
            detail = f"Latest NY Fed median RDE is {display_val} ({sig_note}), firmly on the flat segment of the demand curve where reserve shifts barely move rates."
        elif status == "normal":
            detail = f"Latest RDE is {display_val} ({sig_note}{', 1M ' + d1m_str if d1m_str else ''}): each 1% reserve decline implies ~{abs(v):.2f} bps upward pressure on EFFR−IORB, marking a mild transition slope."
        elif status == "caution":
            detail = f"Latest RDE has deepened to {display_val} ({sig_note}{', 1M ' + d1m_str if d1m_str else ''}): a 1% reserve drop lifts funding spreads by ~{abs(v):.2f} bps, indicating heightened sensitivity to QT or TGA drains."
        else:
            detail = f"Latest RDE is deeply negative at {display_val} ({sig_note}{', 1M ' + d1m_str if d1m_str else ''}), indicating a steep scarcity regime where small reserve outflows can jolt overnight rates."
        return headline, detail

    if indicator_id == "srf_usage":
        recent_5 = [p.value for p in all_points[-5:] if p.value is not None]
        sum_5d = sum(recent_5)
        recent_30 = [p.value for p in all_points[-22:] if p.value is not None]
        active_30d = sum(1 for x in recent_30 if x >= 0.01)
        max_30d = max(recent_30) if recent_30 else 0.0
        _set_comp(0, "5D Cumulative Take-Up")
        _set_comp(1, "1M Single-Day Peak", f"Active on {active_30d} of last 22 trading days")
        ci = 2
        if meta.get("award_rate_pct") is not None:
            _set_comp(ci, "SRF Award / Min Bid Rate")
            ci += 1
        if meta.get("operation_count") is not None:
            _set_comp(ci, "Daily Operations Count")
        headline = f"Daily Take-Up {display_val} · 5D Sum ${sum_5d:.2f}B"
        if v <= 0.005 and sum_5d < 0.5:
            detail = f"SRF take-up on {latest.obs_date} was $0.00B (5D sum ${sum_5d:.2f}B, active {active_30d}d/1M). Private repo clears comfortably below the Fed's policy ceiling."
        elif v <= 1.0:
            recent_warn = (
                f"However, 5D cumulative take-up reached ${sum_5d:.2f}B (1M peak ${max_30d:.2f}B across {active_30d} active days), highlighting settlement/month-end tightness."
                if sum_5d >= 0.5
                else f"Sporadic minimal usage only (1M peak ${max_30d:.2f}B)."
            )
            detail = f"Latest daily SRF allocation was modest at {display_val}. {recent_warn}"
        elif v <= 10.0:
            detail = f"SRF take-up reached {display_val} (5D sum ${sum_5d:.2f}B, 1M peak ${max_30d:.2f}B), showing dealers tapping the policy ceiling amid tighter repo funding."
        else:
            detail = f"Heavy SRF take-up of {display_val} (5D sum ${sum_5d:.2f}B) confirms active Fed safety-valve intervention to bridge a material money-market cash shortfall."
        return headline, detail

    if indicator_id == "bank_reserves":
        _set_comp(0, "Weekly Avg Reserves (Raw)")
        _set_comp(1, "Estimated LCLoR Band", "~10%–11% of U.S. nominal GDP")
        headline = f"Reserve Balances {display_val} · {status_en}"
        if status == "loose":
            detail = f"U.S. bank reserves stand at {display_val}{ctx}, well above the estimated $2.75T–$3.00T LCLoR comfort floor."
        elif status == "normal":
            detail = f"Bank reserves are {display_val}{ctx} — ample overall, though TGA rebuilds or ongoing QT warrant watching the $3.00T threshold."
        elif status == "caution":
            detail = f"Bank reserves have slipped to {display_val}{ctx}, entering the sensitive $2.75T–$3.00T LCLoR watch zone where SOFR and RDE become noticeably more reactive."
        else:
            detail = f"Bank reserves dropped to {display_val}{ctx}, below the $2.75T warning line, raising risk of reserve scarcity and funding volatility."
        return headline, detail

    if indicator_id == "fed_net_liquidity":
        walcl_t = meta.get("walcl_t")
        tga_b = meta.get("tga_b")
        rrp_b = meta.get("rrp_b")
        ci = 0
        if walcl_t is not None:
            _set_comp(ci, "Fed Total Assets (WALCL)")
            ci += 1
        if tga_b is not None:
            _set_comp(ci, "− Treasury General Acct (TGA)")
            ci += 1
        if rrp_b is not None:
            _set_comp(ci, "− Overnight Reverse Repo (ON RRP)")
        rrp_note = (
            " With ON RRP nearly depleted, subsequent TGA or QT shifts transmit ~1:1 into bank reserves."
            if (rrp_b is not None and rrp_b < 30.0)
            else (f" ON RRP retains ${rrp_b:,.1f}B as an excess buffer." if rrp_b is not None else "")
        )
        headline = f"Net Liquidity {display_val} · {status_en}"
        detail = f"Fed Net Liquidity stands at {display_val} (WALCL ${walcl_t:.2f}T − TGA ${tga_b:,.0f}B − ON RRP ${rrp_b:,.1f}B{ctx_inline}), in the [{status_en}] regime.{rrp_note}"
        return headline, detail

    if indicator_id == "hy_oas":
        pct_val = meta.get("pct", v / 100.0)
        _set_comp(0, "HY OAS (%)")
        if len(components) > 1:
            _set_comp(1, "HY − IG Quality Spread")
        headline = f"High Yield OAS {display_val} · {status_en}"
        if status == "loose":
            detail = f"ICE BofA US High Yield OAS is tight at {display_val} ({pct_val:.2f}%{ctx_inline}), signaling open corporate credit markets and strong risk appetite."
        elif status == "normal":
            detail = f"High Yield OAS stands at {display_val}{ctx}, near historical norms with manageable corporate refinancing conditions."
        elif status == "caution":
            detail = f"High Yield OAS widened to {display_val}{ctx}, pointing to cooling risk appetite and higher refinancing premia for leveraged borrowers."
        else:
            detail = f"High Yield OAS surged to {display_val}{ctx}, signaling acute credit stress and impaired high-yield funding access."
        return headline, detail

    if indicator_id == "cp_tbill_spread":
        cp_pct, tb_pct = meta.get("cp_3m_pct"), meta.get("tbill_3m_pct")
        ci = 0
        if cp_pct is not None:
            _set_comp(ci, "3M AA Financial CP (DCPF3M)")
            ci += 1
        if tb_pct is not None:
            _set_comp(ci, "3M T-Bill Rate (DTB3)")
        headline = f"CP−T-Bill Spread {display_val} · {status_en}"
        if v < 0:
            detail = f"3M AA financial CP ({cp_pct:.2f}%) trades slightly below 3M T-Bills ({tb_pct:.2f}%) at {display_val}{ctx}, confirming abundant T-bill supply and stress-free wholesale funding."
        elif status in ("loose", "normal"):
            detail = f"3M financial CP ({cp_pct:.2f}%) over 3M T-Bills ({tb_pct:.2f}%) sits at {display_val}{ctx}, reflecting benign short-term unsecured funding costs."
        elif status == "caution":
            detail = f"CP−T-Bill widened to {display_val}{ctx}, signaling higher short-term wholesale funding premia and more selective MMF demand."
        else:
            detail = f"CP−T-Bill jumped to {display_val}{ctx}, pointing to acute commercial paper funding strain and flight into T-bills."
        return headline, detail

    if indicator_id == "treasury_market_depth":
        ci = 0
        for tenor in ("02", "05", "10", "20", "30"):
            if meta.get(f"r{tenor}_bps") is not None:
                _set_comp(ci, f"{int(tenor)}Y Residual (CMT−Svensson)")
                ci += 1
        fails_list = derived_map.get("treasury_fails", [])
        vol_list = derived_map.get("dealer_treasury_turnover", [])
        fails_note = ""
        if fails_list and fails_list[-1].value is not None:
            fv = fails_list[-1].value
            _set_comp(ci, "Primary Dealer UST Fails")
            ci += 1
            fails_note = f" Primary Dealer Treasury fails stand at ${fv:.1f}B"
        if vol_list and vol_list[-1].value is not None:
            np_b = (vol_list[-1].meta or {}).get("net_position_b")
            _set_comp(ci, "Primary Dealer Daily UST Vol")
            ci += 1
            if np_b is not None:
                _set_comp(ci, "Primary Dealer Net UST Pos")
                fails_note += f", with dealer net inventory at ${np_b:,.0f}B." if fails_note else f" Primary Dealer net inventory stands at ${np_b:,.0f}B."
        elif fails_note:
            fails_note += "."
        headline = f"Curve Fitting Noise {display_val} · {status_en}"
        if status == "loose":
            detail = f"2Y–30Y Treasury yield RMSE vs. the Fed Svensson curve is low at {display_val}{ctx}, signaling deep secondary-market liquidity and efficient arbitrage.{fails_note}"
        elif status == "normal":
            detail = f"Treasury curve fitting noise stands at {display_val}{ctx}, consistent with normal market depth and modest structural friction.{fails_note}"
        elif status == "caution":
            detail = f"Treasury curve noise climbed to {display_val}{ctx}, indicating wider cross-tenor pricing dispersion, thinner orderbook depth, and tighter dealer capacity.{fails_note}"
        else:
            detail = f"Treasury curve noise spiked to {display_val}{ctx}, flagging strained arbitrage and fragile Treasury market depth.{fails_note}"
        return headline, detail

    if indicator_id == "move_index":
        ci = 0
        if meta.get("high") is not None and meta.get("low") is not None:
            _set_comp(ci, "Intraday Range (Low–High)")
            ci += 1
        if ci < len(components):
            _set_comp(ci, "MOVE / VIX Bond-Equity Ratio", "> 5.5x often signals bond-led stress")
        headline = f"Treasury Implied Vol {display_val} · {status_en}"
        if status == "loose":
            detail = f"ICE BofA MOVE sits in the calm zone at {display_val}{ctx}, keeping Treasury collateral valuations stable and haircuts low."
        elif status == "normal":
            detail = f"MOVE stands at {display_val}{ctx}, reflecting orderly rate pricing without notable collateral haircut pressure."
        elif status == "caution":
            detail = f"MOVE rose to {display_val}{ctx}; elevated rate volatility tends to widen repo haircuts and reduce dealer market-making depth."
        else:
            detail = f"MOVE surged to {display_val}{ctx}, signaling turbulent bond markets and heightened cross-asset collateral deleveraging risk."
        return headline, detail

    if indicator_id == "ofr_fsi":
        en_factors = [
            ("credit", "Credit"),
            ("equity_valuation", "Equity Valuation"),
            ("safe_assets", "Safe Assets"),
            ("funding", "Funding"),
            ("volatility", "Volatility"),
        ]
        ci = 0
        drivers: List[Tuple[str, float]] = []
        for k, lbl in en_factors:
            fv = meta.get(k)
            if fv is not None:
                _set_comp(ci, lbl)
                ci += 1
                drivers.append((lbl, float(fv)))
        if meta.get("united_states") is not None:
            _set_comp(ci, "United States Sub-Index")
        top_driver = max(drivers, key=lambda x: x[1]) if drivers else None
        driver_note = f" Top contributing pillar: {top_driver[0]} ({top_driver[1]:+.2f}σ)." if top_driver else ""
        headline = f"Global Financial Stress {display_val} · {status_en}"
        if status == "loose":
            detail = f"U.S. Treasury OFR FSI reads {display_val} (0 = historical mean{ctx_inline}), comfortably in benign low-stress territory.{driver_note}"
        elif status == "normal":
            detail = f"OFR FSI is {display_val}{ctx}, near its long-run average with no broad systemic imbalance.{driver_note}"
        elif status == "caution":
            detail = f"OFR FSI climbed to {display_val}{ctx}, showing above-average cross-market financial stress building.{driver_note}"
        else:
            detail = f"OFR FSI spiked to {display_val}{ctx}, signaling acute systemic financial stress.{driver_note}"
        return headline, detail

    if indicator_id == "nfci":
        anfci = meta.get("anfci")
        if anfci is not None:
            _set_comp(0, "Adjusted NFCI (ANFCI)")
        anfci_note = f" (cycle-adjusted ANFCI {anfci:+.3f}σ)" if anfci is not None else ""
        headline = f"US Financial Conditions {display_val} · {status_en}"
        if status == "loose":
            detail = f"Chicago Fed NFCI stands at {display_val}{anfci_note}{ctx}, well below zero, indicating broadly accommodative U.S. financial conditions."
        elif status == "normal":
            detail = f"NFCI reads {display_val}{anfci_note}{ctx}, slightly looser than or near its long-run equilibrium."
        elif status == "caution":
            detail = f"NFCI turned positive at {display_val}{anfci_note}{ctx}, signaling tighter-than-average U.S. financial conditions."
        else:
            detail = f"NFCI surged to {display_val}{anfci_note}{ctx}, indicating pronounced financial tightening and liquidity strain."
        return headline, detail

    if indicator_id == "sofr_effr":
        if meta.get("sofr_pct") is not None:
            _set_comp(0, "SOFR")
        if meta.get("effr_pct") is not None:
            _set_comp(1 if meta.get("sofr_pct") is not None else 0, "EFFR")
        headline = f"Secured−Unsecured Spread {display_val} · {status_en}"
        tail = (
            "Repo trading above unsecured fed funds highlights heavy Treasury collateral supply or dealer balance-sheet congestion."
            if v > 2.0
            else "Secured repo and unsecured fed funds remain well aligned."
        )
        detail = f"SOFR minus EFFR stands at {display_val}{ctx}. {tail}"
        return headline, detail

    if indicator_id == "fed_total_assets":
        headline = f"Fed Total Assets {display_val}"
        if change_1m is not None and change_1m < -0.01:
            tail = "Assets declined over the past month (ongoing QT runoff); assess alongside TGA and ON RRP for net liquidity impact."
        elif change_1m is not None and change_1m > 0.01:
            tail = "Assets edged higher over the past month, adding marginal base liquidity."
        else:
            tail = "Balance sheet size held largely steady over the past month."
        detail = f"Federal Reserve total assets stand at {display_val}{ctx}. {tail}"
        return headline, detail

    if indicator_id == "tga_balance":
        headline = f"Treasury Cash Account {display_val} · {status_en}"
        tail = (
            "Elevated TGA balances are draining bank reserves; upcoming fiscal outlays should marginally ease funding."
            if status in ("caution", "stress")
            else "TGA sits in a manageable range with limited reserve drain."
        )
        detail = f"Treasury General Account (TGA) balance is {display_val}{ctx}. {tail}"
        return headline, detail

    if indicator_id == "on_rrp":
        headline = f"Overnight Reverse Repo {display_val} · {status_en}"
        tail = (
            "The surplus liquidity cushion is largely depleted, leaving bank reserves directly exposed to QT and TGA swings."
            if v < 30.0
            else "ON RRP still provides a partial buffer against short-term liquidity absorption."
        )
        detail = f"Fed ON RRP stands at {display_val}{ctx}. {tail}"
        return headline, detail

    if indicator_id == "ig_oas":
        _set_comp(0, "IG OAS (%)")
        headline = f"Investment Grade OAS {display_val} · {status_en}"
        tail = "solid blue-chip credit liquidity" if status in ("loose", "normal") else "widening pressure in high-grade credit"
        detail = f"ICE BofA US Investment Grade OAS reads {display_val}{ctx} [{status_en}], indicating {tail}."
        return headline, detail

    if indicator_id == "treasury_fails":
        headline = f"Weekly UST Fails {display_val} · {status_en}"
        tail = (
            "Elevated settlement fails indicate collateral specialness or clearing friction, corroborating thinner market depth."
            if status in ("caution", "stress")
            else "Cash and repo Treasury settlements remain orderly."
        )
        detail = f"Primary Dealer Treasury fails-to-deliver totaled {display_val}{ctx}. {tail}"
        return headline, detail

    if indicator_id == "dealer_treasury_turnover":
        np_b = meta.get("net_position_b")
        if np_b is not None:
            _set_comp(0, "Primary Dealer Net UST Position", "High inventory signals dealer balance-sheet saturation")
        headline = f"Daily UST Vol {display_val}" + (f" · Net Pos ${np_b:,.0f}B" if np_b is not None else "")
        pos_phrase = (
            f" Net dealer Treasury inventory is elevated at ${np_b:,.0f}B, straining balance-sheet capacity in volatile episodes."
            if (np_b is not None and np_b >= 380.0)
            else (f" Net dealer inventory stands at a manageable ${np_b:,.0f}B." if np_b is not None else "")
        )
        detail = f"NY Fed FR 2004 Primary Dealer daily-average Treasury volume is {display_val}{ctx}.{pos_phrase}"
        return headline, detail

    if indicator_id == "stlfsi4":
        headline = f"St. Louis Fed Stress {display_val} · {status_en}"
        detail = f"STLFSI4 stands at {display_val} (0 = normal baseline{ctx}), corroborating OFR FSI and NFCI in the [{status_en}] regime."
        return headline, detail

    if indicator_id == "vix":
        headline = f"S&P 500 Implied Vol {display_val} · {status_en}"
        tail = "orderly equity risk appetite" if status in ("loose", "normal") else "elevated equity hedging demand"
        detail = f"CBOE VIX closed at {display_val}{ctx} [{status_en}], reflecting {tail}."
        return headline, detail

    if indicator_id == "curve_10y2y":
        bps_val = meta.get("bps", v * 100.0)
        _set_comp(0, "Spread (bps)")
        headline = f"10Y−2Y Yield Spread {display_val} ({'Positive' if v >= 0 else 'Inverted'})"
        tail = (
            "A positively sloped curve supports bank net-interest margins and credit intermediation."
            if v >= 0
            else "Curve inversion compresses bank maturity-transformation margins and credit creation."
        )
        detail = f"The 10Y−2Y Treasury spread is {display_val} ({bps_val:+.0f} bps{ctx}). {tail}"
        return headline, detail

    if indicator_id == "sofr_dispersion":
        _set_comp(0, "SOFR 1st / 99th Percentile")
        _set_comp(1, "Overnight SOFR Volume")
        headline = f"SOFR Tail Dispersion {display_val} · {status_en}"
        tail = (
            "Wide 99th−1st repo dispersion warns of marginal funding squeeze at quarter-end or settlement dates."
            if status in ("caution", "stress")
            else "Tight rate distribution confirms orderly overnight Treasury repo allocation."
        )
        detail = f"NY Fed SOFR 99th minus 1st percentile spread stands at {display_val}{ctx}. {tail}"
        return headline, detail

    if indicator_id == "curve_3m10y":
        bps_val = meta.get("bps", v * 100.0)
        _set_comp(0, "10Y / 3M Yields")
        headline = f"10Y−3M Spread {display_val} ({'Positive' if v >= 0 else 'Inverted'})"
        tail = (
            "Positive slope indicates easing front-end monetary restraint."
            if v >= 0
            else "Inversion signals restrictive short-term policy relative to long-end growth expectations."
        )
        detail = f"The 10Y−3M Treasury spread reads {display_val} ({bps_val:+.0f} bps{ctx}). {tail}"
        return headline, detail

    if indicator_id == "curve_2s5s10s":
        _set_comp(0, "2Y / 5Y / 10Y Yields")
        headline = f"2s5s10s Butterfly {display_val}"
        detail = f"Treasury 2s5s10s curvature stands at {display_val}{ctx}, showing the 5Y belly is {'cheap / under hawkish pressure' if v > 0 else 'rich / bid on easing expectations'} relative to the 2Y and 10Y wings."
        return headline, detail

    if indicator_id == "real_yield_10y":
        headline = f"10Y Real Yield {display_val} · {status_en}"
        tail = (
            "Elevated real discount rates tighten financial conditions and weigh on long-duration growth valuations."
            if status in ("caution", "stress")
            else "Contained real rates remain supportive for equity multiples and risk appetite."
        )
        detail = f"10-Year TIPS real yield reads {display_val}{ctx} [{status_en}]. {tail}"
        return headline, detail

    if indicator_id == "breakeven_10y":
        headline = f"10Y Breakeven Inflation {display_val}"
        stance = "well-anchored" if 1.9 <= v <= 2.55 else ("elevated above Fed comfort" if v > 2.55 else "subdued / disinflationary")
        detail = f"Market-implied 10-year inflation expectations stand at {display_val}{ctx}, remaining {stance}."
        return headline, detail

    if indicator_id == "usd_broad":
        headline = f"Broad USD Index {display_val}"
        detail = f"Fed Broad Trade-Weighted U.S. Dollar Index stands at {display_val}{ctx}, tracking offshore dollar funding pressure."
        return headline, detail

    return f"{short_label_en} {display_val}", f"Current reading {display_val} ({status_en}{ctx})."


def build_pillar_summary_en(
    p_cards: Sequence[LiquidityIndicatorCard],
    valid_count: int,
) -> str:
    elevated = [c.short_label_en or c.short_label for c in p_cards if c.status in ("caution", "stress")]
    if valid_count == 0:
        return "No official observations synced for this pillar yet"
    if elevated:
        return f"Watch: {', '.join(elevated[:3])} showing tighter readings"
    return f"All {valid_count} valid indicators remain loose or normal"


def build_executive_diagnosis_en(
    composite_score: Optional[float],
    regime_en: str,
    pillars: Sequence[LiquidityPillarSummary],
    cards: Sequence[LiquidityIndicatorCard],
    srf_recent_active: bool,
    srf_5d_text: Optional[str],
    srf_display_val: Optional[str],
) -> Tuple[str, str, List[str], List[str]]:
    key_signals_en: List[str] = []
    watchpoints_en: List[str] = []

    for c in cards:
        if c.latest_value is None:
            continue
        lbl = c.short_label_en or c.short_label
        if c.status == "stress":
            watchpoints_en.append(f"[STRESS] {lbl} = {c.display_value} ({c.reading_headline_en})")
        elif c.status == "caution":
            watchpoints_en.append(f"[TIGHT] {lbl} = {c.display_value} ({c.reading_headline_en})")
        elif c.is_core and c.status == "loose":
            key_signals_en.append(f"[LOOSE] {lbl} = {c.display_value}")

    if srf_recent_active and srf_5d_text and srf_display_val:
        watchpoints_en.insert(
            0,
            f"[REPO WATCH] SRF 5D cumulative take-up reached {srf_5d_text} (latest {srf_display_val}), signaling settlement-date funding friction",
        )
        key_signals_en = [s for s in key_signals_en if "SRF" not in s]

    if composite_score is None:
        headline_en = "Macro Liquidity Data Not Yet Synced"
        narrative_en = (
            "No macro liquidity time-series are cached in local SQLite yet. Click 'Sync Live Data' in the top right "
            "to fetch 100% official public market feeds from FRED, NY Fed, Federal Reserve Board, U.S. Treasury OFR, and ICE/Yahoo."
        )
    else:
        tight_pillars = [p.name_en for p in pillars if p.status in ("caution", "stress")]
        loose_pillars = [p.name_en for p in pillars if p.status == "loose"]
        headline_en = f"Composite Liquidity Stress {composite_score:.0f}/100 · {regime_en}"
        if tight_pillars and loose_pillars:
            narrative_en = (
                f"Divergent liquidity regime: {', '.join(loose_pillars)} remain accommodative with low stress, "
                f"while {', '.join(tight_pillars)} show marginal tightening signals. Broad credit and systemic stress "
                "remain contained, but reserve levels, overnight repo spreads, and Treasury TGA flows warrant close monitoring."
            )
        elif tight_pillars:
            narrative_en = (
                f"Broad tightening across {', '.join(tight_pillars)}. Closely monitor co-movement across SOFR-IORB, "
                "SRF take-up, Treasury market depth, and High Yield OAS for potential liquidity amplification."
            )
        elif loose_pillars:
            narrative_en = (
                f"Broadly supportive liquidity backdrop: {', '.join(loose_pillars)} remain loose with low stress, "
                "and money-market plumbing, credit spreads, and systemic stress gauges show no tightening alerts."
            )
        else:
            narrative_en = (
                "All five macro liquidity pillars sit within neutral historical norms, with balanced money-market "
                "funding, stable credit spreads, and orderly Treasury volatility."
            )

    return headline_en, narrative_en, key_signals_en[:6], watchpoints_en[:6]
