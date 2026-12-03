"""Dedicated Digital Products & Pinterest Commerce Engine (Section 2)."""

import csv
from io import StringIO
import httpx

from distributor import push_to_postiz
from pinterest_radar import _select_board, publish_pin_to_pinterest
from sites import SiteConfig
import storage


async def _send_webhook_pin(site: SiteConfig, payload: dict) -> bool:
    """Forward a generated Digital Product Pin payload to Make/Zapier/n8n/Buffer webhook."""
    if not site.webhook_url:
        return False
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(site.webhook_url, json=payload)
            return resp.status_code in (200, 201, 202, 204)
    except Exception:
        return False


async def publish_digital_product_pin(
    site: SiteConfig,
    product: dict,
    style: str = "auto",
) -> dict:
    """Generate a 1000x1500 Product Pin, enqueue for RSS, and deliver via API / Webhook / Postiz."""
    title = str(product.get("title") or "").strip()
    product_url = str(product.get("product_url") or "").strip()
    price = str(product.get("price") or "").strip()
    image_query = str(product.get("image_query") or title).strip()
    raw_benefits = str(product.get("benefits") or "")
    bullets = [b.strip() for b in raw_benefits.split("|") if b.strip()][:5]
    if price and len(bullets) < 5:
        bullets.insert(0, f"Instant Digital Download ({price})")

    summary = " • ".join(bullets) if bullets else f"Download {title} today."
    pin_title = f"{title} ({price})" if price and price not in title else title

    result = await publish_pin_to_pinterest(
        site=site,
        title=pin_title[:100],
        summary=summary,
        destination_url=product_url,
        image_query=image_query,
        keyword=title,
        style=style,
        bullets=bullets or None,
    )

    # Plan 2 Bridge: deliver to external Webhook (Make/Zapier/Buffer) or Postiz if configured
    if site.webhook_url:
        result["webhook_sent"] = await _send_webhook_pin(
            site,
            {
                "site_id": site.site_id,
                "account_type": site.account_type,
                "title": pin_title[:100],
                "summary": summary,
                "image_url": result.get("image_url", ""),
                "destination_url": result.get("destination_url", product_url),
                "board_name": result.get("board_name", "default"),
                "price": price,
                "cta_badge": product.get("cta_badge", "GET TEMPLATE"),
            },
        )
    if site.postiz_integration_ids:
        result["postiz_sent"] = await push_to_postiz(
            site,
            pin_title[:100],
            summary,
            result.get("destination_url", product_url),
        )

    return result


def export_digital_products_pinterest_csv(site: SiteConfig, base_url: str = "") -> str:
    """Export generated Pins for a Digital Product account as a Pinterest Bulk Create CSV."""
    rss_items = storage.list_rss_pins(site.site_id, limit=200)
    _, default_board = _select_board(site, site.niche_name)

    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["Title", "Media URL", "Pinterest board", "Thumbnail", "Description", "Link", "Publish date", "Keywords"]
    )
    for item in rss_items:
        img_url = str(item.get("image_url") or "")
        if img_url.startswith("/") and base_url:
            img_url = f"{base_url.rstrip('/')}{img_url}"
        board_name = str(item.get("board_slug") or default_board).replace("-", " ").title()
        writer.writerow(
            [
                str(item.get("title") or "")[:100],
                img_url,
                board_name,
                "",
                str(item.get("description") or "")[:500],
                str(item.get("destination_url") or ""),
                "",
                site.niche_name,
            ]
        )
    return buf.getvalue()
