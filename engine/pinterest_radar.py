"""Pinterest Beast Brain: Trend & Visual-Intent Radar, Multi-Account API v5 Publisher, and Winner Analyzer."""

import asyncio
import base64
from datetime import datetime, timezone
from email.utils import format_datetime
import hashlib
import os
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from xml.sax.saxutils import escape
import httpx

from distributor import build_social_promo_pack
from media import fetch_and_build_pinterest_pin
from miner import mine_longtail_keywords
from publisher import upload_pin_jpeg
from radar import google_news_rss, scan_super_radar
from research import search_live_web
from sites import SiteConfig
import storage

PINTEREST_API_BASE = "https://api.pinterest.com/v5"
PINS_DIR = Path(__file__).resolve().parent / "data" / "pins"

VISUAL_INTENT_BOOSTERS = (
    "ideas", "checklist", "guide", "setup", "tips", "best", "how to",
    "comparison", "2026", "design", "diy", "routine", "plan", "hacks",
)


def _resolve_pinterest_token(site: SiteConfig) -> str:
    """Resolve Pinterest OAuth token from SiteConfig or env secret (PINTEREST_TOKEN_SITE_01)."""
    if site.pinterest_access_token:
        return site.pinterest_access_token
    env_key = f"PINTEREST_TOKEN_{site.site_id.upper().replace('-', '_')}"
    return os.getenv(env_key, "")


def _select_board(site: SiteConfig, keyword: str) -> tuple[str, str]:
    """Select the best matching Pinterest board (board_id, board_name) for a keyword."""
    if not site.pinterest_boards:
        return site.pinterest_board_id, "default"

    kw_tokens = set(re.findall(r"[a-z0-9]+", keyword.lower()))
    best_board = site.pinterest_boards[0]
    best_score = -1

    for board in site.pinterest_boards:
        topics = board.get("topics") or []
        topic_tokens = set()
        for t in topics:
            topic_tokens.update(re.findall(r"[a-z0-9]+", str(t).lower()))
        overlap = len(kw_tokens & topic_tokens)
        if overlap > best_score and board.get("board_id"):
            best_score = overlap
            best_board = board

    board_id = str(best_board.get("board_id") or site.pinterest_board_id)
    board_name = str(best_board.get("board_name") or "default")
    return board_id, board_name


def build_pin_destination_url(base_url: str, keyword: str, board_name: str, style: str) -> str:
    """Inject UTM tracking parameters into the Pin destination URL."""
    parts = urlsplit(base_url)
    query_items = dict(parse_qsl(parts.query, keep_blank_values=True))
    campaign = re.sub(r"[^a-z0-9]+", "-", keyword.lower()).strip("-")[:50] or "evergreen"
    board_slug = re.sub(r"[^a-z0-9]+", "-", board_name.lower()).strip("-")[:30] or "default"
    query_items.update(
        {
            "utm_source": "pinterest",
            "utm_medium": "organic",
            "utm_campaign": campaign,
            "utm_content": f"{style}-{board_slug}",
        }
    )
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query_items), parts.fragment))


async def build_pin_seo_description(keyword: str, caption: str, site_id: str) -> str:
    """Mine 3-4 longtail keywords and prepend them to the Pin description for Pinterest SEO."""
    longtails: list[str] = []
    try:
        mined = await mine_longtail_keywords(keyword, include_modifiers=False)
        for kw in mined:
            clean = kw.strip()
            if clean and clean.lower() != keyword.lower() and clean not in longtails:
                longtails.append(clean)
            if len(longtails) >= 4:
                break
    except Exception:
        longtails = []

    if longtails:
        prefix = f"Topics ({site_id}): {', '.join(longtails[:4])} | "
        return f"{prefix}{caption}"[:500]
    return caption[:500]


def _board_slug(board_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (board_name or "default").lower()).strip("-")[:40] or "default"


