"""Competitor Spy Radar: live SERP competitor scraping, strength extraction & outrank blueprint."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import quote_plus, urlparse

from bs4 import BeautifulSoup
import feedparser
import httpx

from agents import _chat_completion_json, _get_client
from config import settings

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

SKIP_DOMAINS = ("login.", "accounts.", "youtube.com", "facebook.com", "instagram.com")
WEAK_SERP_DOMAINS = (
    "reddit.com",
    "quora.com",
    "medium.com",
    "stackexchange.com",
    "stackoverflow.com",
    "pinterest.com",
    "tumblr.com",
    "answers.com",
)


def score_easy_win_from_serp(
    serp_urls: list[str], competitors: list[dict[str, Any]]
) -> dict[str, Any]:
    """Compute an Easy-Win Opportunity Score (0..100) from forum/UGC presence and thin competitors."""
    weak_domains_found = [
        u for u in serp_urls if any(wd in u.lower() for wd in WEAK_SERP_DOMAINS)
    ]
    thin_competitors = [
        c for c in competitors if c.get("word_count", 0) < 900 or c.get("table_count", 0) == 0
    ]

    forum_bonus = min(45, len(weak_domains_found) * 18)
    thin_bonus = min(35, len(thin_competitors) * 12)
    base = 20 if serp_urls else 35
    score = min(100, base + forum_bonus + thin_bonus)

    if score >= 70:
        label = "🟢 Easy Win (High Opportunity)"
    elif score >= 45:
        label = "🟡 Medium Competition"
    else:
        label = "🔴 High Authority SERP"

    return {
        "easy_win_score": score,
        "difficulty_label": label,
        "forum_ugc_hits": len(weak_domains_found),
        "weak_urls": weak_domains_found[:5],
        "thin_competitors_count": len(thin_competitors),
    }


async def scan_easy_win_opportunity(keyword: str, limit: int = 6) -> dict[str, Any]:
    """Scan live SERP results for weak forum/UGC or thin-content rankings to spot Easy Wins."""
    spy_res = await spy_on_niche_competitors(query=keyword, limit=min(limit, 4))
    urls = [c["url"] for c in spy_res.get("competitors", [])]
    eval_res = score_easy_win_from_serp(urls, spy_res.get("competitors", []))
    return {
        "keyword": keyword,
        **eval_res,
        "avg_competitor_words": spy_res.get("avg_competitor_words", 0),
        "recommended_word_count": spy_res.get("recommended_word_count", 1450),
        "outrank_title": spy_res.get("outrank_blueprint", {}).get("winning_title_idea", ""),
    }


async def _scrape_competitor_page(client: httpx.AsyncClient, url: str, fallback_title: str) -> dict[str, Any] | None:
    """Fetch and dissect a competitor article's headings, word count, tables & strengths."""
    try:
        resp = await client.get(url)
        if resp.status_code != 200 or "text/html" not in resp.headers.get("content-type", ""):
            return None
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "noscript", "nav", "footer"]):
            tag.decompose()

        title = (soup.title.get_text(" ", strip=True) if soup.title else "") or fallback_title
        h2s = [h.get_text(" ", strip=True) for h in soup.find_all("h2") if h.get_text(strip=True)]
        plain_words = len(soup.get_text(" ", strip=True).split())
        tables = len(soup.find_all("table"))
        lists = len(soup.find_all(["ul", "ol"]))
        imgs = len(soup.find_all("img"))

        strengths: list[str] = []
        if plain_words >= 1500:
            strengths.append(f"Deep long-form coverage ({plain_words} words)")
        if tables >= 1:
            strengths.append(f"Structured comparison tables ({tables})")
        if len(h2s) >= 5:
            strengths.append(f"Well-segmented structure ({len(h2s)} H2s)")
        if imgs >= 4:
            strengths.append(f"Visual richness ({imgs} images)")
        if not strengths:
            strengths.append("Lightweight target — easy to outrank with depth + tables")

        return {
            "title": title[:120],
            "url": url,
            "domain": urlparse(url).netloc,
            "word_count": plain_words,
            "h2_count": len(h2s),
            "h2_headings": h2s[:8],
            "table_count": tables,
            "list_count": lists,
            "image_count": imgs,
            "strengths": strengths,
        }
    except Exception:
        return None


