"""Export static Pinterest RSS feeds, Bulk CSVs, and 1000x1500 Pin images into docs/ for GitHub Pages."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from digital_products import export_digital_products_pinterest_csv
from pinterest_radar import build_pinterest_rss_xml
from sites import load_sites

ENGINE_DIR = Path(__file__).resolve().parent
PINS_DIR = ENGINE_DIR / "data" / "pins"
ROOT_DIR = ENGINE_DIR.parent
DOCS_DIR = ROOT_DIR / "docs"


def export_all(base_url: str) -> dict:
    """Build docs/media/pins, docs/pinterest/rss, and docs/pinterest/csv for all enabled sites."""
    base_url = base_url.rstrip("/")
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")

    sites = load_sites()
    exported_sites: list[str] = []

    for site in sites:
        if not site.enabled:
            continue
        exported_sites.append(site.site_id)

        # 1. Copy 1000x1500 Pin images into docs/media/pins/{site_id}/
        src_pins = PINS_DIR / site.site_id
        dst_pins = DOCS_DIR / "media" / "pins" / site.site_id
        if src_pins.is_dir():
            dst_pins.mkdir(parents=True, exist_ok=True)
            for img in src_pins.glob("*.jpg"):
                shutil.copy2(img, dst_pins / img.name)

        # 2. Write main RSS feed + per-board RSS feeds
        rss_dir = DOCS_DIR / "pinterest" / "rss"
        rss_dir.mkdir(parents=True, exist_ok=True)
        main_xml = build_pinterest_rss_xml(site, base_url=base_url)
        (rss_dir / f"{site.site_id}.xml").write_text(main_xml, encoding="utf-8")

        board_dir = rss_dir / site.site_id
        board_dir.mkdir(parents=True, exist_ok=True)
        for board in site.pinterest_boards or []:
            slug = str(board.get("slug", "")).strip()
            if slug:
                b_xml = build_pinterest_rss_xml(site, board_slug=slug, base_url=base_url)
                (board_dir / f"{slug}.xml").write_text(b_xml, encoding="utf-8")

        # 3. Write Bulk CSV
        csv_dir = DOCS_DIR / "pinterest" / "csv"
        csv_dir.mkdir(parents=True, exist_ok=True)
        csv_text = export_digital_products_pinterest_csv(site, base_url=base_url)
        (csv_dir / f"{site.site_id}.csv").write_text(csv_text, encoding="utf-8")

    # 4. Write minimal index.html
    links = "".join(
        f'<li><strong>{sid}</strong>: '
        f'<a href="pinterest/rss/{sid}.xml">RSS Feed</a> · '
        f'<a href="pinterest/csv/{sid}.csv">Bulk CSV</a></li>'
        for sid in exported_sites
    )
    (DOCS_DIR / "index.html").write_text(
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        '<meta name="p:domain_verify" content="8582136f16a76f5e73573d6889490aeb"/>'
        '<meta name="p:domain_verify" content="303ce0378bf42762021d661b827ebdfa"/>'
        "<title>Pinterest Feeds</title></head>"
        f"<body><h1>Pinterest RSS & Bulk CSV Feeds</h1><ul>{links}</ul></body></html>",
        encoding="utf-8",
    )
    return {"base_url": base_url, "sites": exported_sites}


if __name__ == "__main__":
    pages_base = os.getenv(
        "PINTEREST_PAGES_BASE_URL",
        "https://fettoumiwahib8-sys.github.io/vigilant-octo-engine",
    )
    print(export_all(pages_base))