async def _save_pin_image(
    site: SiteConfig,
    pin_bytes: bytes,
    keyword: str,
    alt_text: str,
    public_base_url: str = "",
) -> tuple[str, int]:
    """Save 1000x1500 Pin locally and upload to WordPress Media if configured; return (image_url, size)."""
    slug = re.sub(r"[^a-z0-9]+", "-", keyword.lower()).strip("-")[:40] or "pin"
    short_hash = hashlib.sha256(pin_bytes).hexdigest()[:8]
    filename = f"{slug}-{short_hash}.jpg"

    site_dir = PINS_DIR / site.site_id
    site_dir.mkdir(parents=True, exist_ok=True)
    (site_dir / filename).write_bytes(pin_bytes)

    wp_image_url = await upload_pin_jpeg(site, pin_bytes, filename, alt_text)
    if wp_image_url:
        return wp_image_url, len(pin_bytes)

    rel_path = f"/media/pins/{site.site_id}/{filename}"
    if public_base_url:
        return f"{public_base_url.rstrip('/')}{rel_path}", len(pin_bytes)
    return rel_path, len(pin_bytes)


def build_pinterest_rss_xml(
    site: SiteConfig, board_slug: str | None = None, base_url: str = ""
) -> str:
    """Build a valid RSS 2.0 + Media RSS feed for Pinterest Business Auto-Publish."""
    items = storage.list_rss_pins(site.site_id, board_slug=board_slug, limit=50)
    site_link = site.wp_url.rstrip("/") if site.wp_url else f"https://{site.domain}"
    feed_title = f"{site.niche_name} - Pinterest Pins ({board_slug or 'all'})"
    feed_desc = f"Automated 1000x1500 Pinterest Pins for {site.domain}"

    xml_items: list[str] = []
    for item in items:
        img_url = str(item["image_url"])
        if img_url.startswith("/") and base_url:
            img_url = f"{base_url.rstrip('/')}{img_url}"
        try:
            dt = datetime.fromisoformat(str(item["created_at"]).replace("Z", "+00:00"))
        except Exception:
            dt = datetime.now(timezone.utc)
        pub_date = format_datetime(dt)
        byte_len = int(item.get("image_bytes_len") or 0)

        xml_items.append(
            "\n".join(
                [
                    "    <item>",
                    f"      <title>{escape(str(item['title']))}</title>",
                    f"      <link>{escape(str(item['destination_url']))}</link>",
                    f"      <guid isPermaLink=\"false\">{escape(str(item['guid']))}</guid>",
                    f"      <pubDate>{escape(pub_date)}</pubDate>",
                    f"      <description>{escape(str(item['description']))}</description>",
                    f"      <enclosure url=\"{escape(img_url)}\" length=\"{byte_len}\" type=\"image/jpeg\" />",
                    f"      <media:content url=\"{escape(img_url)}\" medium=\"image\" type=\"image/jpeg\" width=\"1000\" height=\"1500\" />",
                    "    </item>",
                ]
            )
        )

    return "\n".join(
        [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">',
            "  <channel>",
            f"    <title>{escape(feed_title)}</title>",
            f"    <link>{escape(site_link)}</link>",
            f"    <description>{escape(feed_desc)}</description>",
            *xml_items,
            "  </channel>",
            "</rss>",
        ]
    )


def _pinterest_fit_score(topic: str, base_heat: float = 20.0) -> tuple[float, str]:
    """Score a topic 0..100 for Pinterest visual search & save potential, and suggest Pin angle."""
    lower = topic.lower()
    hits = [kw for kw in VISUAL_INTENT_BOOSTERS if kw in lower]
    score = min(100.0, round(base_heat + len(hits) * 14.0, 1))
    if any(k in lower for k in ("ideas", "design", "setup", "diy")):
        angle = "Visual Inspiration / Step-by-Step Guide"
    elif any(k in lower for k in ("best", "comparison", "vs", "review")):
        angle = "Comparison Matrix + Save-for-Later Checklist"
    else:
        angle = "Actionable How-To Pin + Infographic Summary"
    return score, angle


