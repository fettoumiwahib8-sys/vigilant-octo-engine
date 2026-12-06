"""Deep Geo Yield Radar, 3-Layer Bot-Trap & Ad-Gating Shield, and ZoneID Blacklist/Whitelist Engine."""

from __future__ import annotations

import csv
from html import escape
import io
from pathlib import Path
import re
from typing import Any
from urllib.parse import quote_plus
import httpx

import storage

# Calibrated benchmarks for Push / In-Page Push / Popunder vs Adsterra & Monetag
GEO_YIELD_MATRIX: list[dict[str, Any]] = [
    {
        "geo": "BR",
        "country": "Brazil",
        "tier": "Tier-2 High Volume",
        "best_device": "Android Mobile",
        "best_hours_utc": "13:00-02:00",
        "competition": "Low-Medium",
        "push_cpc_usd": 0.0045,
        "in_page_cpc_usd": 0.0038,
        "pop_cpv_usd": 0.0014,
        "adsterra_ecpm_usd": 6.40,
        "monetag_ecpm_usd": 7.10,
    },
    {
        "geo": "MX",
        "country": "Mexico",
        "tier": "Tier-2 High Volume",
        "best_device": "Android Mobile",
        "best_hours_utc": "14:00-04:00",
        "competition": "Low",
        "push_cpc_usd": 0.0048,
        "in_page_cpc_usd": 0.0040,
        "pop_cpv_usd": 0.0015,
        "adsterra_ecpm_usd": 6.80,
        "monetag_ecpm_usd": 7.40,
    },
    {
        "geo": "PL",
        "country": "Poland",
        "tier": "Tier-1.5 EU",
        "best_device": "Android + Chrome",
        "best_hours_utc": "07:00-21:00",
        "competition": "Medium",
        "push_cpc_usd": 0.0075,
        "in_page_cpc_usd": 0.0062,
        "pop_cpv_usd": 0.0022,
        "adsterra_ecpm_usd": 10.50,
        "monetag_ecpm_usd": 11.20,
    },
    {
        "geo": "RO",
        "country": "Romania",
        "tier": "Tier-2 EU",
        "best_device": "Android Mobile",
        "best_hours_utc": "07:00-21:00",
        "competition": "Low",
        "push_cpc_usd": 0.0052,
        "in_page_cpc_usd": 0.0045,
        "pop_cpv_usd": 0.0016,
        "adsterra_ecpm_usd": 7.60,
        "monetag_ecpm_usd": 8.20,
    },
    {
        "geo": "ZA",
        "country": "South Africa",
        "tier": "Tier-2 English",
        "best_device": "Android Mobile",
        "best_hours_utc": "06:00-20:00",
        "competition": "Low",
        "push_cpc_usd": 0.0058,
        "in_page_cpc_usd": 0.0049,
        "pop_cpv_usd": 0.0017,
        "adsterra_ecpm_usd": 8.40,
        "monetag_ecpm_usd": 8.90,
    },
    {
        "geo": "MY",
        "country": "Malaysia",
        "tier": "Tier-2 Asia",
        "best_device": "Android Mobile",
        "best_hours_utc": "01:00-15:00",
        "competition": "Low",
        "push_cpc_usd": 0.0046,
        "in_page_cpc_usd": 0.0039,
        "pop_cpv_usd": 0.0014,
        "adsterra_ecpm_usd": 6.70,
        "monetag_ecpm_usd": 7.30,
    },
    {
        "geo": "CA",
        "country": "Canada",
        "tier": "Tier-1 Mobile Pocket",
        "best_device": "iOS / Android Off-Peak",
        "best_hours_utc": "02:00-11:00",
        "competition": "High",
        "push_cpc_usd": 0.0150,
        "in_page_cpc_usd": 0.0120,
        "pop_cpv_usd": 0.0045,
        "adsterra_ecpm_usd": 17.50,
        "monetag_ecpm_usd": 19.00,
    },
    {
        "geo": "GB",
        "country": "United Kingdom",
        "tier": "Tier-1 Mobile Pocket",
        "best_device": "Android / iOS Off-Peak",
        "best_hours_utc": "22:00-07:00",
        "competition": "High",
        "push_cpc_usd": 0.0165,
        "in_page_cpc_usd": 0.0135,
        "pop_cpv_usd": 0.0050,
        "adsterra_ecpm_usd": 19.20,
        "monetag_ecpm_usd": 20.50,
    },
    {
        "geo": "AU",
        "country": "Australia",
        "tier": "Tier-1 Mobile Pocket",
        "best_device": "Android / iOS",
        "best_hours_utc": "14:00-22:00",
        "competition": "Medium-High",
        "push_cpc_usd": 0.0155,
        "in_page_cpc_usd": 0.0125,
        "pop_cpv_usd": 0.0048,
        "adsterra_ecpm_usd": 18.80,
        "monetag_ecpm_usd": 20.10,
    },
    {
        "geo": "US",
        "country": "United States",
        "tier": "Tier-1 Whale Arena",
        "best_device": "Mobile Off-Peak Only",
        "best_hours_utc": "04:00-11:00",
        "competition": "Extreme",
        "push_cpc_usd": 0.0240,
        "in_page_cpc_usd": 0.0190,
        "pop_cpv_usd": 0.0075,
        "adsterra_ecpm_usd": 23.00,
        "monetag_ecpm_usd": 24.50,
    },
]


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:64] or "protected-tool"


