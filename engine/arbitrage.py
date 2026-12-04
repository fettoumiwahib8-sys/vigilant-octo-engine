"""Section 3: 2026 AdSense Display & RSOC Arbitrage Engine (ROAS/RPM/CPC math, MFA/IVT Compliance & UTM Funnels)."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

import storage

ARBITRAGE_VERTICALS: dict[str, dict[str, Any]] = {
    "home_solar_improvement": {
        "label": "Home Improvement & Solar Energy",
        "typical_display_rpm": 18.0,
        "typical_rsoc_rpc": 0.45,
        "safe_paid_cpc_max": 0.08,
        "best_sources": ["Pinterest Ads", "Taboola / Outbrain Native", "Facebook Soft-Angle"],
    },
    "auto_ev_insurance": {
        "label": "Auto, EVs & Car Maintenance",
        "typical_display_rpm": 22.0,
        "typical_rsoc_rpc": 0.65,
        "safe_paid_cpc_max": 0.10,
        "best_sources": ["Taboola / Outbrain Native", "Facebook Reels"],
    },
    "saas_b2b_productivity": {
        "label": "SaaS, AI Tools & Solopreneur Software",
        "typical_display_rpm": 28.0,
        "typical_rsoc_rpc": 0.85,
        "safe_paid_cpc_max": 0.14,
        "best_sources": ["Pinterest Ads", "Meta Lead-Angle"],
    },
    "health_longevity_wellness": {
        "label": "Wellness, Sleep & Nutrition",
        "typical_display_rpm": 12.0,
        "typical_rsoc_rpc": 0.30,
        "safe_paid_cpc_max": 0.05,
        "best_sources": ["Pinterest Ads", "Native Content Discovery"],
    },
}

BANNED_ARBITRAGE_CLAIMS = (
    "get approved instantly",
    "guaranteed approval",
    "earn $500/day",
    "100% risk-free",
    "miracle cure",
    "instant cash",
)


def calculate_arbitrage_economics(
    ad_spend_usd: float,
    paid_cpc_usd: float,
    mode: str = "display",
    estimated_rpm_usd: float = 18.0,
    pages_per_session: float = 1.6,
    rsoc_ctr_pct: float = 12.0,
    rsoc_rpc_usd: float = 0.45,
) -> dict[str, Any]:
    """Compute 2026 AdSense Display or RSOC Arbitrage unit economics, ROAS & break-even CPC."""
    spend = max(1.0, float(ad_spend_usd))
    cpc = max(0.005, float(paid_cpc_usd))
    pps = max(1.0, min(4.0, float(pages_per_session)))
    visitors = round(spend / cpc)
    pageviews = round(visitors * pps)

    if mode == "rsoc":
        rsoc_clicks = round(visitors * (max(0.1, rsoc_ctr_pct) / 100.0))
        gross_rev = round(rsoc_clicks * max(0.01, rsoc_rpc_usd), 2)
        break_even_cpc = round((max(0.1, rsoc_ctr_pct) / 100.0) * max(0.01, rsoc_rpc_usd), 4)
    else:
        gross_rev = round((pageviews / 1000.0) * max(0.5, estimated_rpm_usd), 2)
        break_even_cpc = round((pps * max(0.5, estimated_rpm_usd)) / 1000.0, 4)

    net_profit = round(gross_rev - spend, 2)
    roas_pct = round((gross_rev / spend) * 100.0, 1)

    if roas_pct >= 150.0:
        verdict = "🟢 SAFE TO SCALE (Clears 150%+ IVT buffer)"
    elif roas_pct >= 105.0:
        verdict = "🟡 THIN MARGIN (Optimize sub-IDs & raise dwell time before scaling)"
    else:
        verdict = "🔴 LOSS / HIGH RISK (Lower acquisition CPC or switch to higher-RPM vertical)"

    return {
        "mode": mode,
        "ad_spend_usd": spend,
        "paid_cpc_usd": cpc,
        "visitors_bought": visitors,
        "total_pageviews": pageviews,
        "gross_revenue_usd": gross_rev,
        "net_profit_usd": net_profit,
        "roas_pct": roas_pct,
        "break_even_cpc_usd": break_even_cpc,
        "verdict": verdict,
    }


def evaluate_arbitrage_compliance(
    ad_headline: str,
    landing_url: str,
    pages_per_session: float = 1.6,
    rsoc_terms_count: int = 4,
    rsoc_blocks_per_page: int = 1,
) -> dict[str, Any]:
    """Audit an arbitrage funnel against 2026 Google MFA, IVT & RSOC RAFs compliance rules."""
    issues: list[str] = []
    warnings: list[str] = []
    low_head = ad_headline.lower()

    for phrase in BANNED_ARBITRAGE_CLAIMS:
        if phrase in low_head:
            issues.append(f"Misrepresentation risk phrase in ad copy: '{phrase}'")

    if pages_per_session > 2.5:
        issues.append("MFA pagination trap risk: keep pages_per_session <= 2.5 (no forced multi-page slideshows).")

    if rsoc_blocks_per_page > 1:
        issues.append("2026 RSOC rule violation: max 1 Related Search block allowed per page.")

    if rsoc_terms_count > 5:
        issues.append("2026 RSOC rule violation: max 5 suggested search terms per block.")

    if "utm_source=" not in landing_url:
        warnings.append("Missing utm_source isolation parameter (required for sub-source IVT filtering).")

    if not landing_url.startswith("https://"):
        issues.append("Landing URL must use HTTPS.")

    return {
        "compliant": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
        "checklist_2026": [
            "Deploy Cloudflare Bot Fight / edge IP filtering before AdSense loads",
            "Use clean 1,200+ word bridge articles with high dwell time (no instant redirects)",
            "Monitor CTR per UTM sub-source; pause any placement > 5% CTR immediately",
            "Store Referrer Ad Creative text + URL mapping for SPN/RSOC transparency",
        ],
    }


def build_arbitrage_campaign_pack(
    site_id: str,
    vertical_key: str,
    topic: str,
    landing_url: str,
    traffic_source: str = "facebook",
    mode: str = "display",
) -> dict[str, Any]:
    """Generate a 2026-compliant Arbitrage Ad Pack with UTM isolation & soft-angle creatives."""
    v = ARBITRAGE_VERTICALS.get(vertical_key, ARBITRAGE_VERTICALS["home_solar_improvement"])
    clean_topic = topic.strip() or v["label"]
    base = landing_url.split("?")[0].rstrip("/")
    slug = "-".join(clean_topic.lower().split()[:5])

    creatives = []
    angles = [
        ("Cost & Breakdown Angle", f"2026 {clean_topic}: Real Costs, Specs & What to Know First"),
        ("Mistake-Prevention Angle", f"Before You Try {clean_topic}, Compare These 3 Trade-Offs"),
        ("Step-by-Step Visual Angle", f"How {clean_topic} Works in Practice (Complete Checklist)"),
    ]
    for idx, (angle_name, headline) in enumerate(angles, start=1):
        params = urlencode(
            {
                "utm_source": traffic_source.lower().replace(" ", "_"),
                "utm_medium": "paid_social" if "facebook" in traffic_source.lower() or "pinterest" in traffic_source.lower() else "native",
                "utm_campaign": slug,
                "utm_content": f"ad_{idx}_{vertical_key}",
            }
        )
        tagged_url = f"{base}?{params}"
        creatives.append(
            {
                "variant": idx,
                "angle": angle_name,
                "compliant_headline": headline[:68],
                "tagged_url": tagged_url,
            }
        )

    compliance = evaluate_arbitrage_compliance(creatives[0]["compliant_headline"], creatives[0]["tagged_url"])
    econ = calculate_arbitrage_economics(
        ad_spend_usd=50.0,
        paid_cpc_usd=v["safe_paid_cpc_max"] * 0.7,
        mode=mode,
        estimated_rpm_usd=v["typical_display_rpm"],
        rsoc_rpc_usd=v["typical_rsoc_rpc"],
    )

    storage.save_arbitrage_campaign(
        site_id=site_id,
        vertical_key=vertical_key,
        topic=clean_topic,
        traffic_source=traffic_source,
        mode=mode,
        ad_spend_usd=econ["ad_spend_usd"],
        projected_roas_pct=econ["roas_pct"],
        tagged_url=creatives[0]["tagged_url"],
    )

    return {
        "site_id": site_id,
        "vertical": v,
        "mode": mode,
        "traffic_source": traffic_source,
        "creatives": creatives,
        "sample_economics": econ,
        "compliance": compliance,
    }