async def scan_pinterest_trends(site: SiteConfig, limit: int = 12) -> list[dict]:
    """Multi-source Pinterest Trend Radar: combines Pinterest Ideas search, Google Trends/News & Autocomplete."""
    seeds = site.niche_keywords[:3] or [site.niche_name.split(",")[0]]
    news_feeds = [google_news_rss(f"{s} (ideas OR guide OR checklist OR best)") for s in seeds[:2]]

    radar_task = scan_super_radar(
        rss_urls=list(dict.fromkeys(site.rss_feeds + news_feeds)),
        niche_keywords=site.niche_keywords,
        include_google_trends=True,
        limit_per_feed=6,
    )
    pin_web_task = search_live_web(f"site:pinterest.com/ideas {seeds[0]}", max_results=5)
    auto_tasks = [mine_longtail_keywords(f"{s} ideas", include_modifiers=False) for s in seeds[:2]]

    radar_res, pin_web_res, *auto_res = await asyncio.gather(
        radar_task, pin_web_task, *auto_tasks, return_exceptions=True
    )

    candidates: list[dict] = []
    seen: set[str] = set()

    if isinstance(radar_res, list):
        for item in radar_res:
            kw = item["keyword"].strip()
            if kw.lower() in seen:
                continue
            seen.add(kw.lower())
            p_score, angle = _pinterest_fit_score(kw, base_heat=item.get("heat_score", 25.0))
            candidates.append(
                {
                    "site_id": site.site_id,
                    "keyword": kw,
                    "source": "super_radar",
                    "source_url": item.get("source_url", ""),
                    "pinterest_score": p_score,
                    "suggested_angle": angle,
                }
            )

    if isinstance(pin_web_res, list):
        for src in pin_web_res:
            clean_title = re.sub(r"\s*\|\s*Pinterest.*$", "", src.title, flags=re.IGNORECASE).strip()
            if not clean_title or clean_title.lower() in seen:
                continue
            seen.add(clean_title.lower())
            p_score, angle = _pinterest_fit_score(clean_title, base_heat=42.0)
            candidates.append(
                {
                    "site_id": site.site_id,
                    "keyword": clean_title,
                    "source": "pinterest_ideas_serp",
                    "source_url": src.url,
                    "pinterest_score": p_score,
                    "suggested_angle": angle,
                }
            )

    for group in auto_res:
        if isinstance(group, list):
            for kw in group[:5]:
                if kw.lower() in seen:
                    continue
                seen.add(kw.lower())
                p_score, angle = _pinterest_fit_score(kw, base_heat=35.0)
                candidates.append(
                    {
                        "site_id": site.site_id,
                        "keyword": kw,
                        "source": "search_autocomplete",
                        "source_url": "",
                        "pinterest_score": p_score,
                        "suggested_angle": angle,
                    }
                )

    candidates.sort(key=lambda x: x["pinterest_score"], reverse=True)
    return candidates[:limit]


