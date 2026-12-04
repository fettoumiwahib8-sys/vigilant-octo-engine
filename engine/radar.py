"""Pro Super Trend & Breakout Radar: Tier-1 Multi-Geo confirmation, noise filtering, recency velocity & RPM scoring."""

import asyncio
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
from urllib.parse import quote_plus
import feedparser
import httpx

USER_AGENT = "SmartBloggingBeast-Radar/3.0 (+https://example.com)"

# High-signal Google Trends RSS endpoints for Tier-1 English markets
GOOGLE_TRENDS_RSS = {
    "US": "https://trends.google.com/trending/rss?geo=US",
    "GB": "https://trends.google.com/trending/rss?geo=GB",
    "CA": "https://trends.google.com/trending/rss?geo=CA",
    "AU": "https://trends.google.com/trending/rss?geo=AU",
}

STOPWORDS = {
    "the", "a", "an", "and", "or", "for", "to", "in", "on", "of", "with", "is", "are",
    "how", "what", "why", "best", "new", "2026", "2025", "from", "by", "at", "this", "that",
}

NOISE_TOKENS = {
    "nba", "nfl", "mlb", "nhl", "ufc", "wwe", "kardashian", "bachelor", "horoscope",
    "lotto", "powerball", "mega millions", "box score", "highlights", "celebrity",
}

HIGH_RPM_TRIGGERS = {
    "solar", "battery", "insurance", "tax", "rebate", "grant", "credit", "mortgage",
    "ai", "software", "saas", "ev", "recall", "price", "cost", "subsidy", "tariff",
    "utility", "rate", "privacy", "security", "loan", "refinance", "notion", "automation",
}


def google_news_rss(query: str) -> str:
    """Build a US English Google News RSS URL for any niche query."""
    return (
        f"https://news.google.com/rss/search?q={quote_plus(query)}"
        "&hl=en-US&gl=US&ceid=US:en"
    )


def _extract_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]{2,}", text.lower())
    return {w for w in words if w not in STOPWORDS}


def _recency_and_velocity(entry: dict) -> tuple[float, str]:
    """Return (0..40 recency score, breakout_velocity label)."""
    raw_date = entry.get("published") or entry.get("updated")
    if not raw_date:
        return 15.0, "📈 Recent"
    try:
        dt = parsedate_to_datetime(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_hours = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0)
        if age_hours <= 6:
            return 40.0, "⚡ 6h Flash Breakout"
        if age_hours <= 24:
            return 30.0, "🔥 24h Rising"
        if age_hours <= 72:
            return 18.0, "📈 72h Steady"
        return 5.0, "🕒 Older"
    except Exception:
        return 15.0, "📈 Recent"


def score_trend_commercial_potential(title: str, recency: float) -> dict:
    """Classify a trend's AdSense/RSOC RPM potential and ideal content format."""
    tokens = _extract_tokens(title)
    rpm_hits = sorted(tokens & HIGH_RPM_TRIGGERS)
    commercial_bonus = min(30.0, len(rpm_hits) * 12.0)

    if len(rpm_hits) >= 2:
        rpm_tier = "$$$ High-RPM Arbitrage"
        recommended_format = "Arbitrage / RSOC Bridge"
    elif len(rpm_hits) == 1:
        rpm_tier = "$$ Medium-RPM Discover"
        recommended_format = "Google Discover 6h Spike" if recency >= 30.0 else "Evergreen Guide"
    else:
        rpm_tier = "$ General Trend"
        recommended_format = "Google Discover 6h Spike" if recency >= 30.0 else "News Brief"

    return {
        "rpm_hits": rpm_hits,
        "commercial_bonus": commercial_bonus,
        "rpm_tier": rpm_tier,
        "recommended_format": recommended_format,
    }


