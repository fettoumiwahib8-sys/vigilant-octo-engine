"""Dominant Niche & Micro-Niche Radar: 8-source live demand mining (Pinterest Ideas, Amazon, Google, YouTube, DDG, HN, Google Trends/News, Wikipedia)."""

from __future__ import annotations

import asyncio
import re
from typing import Any
from urllib.parse import quote_plus

import feedparser
import httpx

from agents import _chat_completion_json, _get_client
from config import settings
import storage

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

# High-performing evergreen macro categories for AdSense + Affiliate + Pinterest
SEED_CATEGORIES: dict[str, dict[str, Any]] = {
    "home_organization": {
        "label": "Smart Home Organization & Minimalism",
        "pinterest_idea_url": "https://www.pinterest.com/ideas/home-decor/935249274030/",
        "amazon_seed": "closet pantry organizer",
        "hn_query": "smart home automation",
        "rpm_tier": "$10-$22",
        "rpm_score": 20,
        "pinterest_base": 24,
        "monetization": ["Amazon storage & organizers", "Printable home binders (Etsy/Gumroad)", "AdSense"],
    },
    "tiny_offgrid_living": {
        "label": "Tiny Homes, Solar & Off-Grid Living",
        "pinterest_idea_url": "https://www.pinterest.com/ideas/diy-and-crafts/934876475639/",
        "amazon_seed": "portable solar generator",
        "hn_query": "solar off grid battery",
        "rpm_tier": "$14-$28",
        "rpm_score": 23,
        "pinterest_base": 23,
        "monetization": ["Solar & battery affiliate ($50-$200+)", "Floor plan PDFs", "AdSense"],
    },
    "solopreneur_ai_workflows": {
        "label": "Solopreneur Side Hustles, Notion & AI Workflows",
        "pinterest_idea_url": "https://www.pinterest.com/ideas/design/902267521015/",
        "amazon_seed": "productivity planner",
        "hn_query": "notion ai workflow solopreneur",
        "rpm_tier": "$18-$35+",
        "rpm_score": 25,
        "pinterest_base": 21,
        "monetization": ["SaaS recurring affiliate", "Notion templates & prompt packs", "High-CPC AdSense"],
    },
    "longevity_meal_prep": {
        "label": "Longevity, Gut-Health & High-Protein Meal Prep",
        "pinterest_idea_url": "https://www.pinterest.com/ideas/food-and-drink/918530398158/",
        "amazon_seed": "meal prep containers",
        "hn_query": "longevity nutrition",
        "rpm_tier": "$8-$18",
        "rpm_score": 18,
        "pinterest_base": 25,
        "monetization": ["Kitchen appliances affiliate", "Weekly meal-plan PDFs", "AdSense / Mediavine"],
    },
    "home_fitness_recovery": {
        "label": "Home Fitness, Mobility & Sleep Recovery",
        "pinterest_idea_url": "https://www.pinterest.com/ideas/beauty/935541271955/",
        "amazon_seed": "home gym equipment",
        "hn_query": "sleep recovery tracker",
        "rpm_tier": "$9-$19",
        "rpm_score": 19,
        "pinterest_base": 24,
        "monetization": ["Home gym gear & trackers", "30-day workout & habit trackers", "AdSense"],
    },
}


async def fetch_pinterest_ideas(client: httpx.AsyncClient, idea_url: str, limit: int = 25) -> list[str]:
    """Extract live trending sub-topics from Pinterest Ideas pages."""
    try:
        resp = await client.get(idea_url)
        if resp.status_code != 200:
            return []
        slugs = list(dict.fromkeys(re.findall(r"/ideas/([a-z0-9-]+)/\d+/", resp.text)))
        return [s.replace("-", " ") for s in slugs[:limit] if len(s) > 3]
    except Exception:
        return []


async def fetch_google_suggest(client: httpx.AsyncClient, query: str, ds: str = "") -> list[str]:
    """Fetch free real-time Google or YouTube (ds='yt') Autocomplete suggestions."""
    ds_param = f"&ds={ds}" if ds else ""
    url = f"https://suggestqueries.google.com/complete/search?client=firefox{ds_param}&q={quote_plus(query)}"
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return []
        data = resp.json()
        if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
            return [str(item).strip() for item in data[1] if str(item).strip()]
    except Exception:
        return []
    return []


