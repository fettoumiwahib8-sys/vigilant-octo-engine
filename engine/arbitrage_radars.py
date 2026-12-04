"""Whale-Grade Arbitrage Radars: Ad Spy Links & Funnel Dissector, CPC-vs-RPM Spread Radar, and Sub-Source IVT Kill-Switch."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import quote_plus
import httpx

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

# High-intent commercial modifiers that drive high AdSense RPM & RSOC RPC
HIGH_INTENT_MODIFIERS = {
    "cost": 1.35,
    "price": 1.30,
    "quotes": 1.55,
    "quote": 1.50,
    "rebate": 1.45,
    "grant": 1.40,
    "tax credit": 1.45,
    "insurance": 1.65,
    "compare": 1.25,
    "comparison": 1.25,
    "calculator": 1.30,
    "best": 1.20,
    "program": 1.25,
    "incentive": 1.40,
    "financing": 1.50,
    "install": 1.30,
    "replacement": 1.35,
    "2026": 1.15,
}

SPREAD_PRESETS = {
    "home_solar_improvement": {"base_rpm": 18.0, "base_rsoc_rpc": 0.45, "est_social_cpc": 0.06},
    "auto_ev_insurance": {"base_rpm": 22.0, "base_rsoc_rpc": 0.65, "est_social_cpc": 0.09},
    "saas_b2b_productivity": {"base_rpm": 28.0, "base_rsoc_rpc": 0.85, "est_social_cpc": 0.12},
    "health_longevity_wellness": {"base_rpm": 12.0, "base_rsoc_rpc": 0.30, "est_social_cpc": 0.05},
}


def build_whale_spy_urls(keyword: str, country: str = "US") -> dict[str, Any]:
    """Generate direct 1-click Whale Ad Spy URLs for Meta Ad Library, Google Ads Transparency & TikTok."""
    clean_kw = keyword.strip() or "solar panel rebates"
    q = quote_plus(clean_kw)
    cc = (country or "US").upper()[:2]

    meta_url = (
        "https://www.facebook.com/ads/library/"
        f"?active_status=active&ad_type=all&country={cc}&q={q}&search_type=keyword_unordered&media_type=all"
    )
    google_url = f"https://adstransparency.google.com/?region={cc}&text={q}"
    tiktok_url = f"https://ads.tiktok.com/business/creativecenter/inspiration/topads/pc/en?keyword={q}"
    pinterest_url = f"https://trends.pinterest.com/search?q={q}&country={cc}"

    longevity_signals = [
        "Filter Meta Ad Library by active ads running >= 14 days (longevity = profitable arbitrage funnel).",
        "Look for 3+ identical ad copies testing different thumbnails (classic whale creative-rotation pattern).",
        "Check destination domain for clean 1,200+ word bridge articles + UTM tags (utm_source / utm_content).",
        "Avoid copying aggressive 'guaranteed/instant' claims that trigger 2026 Google MFA/misrepresentation bans.",
    ]

    return {
        "keyword": clean_kw,
        "country": cc,
        "spy_links": {
            "meta_ad_library": meta_url,
            "google_ads_transparency": google_url,
            "tiktok_creative_center": tiktok_url,
            "pinterest_trends": pinterest_url,
        },
        "whale_checklist": longevity_signals,
    }


async def _fetch_google_suggest(query: str) -> list[str]:
    """Fetch live Google Autocomplete suggestions for a seed query."""
    url = f"https://suggestqueries.google.com/complete/search?client=firefox&q={quote_plus(query)}"
    try:
        async with httpx.AsyncClient(timeout=8.0, headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
                    return [str(x).strip() for x in data[1] if str(x).strip()]
    except Exception:
        pass
    return []


def score_keyword_arbitrage_spread(
    keyword: str,
    vertical_key: str = "home_solar_improvement",
) -> dict[str, Any]:
    """Score a keyword's CPC-vs-RPM arbitrage spread and classify its monetization potential."""
    preset = SPREAD_PRESETS.get(vertical_key, SPREAD_PRESETS["home_solar_improvement"])
    low = keyword.lower()
    multiplier = 1.0
    matched_modifiers: list[str] = []

    for mod, mult in HIGH_INTENT_MODIFIERS.items():
        if mod in low:
            matched_modifiers.append(mod)
            multiplier = max(multiplier, mult)

    # Extra boost if multiple commercial modifiers appear together
    if len(matched_modifiers) >= 2:
        multiplier = round(multiplier * 1.12, 2)

    est_rpm = round(preset["base_rpm"] * multiplier, 2)
    est_rsoc_rpc = round(preset["base_rsoc_rpc"] * multiplier, 2)
    est_cpc = preset["est_social_cpc"]

    # Assume 1.6 pages/session for display & 12% CTR for RSOC
    display_rev_per_click = (1.6 * est_rpm) / 1000.0
    rsoc_rev_per_click = 0.12 * est_rsoc_rpc
    best_rev_per_click = max(display_rev_per_click, rsoc_rev_per_click)
    projected_roas_pct = round((best_rev_per_click / max(0.01, est_cpc)) * 100.0, 1)

    spread_score = min(100, round(projected_roas_pct * 0.45 + len(matched_modifiers) * 12))

    return {
        "keyword": keyword,
        "matched_intent_modifiers": matched_modifiers,
        "est_display_rpm_usd": est_rpm,
        "est_rsoc_rpc_usd": est_rsoc_rpc,
        "est_paid_cpc_usd": est_cpc,
        "projected_roas_pct": projected_roas_pct,
        "spread_score": spread_score,
        "recommended_mode": "rsoc" if rsoc_rev_per_click >= display_rev_per_click else "display",
    }


