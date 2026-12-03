"""Official Model Context Protocol (MCP) Server for the 10-Site Smart Blogging Beast.

Exposes the multi-site portfolio, research, isolated vector memory, generation,
publishing, and distribution pipeline as standard MCP tools.
"""

from mcp.server.mcpserver import MCPServer

from agents import fix_article_draft, run_writer_pipeline
from config import settings
from distributor import build_social_promo_pack, push_to_postiz, send_web_push
from media import fetch_and_optimize_webp
from memory import VectorMemory
from miner import crawl_sitemap_urls, mine_longtail_keywords, scrape_page_structure
from models import TopicInput
from pinterest_radar import (
    analyze_pinterest_niche_profitability,
    analyze_winning_pins,
    scan_pinterest_trends,
)
from pruner import analyze_gsc_opportunities, refresh_existing_post
from publisher import notify_indexnow, publish_to_wordpress
from quality_gate import evaluate_draft, inject_affiliate_links, inject_faq_schema
from research import (
    build_research_brief,
    fetch_super_trends,
    fetch_trend_topics,
    search_live_web,
)
from sites import get_site, load_sites
import storage

mcp = MCPServer("smart-blogging-beast")
memory = VectorMemory()


@mcp.tool()
async def list_configured_sites() -> list[dict]:
    """List all configured sites (up to 10) with their niche, domain, and enabled status."""
    return [
        {
            "site_id": s.site_id,
            "enabled": s.enabled,
            "domain": s.domain,
            "niche_name": s.niche_name,
            "qdrant_collection": s.qdrant_collection,
            "daily_publish_limit": s.daily_publish_limit,
        }
        for s in load_sites()
    ]


@mcp.tool()
async def scan_fresh_trends(
    site_id: str = "site-01",
    rss_urls: list[str] | None = None,
    limit_per_feed: int = 5,
) -> list[dict]:
    """Scan RSS/Reddit/HN feeds for a site and return only fresh topics not yet in its Qdrant memory."""
    site = get_site(site_id)
    feeds = rss_urls if rss_urls is not None else site.rss_feeds
    candidates = fetch_trend_topics(feeds, limit_per_feed)
    fresh: list[dict] = []
    for item in candidates:
        is_dup, _, _ = await memory.check_duplicate_and_get_links(
            item["keyword"], collection_name=site.qdrant_collection
        )
        if not is_dup:
            item["site_id"] = site.site_id
            fresh.append(item)
    return fresh


@mcp.tool()
async def scan_super_radar_for_site(
    site_id: str = "site-01",
    include_google_trends: bool = True,
    limit_per_feed: int = 8,
) -> list[dict]:
    """Run Super Radar (RSS + Google News + Google Trends) with heat scoring & deduplication for a site."""
    site = get_site(site_id)
    candidates = await fetch_super_trends(
        rss_urls=site.rss_feeds,
        niche_keywords=site.niche_keywords,
        include_google_trends=include_google_trends,
        limit_per_feed=limit_per_feed,
    )
    fresh: list[dict] = []
    for item in candidates:
        is_dup, _, _ = await memory.check_duplicate_and_get_links(
            item["keyword"], collection_name=site.qdrant_collection
        )
        if not is_dup:
            item["site_id"] = site.site_id
            fresh.append(item)
    return fresh


@mcp.tool()
async def check_topic_cannibalization(keyword: str, site_id: str = "site-01") -> dict:
    """Check a site's isolated Qdrant Vector Memory to prevent duplicates and get internal links."""
    site = get_site(site_id)
    is_dup, score, links = await memory.check_duplicate_and_get_links(
        keyword, collection_name=site.qdrant_collection
    )
    return {
        "site_id": site.site_id,
        "is_duplicate": is_dup,
        "top_similarity_score": round(score, 3),
        "threshold": settings.similarity_threshold,
        "internal_link_candidates": [lnk.model_dump() for lnk in links],
    }


