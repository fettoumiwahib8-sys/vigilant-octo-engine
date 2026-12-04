"""WordPress REST API Publisher and IndexNow Instant Indexing (Multi-Site)."""

import base64
from html import escape
import os
from pathlib import Path
import re
from typing import Any
import httpx

from models import ArticleDraft
from quality_gate import extract_h2_queries, inject_in_article_images
from sites import SiteConfig

STATIC_SITES_DIR = Path(__file__).resolve().parent / "data" / "static_sites"
DOCS_SITES_DIR = Path(__file__).resolve().parent.parent / "docs" / "sites"


def wp_auth_header(site: SiteConfig) -> dict[str, str]:
    """Build Basic Auth header using the site's WordPress Application Password."""
    token = base64.b64encode(
        f"{site.wp_username}:{site.wp_app_password}".encode("utf-8")
    ).decode("ascii")
    return {"Authorization": f"Basic {token}"}


async def _get_or_create_term(
    client: httpx.AsyncClient, site: SiteConfig, endpoint: str, name: str
) -> int | None:
    """Resolve an existing WordPress category/tag ID by name, or create it."""
    base = site.wp_url.rstrip("/")
    headers = wp_auth_header(site)

    resp = await client.get(f"{base}/wp-json/wp/v2/{endpoint}", headers=headers, params={"search": name})
    if resp.status_code == 200:
        for item in resp.json():
            if item.get("name", "").lower() == name.lower():
                return int(item["id"])

    create_resp = await client.post(
        f"{base}/wp-json/wp/v2/{endpoint}",
        headers=headers,
        json={"name": name},
    )
    if create_resp.status_code in (200, 201):
        return int(create_resp.json()["id"])
    return None


async def upload_featured_webp(
    client: httpx.AsyncClient, site: SiteConfig, image_bytes: bytes, slug: str, alt_text: str
) -> int | None:
    """Upload a WebP image to the site's WordPress Media Library and set its alt text."""
    base = site.wp_url.rstrip("/")
    headers = {
        **wp_auth_header(site),
        "Content-Disposition": f'attachment; filename="{slug}.webp"',
        "Content-Type": "image/webp",
    }
    resp = await client.post(f"{base}/wp-json/wp/v2/media", headers=headers, content=image_bytes)
    if resp.status_code not in (200, 201):
        return None

    media_id = int(resp.json()["id"])
    await client.post(
        f"{base}/wp-json/wp/v2/media/{media_id}",
        headers=wp_auth_header(site),
        json={"alt_text": alt_text},
    )
    return media_id


