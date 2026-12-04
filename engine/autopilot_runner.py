"""Standalone GitHub Actions Autopilot Runner (runs without a 24/7 VPS)."""

import asyncio
from datetime import datetime, timezone
import json
import os

from agents import fix_article_draft, run_writer_pipeline
from config import settings
from digital_products import publish_digital_product_pin
from media import fetch_and_optimize_webp
from memory import VectorMemory
from miner import mine_longtail_keywords
from models import InternalLinkSuggestion, TopicInput
from pinterest_radar import (
    analyze_winning_pins,
    publish_pin_to_pinterest,
    scan_pinterest_trends,
)
from publisher import build_and_inject_in_article_images, notify_indexnow, publish_article
from quality_gate import enhance_article_ux, evaluate_draft, inject_affiliate_links, inject_faq_schema
from research import build_research_brief
from seo_optimizer import (
    audit_article_seo,
    fetch_paa_questions,
    fetch_semantic_entities,
    inject_contextual_internal_links,
    inject_eeat_and_related_box,
)
from sites import load_sites
import storage


async def run_digital_product_cycle(site) -> dict:
    """Run one Pinterest commerce cycle for a Digital Product account (no WP article needed)."""
    product = storage.pop_next_digital_product(site.site_id)
    if not product:
        return {
            "site_id": site.site_id,
            "account_type": "digital_product",
            "status": "skipped_no_products",
        }
    pin_res = await publish_digital_product_pin(site, product)
    recycle_res = await maybe_recycle_weekly_winner(site)
    return {
        "site_id": site.site_id,
        "account_type": "digital_product",
        "product": product["title"],
        "pin": pin_res,
        "weekly_recycle": recycle_res,
    }