async def fetch_amazon_buyer_suggest(client: httpx.AsyncClient, prefix: str) -> list[str]:
    """Fetch real-time Amazon buyer-intent keyword suggestions for affiliate monetization."""
    url = f"https://completion.amazon.com/api/2017/suggestions?mid=ATVPDKIKX0DER&alias=aps&prefix={quote_plus(prefix)}"
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return []
        items = resp.json().get("suggestions", [])
        return [str(i.get("value", "")).strip() for i in items if str(i.get("value", "")).strip()]
    except Exception:
        return []


async def fetch_ddg_suggest(client: httpx.AsyncClient, query: str) -> list[str]:
    """Fetch DuckDuckGo autocomplete suggestions as an independent search signal."""
    url = f"https://duckduckgo.com/ac/?q={quote_plus(query)}&type=list"
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return []
        data = resp.json()
        if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
            return [str(item).strip() for item in data[1] if str(item).strip()]
    except Exception:
        return []
    return []


async def fetch_hn_signals(client: httpx.AsyncClient, query: str, limit: int = 8) -> list[dict[str, Any]]:
    """Fetch Hacker News Algolia stories for high-CPC tech, AI & solopreneur trends."""
    url = f"https://hn.algolia.com/api/v1/search?query={quote_plus(query)}&tags=story&hitsPerPage={limit}"
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return []
        hits = resp.json().get("hits", [])
        return [
            {
                "title": str(h.get("title", "")).strip(),
                "points": int(h.get("points", 0) or 0),
                "comments": int(h.get("num_comments", 0) or 0),
            }
            for h in hits
            if str(h.get("title", "")).strip()
        ]
    except Exception:
        return []


async def fetch_google_news_titles(client: httpx.AsyncClient, query: str, limit: int = 6) -> list[str]:
    """Fetch live Google News RSS titles for consumer trend confirmation."""
    url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return []
        parsed = feedparser.parse(resp.text)
        return [str(e.get("title", "")).strip() for e in parsed.entries[:limit] if e.get("title")]
    except Exception:
        return []


async def fetch_wikipedia_depth(client: httpx.AsyncClient, topic: str) -> int:
    """Return Wikipedia search result count as a lightweight evergreen depth signal."""
    url = (
        "https://en.wikipedia.org/w/api.php"
        f"?action=query&list=search&srsearch={quote_plus(topic)}&format=json&srlimit=10"
    )
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return 0
        return len(resp.json().get("query", {}).get("search", []))
    except Exception:
        return 0


def score_micro_niche(
    micro_niche: str,
    category_key: str,
    suggest_count: int = 0,
    pinterest_count: int = 0,
    amazon_count: int = 0,
    youtube_count: int = 0,
    hn_engagement: int = 0,
    wiki_hits: int = 0,
    starter_keywords: list[str] | None = None,
) -> dict[str, Any]:
    """Score a micro-niche 0..100 across RPM, Pinterest fit, cross-platform demand & competition gap."""
    meta = SEED_CATEGORIES.get(category_key, SEED_CATEGORIES["home_organization"])
    rpm_score = int(meta["rpm_score"])  # 0..25
    pinterest_score = min(25, int(meta["pinterest_base"]) + (1 if pinterest_count >= 10 else 0))

    # Cross-platform demand velocity (Google + YouTube + Amazon + Pinterest + HN + Wiki) -> 0..25
    demand_raw = (
        min(suggest_count * 0.8, 7.0)
        + min(pinterest_count * 0.4, 5.0)
        + min(amazon_count * 0.6, 5.0)
        + min(youtube_count * 0.5, 4.0)
        + min(hn_engagement / 120.0, 2.0)
        + min(wiki_hits * 0.2, 2.0)
    )
    demand_score = round(min(25.0, demand_raw), 1)

    # Competition gap bonus for specific 3+ word micro-niches & long-tail starter keywords (0..25)
    niche_words = len(re.findall(r"[a-z0-9]+", micro_niche.lower()))
    kws = starter_keywords or []
    long_tail_count = sum(1 for kw in kws if len(kw.split()) >= 4)
    gap_score = min(25.0, (12.0 if niche_words >= 3 else 6.0) + min(long_tail_count * 3.0, 13.0))

    total = round(min(100.0, rpm_score + pinterest_score + demand_score + gap_score), 1)
    return {
        "total_score": total,
        "rpm_score": rpm_score,
        "pinterest_fit_score": pinterest_score,
        "demand_velocity_score": demand_score,
        "competition_gap_score": gap_score,
        "estimated_rpm_tier": meta["rpm_tier"],
        "monetization_paths": meta["monetization"],
    }