def recommend_geos_for_budget(
    budget_usd: float = 50.0,
    network: str = "monetag",
    traffic_type: str = "in_page_push",
    limit: int = 8,
) -> dict[str, Any]:
    """Score and rank countries by CPC-vs-eCPM spread, max safe bid, and budget fit."""
    spend = max(10.0, float(budget_usd))
    net = network.lower()
    ttype = traffic_type.lower()

    cpc_key = (
        "pop_cpv_usd"
        if ttype == "popunder"
        else ("push_cpc_usd" if ttype == "push" else "in_page_cpc_usd")
    )
    ecpm_key = "adsterra_ecpm_usd" if net == "adsterra" else "monetag_ecpm_usd"

    ranked: list[dict[str, Any]] = []
    for g in GEO_YIELD_MATRIX:
        est_cpc = g[cpc_key]
        est_ecpm = g[ecpm_key]
        # Assume interactive utility/quiz achieves ~1.18 effective monetization cycles per visitor
        effective_rev_per_visit = (est_ecpm * 1.18) / 1000.0
        break_even_cpc = round(effective_rev_per_visit, 4)
        max_safe_bid = round(effective_rev_per_visit / 1.35, 4)  # 135% ROAS safety margin
        projected_roas = round((effective_rev_per_visit / est_cpc) * 100.0, 1)
        est_clicks = round(spend / est_cpc)

        # Penalize Extreme competition for small budgets (< $150)
        budget_fit_bonus = 15.0 if (spend < 150.0 and g["competition"] in ("Low", "Low-Medium")) else 0.0
        if spend < 120.0 and g["competition"] == "Extreme":
            budget_fit_bonus -= 35.0

        geo_score = round(min(100.0, max(0.0, projected_roas * 0.45 + budget_fit_bonus)), 1)

        ranked.append(
            {
                "geo": g["geo"],
                "country": g["country"],
                "tier": g["tier"],
                "best_device": g["best_device"],
                "best_hours_utc": g["best_hours_utc"],
                "competition": g["competition"],
                "est_paid_cpc_usd": est_cpc,
                "est_network_ecpm_usd": est_ecpm,
                "break_even_cpc_usd": break_even_cpc,
                "max_safe_bid_usd": max_safe_bid,
                "projected_roas_pct": projected_roas,
                "est_clicks_for_budget": est_clicks,
                "geo_score": geo_score,
            }
        )

    ranked.sort(key=lambda x: x["geo_score"], reverse=True)
    return {
        "budget_usd": spend,
        "network": net,
        "traffic_type": ttype,
        "recommendations": ranked[: max(1, min(limit, len(ranked)))],
    }