async def publish_pin_to_pinterest(
    site: SiteConfig,
    title: str,
    summary: str,
    destination_url: str,
    image_query: str,
    keyword: str,
    board_id: str | None = None,
    style: str = "auto",
    bullets: list[str] | None = None,
) -> dict:
    """Generate a 1000x1500 JPEG Pin and publish it to the matched Pinterest board via API v5."""
    today_pins = storage.get_today_pin_count(site.site_id)
    if today_pins >= site.pinterest_daily_limit:
        return {
            "status": "rejected_daily_limit",
            "site_id": site.site_id,
            "today_pins": today_pins,
            "limit": site.pinterest_daily_limit,
        }

    selected_board_id, selected_board_name = _select_board(site, keyword)
    target_board_id = board_id or selected_board_id
    if board_id:
        matched = next(
            (b.get("board_name", "custom") for b in site.pinterest_boards if b.get("board_id") == board_id),
            "custom",
        )
        selected_board_name = str(matched)

    token = _resolve_pinterest_token(site)

    pin_res = await fetch_and_build_pinterest_pin(
        query=image_query,
        title=title,
        domain=site.domain,
        fmt="JPEG",
        style=style,
        bullets=bullets,
    )
    if not pin_res:
        return {"status": "failed_media", "site_id": site.site_id}

    pin_bytes, alt_text = pin_res
    board_slug = _board_slug(selected_board_name)
    tracked_url = build_pin_destination_url(destination_url, keyword, selected_board_name, style)
    promo = build_social_promo_pack(title, summary, tracked_url, keyword, site.domain)
    seo_description = await build_pin_seo_description(keyword, promo["pinterest_caption"], site.site_id)

    image_url, image_len = await _save_pin_image(site, pin_bytes, keyword, alt_text)
    storage.record_rss_pin(
        site_id=site.site_id,
        board_slug=board_slug,
        title=title[:100],
        description=seo_description[:500],
        image_url=image_url,
        destination_url=tracked_url,
        image_bytes_len=image_len,
    )
    rss_feed_path = f"/pinterest/rss/{site.site_id}/{board_slug}.xml"

    secondary_boards = [
        b for b in site.pinterest_boards if b.get("board_id") and b.get("board_id") != target_board_id
    ]
    multi_plan = (
        {
            "next_board_id": secondary_boards[0]["board_id"],
            "next_board_name": secondary_boards[0].get("board_name", "secondary"),
            "recommended_style": "split_magazine",
            "delay_days": 3,
            "note": "Schedule secondary board pin in 2-3 days with split_magazine style to avoid spam.",
        }
        if (secondary_boards and not board_id)
        else None
    )

    if not (token and target_board_id):
        res = {
            "status": "queued_for_rss",
            "site_id": site.site_id,
            "board_name": selected_board_name,
            "board_slug": board_slug,
            "style": style,
            "image_url": image_url,
            "destination_url": tracked_url,
            "rss_feed_path": rss_feed_path,
        }
        if multi_plan:
            res["multi_board_plan"] = multi_plan
        return res

    payload = {
        "board_id": target_board_id,
        "title": title[:100],
        "description": seo_description[:500],
        "alt_text": alt_text[:500],
        "link": tracked_url,
        "media_source": {
            "source_type": "image_base64",
            "content_type": "image/jpeg",
            "data": base64.b64encode(pin_bytes).decode("ascii"),
        },
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{PINTEREST_API_BASE}/pins",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json=payload,
        )
        if resp.status_code not in (200, 201):
            return {
                "status": "failed_api_but_queued_rss",
                "site_id": site.site_id,
                "http_status": resp.status_code,
                "detail": resp.text[:300],
                "rss_feed_path": rss_feed_path,
                "image_url": image_url,
            }
        pin_id = str(resp.json().get("id", ""))

    storage.record_pin(
        site_id=site.site_id,
        pin_id=pin_id,
        board_id=target_board_id,
        title=title,
        destination_url=tracked_url,
        status="published",
    )

    result = {
        "status": "published",
        "site_id": site.site_id,
        "pin_id": pin_id,
        "board_id": target_board_id,
        "board_name": selected_board_name,
        "style": style,
        "image_url": image_url,
        "destination_url": tracked_url,
        "rss_feed_path": rss_feed_path,
    }
    if multi_plan:
        result["multi_board_plan"] = multi_plan
    return result