async def run_site_cycle(site, memory: VectorMemory) -> dict:
    """Run one safe cycle for an enabled account (Blogging or Digital Product)."""
    if getattr(site, "account_type", "blog") == "digital_product":
        return await run_digital_product_cycle(site)
    report = {"site_id": site.site_id, "account_type": "blog", "article": None, "pin": None}

    # 1. Pick next queued Evergreen keyword, auto-refill from Google Suggest if empty, or fallback to Trends
    queued = storage.pop_next_keyword(site.site_id)
    if not queued:
        seed = (site.niche_keywords[0] if site.niche_keywords else site.niche_name).strip()
        try:
            mined = await mine_longtail_keywords(seed, limit=10)
            if mined:
                storage.enqueue_keywords(site.site_id, mined, category="Guides")
                queued = storage.pop_next_keyword(site.site_id)
        except Exception:
            queued = None

    if queued:
        keyword = queued["keyword"]
        category = queued["category"]
        content_type = queued["content_type"]
        queue_id = queued["id"]
    else:
        trends = await scan_pinterest_trends(site, limit=5)
        if not trends:
            report["article"] = "no_topics_found"
            return report
        keyword = trends[0]["keyword"]
        category = "Trending"
        content_type = "trend"
        queue_id = None

    # 2. Generate & publish article if LLM_API_KEY and platform credentials exist
    platform = getattr(site, "publish_platform", "wordpress")
    site_key = site.site_id.upper().replace("-", "_")
    blogger_token = site.blogger_oauth_token or os.getenv(f"BLOGGER_TOKEN_{site_key}", "")
    blogger_refresh = (
        os.getenv(f"BLOGGER_REFRESH_TOKEN_{site_key}", "")
        or os.getenv("BLOGGER_REFRESH_TOKEN", "")
    )
    has_blogger_refresh = bool(
        blogger_refresh and os.getenv("BLOGGER_CLIENT_ID") and os.getenv("BLOGGER_CLIENT_SECRET")
    )
    has_platform_creds = (
        platform == "github_pages"
        or (platform == "blogger" and bool(site.blogger_blog_id and (blogger_token or has_blogger_refresh)))
        or (platform == "wordpress" and bool(site.wp_app_password))
    )
    if settings.llm_api_key and has_platform_creds:
        today_count = storage.get_today_publish_count(site.site_id)
        if today_count >= site.daily_publish_limit:
            if queue_id:
                storage.update_queue_status(queue_id, "pending")
            report["article"] = {"status": "daily_limit_reached", "today_count": today_count}
            return report

        is_dup, _, internal_links = await memory.check_duplicate_and_get_links(
            keyword, collection_name=site.qdrant_collection, site_id=site.site_id
        )
        if not internal_links:
            internal_links = [
                InternalLinkSuggestion(**lnk)
                for lnk in storage.get_related_published_links(site.site_id, keyword, limit=4)
            ]
        if is_dup:
            if queue_id:
                storage.update_queue_status(queue_id, "skipped_duplicate")
            report["article"] = {"status": "skipped_duplicate", "keyword": keyword}
            return report

        topic = TopicInput(
            site_id=site.site_id,
            keyword=keyword,
            category=category,
            content_type="trend" if content_type == "trend" else "evergreen",
        )
        brief = await build_research_brief(keyword)
        paa_questions, semantic_entities = await asyncio.gather(
            fetch_paa_questions(keyword, limit=5),
            fetch_semantic_entities(keyword, limit=10),
        )
        if paa_questions:
            brief.faq_questions = list(dict.fromkeys([*paa_questions, *(brief.faq_questions or [])]))[:6]
        if semantic_entities:
            brief.content_gaps = list(
                dict.fromkeys([f"Cover semantic subtopic: {e}" for e in semantic_entities[:4]] + (brief.content_gaps or []))
            )
        draft = await run_writer_pipeline(topic, brief, internal_links, site)
        quality = evaluate_draft(draft)
        seo_pre = audit_article_seo(draft, site_domain=site.domain, semantic_entities=semantic_entities)
        seo_target = 85 if internal_links else 78
        for _ in range(2):
            if quality.passed and seo_pre["seo_score"] >= seo_target:
                break
            combined_issues = list(dict.fromkeys([*quality.issues, *seo_pre["recommendations"][:4]]))
            try:
                draft = await fix_article_draft(draft, combined_issues, site)
                quality = evaluate_draft(draft)
                seo_pre = audit_article_seo(draft, site_domain=site.domain, semantic_entities=semantic_entities)
            except Exception:
                break

        if not quality.passed:
            if queue_id:
                storage.update_queue_status(queue_id, "failed_quality")
            report["article"] = {
                "status": "failed_quality",
                "keyword": keyword,
                "score": quality.score,
                "issues": quality.issues,
            }
            return report

        html = inject_faq_schema(draft, site.domain, category=category)
        if site.affiliate_rules:
            html = inject_affiliate_links(html, site.affiliate_rules)
        html = inject_contextual_internal_links(html, internal_links, max_links=2)
        html = enhance_article_ux(html, draft.answer_first_summary)
        html = inject_eeat_and_related_box(html, site.niche_name, internal_links)
        html = await build_and_inject_in_article_images(site, html, draft.slug)
        seo_audit = audit_article_seo(draft, site_domain=site.domain, semantic_entities=semantic_entities)
        image_data = await fetch_and_optimize_webp(draft.image_query)
        status = site.default_publish_status
        post_id, post_url = await publish_article(
            site=site,
            draft=draft,
            html_with_schema=html,
            category=category,
            status=status,
            image_data=image_data,
        )
        storage.record_article(
            site_id=site.site_id,
            post_id=post_id,
            keyword=keyword,
            title=draft.title,
            post_url=post_url,
            status=status,
            word_count=draft.word_count,
            quality_score=quality.score,
        )
        if status == "publish":
            await notify_indexnow(site, post_url)
        if queue_id:
            storage.update_queue_status(queue_id, "done")
        report["article"] = {"status": status, "post_url": post_url, "seo_score": seo_audit["seo_score"]}

        # 3. Publish matching 1000x1500 Pin to site's Pinterest board
        bullets = [
            f.get("question", "")
            for f in (draft.faq_schema or [])[:4]
            if isinstance(f, dict) and f.get("question")
        ]
        report["pin"] = await publish_pin_to_pinterest(
            site=site,
            title=draft.title,
            summary=draft.answer_first_summary,
            destination_url=post_url,
            image_query=draft.image_query,
            keyword=keyword,
            bullets=bullets or None,
        )
        report["weekly_recycle"] = await maybe_recycle_weekly_winner(site)
        return report

    # Fallback: if article was skipped (e.g. dry run without LLM key), log trend discovery
    report["article"] = {"status": "dry_run_skipped_missing_keys", "top_trend": keyword}
    report["weekly_recycle"] = await maybe_recycle_weekly_winner(site)
    return report


async def maybe_recycle_weekly_winner(site) -> dict | None:
    """On Mondays, recycle the top-performing Pin with a fresh template style on a secondary board."""
    if datetime.now(timezone.utc).weekday() != 0:
        return None
    analysis = await analyze_winning_pins(site)
    winners = analysis.get("winners") or []
    if not winners:
        return {"status": "skipped_no_winners"}

    top = winners[0]
    title = top.get("title", "").strip()
    dest_url = top.get("destination_url", "").strip()
    if not (title and dest_url):
        return {"status": "skipped_incomplete_winner"}

    alt_board_id = None
    if len(site.pinterest_boards) >= 2:
        alt_board_id = site.pinterest_boards[1].get("board_id")

    return await publish_pin_to_pinterest(
        site=site,
        title=f"{title} (Updated Guide)",
        summary=f"Top-saved guide: {title}",
        destination_url=dest_url,
        image_query=title,
        keyword=title,
        board_id=alt_board_id,
        style="checklist_infographic",
    )


async def main() -> None:
    storage.init_db()
    if not storage.has_today_niche_scan():
        try:
            from niche_radar import dominance_scan

            await dominance_scan(limit_per_category=1)
        except Exception:
            pass
    memory = VectorMemory()
    enabled_sites = [s for s in load_sites() if s.enabled]
    results = []
    for site in enabled_sites:
        try:
            results.append(await run_site_cycle(site, memory))
        except Exception as exc:
            results.append({"site_id": site.site_id, "status": "error", "error": str(exc)})
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
