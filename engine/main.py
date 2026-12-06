"""FastAPI service orchestrating the 10-Site Smart Blogging & Traffic Engine."""

import base64
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

from agents import fix_article_draft, run_writer_pipeline
from arbitrage import (
    ARBITRAGE_VERTICALS,
    build_arbitrage_campaign_pack,
    calculate_arbitrage_economics,
    evaluate_arbitrage_compliance,
)
from arbitrage_radars import (
    build_whale_spy_urls,
    dissect_competitor_funnel,
    evaluate_subsource_kill_switch,
    scan_arbitrage_spread_radar,
)
from arbitrage_shield import (
    build_2026_arbitrage_bridge_html,
    generate_cloudflare_ivt_worker,
)
from bot_geo_shield import (
    POSTBACK_TEMPLATES,
    analyze_zone_ids,
    build_protected_adsterra_bridge,
    fire_qualified_visit_postback,
    generate_bot_trap_snippet,
    reconcile_dual_csv_profit,
    recommend_geos_for_budget,
)
from competitor_spy import scan_easy_win_opportunity, spy_on_niche_competitors
from config import settings
from digital_products import (
    export_digital_products_pinterest_csv,
    publish_digital_product_pin,
)
from distributor import build_social_promo_pack, push_to_postiz, send_web_push
from media import (
    fetch_and_build_pinterest_pin,
    fetch_and_optimize_webp,
    generate_pinterest_pin_pack,
)
from memory import VectorMemory
from miner import build_topic_cluster, crawl_sitemap_urls, mine_longtail_keywords, scrape_page_structure
from models import PipelineResponse, TopicInput
from niche_radar import SEED_CATEGORIES, discover_micro_niches, dominance_scan
from pinterest_radar import (
    PINS_DIR,
    analyze_pinterest_niche_profitability,
    analyze_winning_pins,
    build_pinterest_rss_xml,
    publish_pin_to_pinterest,
    scan_pinterest_trends,
)
from pruner import analyze_gsc_opportunities, refresh_existing_post
from publisher import build_and_inject_in_article_images, notify_indexnow, publish_article
from quality_gate import enhance_article_ux, evaluate_draft, inject_affiliate_links, inject_faq_schema
from research import build_research_brief, fetch_super_trends, fetch_trend_topics
from seo_optimizer import audit_article_seo, fetch_paa_questions, fetch_semantic_entities
from sites import SiteConfig, add_site_to_registry, get_site, load_sites, next_available_site_id, upsert_site_slot
import storage

app = FastAPI(
    title="Smart Blogging & Traffic Beast Engine (10-Site Portfolio)",
    version="2.1.0",
    description="2026 Multi-Site GEO, Google Discover, Queue & Self-Healing Blogging Pipeline.",
)

memory = VectorMemory()
storage.init_db()


class RadarRequest(BaseModel):
    """Input payload for scanning RSS/Reddit trend feeds for a specific site."""

    site_id: str = "site-01"
    rss_urls: list[str] | None = None
    limit_per_feed: int = 5


class SuperRadarRequest(BaseModel):
    """Input payload for multi-source Super Radar (RSS + Google News + Google Trends)."""

    site_id: str = "site-01"
    rss_urls: list[str] | None = None
    include_google_trends: bool = True
    limit_per_feed: int = 8


class RefreshRequest(BaseModel):
    """Input payload for refreshing an aging WordPress post with 2026 live data."""

    site_id: str = "site-01"
    post_id: int
    keyword: str
    category: str = "Guides"


class QueueAddRequest(BaseModel):
    """Bulk enqueue Evergreen keywords for a target site."""

    site_id: str = "site-01"
    keywords: list[str]
    category: str = "Guides"
    content_type: str = "evergreen"


@app.get("/", response_class=HTMLResponse)
async def dashboard() -> str:
    """Serve the 10-Site Command Center Dashboard."""
    html_path = Path(__file__).resolve().parent / "dashboard.html"
    return html_path.read_text(encoding="utf-8")


@app.get("/health")
async def health() -> dict:
    """Health check endpoint for Docker and n8n."""
    sites = load_sites()
    enabled_count = sum(1 for s in sites if s.enabled)
    return {
        "status": "ok",
        "configured_sites": len(sites),
        "enabled_sites": enabled_count,
    }


@app.get("/sites")
async def list_sites() -> dict:
    """List all configured sites (up to 10) with today's publish usage."""
    sites = load_sites()
    return {
        "sites": [
            {
                "site_id": s.site_id,
                "enabled": s.enabled,
                "domain": s.domain,
                "niche_name": s.niche_name,
                "qdrant_collection": s.qdrant_collection,
                "daily_publish_limit": s.daily_publish_limit,
                "today_published": storage.get_today_publish_count(s.site_id),
                "default_publish_status": s.default_publish_status,
            }
            for s in sites
        ]
    }


