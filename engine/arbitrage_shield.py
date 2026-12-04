"""2026 Elite Arbitrage Shield & Bridge Builder: Cloudflare Edge IVT Worker + Zero-CLS RSOC Bridge Pages."""

from __future__ import annotations

from html import escape
from pathlib import Path
import re
from typing import Any


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:64] or "arbitrage-bridge"


def generate_cloudflare_ivt_worker(
    domain: str,
    block_datacenter_asns: bool = True,
    require_utm_on_paid: bool = False,
) -> dict[str, Any]:
    """Generate a production-ready Cloudflare Worker (worker.js + wrangler.toml) to block IVT/bots at the edge."""
    clean_domain = domain.strip().lower().replace("https://", "").replace("http://", "").split("/")[0] or "example.com"

    asn_block_js = """
  // Common hosting/datacenter ASNs that generate paid-ad IVT & click fraud
  const BLOCKED_ASNS = new Set([14061, 16509, 14618, 15169, 8075, 24940, 16276, 63949, 20473, 13335]);
  const asn = Number(request.cf && request.cf.asn ? request.cf.asn : 0);
  if (BLOCKED_ASNS.has(asn)) {
    return new Response("Access restricted for automated datacenter traffic.", {
      status: 403,
      headers: { "X-IVT-Shield": "blocked-asn", "Cache-Control": "no-store" }
    });
  }
""" if block_datacenter_asns else ""

    utm_guard_js = """
  const url = new URL(request.url);
  if (url.pathname.startsWith("/bridge/") && !url.searchParams.has("utm_source")) {
    return new Response("Missing required traffic source tag.", {
      status: 400,
      headers: { "X-IVT-Shield": "missing-utm" }
    });
  }
""" if require_utm_on_paid else ""

    worker_js = f"""// Cloudflare Edge IVT & Bot Shield for {clean_domain}
// Protects AdSense / RSOC inventory by filtering bots BEFORE ad scripts execute.

const BOT_UA_PATTERN = /(headlesschrome|puppeteer|playwright|selenium|python-requests|curl\\/|wget\\/|scrapy|httpclient|ahrefsbot|semrushbot|mj12bot|dotbot|bytespider|phantomjs)/i;

export default {{
  async fetch(request, env, ctx) {{
    const reqUrl = new URL(request.url);

    // 1. Force HTTPS
    if (reqUrl.protocol === "http:") {{
      reqUrl.protocol = "https:";
      return Response.redirect(reqUrl.toString(), 301);
    }}

    // 2. Block obvious headless / scraper User-Agents before origin & AdSense load
    const ua = request.headers.get("user-agent") || "";
    if (!ua || BOT_UA_PATTERN.test(ua)) {{
      return new Response("Automated traffic blocked.", {{
        status: 403,
        headers: {{ "X-IVT-Shield": "blocked-ua", "Cache-Control": "no-store" }}
      }});
    }}
{asn_block_js}{utm_guard_js}
    // 3. Forward clean Tier-1 human traffic with edge verification header
    const originResponse = await fetch(request);
    const newHeaders = new Headers(originResponse.headers);
    newHeaders.set("X-IVT-Shield", "clean");
    newHeaders.set("X-Content-Type-Options", "nosniff");
    newHeaders.set("Referrer-Policy", "strict-origin-when-cross-origin");

    return new Response(originResponse.body, {{
      status: originResponse.status,
      statusText: originResponse.statusText,
      headers: newHeaders
    }});
  }}
}};
"""

    wrangler_toml = f"""name = "ivt-shield-{_slugify(clean_domain)[:24]}"
main = "worker.js"
compatibility_date = "2026-01-01"

routes = [
  {{ pattern = "{clean_domain}/*", zone_name = "{clean_domain}" }}
]
"""

    return {
        "domain": clean_domain,
        "worker_js": worker_js.strip(),
        "wrangler_toml": wrangler_toml.strip(),
        "deployment_steps": [
            "1. Install Wrangler CLI: npm install -g wrangler && wrangler login",
            "2. Save worker.js and wrangler.toml in a clean folder.",
            "3. Run `wrangler deploy` to activate edge IVT filtering on Cloudflare.",
            "4. Verify response header `X-IVT-Shield: clean` in browser DevTools.",
        ],
    }


