"""Multi-site registry loader (supports up to 20 accounts: 10 Blogging + 10 Digital Products)."""

import json
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field

from config import settings

MAX_SITES = 20
SITES_FILE = Path(__file__).resolve().parent / "sites.json"
FALLBACK_SITES_FILE = Path(__file__).resolve().parent.parent / "sites.json"


class SiteConfig(BaseModel):
    """Isolated configuration for a single Blog or Digital Product account."""

    site_id: str
    enabled: bool = True
    account_type: Literal["blog", "digital_product"] = "blog"
    publish_platform: Literal["wordpress", "blogger", "github_pages"] = "wordpress"
    domain: str
    wp_url: str = ""
    wp_username: str = ""
    wp_app_password: str = ""
    blogger_blog_id: str = ""
    blogger_oauth_token: str = ""
    niche_name: str
    target_audience: str
    qdrant_collection: str = ""
    indexnow_key: str = ""
    onesignal_app_id: str = ""
    onesignal_api_key: str = ""
    postiz_integration_ids: list[str] = Field(default_factory=list)
    webhook_url: str = ""
    daily_publish_limit: int = 15
    default_publish_status: Literal["draft", "publish"] = "draft"
    rss_feeds: list[str] = Field(default_factory=list)
    niche_keywords: list[str] = Field(default_factory=list)
    affiliate_rules: dict[str, str] = Field(default_factory=dict)
    gsc_site_url: str = ""
    pinterest_access_token: str = ""
    pinterest_board_id: str = ""
    pinterest_boards: list[dict] = Field(default_factory=list)
    pinterest_daily_limit: int = 5


def load_sites() -> list[SiteConfig]:
    """Load up to 10 configured sites from sites.json, or fallback to .env single-site."""
    target = SITES_FILE if SITES_FILE.exists() else FALLBACK_SITES_FILE
    if not target.exists():
        return [
            SiteConfig(
                site_id="site-01",
                enabled=True,
                domain=settings.domain,
                wp_url=settings.wp_url,
                wp_username=settings.wp_username,
                wp_app_password=settings.wp_app_password,
                niche_name=settings.niche_name,
                target_audience=settings.target_audience,
                qdrant_collection=settings.qdrant_collection,
                indexnow_key=settings.indexnow_key,
                onesignal_app_id=settings.onesignal_app_id,
                onesignal_api_key=settings.onesignal_api_key,
                daily_publish_limit=settings.daily_publish_limit,
                default_publish_status=(
                    "publish" if settings.default_publish_status == "publish" else "draft"
                ),
            )
        ]

    raw = json.loads(target.read_text(encoding="utf-8"))
    sites_raw = raw.get("sites", [])
    if len(sites_raw) > MAX_SITES:
        raise ValueError(f"Maximum allowed sites is {MAX_SITES}, found {len(sites_raw)}.")
    return [SiteConfig(**item) for item in sites_raw]


def get_site(site_id: str) -> SiteConfig:
    """Retrieve a single site configuration by site_id."""
    for site in load_sites():
        if site.site_id == site_id:
            return site
    raise KeyError(f"Site '{site_id}' not found in sites.json.")


def add_site_to_registry(new_site: SiteConfig) -> SiteConfig:
    """Append a new site to sites.json while enforcing MAX_SITES (20) and unique site_id."""
    target = SITES_FILE if SITES_FILE.exists() else FALLBACK_SITES_FILE
    existing = load_sites() if target.exists() else []
    if len(existing) >= MAX_SITES:
        raise ValueError(f"Portfolio cap reached ({MAX_SITES} sites max).")
    if any(s.site_id == new_site.site_id for s in existing):
        raise ValueError(f"Site '{new_site.site_id}' already exists.")

    payload = {"sites": [s.model_dump() for s in existing] + [new_site.model_dump()]}
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return new_site


def next_available_site_id() -> str:
    """Return the first disabled placeholder site_id (e.g. site-03) or next sequential id."""
    existing = load_sites()
    for s in existing:
        if not s.enabled and s.domain in ("", "example.com", "placeholder.example.com"):
            return s.site_id
    next_num = len(existing) + 1
    candidate = f"site-{next_num:02d}"
    while any(s.site_id == candidate for s in existing):
        next_num += 1
        candidate = f"site-{next_num:02d}"
    return candidate


def upsert_site_slot(new_site: SiteConfig) -> SiteConfig:
    """Replace an existing disabled placeholder slot or append a new site within MAX_SITES."""
    target = SITES_FILE if SITES_FILE.exists() else FALLBACK_SITES_FILE
    existing = load_sites() if target.exists() else []
    replaced = False
    out: list[dict] = []
    for s in existing:
        if s.site_id == new_site.site_id and not s.enabled and s.domain in ("", "example.com", "placeholder.example.com"):
            out.append(new_site.model_dump())
            replaced = True
        else:
            out.append(s.model_dump())
    if not replaced:
        if len(existing) >= MAX_SITES:
            raise ValueError(f"Portfolio cap reached ({MAX_SITES} sites max).")
        if any(s.site_id == new_site.site_id for s in existing):
            raise ValueError(f"Site '{new_site.site_id}' already exists.")
        out.append(new_site.model_dump())

    target.write_text(json.dumps({"sites": out}, indent=2, ensure_ascii=False), encoding="utf-8")
    return new_site
