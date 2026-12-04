"""Media pipeline: unique, trend-matched >=1200px WebP images & Magazine-Grade 1000x1500 Pinterest Pins."""

import asyncio
import hashlib
from io import BytesIO
from pathlib import Path
import random
import re
import textwrap
from urllib.parse import quote
import httpx
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from config import settings
import storage

USER_AGENT = "SmartBloggingBeast-Media/2.0 (https://example.com; contact@example.com)"
ALLOWED_WIKIMEDIA_LICENSES = ("cc0", "public domain", "cc by", "cc-by")

FONT_CANDIDATES_BOLD = (
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/calibrib.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)
FONT_CANDIDATES_REGULAR = (
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)


def _load_pro_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a crisp TrueType font on Windows or Linux, falling back safely."""
    candidates = FONT_CANDIDATES_BOLD if bold else FONT_CANDIDATES_REGULAR
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def build_visual_scene_query(raw_topic: str) -> str:
    """Convert a noisy news headline into a clean, concrete visual photography query."""
    cleaned = re.sub(r"\s+[-|]\s+[A-Za-z0-9 .&]+$", "", raw_topic).strip()
    cleaned = re.sub(r"[^A-Za-z0-9\s-]", " ", cleaned)
    stop = {
        "the", "a", "an", "and", "or", "for", "to", "in", "on", "of", "with", "is",
        "are", "how", "what", "why", "can", "will", "says", "launches", "new", "more",
        "2026", "2025", "best", "top", "guide", "review",
    }
    tokens = [w for w in cleaned.split() if w.lower() not in stop and len(w) > 2]
    core = " ".join(tokens[:6]) if tokens else raw_topic[:40]
    return core.strip()


def _is_relevant_stock_match(scene: str, title: str = "", tags: Any = None) -> bool:
    """Reject off-topic Openverse/Wikimedia photos (e.g. 'Stuff of Beauty' for Notion guides)."""
    core_words = [w for w in re.findall(r"[a-z0-9]{4,}", scene.lower())]
    if not core_words:
        return True
    tag_str = " ".join(
        t.get("name", "") if isinstance(t, dict) else str(t) for t in (tags or [])
    ) if isinstance(tags, list) else str(tags or "")
    haystack = f"{title} {tag_str}".lower()
    hits = sum(1 for w in core_words if w in haystack)
    return hits >= (2 if len(core_words) >= 3 else 1)


async def fetch_image_url(query: str) -> tuple[str, str] | None:
    """Search Pexels, Unsplash, Pixabay, or Openverse for an UNUSED landscape high-res image URL."""
    scene = build_visual_scene_query(query)
    async with httpx.AsyncClient(timeout=20.0, headers={"User-Agent": USER_AGENT}) as client:
        if settings.pexels_api_key:
            resp = await client.get(
                "https://api.pexels.com/v1/search",
                headers={"Authorization": settings.pexels_api_key},
                params={"query": scene, "per_page": 10, "orientation": "landscape"},
            )
            if resp.status_code == 200:
                for photo in resp.json().get("photos", []):
                    src = photo["src"].get("large2x") or photo["src"].get("original")
                    if src and not storage.is_image_used(source_url=src):
                        alt = photo.get("alt") or scene
                        return src, alt

        if settings.unsplash_access_key:
            resp = await client.get(
                "https://api.unsplash.com/search/photos",
                headers={"Authorization": f"Client-ID {settings.unsplash_access_key}"},
                params={"query": scene, "per_page": 10, "orientation": "landscape"},
            )
            if resp.status_code == 200:
                for item in resp.json().get("results", []):
                    src = item["urls"].get("raw") + "&w=1400&fm=jpg&q=85"
                    if not storage.is_image_used(source_url=src):
                        alt = item.get("alt_description") or scene
                        return src, alt

        if settings.pixabay_api_key:
            resp = await client.get(
                "https://pixabay.com/api/",
                params={
                    "key": settings.pixabay_api_key,
                    "q": scene,
                    "image_type": "photo",
                    "orientation": "horizontal",
                    "min_width": 1200,
                    "per_page": 10,
                    "safesearch": "true",
                },
            )
            if resp.status_code == 200:
                for hit in resp.json().get("hits", []):
                    src = hit.get("largeImageURL") or hit.get("webformatURL")
                    if src and not storage.is_image_used(source_url=src):
                        return src, hit.get("tags") or scene

        # Openverse (commercial-safe CC photos; try full scene then 2-word core fallback)
        short_scene = " ".join(scene.split()[:2]) or scene
        for q_try in dict.fromkeys([scene, short_scene]):
            try:
                ov_headers = {"User-Agent": USER_AGENT}
                if settings.openverse_api_key:
                    ov_headers["Authorization"] = f"Bearer {settings.openverse_api_key}"
                resp = await client.get(
                    "https://api.openverse.org/v1/images/",
                    headers=ov_headers,
                    params={"q": q_try, "license_type": "commercial", "page_size": 10},
                )
                if resp.status_code == 200:
                    for item in resp.json().get("results", []):
                        src = item.get("url")
                        w = item.get("width") or 0
                        h = item.get("height") or 0
                        title = item.get("title") or ""
                        if (
                            src
                            and w >= 800
                            and w >= h
                            and _is_relevant_stock_match(scene, title, item.get("tags"))
                            and not storage.is_image_used(source_url=src)
                        ):
                            return src, title or q_try
            except Exception:
                continue

    return None


async def fetch_wikimedia_bytes(query: str) -> tuple[bytes, str, str] | None:
    """Fetch an UNUSED commercial-safe free-license photo from Wikimedia Commons (no API key)."""
    scene = build_visual_scene_query(query)
    short_scene = " ".join(scene.split()[:2]) or scene
    for q_try in dict.fromkeys([scene, short_scene]):
        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": f"{q_try} filetype:bitmap",
            "gsrnamespace": "6",
            "gsrlimit": "12",
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": "1400",
            "format": "json",
        }
        try:
            async with httpx.AsyncClient(
                timeout=20.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}
            ) as client:
                resp = await client.get("https://commons.wikimedia.org/w/api.php", params=params)
                if resp.status_code != 200:
                    continue
                pages = resp.json().get("query", {}).get("pages", {})
                for page in pages.values():
                    info_list = page.get("imageinfo") or []
                    if not info_list:
                        continue
                    info = info_list[0]
                    if info.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
                        continue
                    width = info.get("width", 0)
                    height = info.get("height", 0)
                    if width < 800 or height > width:
                        continue

                    meta = info.get("extmetadata") or {}
                    license_short = (meta.get("LicenseShortName", {}).get("value") or "").lower()
                    if "nc" in license_short or not any(
                        lic in license_short for lic in ALLOWED_WIKIMEDIA_LICENSES
                    ):
                        continue

                    alt = (page.get("title") or q_try).replace("File:", "").rsplit(".", 1)[0]
                    if not _is_relevant_stock_match(scene, alt):
                        continue
                    img_url = info.get("thumburl") or info.get("url")
                    if not img_url or storage.is_image_used(source_url=img_url):
                        continue
                    img_resp = await client.get(img_url)
                    if img_resp.status_code == 200 and len(img_resp.content) > 10_000:
                        img_hash = hashlib.sha256(img_resp.content).hexdigest()
                        if storage.is_image_used(image_hash=img_hash):
                            continue
                        return img_resp.content, alt, img_url
        except Exception:
            continue
    return None


async def generate_pollinations_bytes(
    query: str, width: int = 1280, height: int = 720
) -> tuple[bytes, str, str] | None:
    """Generate a unique, trend-matched editorial image via Pollinations.ai (no API key)."""
    scene = build_visual_scene_query(query)
    seed = random.randint(10000, 9999999)
    prompt = (
        f"ultra detailed editorial magazine photography about {scene}, "
        "modern lighting, crisp focus, shallow depth of field, vibrant natural colors, no text, no watermark"
    )
    encoded = quote(prompt)
    endpoints = [
        f"https://image.pollinations.ai/prompt/{encoded}?width={width}&height={height}&seed={seed}&nologo=true&model=flux",
        f"https://gen.pollinations.ai/image/{encoded}?model=flux&width={width}&height={height}&seed={seed}",
    ]
    async with httpx.AsyncClient(
        timeout=45.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    ) as client:
        for url in endpoints:
            try:
                resp = await client.get(url)
                ctype = resp.headers.get("content-type", "")
                if resp.status_code == 200 and ctype.startswith("image/") and len(resp.content) > 10_000:
                    return resp.content, scene, url
            except Exception:
                continue
    return None


def _sync_huggingface_flux(
    query: str, width: int = 1280, height: int = 720
) -> tuple[bytes, str, str] | None:
    """Blocking call to Hugging Face public AI image Spaces via gradio_client."""
    from gradio_client import Client

    scene = build_visual_scene_query(query)
    prompt = (
        f"ultra detailed editorial magazine photography about {scene}, "
        "cinematic lighting, crisp focus, no text, no watermark"
    )
    spaces = ("black-forest-labs/FLUX.1-schnell", "stabilityai/stable-diffusion-3.5-large-turbo")
    for space in spaces:
        try:
            client = Client(space)
            result = client.predict(
                prompt=prompt,
                seed=random.randint(1, 999999),
                randomize_seed=True,
                width=width,
                height=height,
                num_steps=4,
                api_name="/infer",
            )
            file_path = result[0] if isinstance(result, (list, tuple)) else result
            if file_path and Path(str(file_path)).exists():
                return Path(str(file_path)).read_bytes(), scene, f"hf://{space}/{scene}"
        except Exception:
            continue
    return None


async def generate_huggingface_flux_bytes(
    query: str, width: int = 1280, height: int = 720
) -> tuple[bytes, str, str] | None:
    """Generate a unique image via Hugging Face FLUX.1-schnell Space (no API key)."""
    return await asyncio.to_thread(_sync_huggingface_flux, query, width, height)


async def fetch_and_optimize_webp(
    query: str, target_width: int = 1280, prefer_ai: bool = False
) -> tuple[bytes, str] | None:
    """Fetch/generate a UNIQUE, topic-matched >=1200px WebP image and record its hash."""
    raw_bytes: bytes | None = None
    alt_text = build_visual_scene_query(query)
    source_url = ""
    has_curated_stock_key = bool(
        settings.pexels_api_key or settings.unsplash_access_key or settings.pixabay_api_key
    )

    if not prefer_ai and has_curated_stock_key:
        found = await fetch_image_url(query)
        if found:
            image_url, alt_text = found
            try:
                async with httpx.AsyncClient(timeout=25.0, headers={"User-Agent": USER_AGENT}) as client:
                    resp = await client.get(image_url)
                    resp.raise_for_status()
                    raw_bytes = resp.content
                    source_url = image_url
            except Exception:
                raw_bytes = None

    # When no curated stock key is set, prefer topic-exact AI editorial photography first
    if raw_bytes is None:
        pol = await generate_pollinations_bytes(query, width=1280, height=720)
        if pol:
            raw_bytes, alt_text, source_url = pol

    if raw_bytes is None:
        hf = await generate_huggingface_flux_bytes(query, width=1280, height=720)
        if hf:
            raw_bytes, alt_text, source_url = hf

    if raw_bytes is None and not prefer_ai:
        found = await fetch_image_url(query)
        if found:
            image_url, alt_text = found
            try:
                async with httpx.AsyncClient(timeout=25.0, headers={"User-Agent": USER_AGENT}) as client:
                    resp = await client.get(image_url)
                    resp.raise_for_status()
                    raw_bytes = resp.content
                    source_url = image_url
            except Exception:
                raw_bytes = None

    if raw_bytes is None and not prefer_ai:
        wiki = await fetch_wikimedia_bytes(query)
        if wiki:
            raw_bytes, alt_text, source_url = wiki

    if raw_bytes is None:
        return None

    raw_hash = hashlib.sha256(raw_bytes).hexdigest()
    storage.mark_image_used(source_url=source_url, image_hash=raw_hash, query=query)

    img = Image.open(BytesIO(raw_bytes)).convert("RGB")
    if img.width < target_width:
        ratio = target_width / img.width
        img = img.resize((target_width, int(img.height * ratio)), Image.Resampling.LANCZOS)
    elif img.width > 1600:
        ratio = 1600 / img.width
        img = img.resize((1600, int(img.height * ratio)), Image.Resampling.LANCZOS)

    out = BytesIO()
    img.save(out, format="WEBP", quality=82, method=6)
    return out.getvalue(), alt_text


def _draw_gradient_overlay(width: int, height: int, start_y: int) -> Image.Image:
    """Create a smooth vertical dark gradient overlay for magazine-grade typography."""
    grad = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(grad)
    span = max(1, height - start_y)
    for y in range(start_y, height):
        alpha = int(240 * ((y - start_y) / span) ** 1.2)
        draw.line([(0, y), (width, y)], fill=(10, 14, 24, alpha))
    return grad


def generate_pinterest_pin(
    image_bytes: bytes,
    title: str,
    domain: str = "",
    fmt: str = "WEBP",
    style: str = "auto",
    badge: str = "2026 GUIDE",
    bullets: list[str] | None = None,
) -> bytes:
    """Create a magazine-grade 1000x1500 vertical Pinterest Pin using 4 rotating pro layouts."""
    chosen_style = style
    if style == "auto":
        chosen_style = random.choice(
            ["editorial_gradient", "split_magazine", "framed_poster", "checklist_infographic"]
        )

    base = Image.open(BytesIO(image_bytes)).convert("RGBA")
    base = ImageEnhance.Contrast(base).enhance(1.08)
    base = ImageEnhance.Color(base).enhance(1.1)

    title_font = _load_pro_font(60, bold=True)
    badge_font = _load_pro_font(26, bold=True)
    domain_font = _load_pro_font(28, bold=True)

    if chosen_style == "split_magazine":
        canvas = Image.new("RGBA", (1000, 1500), (15, 23, 42, 255))
        top_photo = ImageOps.fit(base, (1000, 880), method=Image.Resampling.LANCZOS)
        canvas.paste(top_photo, (0, 0))
        draw = ImageDraw.Draw(canvas)
        # Accent bar separating photo & editorial panel
        draw.rectangle([(0, 880), (1000, 892)], fill=(59, 130, 246, 255))
        draw.rounded_rectangle([(70, 935), (290, 985)], radius=22, fill=(59, 130, 246, 255))
        draw.text((95, 945), badge[:16], font=badge_font, fill=(255, 255, 255, 255))

        lines = textwrap.wrap(title.strip(), width=23)[:4]
        y = 1020
        for line in lines:
            draw.text((70, y), line, font=title_font, fill=(248, 250, 252, 255))
            y += 78

        draw.rounded_rectangle([(70, 1375), (410, 1435)], radius=28, fill=(16, 185, 129, 255))
        draw.text((100, 1390), "READ FULL GUIDE ->", font=badge_font, fill=(11, 15, 25, 255))
        if domain:
            draw.text((540, 1390), domain.upper()[:26], font=domain_font, fill=(148, 163, 184, 255))
        composed = canvas.convert("RGB")

    elif chosen_style == "framed_poster":
        pin = ImageOps.fit(base, (1000, 1500), method=Image.Resampling.LANCZOS)
        tint = Image.new("RGBA", (1000, 1500), (8, 12, 22, 95))
        pin = Image.alpha_composite(pin, tint)
        draw = ImageDraw.Draw(pin)
        draw.rounded_rectangle([(65, 420), (935, 1140)], radius=34, fill=(11, 15, 25, 225), outline=(59, 130, 246, 255), width=4)
        draw.rounded_rectangle([(110, 465), (330, 515)], radius=20, fill=(245, 158, 11, 255))
        draw.text((135, 475), badge[:16], font=badge_font, fill=(11, 15, 25, 255))

        lines = textwrap.wrap(title.strip(), width=21)[:5]
        y = 555
        for line in lines:
            draw.text((110, y), line, font=title_font, fill=(255, 255, 255, 255))
            y += 80

        if domain:
            draw.text((110, 1055), domain.upper()[:32], font=domain_font, fill=(147, 197, 253, 255))
        composed = pin.convert("RGB")

    elif chosen_style == "checklist_infographic":
        bg = ImageOps.fit(base, (1000, 1500), method=Image.Resampling.LANCZOS).filter(
            ImageFilter.GaussianBlur(radius=18)
        )
        overlay = Image.new("RGBA", (1000, 1500), (11, 18, 36, 218))
        pin = Image.alpha_composite(bg, overlay)
        draw = ImageDraw.Draw(pin)

        # Top SAVE THIS badge
        save_label = "SAVE THIS" if badge == "2026 GUIDE" else badge[:16]
        draw.rounded_rectangle([(70, 65), (300, 120)], radius=24, fill=(16, 185, 129, 255))
        draw.text((98, 78), save_label, font=badge_font, fill=(11, 15, 25, 255))

        # Main title
        title_lines = textwrap.wrap(title.strip(), width=22)[:3]
        y = 155
        for line in title_lines:
            draw.text((70, y), line, font=title_font, fill=(248, 250, 252, 255))
            y += 74

        draw.rectangle([(70, y + 12), (280, y + 18)], fill=(59, 130, 246, 255))
        y += 52

        # 3-5 numbered checklist items
        items = [b.strip() for b in (bullets or []) if b and b.strip()][:5]
        if not items:
            items = [
                "Focus on verified metrics and real-world trade-offs",
                "Compare top options side-by-side before deciding",
                "Follow the step-by-step implementation checklist",
                "Save this guide for your next workflow review",
            ]

        item_font = _load_pro_font(34, bold=False)
        num_font = _load_pro_font(30, bold=True)
        for idx, item in enumerate(items, start=1):
            if y > 1280:
                break
            draw.rounded_rectangle([(70, y), (930, y + 150)], radius=22, fill=(30, 41, 59, 230), outline=(59, 130, 246, 160), width=2)
            draw.ellipse([(95, y + 43), (155, y + 103)], fill=(59, 130, 246, 255))
            draw.text((116, y + 55), str(idx), font=num_font, fill=(255, 255, 255, 255))

            wrapped = textwrap.wrap(item, width=32)[:3]
            ty = y + 26 if len(wrapped) >= 3 else y + 42
            for wline in wrapped:
                draw.text((180, ty), wline, font=item_font, fill=(226, 232, 240, 255))
                ty += 40
            y += 172

        # Footer bar
        draw.rectangle([(70, 1365), (930, 1368)], fill=(51, 65, 85, 255))
        draw.text((70, 1395), "CHECKLIST GUIDE", font=badge_font, fill=(96, 165, 250, 255))
        if domain:
            draw.text((520, 1395), domain.upper()[:28], font=domain_font, fill=(148, 163, 184, 255))
        composed = pin.convert("RGB")

    else:
        # editorial_gradient
        pin = ImageOps.fit(base, (1000, 1500), method=Image.Resampling.LANCZOS)
        grad = _draw_gradient_overlay(1000, 1500, start_y=520)
        pin = Image.alpha_composite(pin, grad)
        draw = ImageDraw.Draw(pin)
        draw.rounded_rectangle([(70, 70), (300, 122)], radius=24, fill=(11, 15, 25, 215))
        draw.text((95, 81), badge[:16], font=badge_font, fill=(96, 165, 250, 255))

        lines = textwrap.wrap(title.strip(), width=22)[:5]
        y = 850
        for line in lines:
            draw.text((75, y), line, font=title_font, fill=(255, 255, 255, 255))
            y += 80

        draw.rectangle([(75, 1315), (275, 1323)], fill=(59, 130, 246, 255))
        if domain:
            draw.text((75, 1355), domain.upper()[:32], font=domain_font, fill=(203, 213, 225, 255))
        composed = pin.convert("RGB")

    out = BytesIO()
    if fmt.upper() == "JPEG":
        composed.save(out, format="JPEG", quality=90, optimize=True)
    else:
        composed.save(out, format="WEBP", quality=86, method=6)
    return out.getvalue()


async def fetch_and_build_pinterest_pin(
    query: str,
    title: str,
    domain: str = "",
    fmt: str = "WEBP",
    prefer_ai: bool = True,
    style: str = "auto",
    bullets: list[str] | None = None,
) -> tuple[bytes, str] | None:
    """Fetch/generate a UNIQUE trend-matched base image and render a Pro 1000x1500 Pinterest Pin."""
    res = await fetch_and_optimize_webp(query, prefer_ai=prefer_ai)
    if not res and prefer_ai:
        res = await fetch_and_optimize_webp(query, prefer_ai=False)
    if not res:
        return None
    img_bytes, alt_text = res
    pin_bytes = generate_pinterest_pin(
        img_bytes, title=title, domain=domain, fmt=fmt, style=style, bullets=bullets
    )
    return pin_bytes, alt_text


def generate_pinterest_pin_pack(
    image_bytes: bytes, title: str, domain: str = "", fmt: str = "WEBP"
) -> list[dict]:
    """Generate 3 distinct 1000x1500 Pin variations (all 3 magazine styles) from one base image."""
    styles = [
        ("editorial_gradient", "2026 GUIDE"),
        ("split_magazine", "TOP PICKS"),
        ("framed_poster", "MUST READ"),
    ]
    pack: list[dict] = []
    for style_name, badge in styles:
        pin_bytes = generate_pinterest_pin(
            image_bytes, title=title, domain=domain, fmt=fmt, style=style_name, badge=badge
        )
        pack.append({"style": style_name, "badge": badge, "bytes": pin_bytes})
    return pack