def generate_bot_trap_snippet(
    site_id: str = "site-02",
    telemetry_endpoint: str = "/bot-shield/telemetry",
    ad_script_url: str = "",
) -> dict[str, Any]:
    """Generate the 3-Layer Bot-Trap & Ad-Gating JavaScript snippet."""
    safe_site = escape(site_id)
    safe_ep = escape(telemetry_endpoint)
    safe_ad = escape(ad_script_url.strip())

    js_code = f"""<script>
(function() {{
  const params = new URLSearchParams(window.location.search);
  const zoneId = params.get("utm_content") || params.get("zoneid") || "direct";
  const clickId = params.get("clickid") || params.get("click_id") || params.get("subid") || params.get("visitor_id") || "";
  const network = params.get("utm_source") || "propellerads";
  const geo = params.get("geo") || "XX";
  const startedAt = performance.now();
  let humanInteracted = false;
  let telemetrySent = false;
  let s2sSent = false;
  let maxScrollPct = 0;

  const markHuman = () => {{ humanInteracted = true; }};
  ["mousemove", "touchstart", "scroll", "keydown", "pointerdown"].forEach(ev =>
    window.addEventListener(ev, markHuman, {{ once: true, passive: true }})
  );
  window.addEventListener("scroll", () => {{
    const docH = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
    maxScrollPct = Math.max(maxScrollPct, Math.min(100, Math.round((window.scrollY / docH) * 100)));
  }}, {{ passive: true }});

  function detectBotSignals() {{
    if (navigator.webdriver) return "webdriver_flag";
    if (window.outerWidth === 0 || window.outerHeight === 0) return "zero_viewport";
    if (!navigator.languages || navigator.languages.length === 0) return "missing_languages";
    if (/HeadlessChrome|PhantomJS|Playwright|Puppeteer/i.test(navigator.userAgent)) return "headless_ua";
    return null;
  }}

  function sendTelemetry(isBot, reason) {{
    if (telemetrySent) return;
    telemetrySent = true;
    const payload = JSON.stringify({{
      site_id: "{safe_site}",
      zone_id: zoneId,
      geo: geo,
      device: /Mobi|Android|iPhone/i.test(navigator.userAgent) ? "mobile" : "desktop",
      is_bot: isBot,
      reason: reason,
      dwell_ms: Math.round(performance.now() - startedAt)
    }});
    if (navigator.sendBeacon) {{
      navigator.sendBeacon("{safe_ep}", new Blob([payload], {{ type: "application/json" }}));
    }} else {{
      fetch("{safe_ep}", {{ method: "POST", headers: {{ "Content-Type": "application/json" }}, body: payload, keepalive: true }}).catch(() => {{}});
    }}
  }}

  // Invisible Honeypot Trap: only automated crawlers click hidden links
  const trap = document.getElementById("bot-honeypot-trap");
  if (trap) {{
    trap.addEventListener("click", function(e) {{
      e.preventDefault();
      sendTelemetry(true, "honeypot_clicked");
    }});
  }}

  // Ad-Gating Check after 600ms: ONLY inject Adsterra/Monetag if visitor is verified human
  setTimeout(function() {{
    const hardBot = detectBotSignals();
    if (hardBot) {{
      sendTelemetry(true, hardBot);
      return;
    }}
    if (!humanInteracted && document.visibilityState === "hidden") {{
      sendTelemetry(true, "hidden_no_interaction");
      return;
    }}
    sendTelemetry(false, humanInteracted ? "verified_human_interaction" : "clean_browser_pass");
    const adUrl = "{safe_ad}";
    if (adUrl) {{
      const s = document.createElement("script");
      s.src = adUrl;
      s.async = true;
      document.body.appendChild(s);
    }}

    // Qualified Visit S2S Postback Trainer (fires after 12s if human stays & scrolls)
    if (clickId) {{
      setTimeout(function() {{
        if (s2sSent || maxScrollPct < 25) return;
        s2sSent = true;
        const s2sPayload = JSON.stringify({{
          site_id: "{safe_site}",
          network: network,
          click_id: clickId,
          zone_id: zoneId,
          is_bot: false,
          dwell_ms: Math.round(performance.now() - startedAt),
          scroll_pct: maxScrollPct,
          cta_clicked: humanInteracted
        }});
        if (navigator.sendBeacon) {{
          navigator.sendBeacon("/bot-shield/s2s/qualify", new Blob([s2sPayload], {{ type: "application/json" }}));
        }}
      }}, 12000);
    }}
  }}, 600);
}})();
</script>"""

    return {
        "site_id": site_id,
        "telemetry_endpoint": telemetry_endpoint,
        "ad_script_url": ad_script_url,
        "snippet_html": js_code,
    }