@mcp.tool()
async def research_live_serp(query: str, max_results: int = 6) -> list[dict]:
    """Search the live 2026 web via Tavily or Brave Search to gather verified sources."""
    sources = await search_live_web(query, max_results=max_results)
    return [s.model_dump() for s in sources]


@mcp.tool()
async def generate_and_publish_article(
    keyword: str,
    site_id: str = "site-01",
    category: str = "Guides",
    content_type: str = "evergreen",
    publish_status: str | None = None,
) -> dict:
    """Run the full autonomous pipeline for a specific site in the 10-site portfolio."""
    site = get_site(site_id)
    if not site.enabled:
        return {"status": "rejected_disabled", "site_id": site_id, "reason": "Site is disabled."}

    today_count = storage.get_today_publish_count(site.site_id)
    if today_count >= site.daily_publish_limit:
        return {
            "status": "rejected_daily_limit",
            "site_id": site_id,
            "reason": f"Daily limit reached ({today_count}/{site.daily_publish_limit}).",
        }

    topic = TopicInput(
        site_id=site_id,
        keyword=keyword,
        category=category,
        content_type="trend" if content_type == "trend" else "evergreen",
        publish_status=publish_status,  # type: ignore[arg-type]
    )

    is_dup, score, internal_links = await memory.check_duplicate_and_get_links(
        topic.keyword, collection_name=site.qdrant_collection
    )
    if is_dup:
        return {
            "site_id": site_id,
            "status": "rejected_duplicate",
            "reason": f"Similarity {score:.2f} >= {settings.similarity_threshold}",
        }

    brief = await build_research_brief(topic.keyword)
    draft = await run_writer_pipeline(topic, brief, internal_links, site)
    quality = evaluate_draft(draft)

    if not quality.passed:
        draft = await fix_article_draft(draft, quality.issues, site)
        quality = evaluate_draft(draft)
        if not quality.passed:
            return {
                "site_id": site_id,
                "status": "rejected_quality",
                "title": draft.title,
                "quality": quality.model_dump(),
            }

    final_html = inject_faq_schema(draft, site.domain, category=topic.category)
    if site.affiliate_rules:
        final_html = inject_affiliate_links(final_html, site.affiliate_rules)
    image_data = await fetch_and_optimize_webp(draft.image_query)
    status = topic.publish_status or site.default_publish_status

    post_id, post_url = await publish_to_wordpress(
        site=site,
        draft=draft,
        html_with_schema=final_html,
        category=topic.category,
        status=status,
        image_data=image_data,
    )

    await memory.store_article(
        keyword=topic.keyword,
        title=draft.title,
        url=post_url,
        summary=draft.answer_first_summary,
        collection_name=site.qdrant_collection,
    )
    storage.record_article(
        site_id=site_id,
        post_id=post_id,
        keyword=topic.keyword,
        title=draft.title,
        post_url=post_url,
        status=status,
        word_count=draft.word_count,
        quality_score=quality.score,
    )
    if status == "publish":
        await notify_indexnow(site, post_url)
        await send_web_push(site, draft.title, draft.answer_first_summary, post_url)
        await push_to_postiz(site, draft.title, draft.answer_first_summary, post_url)

    return {
        "site_id": site_id,
        "status": "published" if status == "publish" else "drafted",
        "post_id": post_id,
        "post_url": post_url,
        "title": draft.title,
        "quality": quality.model_dump(),
    }


@mcp.tool()
async def refresh_aging_article(
    post_id: int, keyword: str, site_id: str = "site-01", category: str = "Guides"
) -> dict:
    """Re-research and update an aging WordPress article with fresh 2026 facts and IndexNow."""
    return await refresh_existing_post(site_id, post_id, keyword, category)


@mcp.tool()
async def enqueue_site_keywords(
    site_id: str, keywords: list[str], category: str = "Guides"
) -> dict:
    """Add Evergreen keywords to a site's persistent SQLite queue."""
    added = storage.enqueue_keywords(site_id, keywords, category, "evergreen")
    return {"site_id": site_id, "added": added}