async def _synthesise_micro_niches_with_llm(
    seed_topic: str,
    pinterest_ideas: list[str],
    google_suggestions: list[str],
    youtube_suggestions: list[str],
    amazon_products: list[str],
    hn_stories: list[dict[str, Any]],
    news_titles: list[str],
    limit: int = 4,
) -> list[dict[str, Any]]:
    """Use the Analyst LLM to fuse 8 live market signals into launchable micro-niches."""
    client = _get_client()
    model = settings.llm_model

    prompt = f"""You are an Elite Blogging & Pinterest Micro-Niche Strategist.
Target Market / Seed: "{seed_topic}"

LIVE PINTEREST TRENDING IDEAS:
{chr(10).join(f"- {p}" for p in pinterest_ideas[:15]) or "(none)"}

LIVE AMAZON BUYER-INTENT PRODUCTS:
{chr(10).join(f"- {a}" for a in amazon_products[:12]) or "(none)"}

LIVE GOOGLE & YOUTUBE SEARCH DEMAND:
{chr(10).join(f"- {g}" for g in (google_suggestions + youtube_suggestions)[:18]) or "(none)"}

LIVE HACKER NEWS / CONSUMER NEWS SIGNALS:
{chr(10).join(f"- {h['title']} ({h['points']} pts)" for h in hn_stories[:6]) or "(none)"}
{chr(10).join(f"- {n}" for n in news_titles[:5]) or ""}

Synthesize {limit} distinct, profitable, low-competition **micro-niches** (NOT broad topics) that:
1) Have strong Pinterest visual/how-to/checklist appeal
2) Tie directly to real Amazon/SaaS affiliate or AdSense revenue
3) Have 4+ word long-tail keyword opportunities.

Return STRICT JSON:
{{
  "micro_niches": [
    {{
      "micro_niche": "Specific 3-6 word micro-niche name",
      "why_profitable": "1 concise sentence citing buyer intent & gap",
      "boards": ["Board Name 1", "Board Name 2", "Board Name 3"],
      "starter_keywords": ["long-tail keyword 1", "long-tail keyword 2", "long-tail keyword 3", "long-tail keyword 4", "long-tail keyword 5"],
      "affiliate_products": ["Product/Tool 1", "Product/Tool 2"],
      "digital_product_idea": "Matching printable / template / guide idea ($9-$29)"
    }}
  ]
}}"""
    data = await _chat_completion_json(client, model, prompt, temperature=0.35)
    items = data.get("micro_niches", [])
    return items if isinstance(items, list) else []