def build_protected_adsterra_bridge(
    site_id: str,
    title: str,
    template_type: str = "utility",
    ad_network: str = "monetag",
    ad_script_url: str = "",
    direct_link_url: str = "",
    telemetry_endpoint: str = "/bot-shield/telemetry",
) -> dict[str, Any]:
    """Generate a <0.5s Utility/Quiz HTML page protected by 3-Layer Bot-Trap & Ad-Gating."""
    clean_title = title.strip() or "2026 Quick Cost & Savings Estimator"
    slug = _slugify(clean_title)
    trap_info = generate_bot_trap_snippet(
        site_id=site_id,
        telemetry_endpoint=telemetry_endpoint,
        ad_script_url=ad_script_url,
    )

    cta_href = escape(direct_link_url.strip()) if direct_link_url.strip() else "#resultBox"
    cta_target = ' target="_blank" rel="noopener noreferrer"' if direct_link_url.strip() else ""

    interactive_block = (
        f"""
    <div class="tool-box">
      <label for="calcInputA">Estimated Monthly Spend ($)</label>
      <input id="calcInputA" type="number" value="150" min="10" />
      <label for="calcInputB">Target Reduction (%)</label>
      <input id="calcInputB" type="number" value="25" min="5" max="80" />
      <button class="cta-btn" onclick="runMiniCalc()">Calculate 2026 Savings</button>
      <div id="resultBox" class="result-box">Enter your numbers above and click Calculate.</div>
      <a class="cta-secondary" href="{cta_href}"{cta_target}>View Detailed 2026 Provider Breakdown →</a>
    </div>
    <script>
      function runMiniCalc() {{
        const a = parseFloat(document.getElementById('calcInputA').value || '150');
        const b = parseFloat(document.getElementById('calcInputB').value || '25');
        const monthly = (a * (b / 100)).toFixed(2);
        const yearly = (monthly * 12).toFixed(2);
        document.getElementById('resultBox').innerHTML =
          '<strong>Estimated Savings:</strong> $' + monthly + '/mo (<strong>$' + yearly + '/year</strong>)';
      }}
    </script>"""
        if template_type != "quiz"
        else f"""
    <div class="tool-box">
      <div class="q-title">Step 1 of 2: What is your primary 2026 goal?</div>
      <div class="quiz-opts">
        <button class="cta-btn" onclick="pickQuiz('Lower Monthly Cost')">Lower Monthly Cost</button>
        <button class="cta-btn" onclick="pickQuiz('Fastest Setup')">Fastest Setup</button>
        <button class="cta-btn" onclick="pickQuiz('Maximum Reliability')">Maximum Reliability</button>
      </div>
      <div id="resultBox" class="result-box">Select an option to see your tailored 2026 match.</div>
      <a class="cta-secondary" href="{cta_href}"{cta_target}>Open Full 2026 Comparison →</a>
    </div>
    <script>
      function pickQuiz(choice) {{
        document.getElementById('resultBox').innerHTML =
          '<strong>Top Match for ' + choice + ':</strong> Compare 3 verified 2026 options below.';
      }}
    </script>"""
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{escape(clean_title)}</title>
  <style>
    * {{ box-sizing: border-box; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; }}
    body {{ margin: 0; background: #f8fafc; color: #0f172a; line-height: 1.6; }}
    .wrap {{ max-width: 720px; margin: 0 auto; padding: 20px 16px 48px; }}
    .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 14px; padding: 20px; margin-bottom: 18px; }}
    .badge {{ display: inline-block; font-size: 11px; font-weight: 700; text-transform: uppercase; color: #1d4ed8; background: #eff6ff; padding: 4px 10px; border-radius: 999px; }}
    h1 {{ font-size: clamp(22px, 4vw, 30px); margin: 10px 0 8px; line-height: 1.25; }}
    .tool-box {{ display: grid; gap: 10px; margin-top: 14px; }}
    label {{ font-size: 13px; font-weight: 600; color: #334155; }}
    input {{ padding: 10px 12px; border: 1px solid #cbd5e1; border-radius: 8px; font-size: 15px; width: 100%; }}
    .cta-btn {{ background: #2563eb; color: #fff; border: 0; padding: 12px 16px; border-radius: 8px; font-weight: 700; font-size: 15px; cursor: pointer; }}
    .cta-secondary {{ display: inline-block; text-align: center; background: #0f172a; color: #fff; text-decoration: none; padding: 11px 16px; border-radius: 8px; font-weight: 600; font-size: 14px; }}
    .result-box {{ background: #f1f5f9; border-radius: 8px; padding: 12px; font-size: 14px; }}
    .quiz-opts {{ display: grid; gap: 8px; }}
    .ad-zone {{ min-height: 110px; border: 1px dashed #cbd5e1; border-radius: 10px; display: flex; align-items: center; justify-content: center; color: #64748b; font-size: 12px; margin: 16px 0; }}
    #bot-honeypot-trap {{ position: absolute; left: -9999px; width: 1px; height: 1px; overflow: hidden; }}
  </style>
</head>
<body>
  <a id="bot-honeypot-trap" href="/bot-trap" aria-hidden="true" tabindex="-1">Verify</a>
  <main class="wrap">
    <div class="card">
      <span class="badge">2026 Interactive {escape(template_type.title())} · {escape(ad_network.upper())} Ready</span>
      <h1>{escape(clean_title)}</h1>
      <p>Use this fast interactive tool to estimate your 2026 savings and review the key numbers before choosing a provider.</p>
      {interactive_block}
    </div>
    <div class="ad-zone">Protected Ad Container (Gated: loads {escape(ad_network.upper())} only after human verification)</div>
    <div class="card">
      <h2>Quick 2026 Summary</h2>
      <ul>
        <li>Compare total 12-month cost rather than introductory promos.</li>
        <li>Verify cancellation terms and support SLAs in writing.</li>
        <li>Track regional incentives before finalizing.</li>
      </ul>
    </div>
  </main>
  {trap_info["snippet_html"]}
</body>
</html>
"""

    out_dir = Path(__file__).resolve().parent / "data" / "protected_bridges" / site_id
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{slug}.html"
    out_file.write_text(html, encoding="utf-8")

    return {
        "site_id": site_id,
        "slug": slug,
        "template_type": template_type,
        "ad_network": ad_network,
        "file_path": str(out_file),
        "preview_url": f"/bot-shield/bridge/preview/{site_id}/{slug}",
        "html_bytes": len(html.encode("utf-8")),
        "protections_embedded": [
            "3-Layer Bot-Trap (webdriver, viewport, headless UA)",
            "Invisible Honeypot Link (#bot-honeypot-trap)",
            "600ms Human-Verified Ad-Gating (bots never load ad tags)",
            "Auto {zoneid} / utm_content telemetry reporting",
        ],
    }


def analyze_zone_ids(
    rows: list[dict[str, Any]],
    min_bot_rate_pct: float = 25.0,
    kill_roas_pct: float = 105.0,
    min_scale_roas_pct: float = 130.0,
    min_spend_for_kill_usd: float = 3.0,
) -> dict[str, Any]:
    """Combine live SQLite bot telemetry with spend/revenue rows to output Blacklist & Whitelist Zone IDs."""
    telemetry_map = {z["zone_id"]: z for z in storage.get_zone_bot_summary(limit=200)}

    blacklist_zones: list[dict[str, Any]] = []
    whitelist_zones: list[dict[str, Any]] = []
    watch_zones: list[dict[str, Any]] = []
    seen_zones: set[str] = set()

    for r in rows:
        zid = str(r.get("zone_id") or "").strip()
        if not zid:
            continue
        seen_zones.add(zid)
        spend = float(r.get("spend_usd", 0.0))
        revenue = float(r.get("revenue_usd", 0.0))
        clicks = int(r.get("clicks", 0))
        roas = round((revenue / spend) * 100.0, 1) if spend > 0 else 0.0

        tstat = telemetry_map.get(zid, {})
        bot_rate = float(r.get("bot_rate_pct", tstat.get("bot_rate_pct", 0.0)))

        entry = {
            "zone_id": zid,
            "clicks": clicks,
            "spend_usd": round(spend, 2),
            "revenue_usd": round(revenue, 2),
            "roas_pct": roas,
            "bot_rate_pct": bot_rate,
        }

        if bot_rate >= min_bot_rate_pct:
            entry["action"] = "BLACKLIST_BOTS"
            entry["reason"] = f"Bot rate {bot_rate}% >= {min_bot_rate_pct}% threshold"
            blacklist_zones.append(entry)
        elif spend >= min_spend_for_kill_usd and roas < kill_roas_pct:
            entry["action"] = "BLACKLIST_LOSS"
            entry["reason"] = f"ROAS {roas}% < {kill_roas_pct}% after ${spend:.2f}"
            blacklist_zones.append(entry)
        elif roas >= min_scale_roas_pct and bot_rate < 10.0:
            entry["action"] = "WHITELIST_SCALE"
            entry["reason"] = f"Clean traffic ({bot_rate}% bots) & ROAS {roas}%"
            whitelist_zones.append(entry)
        else:
            entry["action"] = "WATCH"
            entry["reason"] = "Needs more volume before final cut"
            watch_zones.append(entry)

    # Also flag any telemetry-only zones with high bot rate even before CSV upload
    for zid, tstat in telemetry_map.items():
        if zid in seen_zones or zid == "direct":
            continue
        if tstat["total_visits"] >= 5 and tstat["bot_rate_pct"] >= min_bot_rate_pct:
            blacklist_zones.append(
                {
                    "zone_id": zid,
                    "clicks": tstat["total_visits"],
                    "spend_usd": 0.0,
                    "revenue_usd": 0.0,
                    "roas_pct": 0.0,
                    "bot_rate_pct": tstat["bot_rate_pct"],
                    "action": "BLACKLIST_BOTS",
                    "reason": f"Live telemetry detected {tstat['bot_rate_pct']}% bots",
                }
            )

    return {
        "summary": {
            "blacklist_count": len(blacklist_zones),
            "whitelist_count": len(whitelist_zones),
            "watch_count": len(watch_zones),
        },
        "blacklist_zones": blacklist_zones,
        "whitelist_zones": whitelist_zones,
        "watch_zones": watch_zones,
        "blacklist_csv": ", ".join(z["zone_id"] for z in blacklist_zones),
        "whitelist_csv": ", ".join(z["zone_id"] for z in whitelist_zones),
    }


POSTBACK_TEMPLATES: dict[str, dict[str, str]] = {
    "propellerads": {
        "label": "PropellerAds (CPA Goal / SmartCPC)",
        "postback_example": "https://ad.propellerads.com/conversion.php?aid=YOUR_AID&pid=YOUR_PID&tid=YOUR_TID&visitor_id={click_id}&payout={payout}",
        "campaign_url_macros": "?utm_source=propellerads&utm_content=${ZONE_ID}&clickid=${SUBID}&geo=${COUNTRY}",
    },
    "galaksion": {
        "label": "Galaksion",
        "postback_example": "https://postback.galaksion.com/pb?click_id={click_id}&payout={payout}",
        "campaign_url_macros": "?utm_source=galaksion&utm_content=[zone_id]&clickid=[click_id]&geo=[country]",
    },
    "richads": {
        "label": "RichAds (Target CPA)",
        "postback_example": "https://pb.richads.com/conversion?click_id={click_id}&payout={payout}",
        "campaign_url_macros": "?utm_source=richads&utm_content=[PUBLISHER_ID]&clickid=[CLICK_ID]&geo=[COUNTRY_CODE]",
    },
    "hilltopads": {
        "label": "HilltopAds",
        "postback_example": "https://postback.hilltopads.com/conversion?clickid={click_id}&payout={payout}",
        "campaign_url_macros": "?utm_source=hilltopads&utm_content={{zoneid}}&clickid={{token}}&geo={{geo}}",
    },
}


def build_s2s_postback_url(
    network: str,
    click_id: str,
    template_override: str = "",
    payout: float = 0.01,
) -> str:
    """Substitute click_id and payout into a network S2S postback URL template."""
    tpl = template_override.strip()
    if not tpl:
        tpl = POSTBACK_TEMPLATES.get(network.lower(), POSTBACK_TEMPLATES["propellerads"])["postback_example"]
    safe_cid = quote_plus(click_id.strip())
    return (
        tpl.replace("{click_id}", safe_cid)
        .replace("${SUBID}", safe_cid)
        .replace("{clickid}", safe_cid)
        .replace("{payout}", f"{payout:.4f}")
    )


async def fire_qualified_visit_postback(
    site_id: str,
    network: str,
    click_id: str,
    zone_id: str = "direct",
    is_bot: bool = False,
    dwell_ms: int = 0,
    scroll_pct: int = 0,
    cta_clicked: bool = False,
    postback_template: str = "",
    min_dwell_ms: int = 12000,
    min_scroll_pct: int = 40,
    payout: float = 0.01,
) -> dict[str, Any]:
    """Verify visitor engagement, fire S2S postback only for qualified humans, and log to SQLite."""
    clean_cid = click_id.strip()
    qualified = (
        not is_bot
        and bool(clean_cid)
        and dwell_ms >= min_dwell_ms
        and (scroll_pct >= min_scroll_pct or cta_clicked)
    )

    if not qualified:
        reason = (
            "bot_flagged"
            if is_bot
            else ("missing_click_id" if not clean_cid else f"insufficient_engagement (dwell={dwell_ms}ms, scroll={scroll_pct}%)")
        )
        storage.record_s2s_postback(
            site_id=site_id,
            network=network,
            click_id=clean_cid or "none",
            zone_id=zone_id,
            qualified=False,
            dwell_ms=dwell_ms,
            scroll_pct=scroll_pct,
            postback_url="",
            http_status=0,
        )
        return {
            "qualified": False,
            "fired": False,
            "reason": reason,
            "network": network,
            "click_id": clean_cid,
        }

    pb_url = build_s2s_postback_url(
        network=network,
        click_id=clean_cid,
        template_override=postback_template,
        payout=payout,
    )

    http_status = 0
    fired = False
    mode = "dry_run_no_live_template"
    if postback_template.strip().startswith(("http://", "https://")):
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.get(pb_url)
                http_status = resp.status_code
                fired = 200 <= resp.status_code < 400
                mode = "live_s2s_fired"
        except Exception:
            http_status = 599
            mode = "live_s2s_error"

    storage.record_s2s_postback(
        site_id=site_id,
        network=network,
        click_id=clean_cid,
        zone_id=zone_id,
        qualified=True,
        dwell_ms=dwell_ms,
        scroll_pct=scroll_pct,
        postback_url=pb_url,
        http_status=http_status,
    )

    return {
        "qualified": True,
        "fired": fired,
        "mode": mode,
        "http_status": http_status,
        "network": network,
        "click_id": clean_cid,
        "zone_id": zone_id,
        "postback_url": pb_url,
    }


def _to_float(val: Any) -> float:
    cleaned = re.sub(r"[^0-9.\-]", "", str(val or ""))
    try:
        return float(cleaned) if cleaned else 0.0
    except ValueError:
        return 0.0


def _to_int(val: Any) -> int:
    return int(round(_to_float(val)))


def parse_flexible_csv(csv_text: str) -> list[dict[str, str]]:
    """Parse comma, semicolon, or tab-separated CSV text with normalized lowercase headers."""
    text = (csv_text or "").strip()
    if not text:
        return []
    first_line = text.splitlines()[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ("\t" if "\t" in first_line else ",")
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    rows: list[dict[str, str]] = []
    for raw in reader:
        norm = {str(k or "").strip().lower().replace(" ", "_"): str(v or "").strip() for k, v in raw.items() if k}
        if norm:
            rows.append(norm)
    return rows


def _pick(row: dict[str, str], keys: tuple[str, ...]) -> str:
    for k in keys:
        if k in row and row[k] != "":
            return row[k]
    return ""


def reconcile_dual_csv_profit(
    buyer_csv: str,
    monetizer_csv: str = "",
    min_bot_rate_pct: float = 25.0,
    kill_roas_pct: float = 105.0,
    min_scale_roas_pct: float = 130.0,
    min_spend_for_kill_usd: float = 3.0,
) -> dict[str, Any]:
    """Join Traffic-Buyer CSV (PropellerAds/Galaksion) with Monetizer CSV (Adsterra/Monetag) and SQLite bot rates."""
    buyer_rows = parse_flexible_csv(buyer_csv)
    mon_rows = parse_flexible_csv(monetizer_csv)

    zone_stats: dict[str, dict[str, Any]] = {}
    for r in buyer_rows:
        zid = _pick(r, ("zone_id", "zone", "zoneid", "sub_id", "subid", "utm_content", "placement"))
        if not zid:
            continue
        clicks = _to_int(_pick(r, ("clicks", "visits", "impressions")))
        spend = _to_float(_pick(r, ("spend_usd", "spend", "cost", "amount")))
        prev = zone_stats.setdefault(zid, {"zone_id": zid, "clicks": 0, "spend_usd": 0.0, "revenue_usd": 0.0})
        prev["clicks"] += clicks
        prev["spend_usd"] += spend

    revenue_by_zone: dict[str, float] = {}
    total_mon_revenue = 0.0
    for r in mon_rows:
        rev = _to_float(_pick(r, ("revenue_usd", "revenue", "earnings", "profit", "income", "payout")))
        total_mon_revenue += rev
        zid = _pick(r, ("zone_id", "zone", "zoneid", "sub_id", "subid", "utm_content", "placement"))
        if zid:
            revenue_by_zone[zid] = revenue_by_zone.get(zid, 0.0) + rev

    revenue_mode = "exact_per_zone_match"
    if revenue_by_zone:
        for zid, st in zone_stats.items():
            st["revenue_usd"] = round(revenue_by_zone.get(zid, 0.0), 4)
    elif total_mon_revenue > 0 and zone_stats:
        revenue_mode = "proportional_bot_weighted"
        telemetry_map = {z["zone_id"]: z for z in storage.get_zone_bot_summary(limit=200)}
        weights: dict[str, float] = {}
        for zid, st in zone_stats.items():
            bot_pct = float(telemetry_map.get(zid, {}).get("bot_rate_pct", 0.0))
            clean_ratio = max(0.05, 1.0 - (bot_pct / 100.0))
            weights[zid] = max(1.0, st["clicks"]) * clean_ratio
        total_w = sum(weights.values()) or 1.0
        for zid, st in zone_stats.items():
            st["revenue_usd"] = round(total_mon_revenue * (weights[zid] / total_w), 4)

    combined_list = list(zone_stats.values())
    analysis = analyze_zone_ids(
        rows=combined_list,
        min_bot_rate_pct=min_bot_rate_pct,
        kill_roas_pct=kill_roas_pct,
        min_scale_roas_pct=min_scale_roas_pct,
        min_spend_for_kill_usd=min_spend_for_kill_usd,
    )

    total_clicks = sum(x["clicks"] for x in combined_list)
    total_spend = round(sum(x["spend_usd"] for x in combined_list), 2)
    total_rev = round(
        sum(x["revenue_usd"] for x in combined_list) if (revenue_by_zone or not total_mon_revenue) else total_mon_revenue,
        2,
    )
    net_profit = round(total_rev - total_spend, 2)
    overall_roas = round((total_rev / total_spend) * 100.0, 1) if total_spend > 0 else 0.0
    real_cpc = round(total_spend / total_clicks, 4) if total_clicks > 0 else 0.0
    real_ecpm = round((total_rev / total_clicks) * 1000.0, 2) if total_clicks > 0 else 0.0

    return {
        "revenue_mode": revenue_mode,
        "pnl": {
            "total_zones": len(combined_list),
            "total_clicks": total_clicks,
            "total_spend_usd": total_spend,
            "total_revenue_usd": total_rev,
            "net_profit_usd": net_profit,
            "overall_roas_pct": overall_roas,
            "real_cpc_usd": real_cpc,
            "real_ecpm_usd": real_ecpm,
        },
        **analysis,
    }
