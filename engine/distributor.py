"""Automated Multi-Channel Distribution: Postiz (Social/Pinterest) & OneSignal (Web Push)."""

import httpx
from config import settings
from sites import SiteConfig


async def send_web_push(site: SiteConfig, title: str, summary: str, url: str) -> bool:
    """Broadcast a Web Push notification to the site's subscribers via OneSignal."""
    app_id = site.onesignal_app_id or settings.onesignal_app_id
    api_key = site.onesignal_api_key or settings.onesignal_api_key
    if not (app_id and api_key):
        return False

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://api.onesignal.com/notifications",
            headers={
                "Authorization": f"Key {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "app_id": app_id,
                "included_segments": ["Total Subscriptions"],
                "headings": {"en": title},
                "contents": {"en": summary[:160]},
                "url": url,
            },
        )
        return resp.status_code in (200, 201)


async def push_to_postiz(site: SiteConfig, title: str, summary: str, url: str) -> bool:
    """Create a scheduled social post in self-hosted Postiz for the site's connected channels."""
    if not (settings.postiz_api_url and settings.postiz_api_key and site.postiz_integration_ids):
        return False

    endpoint = f"{settings.postiz_api_url.rstrip('/')}/api/public/v1/posts"
    payload = {
        "type": "now",
        "posts": [
            {
                "integration": {"id": iid},
                "value": [{"content": f"{title}\n\n{summary[:180]}\n\nRead more: {url}"}],
            }
            for iid in site.postiz_integration_ids
        ],
    }

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            endpoint,
            headers={"Authorization": settings.postiz_api_key},
            json=payload,
        )
        return resp.status_code in (200, 201)


def build_social_promo_pack(
    title: str,
    summary: str,
    post_url: str,
    keyword: str,
    domain: str = "",
) -> dict:
    """Generate multi-channel promotional assets (X thread, LinkedIn, Short video script, Pinterest caption, Newsletter)."""
    clean_summary = summary.strip()
    tag = "#" + "".join(w.capitalize() for w in keyword.split()[:3] if w.isalnum())
    url_line = post_url or (f"https://{domain}" if domain else "")

    x_thread = [
        f"1/ {title}\n\nMost people miss what actually changed in 2026. Here's the quick breakdown:",
        f"2/ Key takeaway: {clean_summary[:220]}",
        f"3/ Practical tip: Focus on measurable benchmarks, real workflow fit, and avoid outdated 2024 setups.",
        f"4/ Full guide with comparison table & FAQ:\n{url_line}\n\n{tag} #Guide",
    ]

    linkedin_post = (
        f"{title}\n\n"
        f"{clean_summary}\n\n"
        f"We broke down the real-world pros, cons, and step-by-step setup so you can decide fast.\n\n"
        f"Read the full breakdown: {url_line}\n\n"
        f"{tag} #Productivity #Tech2026"
    )

    short_video_script = (
        f"[0-5s Hook]: Stop scrolling — here is what you need to know about {keyword} in 2026.\n"
        f"[5-35s Value]: {clean_summary[:260]}\n"
        f"[35-45s CTA]: Full comparison table and checklist are live now at {url_line}."
    )

    pinterest_caption = (
        f"{title} | {clean_summary[:220]} Save this pin for later and read the full guide at {url_line} {tag}"
    )

    newsletter_blurb = (
        f"Featured Guide: {title}\n"
        f"{clean_summary[:200]}\n"
        f"Read now -> {url_line}"
    )

    return {
        "keyword": keyword,
        "title": title,
        "post_url": url_line,
        "x_thread": x_thread,
        "linkedin_post": linkedin_post,
        "short_video_script": short_video_script,
        "pinterest_caption": pinterest_caption,
        "newsletter_blurb": newsletter_blurb,
    }