@app.post("/articles/generate", response_model=PipelineResponse)
async def generate_and_publish(topic: TopicInput) -> PipelineResponse:
    """Run the full 8-stage self-healing pipeline for a target site and keyword."""
    if not settings.llm_api_key:
        raise HTTPException(status_code=400, detail="LLM_API_KEY is not configured.")

    try:
        site = get_site(topic.site_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if not site.enabled:
        raise HTTPException(status_code=400, detail=f"Site '{site.site_id}' is disabled in sites.json.")

    # 0. Enforce Daily Publish Limit
    today_count = storage.get_today_publish_count(site.site_id)
    if today_count >= site.daily_publish_limit:
        return PipelineResponse(
            site_id=site.site_id,
            status="rejected_daily_limit",
            keyword=topic.keyword,
            reason=f"Daily limit reached ({today_count}/{site.daily_publish_limit}).",
        )

    # 1. Isolated Vector Memory Check (Cannibalization Guard + Internal Links)
    is_duplicate, score, internal_links = await memory.check_duplicate_and_get_links(
        topic.keyword, collection_name=site.qdrant_collection
    )
    if is_duplicate:
        return PipelineResponse(
            site_id=site.site_id,
            status="rejected_duplicate",
            keyword=topic.keyword,
            reason=f"Semantic similarity {score:.2f} >= threshold {settings.similarity_threshold}.",
        )

    # 2. Live Web Research (Tavily / Brave)
    brief = await build_research_brief(topic.keyword)

    # 3. Multi-Agent Writer Pipeline (Analyst -> Architect/Writer)
    draft = await run_writer_pipeline(topic, brief, internal_links, site)

    # 4. Automated Quality Gate + Self-Healing Editor Retry Loop
    quality = evaluate_draft(draft)
    if not quality.passed:
        draft = await fix_article_draft(draft, quality.issues, site)
        quality = evaluate_draft(draft)
        if not quality.passed:
            return PipelineResponse(
                site_id=site.site_id,
                status="rejected_quality",
                keyword=topic.keyword,
                title=draft.title,
                quality=quality,
                reason="; ".join(quality.issues),
            )

    final_html = inject_faq_schema(draft, site.domain, category=topic.category)
    if site.affiliate_rules:
        final_html = inject_affiliate_links(final_html, site.affiliate_rules)
    final_html = enhance_article_ux(final_html, draft.answer_first_summary)
    final_html = await build_and_inject_in_article_images(site, final_html, draft.slug)

    # 5. Media Pipeline (>=1200px WebP for Google Discover)
    image_data = await fetch_and_optimize_webp(draft.image_query)

    # 6. Multi-Platform Publishing (WordPress / Google Blogger / GitHub Pages)
    target_status = topic.publish_status or site.default_publish_status
    post_id, post_url = await publish_article(
        site=site,
        draft=draft,
        html_with_schema=final_html,
        category=topic.category,
        status=target_status,
        image_data=image_data,
    )

    # 7. Store in Vector Memory + SQLite Ledger + Distribute
    await memory.store_article(
        keyword=topic.keyword,
        title=draft.title,
        url=post_url,
        summary=draft.answer_first_summary,
        collection_name=site.qdrant_collection,
    )
    storage.record_article(
        site_id=site.site_id,
        post_id=post_id,
        keyword=topic.keyword,
        title=draft.title,
        post_url=post_url,
        status=target_status,
        word_count=draft.word_count,
        quality_score=quality.score,
    )
    if target_status == "publish":
        await notify_indexnow(site, post_url)
        await send_web_push(site, draft.title, draft.answer_first_summary, post_url)
        await push_to_postiz(site, draft.title, draft.answer_first_summary, post_url)

    return PipelineResponse(
        site_id=site.site_id,
        status="published" if target_status == "publish" else "drafted",
        keyword=topic.keyword,
        title=draft.title,
        post_url=post_url,
        post_id=post_id,
        quality=quality,
    )


@app.get("/queue")
async def get_queue(site_id: str | None = None, limit: int = 30) -> dict:
    """List queued Evergreen/Trend keywords from SQLite."""
    return {"items": storage.list_queue(site_id=site_id, limit=limit)}


@app.post("/queue/add")
async def queue_add(req: QueueAddRequest) -> dict:
    """Bulk enqueue Evergreen keywords into SQLite for a site."""
    added = storage.enqueue_keywords(req.site_id, req.keywords, req.category, req.content_type)
    return {"site_id": req.site_id, "added": added}


@app.post("/queue/process/{site_id}", response_model=PipelineResponse)
async def queue_process_next(site_id: str) -> PipelineResponse:
    """Pop the next pending keyword for site_id and run the full pipeline."""
    item = storage.pop_next_keyword(site_id)
    if not item:
        raise HTTPException(status_code=404, detail=f"No pending keywords in queue for '{site_id}'.")

    try:
        result = await generate_and_publish(
            TopicInput(
                site_id=item["site_id"],
                keyword=item["keyword"],
                category=item["category"],
                content_type=item["content_type"],
            )
        )
        final_q_status = "done" if result.status in ("published", "drafted") else "failed"
        storage.update_queue_status(item["id"], final_q_status)
        return result
    except Exception:
        storage.update_queue_status(item["id"], "failed")
        raise


@app.get("/ledger")
async def get_ledger(limit: int = 25) -> dict:
    """Return recent published/drafted articles from the SQLite ledger."""
    return {"articles": storage.list_recent_ledger(limit=limit)}


@app.get("/ledger/stale/{site_id}")
async def get_stale(site_id: str, older_than_days: int = 60, limit: int = 10) -> dict:
    """Find aging articles ready for automated 2026 refresh."""
    return {"stale_articles": storage.get_stale_articles(site_id, older_than_days, limit)}


@app.post("/radar/scan")
async def scan_trends(req: RadarRequest) -> dict[str, list[dict]]:
    """Scan RSS/Reddit feeds for a site and return only fresh uncovered topics."""
    try:
        site = get_site(req.site_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    feeds = req.rss_urls if req.rss_urls is not None else site.rss_feeds
    candidates = fetch_trend_topics(feeds, req.limit_per_feed)
    fresh_topics: list[dict] = []

    for item in candidates:
        is_dup, _, _ = await memory.check_duplicate_and_get_links(
            item["keyword"], collection_name=site.qdrant_collection
        )
        if not is_dup:
            item["site_id"] = site.site_id
            fresh_topics.append(item)

    return {"fresh_topics": fresh_topics}


@app.post("/radar/super")
async def scan_super_trends(req: SuperRadarRequest) -> dict[str, list[dict]]:
    """Run Super Radar (RSS + Google News + Google Trends) with heat scoring & deduplication."""
    try:
        site = get_site(req.site_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    feeds = req.rss_urls if req.rss_urls is not None else site.rss_feeds
    candidates = await fetch_super_trends(
        rss_urls=feeds,
        niche_keywords=site.niche_keywords,
        include_google_trends=req.include_google_trends,
        limit_per_feed=req.limit_per_feed,
    )
    fresh_topics: list[dict] = []

    for item in candidates:
        is_dup, _, _ = await memory.check_duplicate_and_get_links(
            item["keyword"], collection_name=site.qdrant_collection
        )
        if not is_dup:
            item["site_id"] = site.site_id
            fresh_topics.append(item)

    return {"fresh_topics": fresh_topics}


@app.post("/articles/refresh")
async def refresh_article(req: RefreshRequest) -> dict:
    """Refresh an underperforming or aging article and re-ping IndexNow."""
    return await refresh_existing_post(req.site_id, req.post_id, req.keyword, req.category)


class KeywordMineRequest(BaseModel):
    """Input payload for mining long-tail keywords from Google Autocomplete."""

    seed: str
    site_id: str = "site-01"
    auto_enqueue: bool = False
    category: str = "Guides"


@app.post("/mine/keywords")
async def api_mine_keywords(req: KeywordMineRequest) -> dict:
    """Mine long-tail keywords and optionally add them to the site's SQLite queue."""
    keywords = await mine_longtail_keywords(req.seed, include_modifiers=True)
    added = 0
    if req.auto_enqueue and keywords:
        added = storage.enqueue_keywords(req.site_id, keywords, req.category, "evergreen")
    return {"site_id": req.site_id, "count": len(keywords), "added": added, "keywords": keywords}


@app.get("/mine/scrape")
async def api_scrape_page(url: str) -> dict:
    """Deep-scrape any URL for headings, word count, tables, and clean text."""
    return await scrape_page_structure(url)


@app.get("/mine/sitemap")
async def api_crawl_sitemap(sitemap_url: str, limit: int = 100) -> dict:
    """Crawl an XML sitemap to extract URLs."""
    urls = await crawl_sitemap_urls(sitemap_url, limit=limit)
    return {"count": len(urls), "urls": urls}


class TopicClusterRequest(BaseModel):
    site_id: str = "site-01"
    seed: str
    category: str = "Guides"
    spoke_count: int = 5
    auto_enqueue: bool = True


@app.post("/mine/cluster")
async def api_build_topic_cluster(req: TopicClusterRequest) -> dict:
    """Generate a 1 Pillar + N Spokes Topic Cluster and optionally enqueue all into keyword_queue."""
    site = get_site(req.site_id)
    cluster = await build_topic_cluster(req.seed, spoke_count=req.spoke_count)
    added = 0
    if req.auto_enqueue:
        added = storage.enqueue_keywords(
            site.site_id, cluster["all_keywords"], category=req.category, content_type="evergreen"
        )
    return {"site_id": site.site_id, **cluster, "enqueued": added}


class PromoPackRequest(BaseModel):
    """Input payload for generating multi-channel social promo assets."""

    title: str
    summary: str
    post_url: str = ""
    keyword: str
    domain: str = ""


@app.post("/promo/pack")
async def api_promo_pack(req: PromoPackRequest) -> dict:
    """Generate X thread, LinkedIn post, 45s short video script, Pinterest caption, and newsletter blurb."""
    return build_social_promo_pack(
        title=req.title,
        summary=req.summary,
        post_url=req.post_url,
        keyword=req.keyword,
        domain=req.domain,
    )


class PinterestPinRequest(BaseModel):
    """Input payload for generating a 1000x1500 vertical Pinterest Pin."""

    query: str
    title: str
    domain: str = ""
    raw_webp: bool = False


@app.post("/media/pinterest-pin")
async def api_pinterest_pin(req: PinterestPinRequest):
    """Fetch/generate a base image and return a 1000x1500 WebP Pinterest Pin."""
    res = await fetch_and_build_pinterest_pin(req.query, req.title, req.domain)
    if not res:
        raise HTTPException(status_code=502, detail="Could not fetch or generate base image.")
    pin_bytes, alt_text = res
    if req.raw_webp:
        return Response(content=pin_bytes, media_type="image/webp")
    return {
        "ok": True,
        "format": "WEBP",
        "dimensions": "1000x1500",
        "bytes": len(pin_bytes),
        "alt": alt_text,
        "base64_webp": base64.b64encode(pin_bytes).decode("ascii"),
    }


@app.post("/media/pin-pack")
async def api_pinterest_pin_pack(req: PinterestPinRequest) -> dict:
    """Generate 3 distinct 1000x1500 magazine-grade Pin variations from one unique image."""
    res = await fetch_and_optimize_webp(req.query, prefer_ai=True)
    if not res:
        raise HTTPException(status_code=502, detail="Could not fetch or generate base image.")
    img_bytes, alt_text = res
    pack = generate_pinterest_pin_pack(img_bytes, title=req.title, domain=req.domain, fmt="WEBP")
    return {
        "ok": True,
        "alt": alt_text,
        "count": len(pack),
        "pins": [
            {
                "style": p["style"],
                "badge": p["badge"],
                "bytes": len(p["bytes"]),
                "base64_webp": base64.b64encode(p["bytes"]).decode("ascii"),
            }
            for p in pack
        ],
    }


class GscAnalyzeRequest(BaseModel):
    """Input payload for Google Search Console Striking Distance & Low-CTR analysis."""

    site_id: str = "site-01"
    days: int = 28
    rows_override: list[dict] | None = None


@app.post("/pruner/gsc-analyze")
async def api_gsc_analyze(req: GscAnalyzeRequest) -> dict:
    """Analyze GSC data (or passed rows) to surface Striking Distance (pos 5-15) & Low-CTR refresh targets."""
    site = get_site(req.site_id)
    target_url = site.gsc_site_url or site.wp_url
    return analyze_gsc_opportunities(
        gsc_site_url=target_url, days=req.days, rows_override=req.rows_override
    )


class PinterestRadarRequest(BaseModel):
    """Input payload for scanning Pinterest visual-intent trends."""

    site_id: str = "site-01"
    limit: int = 12


@app.post("/pinterest/radar")
async def api_pinterest_radar(req: PinterestRadarRequest) -> dict:
    """Run the multi-source Pinterest Trend & Visual-Intent Radar for a site."""
    site = get_site(req.site_id)
    trends = await scan_pinterest_trends(site, limit=req.limit)
    return {"site_id": site.site_id, "count": len(trends), "trends": trends}


class PinterestPublishRequest(BaseModel):
    """Input payload for publishing a 1000x1500 Pin via Pinterest API v5."""

    site_id: str = "site-01"
    title: str
    summary: str
    destination_url: str
    image_query: str
    keyword: str


@app.post("/pinterest/publish")
async def api_pinterest_publish(req: PinterestPublishRequest) -> dict:
    """Generate and publish a 1000x1500 Pin to the site's Pinterest board."""
    site = get_site(req.site_id)
    return await publish_pin_to_pinterest(
        site=site,
        title=req.title,
        summary=req.summary,
        destination_url=req.destination_url,
        image_query=req.image_query,
        keyword=req.keyword,
    )


class PinterestWinnersRequest(BaseModel):
    """Input payload for analyzing winning Pins on a site."""

    site_id: str = "site-01"
    metrics_override: list[dict] | None = None


@app.post("/pinterest/winners")
async def api_pinterest_winners(req: PinterestWinnersRequest) -> dict:
    """Analyze winning Pins and return recommended follow-up variations."""
    site = get_site(req.site_id)
    return await analyze_winning_pins(site, metrics_override=req.metrics_override)


@app.post("/pinterest/niche-analyzer")
async def api_pinterest_niche_analyzer(req: PinterestRadarRequest) -> dict:
    """Rank Pinterest trends by Commercial Intent, Seasonal Timing (45-day lookahead) & Visual Fit."""
    site = get_site(req.site_id)
    return await analyze_pinterest_niche_profitability(site, limit=req.limit)


PINTEREST_IDEA_CATEGORIES = {
    "home_decor": "https://www.pinterest.com/ideas/home-decor/935249274030/",
    "diy_and_crafts": "https://www.pinterest.com/ideas/diy-and-crafts/934876475639/",
    "food_and_drink": "https://www.pinterest.com/ideas/food-and-drink/918530398158/",
    "design": "https://www.pinterest.com/ideas/design/902267521015/",
    "beauty": "https://www.pinterest.com/ideas/beauty/935541271955/",
    "travel": "https://www.pinterest.com/ideas/travel/908182459161/",
    "womens_fashion": "https://www.pinterest.com/ideas/womens-fashion/948967005229/",
}


@app.get("/pinterest/live-ideas")
async def api_pinterest_live_ideas(category: str = "home_decor", limit: int = 24) -> dict:
    """Fetch live trending sub-topics directly from Pinterest Ideas pages."""
    import httpx as _httpx
    from niche_radar import USER_AGENT, fetch_pinterest_ideas

    url = PINTEREST_IDEA_CATEGORIES.get(category, PINTEREST_IDEA_CATEGORIES["home_decor"])
    async with _httpx.AsyncClient(timeout=12.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        ideas = await fetch_pinterest_ideas(client, url, limit=limit)
    return {"category": category, "count": len(ideas), "trends": ideas}


class NicheRadarRequest(BaseModel):
    seed: str = "auto"
    category_key: str = "home_organization"
    limit: int = 5


@app.get("/niche-radar/categories")
def api_niche_radar_categories() -> dict:
    """List supported high-RPM evergreen blogging categories for Micro-Niche Radar."""
    return {
        "categories": [
            {"key": k, "label": v["label"], "rpm_tier": v["rpm_tier"], "monetization": v["monetization"]}
            for k, v in SEED_CATEGORIES.items()
        ]
    }


@app.post("/niche-radar/scan")
async def api_niche_radar_scan(req: NicheRadarRequest) -> dict:
    """Discover & score profitable blogging micro-niches from 8 live sources."""
    return await discover_micro_niches(seed=req.seed, category_key=req.category_key, limit=req.limit)


@app.get("/niche-radar/daily")
def api_niche_radar_daily(limit: int = 10) -> dict:
    """Return today's (or latest) saved rising micro-niches for instant Dashboard rendering."""
    return storage.get_latest_daily_niches(limit=limit)


@app.post("/niche-radar/dominance-scan")
async def api_niche_radar_dominance_scan(limit_per_category: int = 2) -> dict:
    """Scan all 5 evergreen categories concurrently and rank the Global Top Micro-Niches."""
    return await dominance_scan(limit_per_category=limit_per_category)


class CompetitorSpyRequest(BaseModel):
    query: str
    limit: int = 4


@app.post("/niche-radar/competitor-spy")
async def api_competitor_spy(req: CompetitorSpyRequest) -> dict:
    """Scrape top ranking competitors for a niche/keyword and generate an Outrank Blueprint."""
    return await spy_on_niche_competitors(query=req.query, limit=req.limit)


@app.post("/seo/easy-win")
async def api_seo_easy_win(req: CompetitorSpyRequest) -> dict:
    """Detect forum/UGC gaps & thin competitors to score Easy-Win ranking potential."""
    return await scan_easy_win_opportunity(keyword=req.query, limit=req.limit)


@app.get("/pruner/published/{site_id}")
def api_pruner_published(site_id: str, limit: int = 10) -> dict:
    """List published articles for a site ready for Striking Distance refresh."""
    get_site(site_id)
    return {"site_id": site_id, "articles": storage.get_published_articles(site_id=site_id, limit=limit)}


class SeoPaaRequest(BaseModel):
    keyword: str
    limit: int = 6


@app.post("/seo/paa")
async def api_seo_paa(req: SeoPaaRequest) -> dict:
    """Mine real-time Google Autocomplete People-Also-Ask question queries + semantic entities."""
    questions, entities = await __import__("asyncio").gather(
        fetch_paa_questions(req.keyword, limit=req.limit),
        fetch_semantic_entities(req.keyword, limit=10),
    )
    return {
        "keyword": req.keyword,
        "questions": questions,
        "semantic_entities": entities,
        "count": len(questions),
    }


class LaunchNicheSiteRequest(BaseModel):
    micro_niche: str
    domain: str = ""
    publish_platform: str = "github_pages"
    pinterest_boards: list[str] = []
    starter_keywords: list[str] = []


@app.post("/sites/launch-from-niche")
def api_launch_site_from_niche(req: LaunchNicheSiteRequest) -> dict:
    """1-click create a new GitHub Pages site in sites.json from a Micro-Niche Radar card & seed its queue."""
    import re as _re

    site_id = next_available_site_id()
    platform = req.publish_platform if req.publish_platform in ("wordpress", "blogger", "github_pages") else "github_pages"
    if req.domain.strip():
        domain = req.domain.strip()
    elif platform == "github_pages":
        domain = f"fettoumiwahib8-sys.github.io/vigilant-octo-engine/sites/{site_id}"
    else:
        slug = _re.sub(r"[^a-z0-9]+", "-", req.micro_niche.lower()).strip("-")[:35] or site_id
        domain = f"{slug}.blogspot.com"

    boards = [
        {
            "id": f"board-{i+1}",
            "name": b,
            "slug": _re.sub(r"[^a-z0-9]+", "-", b.lower()).strip("-"),
            "keywords": [b.lower()],
        }
        for i, b in enumerate(req.pinterest_boards[:3])
        if b.strip()
    ]
    new_site = SiteConfig(
        site_id=site_id,
        enabled=(platform == "github_pages"),
        account_type="blog",
        publish_platform=platform,
        domain=domain,
        niche_name=req.micro_niche,
        target_audience=f"Readers interested in {req.micro_niche}",
        qdrant_collection=f"beast_{site_id.replace('-', '_')}",
        niche_keywords=req.starter_keywords[:5],
        pinterest_boards=boards,
        default_publish_status="publish" if platform == "github_pages" else "draft",
        daily_publish_limit=5,
        pinterest_daily_limit=3,
    )
    try:
        created = upsert_site_slot(new_site)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    added_kws = storage.enqueue_keywords(site_id, req.starter_keywords[:5], category="Guides")
    return {"status": "launched_ready" if created.enabled else "created_disabled_ready_for_keys", "site": created.model_dump(), "queued_keywords": added_kws}


class SeoAuditRequest(BaseModel):
    title: str
    meta_description: str = ""
    focus_keyword: str
    html_content: str
    site_domain: str = ""
    faq_count: int = 3


@app.post("/seo/audit")
def api_seo_audit(req: SeoAuditRequest) -> dict:
    """Run an On-Page Google SEO & E-E-A-T audit (0..100) on article HTML."""
    from models import ArticleDraft
    import re as _re

    words = len(_re.sub(r"<[^>]+>", " ", req.html_content).split())
    draft = ArticleDraft(
        title=req.title,
        slug="audit-preview",
        meta_title=req.title[:60],
        meta_description=req.meta_description,
        focus_keyword=req.focus_keyword,
        answer_first_summary="",
        html_content=req.html_content,
        faq_schema=[{"question": f"Q{i}", "answer": "A"} for i in range(req.faq_count)],
        image_query=req.focus_keyword,
        word_count=words,
    )
    return audit_article_seo(draft, site_domain=req.site_domain)


@app.get("/media/pins/{site_id}/{filename}")
def api_serve_pin_image(site_id: str, filename: str) -> Response:
    """Serve a generated 1000x1500 Pinterest Pin JPEG for RSS Auto-Publish & preview."""
    safe_site = Path(site_id).name
    safe_file = Path(filename).name
    target = (PINS_DIR / safe_site / safe_file).resolve()
    if not str(target).startswith(str(PINS_DIR.resolve())) or not target.is_file():
        raise HTTPException(status_code=404, detail="Pin image not found.")
    return Response(content=target.read_bytes(), media_type="image/jpeg")


@app.get("/pinterest/rss/{site_id}.xml")
def api_pinterest_rss_all(site_id: str, request: Request) -> Response:
    """Serve the full Pinterest Business Auto-Publish RSS 2.0 feed for a site."""
    site = get_site(site_id)
    xml = build_pinterest_rss_xml(site, board_slug=None, base_url=str(request.base_url))
    return Response(content=xml, media_type="application/rss+xml; charset=utf-8")


@app.get("/pinterest/rss/{site_id}/{board_slug}.xml")
def api_pinterest_rss_board(site_id: str, board_slug: str, request: Request) -> Response:
    """Serve a board-specific Pinterest Business Auto-Publish RSS 2.0 feed."""
    site = get_site(site_id)
    xml = build_pinterest_rss_xml(site, board_slug=board_slug, base_url=str(request.base_url))
    return Response(content=xml, media_type="application/rss+xml; charset=utf-8")


# ---------------------------------------------------------------------------
# Section 2: Digital Products & Pinterest Commerce Endpoints
# ---------------------------------------------------------------------------


class DigitalProductItem(BaseModel):
    title: str
    product_url: str
    price: str = ""
    benefits: list[str] = []
    image_query: str = ""
    cta_badge: str = "GET TEMPLATE"


class DigitalProductBatchRequest(BaseModel):
    site_id: str
    products: list[DigitalProductItem]


@app.post("/digital-products/add")
def api_add_digital_products(req: DigitalProductBatchRequest) -> dict:
    """Add digital products to an account's rotating Pinterest catalog."""
    site = get_site(req.site_id)
    added = storage.add_digital_products(
        site.site_id, [p.model_dump() for p in req.products]
    )
    return {"site_id": site.site_id, "added": added}


@app.get("/digital-products")
def api_list_digital_products(site_id: str | None = None, limit: int = 50) -> list[dict]:
    """List digital products for one account or across all accounts."""
    return storage.list_digital_products(site_id=site_id, limit=limit)


class DigitalProductPinRequest(BaseModel):
    site_id: str
    style: str = "auto"


@app.post("/digital-products/publish-pin")
async def api_publish_digital_product_pin(req: DigitalProductPinRequest) -> dict:
    """Pick the next digital product in rotation and generate/publish its 1000x1500 Pin."""
    site = get_site(req.site_id)
    product = storage.pop_next_digital_product(site.site_id)
    if not product:
        raise HTTPException(status_code=404, detail="No active digital products found for this account.")
    return await publish_digital_product_pin(site, product, style=req.style)


@app.get("/digital-products/export-csv/{site_id}")
def api_export_digital_products_csv(site_id: str, request: Request) -> Response:
    """Export generated Pins as a Pinterest Business Bulk Create CSV file."""
    site = get_site(site_id)
    csv_data = export_digital_products_pinterest_csv(site, base_url=str(request.base_url))
    return Response(
        content=csv_data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{site.site_id}-pinterest-bulk.csv"'},
    )


# ---------------------------------------------------------------------------
# Section 3: 2026 AdSense & RSOC Traffic Arbitrage Command Center
# ---------------------------------------------------------------------------


class ArbitrageCalculateRequest(BaseModel):
    ad_spend_usd: float = 100.0
    paid_cpc_usd: float = 0.08
    mode: str = "display"  # "display" or "rsoc"
    estimated_rpm_usd: float = 18.0
    pages_per_session: float = 1.6
    rsoc_ctr_pct: float = 12.0
    rsoc_rpc_usd: float = 0.45


class ArbitrageComplianceRequest(BaseModel):
    ad_headline: str
    landing_url: str
    pages_per_session: float = 1.6
    rsoc_terms_count: int = 4
    rsoc_blocks_per_page: int = 1


class ArbitrageCampaignPackRequest(BaseModel):
    site_id: str
    vertical_key: str = "home_solar_improvement"
    topic: str
    landing_url: str
    traffic_source: str = "facebook"
    mode: str = "display"


@app.get("/arbitrage/verticals")
def api_arbitrage_verticals() -> dict:
    """List high-RPM 2026 arbitrage verticals with safe CPC/RPM/RSOC benchmarks."""
    return {"verticals": ARBITRAGE_VERTICALS}


@app.post("/arbitrage/calculate")
def api_arbitrage_calculate(req: ArbitrageCalculateRequest) -> dict:
    """Compute Display AdSense or RSOC ROAS, break-even CPC, and safety verdict."""
    return calculate_arbitrage_economics(
        ad_spend_usd=req.ad_spend_usd,
        paid_cpc_usd=req.paid_cpc_usd,
        mode=req.mode,
        estimated_rpm_usd=req.estimated_rpm_usd,
        pages_per_session=req.pages_per_session,
        rsoc_ctr_pct=req.rsoc_ctr_pct,
        rsoc_rpc_usd=req.rsoc_rpc_usd,
    )


@app.post("/arbitrage/compliance-check")
def api_arbitrage_compliance(req: ArbitrageComplianceRequest) -> dict:
    """Audit an arbitrage ad + landing page against 2026 Google MFA/IVT & RSOC rules."""
    return evaluate_arbitrage_compliance(
        ad_headline=req.ad_headline,
        landing_url=req.landing_url,
        pages_per_session=req.pages_per_session,
        rsoc_terms_count=req.rsoc_terms_count,
        rsoc_blocks_per_page=req.rsoc_blocks_per_page,
    )


@app.post("/arbitrage/campaign-pack")
def api_arbitrage_campaign_pack(req: ArbitrageCampaignPackRequest) -> dict:
    """Generate 3 soft-angle compliant creatives with UTM isolation and save campaign."""
    get_site(req.site_id)
    return build_arbitrage_campaign_pack(
        site_id=req.site_id,
        vertical_key=req.vertical_key,
        topic=req.topic,
        landing_url=req.landing_url,
        traffic_source=req.traffic_source,
        mode=req.mode,
    )


@app.get("/arbitrage/campaigns")
def api_arbitrage_campaigns(limit: int = 20) -> list[dict]:
    """List saved arbitrage campaigns from SQLite."""
    return storage.list_arbitrage_campaigns(limit=limit)


class WhaleSpyRequest(BaseModel):
    keyword: str
    country: str = "US"


class SpreadRadarRequest(BaseModel):
    seed_topic: str
    vertical_key: str = "home_solar_improvement"
    limit: int = 8


class KillSwitchRow(BaseModel):
    sub_id: str
    spend_usd: float
    revenue_usd: float
    ctr_pct: float
    avg_dwell_sec: float = 30.0


class KillSwitchRequest(BaseModel):
    subsources: list[KillSwitchRow]
    max_safe_ctr_pct: float = 5.0
    min_safe_dwell_sec: float = 15.0
    min_scale_roas_pct: float = 150.0
    kill_roas_pct: float = 105.0
    min_spend_for_kill_usd: float = 15.0


@app.post("/arbitrage/radars/spy-urls")
def api_whale_spy_urls(req: WhaleSpyRequest) -> dict:
    """Generate 1-click Whale Ad Spy links (Meta Ad Library, Google Transparency, TikTok)."""
    return build_whale_spy_urls(keyword=req.keyword, country=req.country)


@app.post("/arbitrage/radars/spread-scanner")
async def api_spread_scanner(req: SpreadRadarRequest) -> dict:
    """Scan live suggestions for high-RPM CPC-vs-RPM spreads and 5 compliant RSOC terms."""
    return await scan_arbitrage_spread_radar(
        seed_topic=req.seed_topic,
        vertical_key=req.vertical_key,
        limit=req.limit,
    )


@app.post("/arbitrage/radars/kill-switch")
def api_kill_switch_guard(req: KillSwitchRequest) -> dict:
    """Audit per-UTM sub-sources for IVT/CTR spikes and ROAS kill-switches."""
    return evaluate_subsource_kill_switch(
        subsources=[row.model_dump() for row in req.subsources],
        max_safe_ctr_pct=req.max_safe_ctr_pct,
        min_safe_dwell_sec=req.min_safe_dwell_sec,
        min_scale_roas_pct=req.min_scale_roas_pct,
        kill_roas_pct=req.kill_roas_pct,
        min_spend_for_kill_usd=req.min_spend_for_kill_usd,
    )


class CloudflareWorkerRequest(BaseModel):
    domain: str
    block_datacenter_asns: bool = True
    require_utm_on_paid: bool = False


class BridgeGenerateRequest(BaseModel):
    site_id: str
    topic: str
    vertical_label: str = "Home & Energy"
    rsoc_terms: list[str] | None = None
    adsense_pub_id: str = ""


@app.post("/arbitrage/shield/cloudflare-worker")
def api_cloudflare_ivt_worker(req: CloudflareWorkerRequest) -> dict:
    """Generate a Cloudflare Edge IVT & Bot Shield worker.js + wrangler.toml."""
    return generate_cloudflare_ivt_worker(
        domain=req.domain,
        block_datacenter_asns=req.block_datacenter_asns,
        require_utm_on_paid=req.require_utm_on_paid,
    )


@app.post("/arbitrage/bridge/generate")
def api_arbitrage_bridge_generate(req: BridgeGenerateRequest) -> dict:
    """Build and save a 2026 zero-CLS RSOC/AdSense Arbitrage Bridge HTML page."""
    get_site(req.site_id)
    return build_2026_arbitrage_bridge_html(
        site_id=req.site_id,
        topic=req.topic,
        vertical_label=req.vertical_label,
        rsoc_terms=req.rsoc_terms,
        adsense_pub_id=req.adsense_pub_id,
    )


@app.get("/arbitrage/bridge/preview/{site_id}/{slug}", response_class=HTMLResponse)
def api_arbitrage_bridge_preview(site_id: str, slug: str) -> HTMLResponse:
    """Serve a generated Arbitrage Bridge HTML page for instant browser preview."""
    get_site(site_id)
    safe_slug = "".join(c for c in slug if c.isalnum() or c == "-")
    bridge_path = Path(__file__).resolve().parent / "data" / "bridges" / site_id / f"{safe_slug}.html"
    if not bridge_path.exists():
        raise HTTPException(status_code=404, detail="Bridge page not found. Generate it first.")
    return HTMLResponse(bridge_path.read_text(encoding="utf-8"))


class FunnelDissectorRequest(BaseModel):
    competitor_url: str = ""
    competitor_ad_text: str = ""
    vertical_key: str = "home_solar_improvement"


@app.post("/arbitrage/radars/funnel-dissector")
async def api_funnel_dissector(req: FunnelDissectorRequest) -> dict:
    """Dissect a competitor landing page + ad copy and generate 3 superior 2026-compliant angles."""
    if not req.competitor_url.strip() and not req.competitor_ad_text.strip():
        raise HTTPException(status_code=400, detail="Provide competitor_url or competitor_ad_text.")
    return await dissect_competitor_funnel(
        competitor_url=req.competitor_url,
        competitor_ad_text=req.competitor_ad_text,
        vertical_key=req.vertical_key,
    )


# ---------------------------------------------------------------------------
# Section 4: Deep Geo Yield Radar, 3-Layer Bot-Trap & ZoneID Blacklist Engine
# ---------------------------------------------------------------------------


class GeoRadarRequest(BaseModel):
    budget_usd: float = 50.0
    network: str = "monetag"
    traffic_type: str = "in_page_push"
    limit: int = 8


class BotTelemetryRequest(BaseModel):
    site_id: str = "site-02"
    zone_id: str = "direct"
    geo: str = "XX"
    device: str = "mobile"
    is_bot: bool = False
    reason: str = "clean"
    dwell_ms: int = 600


class ProtectedBridgeRequest(BaseModel):
    site_id: str = "site-02"
    title: str
    template_type: str = "utility"
    ad_network: str = "monetag"
    ad_script_url: str = ""
    direct_link_url: str = ""


class ZoneRowInput(BaseModel):
    zone_id: str
    clicks: int = 0
    spend_usd: float = 0.0
    revenue_usd: float = 0.0
    bot_rate_pct: float | None = None


class ZoneAnalyzerRequest(BaseModel):
    rows: list[ZoneRowInput] = []
    min_bot_rate_pct: float = 25.0
    kill_roas_pct: float = 105.0
    min_scale_roas_pct: float = 130.0
    min_spend_for_kill_usd: float = 3.0


@app.post("/bot-shield/geo-radar")
def api_bot_shield_geo_radar(req: GeoRadarRequest) -> dict:
    """Rank countries by CPC-vs-eCPM spread, max safe bid, and budget fit."""
    return recommend_geos_for_budget(
        budget_usd=req.budget_usd,
        network=req.network,
        traffic_type=req.traffic_type,
        limit=req.limit,
    )


@app.post("/bot-shield/telemetry")
def api_bot_shield_telemetry(req: BotTelemetryRequest) -> dict:
    """Record client-side 3-Layer Bot-Trap verification telemetry per zone_id."""
    storage.record_bot_telemetry(
        site_id=req.site_id,
        zone_id=req.zone_id,
        geo=req.geo,
        device=req.device,
        is_bot=req.is_bot,
        reason=req.reason,
        dwell_ms=req.dwell_ms,
    )
    return {"recorded": True, "zone_id": req.zone_id, "is_bot": req.is_bot}


@app.get("/bot-shield/telemetry/zones")
def api_bot_shield_telemetry_zones(limit: int = 50) -> dict:
    """Return aggregated bot rates and dwell times per zone_id from SQLite."""
    return {"zones": storage.get_zone_bot_summary(limit=limit)}


@app.post("/bot-shield/zone-analyzer")
def api_bot_shield_zone_analyzer(req: ZoneAnalyzerRequest) -> dict:
    """Combine live bot telemetry and spend/revenue rows to output Blacklist & Whitelist Zone IDs."""
    cleaned_rows = []
    for r in req.rows:
        d = r.model_dump(exclude_none=True)
        cleaned_rows.append(d)
    return analyze_zone_ids(
        rows=cleaned_rows,
        min_bot_rate_pct=req.min_bot_rate_pct,
        kill_roas_pct=req.kill_roas_pct,
        min_scale_roas_pct=req.min_scale_roas_pct,
        min_spend_for_kill_usd=req.min_spend_for_kill_usd,
    )


@app.post("/bot-shield/bridge/generate")
def api_bot_shield_bridge_generate(req: ProtectedBridgeRequest) -> dict:
    """Build a <0.5s Utility/Quiz page protected by 3-Layer Bot-Trap & Ad-Gating."""
    get_site(req.site_id)
    return build_protected_adsterra_bridge(
        site_id=req.site_id,
        title=req.title,
        template_type=req.template_type,
        ad_network=req.ad_network,
        ad_script_url=req.ad_script_url,
        direct_link_url=req.direct_link_url,
    )


@app.get("/bot-shield/bridge/preview/{site_id}/{slug}", response_class=HTMLResponse)
def api_bot_shield_bridge_preview(site_id: str, slug: str) -> HTMLResponse:
    """Preview a generated Bot-Trap protected Utility/Quiz page."""
    get_site(site_id)
    safe_slug = "".join(c for c in slug if c.isalnum() or c == "-")
    bridge_path = Path(__file__).resolve().parent / "data" / "protected_bridges" / site_id / f"{safe_slug}.html"
    if not bridge_path.exists():
        raise HTTPException(status_code=404, detail="Protected bridge page not found.")
    return HTMLResponse(bridge_path.read_text(encoding="utf-8"))


@app.get("/bot-shield/snippet/{site_id}")
def api_bot_shield_snippet(site_id: str, ad_script_url: str = "") -> dict:
    """Return standalone 3-Layer Bot-Trap & Ad-Gating JS snippet for any static page."""
    get_site(site_id)
    return generate_bot_trap_snippet(site_id=site_id, ad_script_url=ad_script_url)


class S2SQualifyRequest(BaseModel):
    site_id: str = "site-02"
    network: str = "propellerads"
    click_id: str
    zone_id: str = "direct"
    is_bot: bool = False
    dwell_ms: int = 14000
    scroll_pct: int = 50
    cta_clicked: bool = False
    postback_template: str = ""
    min_dwell_ms: int = 12000
    min_scroll_pct: int = 40
    payout: float = 0.01


@app.get("/bot-shield/s2s/templates")
def api_s2s_templates() -> dict:
    """Return S2S Postback & Campaign URL tracking macro templates for traffic networks."""
    return {"networks": POSTBACK_TEMPLATES}


@app.post("/bot-shield/s2s/qualify")
async def api_s2s_qualify(req: S2SQualifyRequest) -> dict:
    """Verify engagement and fire S2S Postback only for qualified human visitors."""
    return await fire_qualified_visit_postback(
        site_id=req.site_id,
        network=req.network,
        click_id=req.click_id,
        zone_id=req.zone_id,
        is_bot=req.is_bot,
        dwell_ms=req.dwell_ms,
        scroll_pct=req.scroll_pct,
        cta_clicked=req.cta_clicked,
        postback_template=req.postback_template,
        min_dwell_ms=req.min_dwell_ms,
        min_scroll_pct=req.min_scroll_pct,
        payout=req.payout,
    )


@app.get("/bot-shield/s2s/logs")
def api_s2s_logs(limit: int = 30) -> dict:
    """List recent S2S Postback conversion training events from SQLite."""
    return {"logs": storage.list_s2s_postbacks(limit=limit)}


class DualCsvReconcileRequest(BaseModel):
    buyer_csv: str
    monetizer_csv: str = ""
    min_bot_rate_pct: float = 25.0
    kill_roas_pct: float = 105.0
    min_scale_roas_pct: float = 130.0
    min_spend_for_kill_usd: float = 3.0


@app.post("/bot-shield/dual-csv-reconcile")
def api_dual_csv_reconcile(req: DualCsvReconcileRequest) -> dict:
    """Join raw Buyer CSV (PropellerAds/Galaksion) with Monetizer CSV (Adsterra/Monetag) & SQLite bot telemetry."""
    if not req.buyer_csv.strip():
        raise HTTPException(status_code=400, detail="buyer_csv cannot be empty.")
    return reconcile_dual_csv_profit(
        buyer_csv=req.buyer_csv,
        monetizer_csv=req.monetizer_csv,
        min_bot_rate_pct=req.min_bot_rate_pct,
        kill_roas_pct=req.kill_roas_pct,
        min_scale_roas_pct=req.min_scale_roas_pct,
        min_spend_for_kill_usd=req.min_spend_for_kill_usd,
    )