async def upload_pin_jpeg(
    site: SiteConfig, pin_bytes: bytes, filename: str, alt_text: str
) -> str | None:
    """Upload a 1000x1500 Pinterest Pin JPEG to WordPress Media Library and return its public URL."""
    if not (site.wp_url and site.wp_app_password):
        return None
    base = site.wp_url.rstrip("/")
    headers = {
        **wp_auth_header(site),
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Content-Type": "image/jpeg",
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(f"{base}/wp-json/wp/v2/media", headers=headers, content=pin_bytes)
            if resp.status_code not in (200, 201):
                return None
            data = resp.json()
            media_id = int(data["id"])
            source_url = str(data.get("source_url") or "")
            if alt_text:
                await client.post(
                    f"{base}/wp-json/wp/v2/media/{media_id}",
                    headers=wp_auth_header(site),
                    json={"alt_text": alt_text[:300]},
                )
            return source_url or None
    except Exception:
        return None


async def upload_inline_webp(
    client: httpx.AsyncClient, site: SiteConfig, image_bytes: bytes, slug: str, alt_text: str
) -> str | None:
    """Upload an inline WebP image to WordPress Media Library and return its public source_url."""
    base = site.wp_url.rstrip("/")
    headers = {
        **wp_auth_header(site),
        "Content-Disposition": f'attachment; filename="{slug}.webp"',
        "Content-Type": "image/webp",
    }
    resp = await client.post(f"{base}/wp-json/wp/v2/media", headers=headers, content=image_bytes)
    if resp.status_code not in (200, 201):
        return None
    data = resp.json()
    media_id = int(data["id"])
    source_url = str(data.get("source_url") or "")
    if alt_text:
        await client.post(
            f"{base}/wp-json/wp/v2/media/{media_id}",
            headers=wp_auth_header(site),
            json={"alt_text": alt_text[:300]},
        )
    return source_url or None


async def build_and_inject_in_article_images(
    site: SiteConfig, html: str, base_slug: str, max_images: int = 2
) -> str:
    """Generate unique H2-matched images and inject <figure> tags for WordPress or Blogger."""
    platform = getattr(site, "publish_platform", "wordpress")
    if platform == "wordpress" and not (site.wp_url and site.wp_app_password):
        return html
    if platform not in ("wordpress", "blogger"):
        return html

    queries = extract_h2_queries(html, max_images=max_images)
    if not queries:
        return html

    from media import fetch_and_optimize_webp, fetch_image_url, fetch_wikimedia_bytes
    import hashlib
    import storage

    uploaded: list[dict] = []
    if platform == "blogger":
        for query in queries:
            found = await fetch_image_url(query)
            if found:
                url, alt = found
                storage.mark_image_used(source_url=url, image_hash=hashlib.sha256(url.encode()).hexdigest(), query=query)
                uploaded.append({"url": url, "alt": alt, "caption": query})
                continue
            wiki = await fetch_wikimedia_bytes(query)
            if wiki:
                _, alt, url = wiki
                storage.mark_image_used(source_url=url, image_hash=hashlib.sha256(url.encode()).hexdigest(), query=query)
                uploaded.append({"url": url, "alt": alt, "caption": query})
                continue
            res = await fetch_and_optimize_webp(query)
            if res:
                img_bytes, alt = res
                data_uri = f"data:image/webp;base64,{base64.b64encode(img_bytes).decode('ascii')}"
                uploaded.append({"url": data_uri, "alt": alt, "caption": query})
        return inject_in_article_images(html, uploaded)

    async with httpx.AsyncClient(timeout=30.0) as client:
        for idx, query in enumerate(queries, start=1):
            res = await fetch_and_optimize_webp(query)
            if not res:
                continue
            img_bytes, alt_text = res
            url = await upload_inline_webp(
                client, site, img_bytes, f"{base_slug}-section-{idx}", alt_text
            )
            if url:
                uploaded.append({"url": url, "alt": alt_text, "caption": query})

    return inject_in_article_images(html, uploaded)


async def publish_to_wordpress(
    site: SiteConfig,
    draft: ArticleDraft,
    html_with_schema: str,
    category: str,
    status: str,
    image_data: tuple[bytes, str] | None = None,
) -> tuple[int, str]:
    """Create a WordPress post on the target site with categories, tags, and featured media."""
    base = site.wp_url.rstrip("/")
    headers = wp_auth_header(site)

    async with httpx.AsyncClient(timeout=30.0) as client:
        category_id = await _get_or_create_term(client, site, "categories", category)
        tag_ids: list[int] = []
        for tag in draft.tags[:6]:
            tid = await _get_or_create_term(client, site, "tags", tag)
            if tid:
                tag_ids.append(tid)

        featured_media_id = None
        if image_data:
            img_bytes, alt_text = image_data
            featured_media_id = await upload_featured_webp(
                client, site, img_bytes, draft.slug, alt_text
            )

        payload: dict[str, Any] = {
            "title": draft.title,
            "slug": draft.slug,
            "content": html_with_schema,
            "excerpt": draft.meta_description,
            "status": status,
        }
        if category_id:
            payload["categories"] = [category_id]
        if tag_ids:
            payload["tags"] = tag_ids
        if featured_media_id:
            payload["featured_media"] = featured_media_id

        resp = await client.post(f"{base}/wp-json/wp/v2/posts", headers=headers, json=payload)
        resp.raise_for_status()
        post = resp.json()
        return int(post["id"]), str(post["link"])


async def _resolve_blogger_token(site: SiteConfig, force_refresh: bool = False) -> str:
    """Resolve Blogger OAuth2 access token, auto-refreshing via refresh_token when available."""
    site_key = site.site_id.upper().replace("-", "_")
    env_key = f"BLOGGER_TOKEN_{site_key}"
    token = site.blogger_oauth_token or os.getenv(env_key, "")

    refresh_token = (
        os.getenv(f"BLOGGER_REFRESH_TOKEN_{site_key}", "")
        or os.getenv("BLOGGER_REFRESH_TOKEN", "")
    )
    client_id = os.getenv("BLOGGER_CLIENT_ID", "")
    client_secret = os.getenv("BLOGGER_CLIENT_SECRET", "")

    if (force_refresh or not token) and refresh_token and client_id and client_secret:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            resp.raise_for_status()
            new_token = str(resp.json().get("access_token", "")).strip()
            if new_token:
                os.environ[env_key] = new_token
                return new_token
    return token


async def publish_to_blogger(
    site: SiteConfig,
    draft: ArticleDraft,
    html_with_schema: str,
    category: str,
    status: str,
    image_data: tuple[bytes, str] | None = None,
) -> tuple[int, str]:
    """Publish or draft an article on Google Blogger (*.blogspot.com) with hero image."""
    token = await _resolve_blogger_token(site)
    if not (token and site.blogger_blog_id):
        raise ValueError("Missing blogger_blog_id or BLOGGER_TOKEN_<SITE_ID>.")

    hero_html = ""
    if image_data:
        img_bytes, alt_text = image_data
        b64 = base64.b64encode(img_bytes).decode("ascii")
        hero_html = (
            f'<figure class="beast-hero-fig" style="margin:0 0 20px 0;">'
            f'<img src="data:image/webp;base64,{b64}" alt="{escape(alt_text)}" '
            f'style="width:100%;height:auto;border-radius:10px;" />'
            f'</figure>\n'
        )

    labels = list(dict.fromkeys([category, *draft.tags[:4]]))
    is_draft = "true" if status == "draft" else "false"
    endpoint = f"https://www.googleapis.com/blogger/v3/blogs/{site.blogger_blog_id}/posts/"
    payload = {
        "kind": "blogger#post",
        "title": draft.title,
        "content": hero_html + html_with_schema,
        "labels": labels,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            endpoint,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            params={"isDraft": is_draft},
            json=payload,
        )
        if resp.status_code == 401:
            refreshed = await _resolve_blogger_token(site, force_refresh=True)
            if refreshed and refreshed != token:
                resp = await client.post(
                    endpoint,
                    headers={"Authorization": f"Bearer {refreshed}", "Content-Type": "application/json"},
                    params={"isDraft": is_draft},
                    json=payload,
                )
        resp.raise_for_status()
        post = resp.json()
        post_id = int(re.sub(r"\D", "", str(post.get("id", "0")))[:12] or 0)
        return post_id, str(post.get("url") or f"https://{site.domain}/")


def publish_to_static_site(
    site: SiteConfig,
    draft: ArticleDraft,
    html_with_schema: str,
    category: str,
    image_data: tuple[bytes, str] | None = None,
) -> tuple[int, str]:
    """Generate a fast, SEO-ready static HTML5 site (for GitHub Pages / Cloudflare Pages)."""
    use_docs_pages = "github.io/" in site.domain.lower() and not site.domain.lower().startswith("demo.")
    site_dir = (DOCS_SITES_DIR / site.site_id) if use_docs_pages else (STATIC_SITES_DIR / site.site_id)
    img_dir = site_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    base_url = f"https://{site.domain}".rstrip("/")
    page_url = f"{base_url}/{draft.slug}.html"
    og_image_tag = ""
    featured_html = ""
    if image_data:
        img_bytes, alt_text = image_data
        (img_dir / f"{draft.slug}.webp").write_bytes(img_bytes)
        og_img_url = f"{base_url}/images/{draft.slug}.webp"
        og_image_tag = f'  <meta property="og:image" content="{escape(og_img_url)}" />'
        featured_html = (
            f'<figure style="margin:18px 0;"><img src="images/{escape(draft.slug)}.webp" '
            f'alt="{escape(alt_text)}" style="width:100%;height:auto;border-radius:12px;" /></figure>'
        )

    page_html = "\n".join(
        [
            "<!DOCTYPE html>",
            '<html lang="en">',
            "<head>",
            '  <meta charset="UTF-8" />',
            '  <meta name="viewport" content="width=device-width, initial-scale=1.0" />',
            '  <meta name="robots" content="max-image-preview:large" />',
            f"  <title>{escape(draft.meta_title or draft.title)}</title>",
            f'  <meta name="description" content="{escape(draft.meta_description)}" />',
            f'  <meta property="og:type" content="article" />',
            f'  <meta property="og:title" content="{escape(draft.title)}" />',
            f'  <meta property="og:description" content="{escape(draft.meta_description)}" />',
            f'  <meta property="og:url" content="{escape(page_url)}" />',
            og_image_tag,
            f'  <link rel="canonical" href="{escape(page_url)}" />',
            "  <style>body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:860px;margin:0 auto;padding:24px 18px;line-height:1.75;color:#0f172a;background:#fff;}a{color:#1d4ed8;}table{width:100%;border-collapse:collapse;margin:18px 0;font-size:15px;}th,td{border:1px solid #cbd5e1;padding:10px 12px;text-align:left;}th{background:#f8fafc;}h1{line-height:1.25;font-size:clamp(26px,4vw,36px);}h2{margin-top:28px;color:#0f172a;}img{max-width:100%;height:auto;}</style>",
            "</head>",
            "<body>",
            f'  <p style="font-size:14px;color:#475569;"><a href="index.html" style="font-weight:600;text-decoration:none;">← {escape(site.niche_name)}</a> · <span>{escape(category)}</span></p>',
            f"  <h1>{escape(draft.title)}</h1>",
            featured_html,
            html_with_schema,
            "</body>",
            "</html>",
        ]
    )
    (site_dir / f"{draft.slug}.html").write_text(page_html, encoding="utf-8")

    # Rebuild responsive index.html & sitemap.xml from all generated article pages
    article_files = sorted(
        (p for p in site_dir.glob("*.html") if p.name not in ("index.html",)),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    cards_html = "\n".join(
        f'    <a class="card" href="{escape(p.name)}"><strong>{escape(p.stem.replace("-", " ").title())}</strong><span>Read full guide →</span></a>'
        for p in article_files
    )
    verify_meta = (
        '<meta name="p:domain_verify" content="8582136f16a76f5e73573d6889490aeb"/>'
        if site.site_id == "site-02"
        else ""
    )
    index_html = "\n".join(
        [
            "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8' />",
            f"<title>{escape(site.niche_name)}</title>",
            "<meta name='viewport' content='width=device-width, initial-scale=1.0' />",
            verify_meta,
            "<style>body{font-family:system-ui,-apple-system,sans-serif;max-width:920px;margin:0 auto;padding:28px 18px;background:#f8fafc;color:#0f172a;}h1{margin-bottom:6px;}.sub{color:#475569;margin-bottom:24px;}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px;}.card{display:flex;flex-direction:column;gap:8px;background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:18px;text-decoration:none;color:#0f172a;}.card:hover{border-color:#2563eb;}.card span{color:#2563eb;font-size:14px;font-weight:600;}</style>",
            "</head><body>",
            f"<h1>{escape(site.niche_name)}</h1>",
            f"<p class='sub'>{escape(site.target_audience)}</p>",
            "<div class='grid'>",
            cards_html,
            "</div></body></html>",
        ]
    )
    (site_dir / "index.html").write_text(index_html, encoding="utf-8")

    sitemap_urls = "\n".join(
        f"  <url><loc>{escape(base_url)}/{escape(p.name)}</loc></url>" for p in article_files
    )
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{escape(base_url)}/</loc></url>\n"
        f"{sitemap_urls}\n</urlset>"
    )
    (site_dir / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8")
    (site_dir / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {base_url}/sitemap.xml\n", encoding="utf-8"
    )
    return abs(hash(draft.slug)) % 10_000_000, page_url


async def publish_article(
    site: SiteConfig,
    draft: ArticleDraft,
    html_with_schema: str,
    category: str,
    status: str,
    image_data: tuple[bytes, str] | None = None,
) -> tuple[int, str]:
    """Dispatch publishing to WordPress, Google Blogger, or GitHub Pages static site."""
    platform = getattr(site, "publish_platform", "wordpress")
    if platform == "blogger":
        return await publish_to_blogger(site, draft, html_with_schema, category, status, image_data)
    if platform == "github_pages":
        return publish_to_static_site(site, draft, html_with_schema, category, image_data)
    return await publish_to_wordpress(site, draft, html_with_schema, category, status, image_data)


async def notify_indexnow(site: SiteConfig, post_url: str) -> bool:
    """Ping IndexNow API for instant discovery by Bing / ChatGPT Search / Yandex."""
    if not site.indexnow_key:
        return False

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://api.indexnow.org/indexnow",
            json={
                "host": site.domain,
                "key": site.indexnow_key,
                "keyLocation": f"https://{site.domain}/{site.indexnow_key}.txt",
                "urlList": [post_url],
            },
        )
        return resp.status_code in (200, 202)