def _is_noise_title(title: str, niche_tokens: set[str]) -> bool:
    """Filter out sports/gossip noise unless explicitly requested by site niche keywords."""
    low = title.lower()
    for noise in NOISE_TOKENS:
        if noise in low and noise not in niche_tokens:
            return True
    return False


async def _fetch_feed(client: httpx.AsyncClient, url: str) -> tuple[str, list[dict]]:
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return url, []
        parsed = feedparser.parse(resp.text)
        return url, list(parsed.entries)
    except Exception:
        return url, []


def _geo_from_url(url: str) -> str | None:
    for geo, gurl in GOOGLE_TRENDS_RSS.items():
        if url == gurl or f"geo={geo}" in url:
            return geo
    return None


async def scan_super_radar(
    rss_urls: list[str],
    niche_keywords: list[str] | None = None,
    include_google_trends: bool = True,
    limit_per_feed: int = 8,
) -> list[dict]:
    """Fetch RSS + Tier-1 Multi-Geo Trends concurrently, filter noise, and score by velocity + RPM."""
    urls = list(dict.fromkeys(rss_urls))
    if niche_keywords:
        urls.append(google_news_rss(" OR ".join(niche_keywords[:4])))
    if include_google_trends:
        urls.extend(GOOGLE_TRENDS_RSS.values())

    async with httpx.AsyncClient(
        timeout=15.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    ) as client:
        results = await asyncio.gather(*(_fetch_feed(client, u) for u in urls))

    raw_items: list[dict] = []
    niche_tokens = _extract_tokens(" ".join(niche_keywords or []))

    for feed_url, entries in results:
        is_gtrends = "trends.google.com" in feed_url
        geo = _geo_from_url(feed_url)
        for entry in entries[:limit_per_feed]:
            title = (entry.get("title") or "").strip()
            if not title or _is_noise_title(title, niche_tokens):
                continue
            tokens = _extract_tokens(title)
            if is_gtrends and niche_tokens and not (tokens & niche_tokens):
                continue

            recency, velocity = _recency_and_velocity(entry)
            raw_items.append(
                {
                    "keyword": title,
                    "source_url": entry.get("link", ""),
                    "feed_source": feed_url,
                    "geo": geo,
                    "published": entry.get("published", ""),
                    "recency": recency,
                    "velocity": velocity,
                    "tokens": tokens,
                    "content_type": "trend",
                }
            )

    ranked: list[dict] = []
    seen_titles: set[str] = set()

    for item in raw_items:
        norm = item["keyword"].lower()
        if norm in seen_titles:
            continue
        seen_titles.add(norm)

        cross_hits = 0
        geos: set[str] = {item["geo"]} if item["geo"] else set()
        for other in raw_items:
            if other["feed_source"] == item["feed_source"] or not item["tokens"]:
                continue
            overlap = len(item["tokens"] & other["tokens"])
            if overlap >= 2 or other["keyword"].lower() == norm:
                cross_hits += 1
                if other["geo"]:
                    geos.add(other["geo"])

        comm = score_trend_commercial_potential(item["keyword"], item["recency"])
        geo_bonus = min(max(len(geos) - 1, 0) * 7.5, 15.0)
        cross_bonus = min(cross_hits * 15.0, 35.0)
        heat_score = round(min(100.0, item["recency"] + cross_bonus + geo_bonus + comm["commercial_bonus"]), 1)

        ranked.append(
            {
                "keyword": item["keyword"],
                "source_url": item["source_url"],
                "feed_source": item["feed_source"],
                "published": item["published"],
                "heat_score": heat_score,
                "cross_source_hits": cross_hits,
                "geos": sorted(geos) if geos else ["US"],
                "breakout_velocity": item["velocity"],
                "rpm_tier": comm["rpm_tier"],
                "recommended_format": comm["recommended_format"],
                "rpm_triggers": comm["rpm_hits"],
                "content_type": "trend",
            }
        )

    ranked.sort(key=lambda x: x["heat_score"], reverse=True)
    return ranked
