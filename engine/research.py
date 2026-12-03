"""Live web research (Tavily / Brave Search) and RSS/Reddit trend radar."""

import asyncio
from typing import Any
from urllib.parse import parse_qs, urlparse
from bs4 import BeautifulSoup
import feedparser
import httpx

from config import settings
from miner import scrape_page_structure
from models import ResearchBrief, SourceItem
from radar import google_news_rss, scan_super_radar


async def search_live_web(query: str, max_results: int = 6) -> list[SourceItem]:
    """Query live search APIs (Tavily or Brave) for up-to-date 2026 facts."""
    async with httpx.AsyncClient(timeout=25.0) as client:
        if settings.research_provider == "brave" and settings.brave_api_key:
            resp = await client.get(
                "https://api.search.brave.com/res/v1/web/search",
                headers={"X-Subscription-Token": settings.brave_api_key, "Accept": "application/json"},
                params={"q": query, "count": max_results},
            )
            resp.raise_for_status()
            items = resp.json().get("web", {}).get("results", [])
            return [
                SourceItem(
                    title=item.get("title", ""),
                    url=item.get("url", ""),
                    snippet=item.get("description", ""),
                )
                for item in items[:max_results]
                if item.get("url")
            ]

        if settings.tavily_api_key:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": settings.tavily_api_key,
                    "query": query,
                    "search_depth": "advanced",
                    "max_results": max_results,
                    "include_answer": False,
                },
            )
            resp.raise_for_status()
            items = resp.json().get("results", [])
            return [
                SourceItem(
                    title=item.get("title", ""),
                    url=item.get("url", ""),
                    snippet=item.get("content", ""),
                )
                for item in items[:max_results]
                if item.get("url")
            ]

    # Free no-key fallback 1: DuckDuckGo HTML search
    try:
        async with httpx.AsyncClient(
            timeout=20.0,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
        ) as client:
            resp = await client.post("https://html.duckduckgo.com/html/", data={"q": query})
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                results: list[SourceItem] = []
                for res in soup.select(".result")[:max_results]:
                    link = res.select_one(".result__a")
                    snip = res.select_one(".result__snippet")
                    if not link or not link.get("href"):
                        continue
                    href = str(link["href"])
                    if "uddg=" in href:
                        qs = parse_qs(urlparse(href).query)
                        href = qs.get("uddg", [href])[0]
                    if href.startswith("http"):
                        results.append(
                            SourceItem(
                                title=link.get_text(" ", strip=True),
                                url=href,
                                snippet=snip.get_text(" ", strip=True) if snip else "",
                            )
                        )
                if results:
                    return results
    except Exception:
        pass

    # Free no-key fallback 2: Google News RSS
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            resp = await client.get(google_news_rss(query))
            if resp.status_code == 200:
                parsed = feedparser.parse(resp.text)
                return [
                    SourceItem(
                        title=str(e.get("title", "")).strip(),
                        url=str(e.get("link", "")),
                        snippet=str(e.get("summary", ""))[:300],
                    )
                    for e in parsed.entries[:max_results]
                    if e.get("link")
                ]
    except Exception:
        pass

    return []


async def build_research_brief(keyword: str) -> ResearchBrief:
    """Gather live SERP sources and deep-scrape top 3 competitor pages for real content depth."""
    sources = await search_live_web(keyword, max_results=6)
    if sources:
        scraped = await asyncio.gather(
            *(scrape_page_structure(s.url, max_chars=2500) for s in sources[:3]),
            return_exceptions=True,
        )
        for src, page in zip(sources[:3], scraped):
            if isinstance(page, dict) and page.get("ok"):
                h_list = ", ".join(h["text"] for h in page.get("headings", [])[:10])
                src.snippet = (
                    f"[WordCount: {page.get('word_count', 0)} | Headings: {h_list}]\n"
                    f"{page.get('excerpt', src.snippet)}"
                )
    return ResearchBrief(keyword=keyword, sources=sources)


def fetch_trend_topics(rss_urls: list[str], limit_per_feed: int = 5) -> list[dict[str, Any]]:
    """Poll RSS, Reddit (.rss), or Google Trends feeds for fresh trend topics."""
    discovered: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    for url in rss_urls:
        feed = feedparser.parse(url)
        for entry in feed.entries[:limit_per_feed]:
            title = (entry.get("title") or "").strip()
            if not title or title.lower() in seen_titles:
                continue
            seen_titles.add(title.lower())
            discovered.append(
                {
                    "keyword": title,
                    "source_url": entry.get("link", ""),
                    "content_type": "trend",
                }
            )
    return discovered


async def fetch_super_trends(
    rss_urls: list[str],
    niche_keywords: list[str] | None = None,
    include_google_trends: bool = True,
    limit_per_feed: int = 8,
) -> list[dict[str, Any]]:
    """Aggregate RSS, Google News, and Google Trends with recency and cross-source heat scoring."""
    return await scan_super_radar(
        rss_urls=rss_urls,
        niche_keywords=niche_keywords,
        include_google_trends=include_google_trends,
        limit_per_feed=limit_per_feed,
    )