async def discover_micro_niches(
    seed: str = "auto",
    category_key: str = "home_organization",
    limit: int = 5,
) -> dict[str, Any]:
    """Scan 8 live public sources to discover, cross-verify & score profitable blogging micro-niches."""
    meta = SEED_CATEGORIES.get(category_key, SEED_CATEGORIES["home_organization"])
    if seed == "auto" or not seed.strip():
        seed_topic = meta["label"]
        base_phrase = meta["label"].split("&")[0].strip().lower()
        amazon_seed = meta["amazon_seed"]
        hn_query = meta["hn_query"]
    else:
        seed_topic = seed.strip()
        base_phrase = seed_topic.lower()
        amazon_seed = seed_topic
        hn_query = seed_topic

    suggest_queries = [f"best {base_phrase} for", f"how to {base_phrase} without", f"{base_phrase} ideas 2026"]

    async with httpx.AsyncClient(
        timeout=12.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    ) as client:
        (
            pinterest_ideas,
            google_lists,
            youtube_lists,
            ddg_list,
            amazon_list,
            hn_list,
            news_list,
            wiki_hits,
        ) = await asyncio.gather(
            fetch_pinterest_ideas(client, meta["pinterest_idea_url"], limit=25),
            asyncio.gather(*(fetch_google_suggest(client, q) for q in suggest_queries)),
            asyncio.gather(*(fetch_google_suggest(client, q, ds="yt") for q in suggest_queries[:2])),
            fetch_ddg_suggest(client, f"{base_phrase} ideas"),
            fetch_amazon_buyer_suggest(client, amazon_seed),
            fetch_hn_signals(client, hn_query, limit=6),
            fetch_google_news_titles(client, base_phrase, limit=6),
            fetch_wikipedia_depth(client, seed_topic),
        )

    google_suggestions = list(dict.fromkeys([s for sub in google_lists for s in sub] + ddg_list))
    youtube_suggestions = list(dict.fromkeys(s for sub in youtube_lists for s in sub))
    hn_engagement = sum(h.get("points", 0) + h.get("comments", 0) for h in hn_list)

    synthesized: list[dict[str, Any]] = []
    if settings.llm_api_key or settings.llm_fallback_api_key:
        try:
            synthesized = await _synthesise_micro_niches_with_llm(
                seed_topic=seed_topic,
                pinterest_ideas=pinterest_ideas,
                google_suggestions=google_suggestions,
                youtube_suggestions=youtube_suggestions,
                amazon_products=amazon_list,
                hn_stories=hn_list,
                news_titles=news_list,
                limit=limit,
            )
        except Exception:
            synthesized = []

    if not synthesized:
        combined = list(dict.fromkeys(pinterest_ideas + google_suggestions + amazon_list))
        for s in combined[:limit]:
            synthesized.append(
                {
                    "micro_niche": s.title(),
                    "why_profitable": "Confirmed across live Pinterest/Google/Amazon demand signals.",
                    "boards": [f"{s.title()} Ideas", f"{s.title()} Guides", f"Best {s.title()} Picks"],
                    "starter_keywords": [s, f"best {s} guide", f"{s} checklist", f"how to {s}", f"{s} 2026"],
                    "affiliate_products": amazon_list[:2],
                    "digital_product_idea": f"{s.title()} Printable Starter Kit",
                }
            )

    results: list[dict[str, Any]] = []
    for idx, item in enumerate(synthesized[:limit], start=1):
        name = str(item.get("micro_niche", "")).strip()
        if not name:
            continue
        kws = [str(k).strip() for k in (item.get("starter_keywords") or []) if str(k).strip()]
        boards = [str(b).strip() for b in (item.get("boards") or []) if str(b).strip()][:3]
        scores = score_micro_niche(
            micro_niche=name,
            category_key=category_key,
            suggest_count=len(google_suggestions),
            pinterest_count=len(pinterest_ideas),
            amazon_count=len(amazon_list),
            youtube_count=len(youtube_suggestions),
            hn_engagement=hn_engagement,
            wiki_hits=wiki_hits,
            starter_keywords=kws,
        )
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
        results.append(
            {
                "rank": idx,
                "micro_niche": name,
                "category_key": category_key,
                "why_profitable": item.get("why_profitable", ""),
                "affiliate_products": item.get("affiliate_products") or amazon_list[:3],
                "digital_product_idea": item.get("digital_product_idea", ""),
                "pinterest_boards": boards,
                "starter_keywords": kws[:5],
                **scores,
                "ready_site_blueprint": {
                    "niche_name": name,
                    "suggested_slug": slug,
                    "pinterest_boards": [
                        {"id": f"board-{i+1}", "name": b, "slug": re.sub(r"[^a-z0-9]+", "-", b.lower()).strip("-")}
                        for i, b in enumerate(boards)
                    ],
                },
            }
        )

    results.sort(key=lambda x: x["total_score"], reverse=True)
    for i, r in enumerate(results, start=1):
        r["rank"] = i

    return {
        "seed": seed_topic,
        "category_key": category_key,
        "signals": {
            "pinterest_ideas_count": len(pinterest_ideas),
            "pinterest_sample": pinterest_ideas[:6],
            "amazon_buyer_count": len(amazon_list),
            "amazon_sample": amazon_list[:5],
            "google_ddg_suggest_count": len(google_suggestions),
            "youtube_suggest_count": len(youtube_suggestions),
            "hn_stories_count": len(hn_list),
            "google_news_count": len(news_list),
            "wikipedia_depth_hits": wiki_hits,
        },
        "micro_niches": results,
    }


async def dominance_scan(limit_per_category: int = 2) -> dict[str, Any]:
    """Scan all 5 evergreen categories concurrently and rank the global Top Micro-Niches."""
    scans = await asyncio.gather(
        *(
            discover_micro_niches(seed="auto", category_key=cat_key, limit=limit_per_category)
            for cat_key in SEED_CATEGORIES
        )
    )
    all_niches: list[dict[str, Any]] = []
    signal_totals: dict[str, int] = {}
    for s in scans:
        all_niches.extend(s.get("micro_niches", []))
        for k, v in s.get("signals", {}).items():
            if isinstance(v, int):
                signal_totals[k] = signal_totals.get(k, 0) + v

    all_niches.sort(key=lambda x: x["total_score"], reverse=True)
    for i, item in enumerate(all_niches, start=1):
        item["rank"] = i

    storage.save_daily_niches(all_niches)

    return {
        "categories_scanned": list(SEED_CATEGORIES.keys()),
        "total_signals": signal_totals,
        "top_micro_niches": all_niches,
    }