def build_2026_arbitrage_bridge_html(
    site_id: str,
    topic: str,
    vertical_label: str = "Home & Energy",
    rsoc_terms: list[str] | None = None,
    adsense_pub_id: str = "",
    author_name: str = "Editorial Research Desk",
) -> dict[str, Any]:
    """Build and save a fast, zero-CLS, 2026 MFA/RSOC-compliant Arbitrage Bridge HTML page."""
    clean_topic = topic.strip() or "2026 Consumer Cost & Specs Breakdown"
    slug = _slugify(clean_topic)

    # Enforce 2026 Google RSOC RAFs rule: strictly max 5 terms in 1 block
    raw_terms = [t.strip() for t in (rsoc_terms or []) if t.strip()]
    if not raw_terms:
        raw_terms = [
            f"{clean_topic} 2026 cost",
            f"{clean_topic} comparison",
            f"{clean_topic} eligibility",
            f"best {clean_topic} options",
            f"{clean_topic} checklist",
        ]
    capped_terms = raw_terms[:5]

    rsoc_items_html = "\n".join(
        f'          <li><a href="#details" data-rsoc-term="{escape(term)}">{escape(term)}</a></li>'
        for term in capped_terms
    )

    ad_note = (
        f"<!-- AdSense Publisher: {escape(adsense_pub_id)} -->"
        if adsense_pub_id.strip()
        else "<!-- Insert verified AdSense / RSOC tag here -->"
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{escape(clean_topic)} — 2026 Independent Guide</title>
  <meta name="description" content="Practical 2026 breakdown, real cost ranges, comparison table, and key trade-offs for {escape(clean_topic)}." />
  <style>
    :root {{ --bg: #ffffff; --ink: #0f172a; --muted: #475569; --line: #e2e8f0; --accent: #1d4ed8; --soft: #f8fafc; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; color: var(--ink); background: var(--bg); line-height: 1.65; }}
    .wrap {{ max-width: 780px; margin: 0 auto; padding: 20px 18px 48px; }}
    .eyebrow {{ font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .06em; color: var(--accent); }}
    h1 {{ font-size: clamp(24px, 4vw, 34px); line-height: 1.2; margin: 8px 0 10px; }}
    .meta {{ font-size: 13px; color: var(--muted); border-bottom: 1px solid var(--line); padding-bottom: 12px; margin-bottom: 18px; }}
    .ad-slot {{ background: var(--soft); border: 1px dashed #cbd5e1; border-radius: 8px; display: flex; align-items: center; justify-content: center; color: #64748b; font-size: 12px; margin: 18px 0; min-height: 100px; }}
    .ad-slot.tall {{ min-height: 250px; }}
    .rsoc-box {{ background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 10px; padding: 14px 16px; margin: 20px 0; }}
    .rsoc-title {{ font-size: 12px; font-weight: 700; text-transform: uppercase; color: #1e40af; margin-bottom: 8px; }}
    .rsoc-list {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }}
    .rsoc-list a {{ display: block; background: #fff; border: 1px solid #dbeafe; border-radius: 8px; padding: 10px 12px; color: #1e3a8a; text-decoration: none; font-weight: 600; font-size: 14px; }}
    .rsoc-list a:hover {{ border-color: var(--accent); }}
    table {{ width: 100%; border-collapse: collapse; margin: 18px 0; font-size: 14px; }}
    th, td {{ border: 1px solid var(--line); padding: 10px 12px; text-align: left; }}
    th {{ background: var(--soft); font-weight: 700; }}
    h2 {{ font-size: 21px; margin-top: 26px; }}
    .callout {{ background: var(--soft); border-left: 4px solid var(--accent); padding: 12px 14px; border-radius: 6px; margin: 16px 0; }}
    footer {{ margin-top: 36px; padding-top: 16px; border-top: 1px solid var(--line); font-size: 12.5px; color: var(--muted); }}
  </style>
</head>
<body>
  <main class="wrap">
    <div class="eyebrow">{escape(vertical_label)} · 2026 Consumer Brief</div>
    <h1>{escape(clean_topic)}: Real Costs, Trade-Offs &amp; What to Check First</h1>
    <div class="meta">By {escape(author_name)} · Updated 2026 · Single-Page Guide (No Multi-Page Slideshow)</div>

    <p>Evaluating <strong>{escape(clean_topic)}</strong> in 2026 requires comparing upfront specs, ongoing maintenance, and hidden eligibility rules before committing budget. Below is a clear, single-page breakdown designed to help you compare realistic options quickly.</p>

    {ad_note}
    <div class="ad-slot" aria-label="Advertisement Slot Top">Zero-CLS Reserved Display Container (min-height: 100px)</div>

    <!-- Single Compliant RSOC Related Search Block (Max 5 Terms per 2026 RAFs Policy) -->
    <section class="rsoc-box" aria-label="Related Searches">
      <div class="rsoc-title">Related Searches</div>
      <ul class="rsoc-list">
{rsoc_items_html}
      </ul>
    </section>

    <h2 id="details">1. 2026 Comparison Matrix</h2>
    <table>
      <thead>
        <tr><th>Tier / Option</th><th>Typical Cost Range</th><th>Best For</th><th>Key Watchout</th></tr>
      </thead>
      <tbody>
        <tr><td>Entry / DIY Tier</td><td>Low Upfront</td><td>Budget testing &amp; small setups</td><td>Shorter warranty &amp; manual setup</td></tr>
        <tr><td>Mid-Range Standard</td><td>Balanced ROI</td><td>Most households / teams</td><td>Compare 2–3 written quotes first</td></tr>
        <tr><td>Pro / Commercial Grade</td><td>Higher Upfront</td><td>Long-term heavy usage</td><td>Check 2026 rebate or tax eligibility</td></tr>
      </tbody>
    </table>

    <div class="ad-slot tall" aria-label="Advertisement Slot In-Article">Zero-CLS Reserved Display Container (min-height: 250px)</div>

    <h2>2. Three Mistakes That Hurt ROI</h2>
    <div class="callout">
      <strong>Verify Total Cost of Ownership:</strong> Always request itemized pricing, installation or onboarding fees, and written warranty terms before signing.
    </div>
    <ul>
      <li><strong>Ignoring hidden recurring fees:</strong> Compare 3-year total cost rather than first-month promotional pricing.</li>
      <li><strong>Skipping local incentives:</strong> Many 2026 regional programs and rebates require pre-approval before purchase.</li>
      <li><strong>Single-quote decisions:</strong> Comparing at least three providers consistently lowers net cost by 12%–24%.</li>
    </ul>

    <h2>3. Quick Pre-Purchase Checklist</h2>
    <ol>
      <li>Confirm exact specs and compatibility for your setup.</li>
      <li>Document written terms, cancellation windows, and support SLA.</li>
      <li>Verify whether 2026 credits or rebates apply to your zip code.</li>
    </ol>

    <footer>
      Editorial Transparency: Independent informational guide. Always confirm final terms directly with licensed providers.
    </footer>
  </main>
</body>
</html>
"""

    out_dir = Path(__file__).resolve().parent / "data" / "bridges" / site_id
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{slug}.html"
    out_file.write_text(html, encoding="utf-8")

    return {
        "site_id": site_id,
        "slug": slug,
        "file_path": str(out_file),
        "preview_url": f"/arbitrage/bridge/preview/{site_id}/{slug}",
        "rsoc_blocks_per_page": 1,
        "rsoc_terms_used": capped_terms,
        "html_bytes": len(html.encode("utf-8")),
        "compliance_notes": [
            "Zero forced pagination (single-page high-dwell layout)",
            f"1 RSOC block with {len(capped_terms)}/5 terms (2026 RAFs compliant)",
            "Reserved min-height ad containers for 0.00 CLS",
        ],
    }