async def analyze_winning_pins(
    site: SiteConfig, metrics_override: list[dict] | None = None
) -> dict:
    """Fetch Pin metrics via Pinterest API v5 (or override) and recommend winning Pin variations."""
    rows: list[dict] = []
    if metrics_override is not None:
        rows = metrics_override
    else:
        token = _resolve_pinterest_token(site)
        saved_pins = storage.list_site_pins(site.site_id, limit=15)
        if not token or not saved_pins:
            return {
                "site_id": site.site_id,
                "status": "no_data",
                "message": "Publish pins with a Pinterest token or pass metrics_override.",
                "winners": [],
            }
        async with httpx.AsyncClient(timeout=20.0) as client:
            for p in saved_pins:
                if not p.get("pin_id"):
                    continue
                resp = await client.get(
                    f"{PINTEREST_API_BASE}/pins/{p['pin_id']}",
                    headers={"Authorization": f"Bearer {token}"},
                    params={"pin_metrics": "true"},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    m = (data.get("pin_metrics") or {}).get("90d") or {}
                    rows.append(
                        {
                            "pin_id": p["pin_id"],
                            "title": p["title"],
                            "destination_url": p["destination_url"],
                            "impressions": int(m.get("impression", 0)),
                            "saves": int(m.get("save", 0)),
                            "outbound_clicks": int(m.get("outbound_click", 0)),
                        }
                    )

    scored: list[dict] = []
    for r in rows:
        impr = int(r.get("impressions", 0))
        saves = int(r.get("saves", 0))
        clicks = int(r.get("outbound_clicks", 0))
        win_score = clicks * 5 + saves * 3 + round(impr / 100.0, 1)
        scored.append(
            {
                "pin_id": r.get("pin_id", ""),
                "title": r.get("title", ""),
                "destination_url": r.get("destination_url", ""),
                "impressions": impr,
                "saves": saves,
                "outbound_clicks": clicks,
                "winner_score": win_score,
                "next_action": (
                    "Create 2 fresh 1000x1500 design variations and expand linked article"
                    if win_score >= 20
                    else "Test stronger curiosity-gap overlay title"
                ),
            }
        )

    scored.sort(key=lambda x: x["winner_score"], reverse=True)
    return {
        "site_id": site.site_id,
        "status": "ok",
        "analyzed_count": len(scored),
        "winners": scored[:10],
    }


COMMERCIAL_SIGNALS = (
    "best", "review", "vs", "comparison", "budget", "under", "cheap",
    "top", "tools", "software", "kit", "gear", "setup", "worth", "pricing",
)

SEASONAL_CALENDAR = {
    1: ["organization", "budgeting", "fitness", "tax", "productivity"],
    2: ["spring", "gardening", "travel", "fitness", "solar"],
    3: ["spring cleaning", "garden", "outdoor", "travel", "diy"],
    4: ["summer", "solar", "outdoor", "carry-on", "camping"],
    5: ["summer", "travel", "pet", "solar", "vacation"],
    6: ["summer", "outdoor", "cooling", "travel", "energy"],
    7: ["back to school", "productivity", "ai tools", "budget", "workspace"],
    8: ["fall", "smart home", "home office", "crm", "routine"],
    9: ["autumn", "energy saving", "heating", "investing", "security"],
    10: ["holiday", "gift", "smart home", "black friday", "winter"],
    11: ["holiday", "black friday", "cyber monday", "new year", "tax", "fitness"],
    12: ["new year", "2027", "organization", "budget", "home gym", "goals"],
}


def score_topic_profitability(topic: str, niche_name: str = "") -> dict:
    """Score a topic on Commercial Intent, Pinterest Visual Fit, and 45-Day Seasonal Timing."""
    lower = f"{topic} {niche_name}".lower()
    comm_hits = [w for w in COMMERCIAL_SIGNALS if w in lower]
    vis_hits = [w for w in VISUAL_INTENT_BOOSTERS if w in lower]

    now_month = datetime.now(timezone.utc).month
    next_month = (now_month % 12) + 1
    seasonal_terms = set(SEASONAL_CALENDAR.get(now_month, []) + SEASONAL_CALENDAR.get(next_month, []))
    seas_hits = [w for w in seasonal_terms if w in lower]

    commercial_score = min(40.0, len(comm_hits) * 14.0)
    visual_score = min(35.0, len(vis_hits) * 10.0)
    seasonal_score = min(25.0, len(seas_hits) * 12.5)
    profit_score = round(commercial_score + visual_score + seasonal_score, 1)

    if comm_hits and vis_hits:
        bucket = "High-RPM Affiliate + Evergreen Pin"
    elif seas_hits:
        bucket = "45-Day Seasonal Rising Opportunity"
    elif comm_hits:
        bucket = "Buyer-Intent Comparison"
    else:
        bucket = "Informational Discovery"

    return {
        "topic": topic,
        "profit_score": profit_score,
        "commercial_signals": comm_hits,
        "seasonal_signals": seas_hits,
        "monetization_bucket": bucket,
    }


async def analyze_pinterest_niche_profitability(site: SiteConfig, limit: int = 12) -> dict:
    """Discover trends for a site and rank them by Commercial Intent, Visual Fit & Seasonal Timing."""
    trends = await scan_pinterest_trends(site, limit=max(limit, 15))
    analyzed: list[dict] = []
    for t in trends:
        prof = score_topic_profitability(t["keyword"], site.niche_name)
        combined = round((t["pinterest_score"] * 0.5) + (prof["profit_score"] * 0.5), 1)
        analyzed.append(
            {
                **t,
                "profit_score": prof["profit_score"],
                "combined_opportunity_score": combined,
                "monetization_bucket": prof["monetization_bucket"],
                "commercial_signals": prof["commercial_signals"],
                "seasonal_signals": prof["seasonal_signals"],
            }
        )
    analyzed.sort(key=lambda x: x["combined_opportunity_score"], reverse=True)
    return {
        "site_id": site.site_id,
        "niche_name": site.niche_name,
        "count": len(analyzed[:limit]),
        "opportunities": analyzed[:limit],
    }
