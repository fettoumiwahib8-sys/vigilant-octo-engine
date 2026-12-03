"""Super Trend & News Radar: Multi-source aggregation, recency weighting & cross-source heat scoring."""

import asyncio
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
from urllib.parse import quote_plus
import feedparser
import httpx

USER_AGENT = "SmartBloggingBeast-Radar/2.0 (+https://example.com)"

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


def google_news_rss(query: str) -> str:
    """Build a US English Google News RSS URL for any niche query."""
    return (
        f"https://news.google.com/rss/search?q={quote_plus(query)}"
        "&hl=en-US&gl=US&ceid=US:en"
    )


def _extract_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]{3,}", text.lower())
    return {w for w in words if w not in STOPWORDS}


def _recency_score(entry: dict) -> float:
    """Score 0..40 based on how recently the item was published."""
    raw_date = entry.get("published") or entry.get("updated")
    if not raw_date:
        return 15.0
    try:
        dt = parsedate_to_datetime(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_hours = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0)
        if age_hours <= 6:
            return 40.0
        if age_hours <= 24:
            return 30.0
        if age_hours <= 72:
            return 18.0
        return 5.0
    except Exception:
        return 15.0


async def _fetch_feed(client: httpx.AsyncClient, url: str) -> tuple[str, list[dict]]:
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return url, []
        parsed = feedparser.parse(resp.text)
        return url, list(parsed.entries)
    except Exception:
        return url, []


async def scan_super_radar(
    rss_urls: list[str],
    niche_keywords: list[str] | None = None,
    include_google_trends: bool = True,
    limit_per_feed: int = 8,
) -> list[dict]:
    """Fetch feeds concurrently, score by recency + cross-source confirmation, and return ranked trends."""
    urls = list(dict.fromkeys(rss_urls))
    if niche_keywords:
        urls.append(google_news_rss(" OR ".join(niche_keywords[:4])))
    if include_google_trends:
        urls.append(GOOGLE_TRENDS_RSS["US"])

    async with httpx.AsyncClient(
        timeout=15.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    ) as client:
        results = await asyncio.gather(*(_fetch_feed(client, u) for u in urls))

    raw_items: list[dict] = []
    niche_tokens = _extract_tokens(" ".join(niche_keywords or []))

    for feed_url, entries in results:
        is_gtrends = "trends.google.com" in feed_url
        for entry in entries[:limit_per_feed]:
            title = (entry.get("title") or "").strip()
            if not title:
                continue
            tokens = _extract_tokens(title)
            if is_gtrends and niche_tokens and not (tokens & niche_tokens):
                continue

            raw_items.append(
                {
                    "keyword": title,
                    "source_url": entry.get("link", ""),
                    "feed_source": feed_url,
                    "published": entry.get("published", ""),
                    "recency": _recency_score(entry),
                    "tokens": tokens,
                    "content_type": "trend",
                }
            )

    # Cross-source confirmation: boost topics echoed by multiple independent feeds
    ranked: list[dict] = []
    seen_titles: set[str] = set()

    for item in raw_items:
        norm = item["keyword"].lower()
        if norm in seen_titles:
            continue
        seen_titles.add(norm)

        cross_hits = 0
        for other in raw_items:
            if other["feed_source"] == item["feed_source"] or not item["tokens"]:
                continue
            overlap = len(item["tokens"] & other["tokens"])
            if overlap >= 2:
                cross_hits += 1

        heat_score = round(item["recency"] + min(cross_hits * 25.0, 60.0), 1)
        ranked.append(
            {
                "keyword": item["keyword"],
                "source_url": item["source_url"],
                "feed_source": item["feed_source"],
                "published": item["published"],
                "heat_score": heat_score,
                "cross_source_hits": cross_hits,
                "content_type": "trend",
            }
        )

    ranked.sort(key=lambda x: x["heat_score"], reverse=True)
    return ranked