async def spy_on_niche_competitors(query: str, limit: int = 4) -> dict[str, Any]:
    """Discover top SERP competitors via Bing Search RSS (+ Google News RSS fallback), dissect them, and build an Outrank Blueprint."""
    core_q = " ".join(query.strip().split()[:3])
    rss_urls = [
        f"https://www.bing.com/search?q={quote_plus(query.strip())}&format=rss",
        f"https://www.bing.com/search?q={quote_plus(core_q)}&format=rss",
        f"https://news.google.com/rss/search?q={quote_plus(core_q)}&hl=en-US&gl=US&ceid=US:en",
    ]

    async with httpx.AsyncClient(
        timeout=8.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    ) as client:
        rss_resps = await asyncio.gather(*(client.get(u) for u in rss_urls), return_exceptions=True)
        candidates: list[tuple[str, str]] = []
        seen_urls: set[str] = set()
        for r in rss_resps:
            if isinstance(r, Exception) or getattr(r, "status_code", 0) != 200:
                continue
            for e in feedparser.parse(r.text).entries:
                link = str(e.get("link", "")).strip()
                title = str(e.get("title", "")).strip()
                if (
                    not link.startswith("http")
                    or link in seen_urls
                    or any(s in link.lower() for s in SKIP_DOMAINS)
                    or "news.google.com" in link.lower()
                ):
                    continue
                seen_urls.add(link)
                candidates.append((link, title))
                if len(candidates) >= limit + 3:
                    break
            if len(candidates) >= limit + 2:
                break

        scraped = await asyncio.gather(
            *(_scrape_competitor_page(client, url, ttl) for url, ttl in candidates)
        )

    competitors = [c for c in scraped if c is not None][:limit]
    avg_words = round(sum(c["word_count"] for c in competitors) / len(competitors)) if competitors else 1200
    max_words = max((c["word_count"] for c in competitors), default=1200)
    recommended_words = max(1450, min(2800, max_words + 300))

    blueprint: dict[str, Any] = {
        "what_competitors_do_well": [s for c in competitors for s in c["strengths"]][:4],
        "content_gaps_to_exploit": [
            "Add a clear 2026 comparison table with pros/cons and pricing",
            "Include an Answer-First Key Takeaways box & FAQ Schema",
            "Cover edge-case limitations competitors ignore",
        ],
        "winning_title_idea": f"{query.title()}: Complete 2026 Guide, Setup & Mistakes to Avoid",
        "must_have_sections": [
            f"What Makes {query.title()} Worth It in 2026?",
            "Step-by-Step Setup & Configuration",
            "Side-by-Side Comparison Table",
            "Common Mistakes & Limitations to Avoid",
            "Frequently Asked Questions",
        ],
    }

    if competitors and (settings.llm_api_key or settings.llm_fallback_api_key):
        try:
            comp_summary = "\n".join(
                f"- {c['domain']} | {c['word_count']} words | {c['table_count']} tables | H2s: {c['h2_headings'][:5]}"
                for c in competitors
            )
            prompt = f"""You are an Elite SEO Competitor Analyst.
Target Niche/Keyword: "{query}"

TOP RANKING COMPETITORS SCRAPED LIVE:
{comp_summary}

Analyze what makes these competitors rank and identify high-level topic gaps so our article is 100% original and distinct.
STRICT GOOGLE POLICY RULE: NEVER copy, spin, or mirror competitor titles, headings, or wording. Extract abstract ideas, missing subtopics, and user-intent angles ONLY.
Return STRICT JSON:
{{
  "what_competitors_do_well": ["strength 1", "strength 2", "strength 3"],
  "content_gaps_to_exploit": ["gap 1", "gap 2", "gap 3", "gap 4"],
  "winning_title_idea": "Higher-CTR 2026 SEO title (55-68 chars)",
  "must_have_sections": ["H2 1", "H2 2", "H2 3", "H2 4", "H2 5"]
}}"""
            llm_data = await _chat_completion_json(
                _get_client(), settings.llm_model, prompt, temperature=0.3, prefer_fallback_first=True
            )
            if isinstance(llm_data, dict) and llm_data.get("content_gaps_to_exploit"):
                blueprint = llm_data
        except Exception:
            pass

    return {
        "query": query,
        "competitors_analyzed": len(competitors),
        "avg_competitor_words": avg_words,
        "recommended_word_count": recommended_words,
        "competitors": competitors,
        "outrank_blueprint": blueprint,
    }
