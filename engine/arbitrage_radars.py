"""Whale-Grade Arbitrage Radars: Ad Spy Links & Funnel Dissector, CPC-vs-RPM Spread Radar, and Sub-Source IVT Kill-Switch."""

from __future__ import annotations

import asyncio
import re
from typing import Any
from urllib.parse import quote_plus
from bs4 import BeautifulSoup
import httpx

from agents import _chat_completion_json
from config import settings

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


RISKY_HOOK_PHRASES = (
    "guaranteed",
    "instant",
    "miracle",
    "100% free",
    "secret trick",
    "nobody tells you",
    "get approved",
    "earn $",
)


async def _fetch_competitor_html(url: str) -> str:
    """Fetch live competitor landing page HTML."""
    if not url or not url.startswith(("http://", "https://")):
        return ""
    try:
        async with httpx.AsyncClient(
            timeout=12.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}
        ) as client:
            resp = await client.get(url)
            if resp.status_code == 200 and "text/html" in resp.headers.get("content-type", ""):
                return resp.text
    except Exception:
        pass
    return ""


def _classify_hook_and_risks(text: str) -> tuple[str, list[str]]:
    low = text.lower()
    if any(w in low for w in ("cost", "price", "overpaying", "save", "$", "fee")):
        hook_type = "Cost / Hidden-Fee Shock"
    elif any(w in low for w in ("before", "deadline", "expires", "last chance", "2026")):
        hook_type = "Urgency / Timely Policy Hook"
    elif any(w in low for w in ("secret", "trick", "nobody", "shocking")):
        hook_type = "Curiosity / Clickbait Hook (High MFA Risk)"
    else:
        hook_type = "Comparison / Informational Hook"

    risks = [p for p in RISKY_HOOK_PHRASES if p in low]
    return hook_type, risks


async def dissect_competitor_funnel(
    competitor_url: str = "",
    competitor_ad_text: str = "",
    vertical_key: str = "home_solar_improvement",
) -> dict[str, Any]:
    """Dissect a competitor landing page + ad copy, detect MFA/ad-density risks, and rewrite 3 superior 2026 angles."""
    html = await _fetch_competitor_html(competitor_url.strip()) if competitor_url.strip() else ""

    page_structure: dict[str, Any] = {
        "fetched": bool(html),
        "url": competitor_url.strip(),
        "title": "",
        "h1": "",
        "h2_headings": [],
        "word_count": 0,
        "table_count": 0,
        "ad_signals_count": 0,
        "pagination_trap_detected": False,
        "estimated_ad_density": "Not Scanned",
    }

    if html:
        low_html = html.lower()
        ad_signals = (
            low_html.count("adsbygoogle")
            + low_html.count("googlesyndication")
            + low_html.count("taboola")
            + low_html.count("outbrain")
            + low_html.count("mgid")
            + low_html.count("ad-slot")
        )
        pagination_trap = any(
            marker in low_html for marker in ("?page=2", "next page", "page 1 of", "slideshow")
        )

        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()

        title = soup.title.get_text(" ", strip=True) if soup.title else ""
        h1_tag = soup.find("h1")
        h1 = h1_tag.get_text(" ", strip=True) if h1_tag else ""
        h2s = [h.get_text(" ", strip=True) for h in soup.find_all("h2")[:8] if h.get_text(strip=True)]
        words = len(re.findall(r"\w+", soup.get_text(" ", strip=True)))
        tables = len(soup.find_all("table"))

        if ad_signals >= 6 or pagination_trap or words < 450:
            density = "🔴 Heavy / MFA Risk"
        elif ad_signals >= 3:
            density = "🟡 Balanced Monetization"
        else:
            density = "🟢 Clean / Low Ad Density"

        page_structure.update(
            {
                "title": title,
                "h1": h1,
                "h2_headings": h2s,
                "word_count": words,
                "table_count": tables,
                "ad_signals_count": ad_signals,
                "pagination_trap_detected": pagination_trap,
                "estimated_ad_density": density,
            }
        )

    combined_copy = " ".join(
        x for x in [competitor_ad_text.strip(), page_structure["h1"], page_structure["title"]] if x
    )
    hook_type, mfa_risks = _classify_hook_and_risks(combined_copy or vertical_key.replace("_", " "))

    topic_seed = (
        page_structure["h1"]
        or page_structure["title"]
        or competitor_ad_text.strip()[:70]
        or vertical_key.replace("_", " ").title()
    )
    clean_topic = re.sub(r"[^a-zA-Z0-9\s\-&]", "", topic_seed).strip()[:60] or "2026 Consumer Guide"

    rewritten_angles = [
        {
            "angle": "Transparent Cost & Specs Breakdown",
            "headline": f"2026 {clean_topic}: Real Cost Ranges & Key Specs",
            "why_it_beats_competitor": "Replaces vague hype with concrete 2026 pricing & zero-clickbait E-E-A-T framing.",
        },
        {
            "angle": "Mistake-Prevention & Trade-Offs",
            "headline": f"Before Choosing {clean_topic}, Compare These 3 Trade-Offs",
            "why_it_beats_competitor": "Triggers high dwell time and comparison intent without triggering MFA/misrepresentation flags.",
        },
        {
            "angle": "Actionable 2026 Checklist",
            "headline": f"How {clean_topic} Works in 2026 (Step-by-Step Checklist)",
            "why_it_beats_competitor": "Ideal for single-page Zero-CLS RSOC bridge layouts with 1 clean Related Search block.",
        },
    ]
    used_llm = False

    if settings.llm_api_key.strip():
        try:
            prompt = (
                "You are an elite 2026 Google AdSense & RSOC Arbitrage strategist. "
                f"Competitor ad copy: {competitor_ad_text!r}\n"
                f"Competitor page H1/Title: {page_structure['h1'] or page_structure['title']!r}\n"
                f"Detected hook: {hook_type}. MFA risks: {mfa_risks}.\n"
                "Rewrite 3 superior, 2026-compliant English ad angles (no guaranteed/instant/miracle claims) "
                "as JSON: {\"angles\": [{\"angle\": str, \"headline\": str, \"why_it_beats_competitor\": str}]}"
            )
            llm_res = await _chat_completion_json(
                "Return strict JSON only.", prompt, temperature=0.35
            )
            if isinstance(llm_res.get("angles"), list) and len(llm_res["angles"]) >= 3:
                rewritten_angles = llm_res["angles"][:3]
                used_llm = True
        except Exception:
            pass

    return {
        "vertical_key": vertical_key,
        "detected_hook_type": hook_type,
        "mfa_policy_risks": mfa_risks,
        "page_structure": page_structure,
        "superior_2026_angles": rewritten_angles,
        "used_llm": used_llm,
    }
