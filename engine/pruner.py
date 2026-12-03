"""Automated Content Refresh & Pruning to maintain domain authority in 2026 (Multi-Site)."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import httpx
from agents import run_writer_pipeline
from config import settings
from models import TopicInput
from publisher import notify_indexnow, wp_auth_header
from quality_gate import evaluate_draft, inject_faq_schema
from research import build_research_brief
from sites import get_site
import storage


def _fetch_gsc_rows_from_api(gsc_site_url: str, days: int = 28) -> list[dict]:
    """Query Google Search Console API if google-api-python-client & credentials JSON are available."""
    creds_path = settings.gsc_credentials_path
    if not creds_path or not Path(creds_path).exists():
        return []
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        creds = service_account.Credentials.from_service_account_file(
            creds_path, scopes=["https://www.googleapis.com/auth/webmasters.readonly"]
        )
        service = build("searchconsole", "v1", credentials=creds)
        end_dt = datetime.now(timezone.utc).date()
        start_dt = end_dt - timedelta(days=days)
        resp = (
            service.searchanalytics()
            .query(
                siteUrl=gsc_site_url,
                body={
                    "startDate": start_dt.isoformat(),
                    "endDate": end_dt.isoformat(),
                    "dimensions": ["page", "query"],
                    "rowLimit": 5000,
                },
            )
            .execute()
        )
        return resp.get("rows", [])
    except Exception:
        return []


def analyze_gsc_opportunities(
    gsc_site_url: str = "",
    days: int = 28,
    rows_override: list[dict] | None = None,
) -> dict:
    """Analyze GSC rows for Striking Distance (pos 5-15) and Low-CTR quick-win refresh targets."""
    rows = rows_override if rows_override is not None else _fetch_gsc_rows_from_api(gsc_site_url, days)
    if not rows:
        return {
            "status": "no_data",
            "message": "Configure GSC_CREDENTIALS_PATH & gsc_site_url, or pass rows_override.",
            "striking_distance": [],
            "low_ctr_opportunities": [],
        }

    by_page: dict[str, dict] = {}
    for r in rows:
        keys = r.get("keys") or []
        page = keys[0] if len(keys) > 0 else r.get("page", "")
        query = keys[1] if len(keys) > 1 else r.get("query", "")
        if not page:
            continue
        impr = float(r.get("impressions", 0))
        clicks = float(r.get("clicks", 0))
        pos = float(r.get("position", 0))

        entry = by_page.setdefault(
            page,
            {"page": page, "top_query": query, "top_impr": -1.0, "impressions": 0.0, "clicks": 0.0, "pos_weighted": 0.0},
        )
        entry["impressions"] += impr
        entry["clicks"] += clicks
        entry["pos_weighted"] += pos * max(impr, 1.0)
        if impr > entry["top_impr"]:
            entry["top_impr"] = impr
            entry["top_query"] = query

    striking: list[dict] = []
    low_ctr: list[dict] = []
    for entry in by_page.values():
        impr = entry["impressions"]
        avg_pos = entry["pos_weighted"] / max(impr, 1.0)
        ctr = entry["clicks"] / max(impr, 1.0)
        item = {
            "page": entry["page"],
            "top_query": entry["top_query"],
            "avg_position": round(avg_pos, 2),
            "impressions": int(impr),
            "clicks": int(entry["clicks"]),
            "ctr": round(ctr, 4),
        }
        if 5.0 <= avg_pos <= 15.0 and impr >= 50:
            item["recommended_action"] = "expand_content_and_internal_links"
            striking.append(item)
        elif avg_pos <= 10.0 and impr >= 100 and ctr < 0.025:
            item["recommended_action"] = "rewrite_title_and_meta_for_ctr"
            low_ctr.append(item)

    striking.sort(key=lambda x: x["impressions"], reverse=True)
    low_ctr.sort(key=lambda x: x["impressions"], reverse=True)
    return {
        "status": "ok",
        "analyzed_pages": len(by_page),
        "striking_distance": striking[:20],
        "low_ctr_opportunities": low_ctr[:20],
    }


async def refresh_existing_post(
    site_id: str, post_id: int, keyword: str, category: str = "Guides"
) -> dict:
    """Re-research a post with fresh 2026 data and update it in the target WordPress site."""
    site = get_site(site_id)
    brief = await build_research_brief(keyword)
    topic = TopicInput(site_id=site_id, keyword=keyword, category=category, content_type="evergreen")
    draft = await run_writer_pipeline(topic, brief, internal_links=[], site=site)
    quality = evaluate_draft(draft)

    if not quality.passed:
        return {"status": "skipped_quality", "site_id": site_id, "post_id": post_id, "issues": quality.issues}

    updated_html = inject_faq_schema(draft, site.domain)
    base = site.wp_url.rstrip("/")

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{base}/wp-json/wp/v2/posts/{post_id}",
            headers=wp_auth_header(site),
            json={
                "title": draft.title,
                "content": updated_html,
                "excerpt": draft.meta_description,
            },
        )
        resp.raise_for_status()
        post_url = str(resp.json().get("link", ""))

    if post_url:
        await notify_indexnow(site, post_url)
    storage.mark_refreshed(site_id, post_id)

    return {
        "status": "refreshed",
        "site_id": site_id,
        "post_id": post_id,
        "post_url": post_url,
        "quality_score": quality.score,
    }