async def scan_arbitrage_spread_radar(
    seed_topic: str,
    vertical_key: str = "home_solar_improvement",
    limit: int = 8,
) -> dict[str, Any]:
    """Scan live suggestions for high-RPM arbitrage keywords and build 5 compliant RSOC terms."""
    clean_seed = seed_topic.strip() or "home solar rebate"
    queries = [
        clean_seed,
        f"{clean_seed} cost",
        f"{clean_seed} quotes",
        f"best {clean_seed}",
    ]
    batches = await asyncio.gather(*(_fetch_google_suggest(q) for q in queries))

    candidates: list[str] = []
    seen: set[str] = set()
    for batch in batches:
        for item in batch:
            norm = item.lower()
            if norm not in seen:
                seen.add(norm)
                candidates.append(item)

    if not candidates:
        candidates = [
            f"{clean_seed} cost breakdown 2026",
            f"{clean_seed} quotes comparison",
            f"best {clean_seed} incentives",
            f"{clean_seed} calculator",
            f"{clean_seed} tax credit eligibility",
        ]

    scored = [score_keyword_arbitrage_spread(kw, vertical_key=vertical_key) for kw in candidates]
    scored.sort(key=lambda x: x["spread_score"], reverse=True)
    top = scored[: max(1, min(limit, 15))]

    # 2026 Google RSOC RAFs rule: strictly max 5 suggested search terms per block
    rsoc_terms = [item["keyword"] for item in top[:5]]

    return {
        "seed_topic": clean_seed,
        "vertical_key": vertical_key,
        "opportunities_count": len(top),
        "opportunities": top,
        "rsoc_compliant_5_terms": rsoc_terms,
    }


def evaluate_subsource_kill_switch(
    subsources: list[dict[str, Any]],
    max_safe_ctr_pct: float = 5.0,
    min_safe_dwell_sec: float = 15.0,
    min_scale_roas_pct: float = 150.0,
    kill_roas_pct: float = 105.0,
    min_spend_for_kill_usd: float = 15.0,
) -> dict[str, Any]:
    """Audit per-UTM sub-sources for IVT/click-fraud spikes and unprofitable ROAS kill-switches."""
    evaluated: list[dict[str, Any]] = []
    counts = {"PAUSE_IVT": 0, "KILL_LOSS": 0, "SCALE_WINNER": 0, "WATCH": 0}

    for row in subsources:
        sub_id = str(row.get("sub_id") or row.get("utm_content") or "unknown")
        spend = float(row.get("spend_usd", 0.0))
        revenue = float(row.get("revenue_usd", 0.0))
        ctr = float(row.get("ctr_pct", 0.0))
        dwell = float(row.get("avg_dwell_sec", 30.0))
        roas = round((revenue / spend) * 100.0, 1) if spend > 0 else 0.0

        reasons: list[str] = []
        if ctr > max_safe_ctr_pct:
            action = "PAUSE_IVT"
            reasons.append(f"CTR {ctr}% exceeds safe {max_safe_ctr_pct}% cap (IVT/click-bomb risk)")
        elif dwell < min_safe_dwell_sec and spend >= 5.0:
            action = "PAUSE_IVT"
            reasons.append(f"Avg dwell {dwell}s < {min_safe_dwell_sec}s (bot/accidental click signal)")
        elif spend >= min_spend_for_kill_usd and roas < kill_roas_pct:
            action = "KILL_LOSS"
            reasons.append(f"ROAS {roas}% < {kill_roas_pct}% after ${spend:.2f} spend")
        elif roas >= min_scale_roas_pct and 0.6 <= ctr <= max_safe_ctr_pct and dwell >= 25.0:
            action = "SCALE_WINNER"
            reasons.append(f"ROAS {roas}% clears {min_scale_roas_pct}% buffer with clean engagement")
        else:
            action = "WATCH"
            reasons.append("Insufficient data or borderline margin — monitor closely")

        counts[action] += 1
        evaluated.append(
            {
                "sub_id": sub_id,
                "spend_usd": round(spend, 2),
                "revenue_usd": round(revenue, 2),
                "roas_pct": roas,
                "ctr_pct": ctr,
                "avg_dwell_sec": dwell,
                "action": action,
                "reasons": reasons,
            }
        )

    return {
        "total_checked": len(evaluated),
        "summary": counts,
        "decisions": evaluated,
    }