@mcp.tool()
async def get_aging_articles_for_refresh(
    site_id: str = "site-01", older_than_days: int = 60, limit: int = 10
) -> list[dict]:
    """Find aging articles in the SQLite ledger ready for a 2026 content refresh."""
    return storage.get_stale_articles(site_id, older_than_days, limit)


@mcp.tool()
async def scrape_and_extract_page(url: str, max_chars: int = 6000) -> dict:
    """Deep-scrape a web page to extract its H2/H3 outline, word count, tables, and clean text."""
    return await scrape_page_structure(url, max_chars=max_chars)


@mcp.tool()
async def mine_serp_competitors(query: str, top_n: int = 3) -> dict:
    """Search live SERP for a query and deep-scrape the top N competitor pages for gap analysis."""
    sources = await search_live_web(query, max_results=max(top_n, 5))
    scraped_pages = []
    for src in sources[:top_n]:
        scraped_pages.append(await scrape_page_structure(src.url, max_chars=3500))
    return {
        "query": query,
        "serp_urls": [s.url for s in sources],
        "competitor_deep_dives": scraped_pages,
    }


@mcp.tool()
async def mine_and_enqueue_keywords(
    seed: str,
    site_id: str = "site-01",
    auto_enqueue: bool = False,
    category: str = "Guides",
) -> dict:
    """Mine real long-tail keywords from Google Autocomplete and optionally enqueue unique ones."""
    site = get_site(site_id)
    raw_keywords = await mine_longtail_keywords(seed, include_modifiers=True)
    added = 0
    if auto_enqueue and raw_keywords:
        added = storage.enqueue_keywords(site.site_id, raw_keywords, category, "evergreen")
    return {
        "site_id": site.site_id,
        "seed": seed,
        "discovered_count": len(raw_keywords),
        "keywords": raw_keywords,
        "enqueued_count": added,
    }


@mcp.tool()
async def crawl_site_sitemap(sitemap_url: str, limit: int = 100) -> dict:
    """Crawl an XML sitemap (or sitemap index) to extract all URLs for auditing or linking."""
    urls = await crawl_sitemap_urls(sitemap_url, limit=limit)
    return {"sitemap_url": sitemap_url, "count": len(urls), "urls": urls}


@mcp.tool()
async def generate_social_promo_pack(
    title: str, summary: str, post_url: str, keyword: str, domain: str = ""
) -> dict:
    """Generate X thread, LinkedIn post, 45s short video script, Pinterest caption, and newsletter blurb."""
    return build_social_promo_pack(title, summary, post_url, keyword, domain)


@mcp.tool()
async def analyze_gsc_refresh_opportunities(
    site_id: str = "site-01", days: int = 28, rows_override: list[dict] | None = None
) -> dict:
    """Analyze Google Search Console data to find Striking Distance (pos 5-15) & Low-CTR articles to refresh."""
    site = get_site(site_id)
    return analyze_gsc_opportunities(site.gsc_site_url or site.wp_url, days=days, rows_override=rows_override)


@mcp.tool()
async def scan_pinterest_trend_radar(site_id: str = "site-01", limit: int = 12) -> dict:
    """Scan Pinterest Ideas, Google Trends, News & Autocomplete for visual-intent Pinterest trends."""
    site = get_site(site_id)
    trends = await scan_pinterest_trends(site, limit=limit)
    return {"site_id": site.site_id, "count": len(trends), "trends": trends}


@mcp.tool()
async def analyze_pinterest_winners(
    site_id: str = "site-01", metrics_override: list[dict] | None = None
) -> dict:
    """Analyze top-performing Pinterest Pins and suggest fresh variations."""
    site = get_site(site_id)
    return await analyze_winning_pins(site, metrics_override=metrics_override)


@mcp.tool()
async def analyze_profitable_pinterest_niches(site_id: str = "site-01", limit: int = 12) -> dict:
    """Analyze Pinterest trends for Commercial/Affiliate intent, 45-day seasonal timing, and profitability."""
    site = get_site(site_id)
    return await analyze_pinterest_niche_profitability(site, limit=limit)


if __name__ == "__main__":
    mcp.run(transport="stdio")
