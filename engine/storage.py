"""SQLite persistence for Keyword Queue, Published Ledger, and Daily Rate Limiting."""

from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
import re
import sqlite3

DB_PATH = Path(__file__).resolve().parent / "data" / "beast.db"


def _connect() -> sqlite3.Connection:
    """Open a SQLite connection with row_factory enabled, creating parent dirs if needed."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Initialize keyword_queue and published_ledger tables if they do not exist."""
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS keyword_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                keyword TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Guides',
                content_type TEXT NOT NULL DEFAULT 'evergreen',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(site_id, keyword)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS published_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                post_id INTEGER,
                keyword TEXT NOT NULL,
                title TEXT NOT NULL,
                post_url TEXT NOT NULL,
                status TEXT NOT NULL,
                word_count INTEGER NOT NULL DEFAULT 0,
                quality_score INTEGER NOT NULL DEFAULT 0,
                published_at TEXT NOT NULL,
                last_refreshed_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pinterest_pins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                pin_id TEXT,
                board_id TEXT NOT NULL,
                title TEXT NOT NULL,
                destination_url TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'published',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS used_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_url TEXT,
                image_hash TEXT NOT NULL UNIQUE,
                query TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pinterest_rss_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                board_slug TEXT NOT NULL DEFAULT 'default',
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                image_url TEXT NOT NULL,
                image_bytes_len INTEGER NOT NULL DEFAULT 0,
                destination_url TEXT NOT NULL,
                guid TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS digital_products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                title TEXT NOT NULL,
                product_url TEXT NOT NULL,
                price TEXT NOT NULL DEFAULT '',
                benefits TEXT NOT NULL DEFAULT '',
                image_query TEXT NOT NULL,
                cta_badge TEXT NOT NULL DEFAULT 'GET TEMPLATE',
                status TEXT NOT NULL DEFAULT 'active',
                last_pinned_at TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(site_id, product_url)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS digital_products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                title TEXT NOT NULL,
                product_url TEXT NOT NULL,
                price TEXT NOT NULL DEFAULT '',
                benefits TEXT NOT NULL DEFAULT '',
                image_query TEXT NOT NULL,
                cta_badge TEXT NOT NULL DEFAULT 'GET TEMPLATE',
                status TEXT NOT NULL DEFAULT 'active',
                last_pinned_at TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(site_id, product_url)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS daily_niche_radar (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scan_date TEXT NOT NULL,
                rank_num INTEGER NOT NULL,
                micro_niche TEXT NOT NULL,
                category_key TEXT NOT NULL,
                total_score REAL NOT NULL,
                estimated_rpm_tier TEXT NOT NULL,
                why_profitable TEXT NOT NULL DEFAULT '',
                digital_product_idea TEXT NOT NULL DEFAULT '',
                pinterest_boards_json TEXT NOT NULL DEFAULT '[]',
                starter_keywords_json TEXT NOT NULL DEFAULT '[]',
                affiliate_products_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                UNIQUE(scan_date, micro_niche)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS arbitrage_campaigns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                vertical_key TEXT NOT NULL,
                topic TEXT NOT NULL,
                traffic_source TEXT NOT NULL,
                mode TEXT NOT NULL,
                ad_spend_usd REAL NOT NULL,
                projected_roas_pct REAL NOT NULL,
                tagged_url TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bot_telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                zone_id TEXT NOT NULL,
                geo TEXT NOT NULL,
                device TEXT NOT NULL,
                is_bot INTEGER NOT NULL,
                reason TEXT NOT NULL,
                dwell_ms INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS s2s_postbacks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                network TEXT NOT NULL,
                click_id TEXT NOT NULL,
                zone_id TEXT NOT NULL,
                qualified INTEGER NOT NULL,
                dwell_ms INTEGER NOT NULL,
                scroll_pct INTEGER NOT NULL,
                postback_url TEXT NOT NULL,
                http_status INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_today_publish_count(site_id: str) -> int:
    """Return how many articles were generated/published today (UTC) for a given site."""
    init_db()
    today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS cnt FROM published_ledger
            WHERE site_id = ? AND published_at LIKE ?
            """,
            (site_id, f"{today_prefix}%"),
        ).fetchone()
    return int(row["cnt"]) if row else 0


def record_article(
    site_id: str,
    post_id: int | None,
    keyword: str,
    title: str,
    post_url: str,
    status: str,
    word_count: int,
    quality_score: int,
) -> None:
    """Log a published or drafted article in the persistent ledger."""
    init_db()
    now = _utc_now_iso()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO published_ledger
            (site_id, post_id, keyword, title, post_url, status, word_count, quality_score, published_at, last_refreshed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (site_id, post_id, keyword, title, post_url, status, word_count, quality_score, now, now),
        )
        conn.commit()


def mark_refreshed(site_id: str, post_id: int) -> None:
    """Update last_refreshed_at timestamp after a successful article refresh."""
    init_db()
    with _connect() as conn:
        conn.execute(
            "UPDATE published_ledger SET last_refreshed_at = ? WHERE site_id = ? AND post_id = ?",
            (_utc_now_iso(), site_id, post_id),
        )
        conn.commit()


def enqueue_keywords(
    site_id: str, keywords: list[str], category: str = "Guides", content_type: str = "evergreen"
) -> int:
    """Insert unique keywords into the site's pending queue; returns count added."""
    init_db()
    now = _utc_now_iso()
    added = 0
    with _connect() as conn:
        for kw in keywords:
            clean = kw.strip()
            if not clean:
                continue
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO keyword_queue
                (site_id, keyword, category, content_type, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'pending', ?, ?)
                """,
                (site_id, clean, category, content_type, now, now),
            )
            added += cur.rowcount
        conn.commit()
    return added


def pop_next_keyword(site_id: str) -> dict | None:
    """Fetch and mark the oldest pending keyword as 'processing' for a site."""
    init_db()
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT id, site_id, keyword, category, content_type
            FROM keyword_queue
            WHERE site_id = ? AND status = 'pending'
            ORDER BY id ASC LIMIT 1
            """,
            (site_id,),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE keyword_queue SET status = 'processing', updated_at = ? WHERE id = ?",
            (_utc_now_iso(), row["id"]),
        )
        conn.commit()
        return dict(row)


def update_queue_status(queue_id: int, status: str) -> None:
    """Mark a queued keyword as 'done' or 'failed'."""
    init_db()
    with _connect() as conn:
        conn.execute(
            "UPDATE keyword_queue SET status = ?, updated_at = ? WHERE id = ?",
            (status, _utc_now_iso(), queue_id),
        )
        conn.commit()


def list_recent_ledger(limit: int = 25) -> list[dict]:
    """Return recent entries from published_ledger for dashboard monitoring."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT site_id, post_id, keyword, title, post_url, status, word_count, quality_score, published_at
            FROM published_ledger
            ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def add_digital_products(site_id: str, products: list[dict]) -> int:
    """Insert digital products into the site's catalog (ignoring duplicate product_url)."""
    init_db()
    now = _utc_now_iso()
    added = 0
    with _connect() as conn:
        for prod in products:
            title = str(prod.get("title") or "").strip()
            url = str(prod.get("product_url") or "").strip()
            if not (title and url):
                continue
            benefits = prod.get("benefits") or ""
            if isinstance(benefits, list):
                benefits = "|".join(str(b).strip() for b in benefits if str(b).strip())
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO digital_products
                (site_id, title, product_url, price, benefits, image_query, cta_badge, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?)
                """,
                (
                    site_id,
                    title,
                    url,
                    str(prod.get("price") or "").strip(),
                    str(benefits),
                    str(prod.get("image_query") or title).strip(),
                    str(prod.get("cta_badge") or "GET TEMPLATE").strip()[:16],
                    now,
                ),
            )
            added += cur.rowcount
        conn.commit()
    return added


def list_digital_products(site_id: str | None = None, limit: int = 50) -> list[dict]:
    """List digital products for a specific account or all accounts."""
    init_db()
    with _connect() as conn:
        if site_id:
            rows = conn.execute(
                """
                SELECT id, site_id, title, product_url, price, benefits, image_query,
                       cta_badge, status, last_pinned_at, created_at
                FROM digital_products
                WHERE site_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (site_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, site_id, title, product_url, price, benefits, image_query,
                       cta_badge, status, last_pinned_at, created_at
                FROM digital_products
                ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def pop_next_digital_product(site_id: str) -> dict | None:
    """Pick the least-recently-pinned active digital product so all products rotate fairly."""
    init_db()
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT id, site_id, title, product_url, price, benefits, image_query, cta_badge
            FROM digital_products
            WHERE site_id = ? AND status = 'active'
            ORDER BY COALESCE(last_pinned_at, '') ASC, id ASC
            LIMIT 1
            """,
            (site_id,),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE digital_products SET last_pinned_at = ? WHERE id = ?",
            (_utc_now_iso(), row["id"]),
        )
        conn.commit()
        return dict(row)


def has_today_niche_scan() -> bool:
    """Return True if today's (UTC) rising micro-niche scan has already been stored."""
    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM daily_niche_radar WHERE scan_date = ?",
            (today,),
        ).fetchone()
    return bool(row and row["cnt"] > 0)


def save_daily_niches(niches: list[dict]) -> int:
    """Store today's ranked rising micro-niches in SQLite for instant Dashboard display."""
    import json

    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = _utc_now_iso()
    saved = 0
    with _connect() as conn:
        conn.execute("DELETE FROM daily_niche_radar WHERE scan_date = ?", (today,))
        for idx, item in enumerate(niches, start=1):
            name = str(item.get("micro_niche", "")).strip()
            if not name:
                continue
            conn.execute(
                """
                INSERT OR REPLACE INTO daily_niche_radar (
                    scan_date, rank_num, micro_niche, category_key, total_score,
                    estimated_rpm_tier, why_profitable, digital_product_idea,
                    pinterest_boards_json, starter_keywords_json, affiliate_products_json,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    today,
                    int(item.get("rank") or idx),
                    name,
                    str(item.get("category_key") or ""),
                    float(item.get("total_score") or 0.0),
                    str(item.get("estimated_rpm_tier") or ""),
                    str(item.get("why_profitable") or ""),
                    str(item.get("digital_product_idea") or ""),
                    json.dumps(item.get("pinterest_boards") or [], ensure_ascii=False),
                    json.dumps(item.get("starter_keywords") or [], ensure_ascii=False),
                    json.dumps(item.get("affiliate_products") or [], ensure_ascii=False),
                    now,
                ),
            )
            saved += 1
        conn.commit()
    return saved


def get_latest_daily_niches(limit: int = 10) -> dict:
    """Return the most recent daily rising micro-niches batch for the Dashboard UI."""
    import json

    init_db()
    with _connect() as conn:
        date_row = conn.execute(
            "SELECT scan_date FROM daily_niche_radar ORDER BY scan_date DESC LIMIT 1"
        ).fetchone()
        if not date_row:
            return {"scan_date": None, "niches": []}
        scan_date = date_row["scan_date"]
        rows = conn.execute(
            """
            SELECT rank_num, micro_niche, category_key, total_score, estimated_rpm_tier,
                   why_profitable, digital_product_idea, pinterest_boards_json,
                   starter_keywords_json, affiliate_products_json, created_at
            FROM daily_niche_radar
            WHERE scan_date = ?
            ORDER BY rank_num ASC
            LIMIT ?
            """,
            (scan_date, limit),
        ).fetchall()

    niches = []
    for r in rows:
        niches.append(
            {
                "rank": r["rank_num"],
                "micro_niche": r["micro_niche"],
                "category_key": r["category_key"],
                "total_score": r["total_score"],
                "estimated_rpm_tier": r["estimated_rpm_tier"],
                "why_profitable": r["why_profitable"],
                "digital_product_idea": r["digital_product_idea"],
                "pinterest_boards": json.loads(r["pinterest_boards_json"] or "[]"),
                "starter_keywords": json.loads(r["starter_keywords_json"] or "[]"),
                "affiliate_products": json.loads(r["affiliate_products_json"] or "[]"),
                "created_at": r["created_at"],
            }
        )
    return {"scan_date": scan_date, "niches": niches}


def get_related_published_links(site_id: str, keyword: str, limit: int = 4) -> list[dict]:
    """Return related published articles from SQLite for internal linking (no Qdrant needed)."""
    import re

    init_db()
    kw_tokens = {
        t for t in re.findall(r"[a-z0-9]{3,}", keyword.lower())
        if t not in {"the", "and", "for", "with", "how", "best", "guide"}
    }
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT title, post_url, keyword
            FROM published_ledger
            WHERE site_id = ? AND status = 'publish' AND post_url != ''
            ORDER BY id DESC
            LIMIT 30
            """,
            (site_id,),
        ).fetchall()

    scored: list[tuple[int, dict]] = []
    for r in rows:
        url = str(r["post_url"] or "").strip()
        title = str(r["title"] or "").strip()
        if not url or not title:
            continue
        row_tokens = set(re.findall(r"[a-z0-9]{3,}", f"{title} {r['keyword']}".lower()))
        overlap = len(kw_tokens & row_tokens)
        scored.append(
            (overlap, {"title": title, "url": url, "anchor_hint": r["keyword"] or title, "score": float(overlap)})
        )

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:limit]]


def get_published_articles(site_id: str, limit: int = 10) -> list[dict]:
    """Return recent published articles for a site from published_ledger."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, title, post_url, keyword, status, word_count, quality_score, published_at
            FROM published_ledger
            WHERE site_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (site_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def save_arbitrage_campaign(
    site_id: str,
    vertical_key: str,
    topic: str,
    traffic_source: str,
    mode: str,
    ad_spend_usd: float,
    projected_roas_pct: float,
    tagged_url: str,
) -> None:
    """Record a 2026 AdSense / RSOC Arbitrage campaign in SQLite."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO arbitrage_campaigns (
                site_id, vertical_key, topic, traffic_source, mode,
                ad_spend_usd, projected_roas_pct, tagged_url, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id,
                vertical_key,
                topic,
                traffic_source,
                mode,
                ad_spend_usd,
                projected_roas_pct,
                tagged_url,
                _utc_now_iso(),
            ),
        )
        conn.commit()


def list_arbitrage_campaigns(limit: int = 20) -> list[dict]:
    """List recent AdSense / RSOC Arbitrage campaigns."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, vertical_key, topic, traffic_source, mode,
                   ad_spend_usd, projected_roas_pct, tagged_url, created_at
            FROM arbitrage_campaigns
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def record_bot_telemetry(
    site_id: str,
    zone_id: str,
    geo: str,
    device: str,
    is_bot: bool,
    reason: str = "clean",
    dwell_ms: int = 0,
) -> None:
    """Persist per-zone visitor human/bot verification telemetry."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO bot_telemetry (
                site_id, zone_id, geo, device, is_bot, reason, dwell_ms, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id or "site-02",
                (zone_id or "unknown").strip(),
                (geo or "XX").upper()[:4],
                (device or "unknown").lower()[:24],
                1 if is_bot else 0,
                reason[:120],
                max(0, int(dwell_ms)),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def get_zone_bot_summary(limit: int = 50) -> list[dict]:
    """Aggregate total visits, bot hits, and bot rate % per zone_id."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT zone_id,
                   COUNT(*) AS total_visits,
                   SUM(is_bot) AS bot_hits,
                   ROUND(AVG(dwell_ms), 0) AS avg_dwell_ms,
                   MAX(created_at) AS last_seen
            FROM bot_telemetry
            GROUP BY zone_id
            ORDER BY bot_hits DESC, total_visits DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    result: list[dict] = []
    for r in rows:
        total = int(r["total_visits"] or 0)
        bots = int(r["bot_hits"] or 0)
        bot_rate = round((bots / total) * 100.0, 1) if total > 0 else 0.0
        result.append(
            {
                "zone_id": r["zone_id"],
                "total_visits": total,
                "bot_hits": bots,
                "human_hits": max(0, total - bots),
                "bot_rate_pct": bot_rate,
                "avg_dwell_ms": int(r["avg_dwell_ms"] or 0),
                "last_seen": r["last_seen"],
            }
        )
    return result


def record_s2s_postback(
    site_id: str,
    network: str,
    click_id: str,
    zone_id: str,
    qualified: bool,
    dwell_ms: int,
    scroll_pct: int,
    postback_url: str,
    http_status: int,
) -> None:
    """Record an S2S conversion postback attempt for traffic-network AI training."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO s2s_postbacks (
                site_id, network, click_id, zone_id, qualified,
                dwell_ms, scroll_pct, postback_url, http_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id or "site-02",
                network.lower(),
                click_id,
                zone_id or "direct",
                1 if qualified else 0,
                max(0, int(dwell_ms)),
                max(0, min(100, int(scroll_pct))),
                postback_url,
                int(http_status),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def list_s2s_postbacks(limit: int = 30) -> list[dict]:
    """List recent S2S Postback events."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, network, click_id, zone_id, qualified,
                   dwell_ms, scroll_pct, postback_url, http_status, created_at
            FROM s2s_postbacks
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_stale_articles(site_id: str, older_than_days: int = 60, limit: int = 10) -> list[dict]:
    """Find articles that have not been refreshed within older_than_days."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT site_id, post_id, keyword, title, post_url, last_refreshed_at
            FROM published_ledger
            WHERE site_id = ? AND post_id IS NOT NULL
              AND julianday('now') - julianday(COALESCE(last_refreshed_at, published_at)) >= ?
            ORDER BY COALESCE(last_refreshed_at, published_at) ASC
            LIMIT ?
            """,
            (site_id, older_than_days, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def add_digital_products(site_id: str, products: list[dict]) -> int:
    """Insert digital products into the site's catalog (ignoring duplicate product_url)."""
    init_db()
    now = _utc_now_iso()
    added = 0
    with _connect() as conn:
        for prod in products:
            title = str(prod.get("title") or "").strip()
            url = str(prod.get("product_url") or "").strip()
            if not (title and url):
                continue
            benefits = prod.get("benefits") or ""
            if isinstance(benefits, list):
                benefits = "|".join(str(b).strip() for b in benefits if str(b).strip())
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO digital_products
                (site_id, title, product_url, price, benefits, image_query, cta_badge, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?)
                """,
                (
                    site_id,
                    title,
                    url,
                    str(prod.get("price") or "").strip(),
                    str(benefits),
                    str(prod.get("image_query") or title).strip(),
                    str(prod.get("cta_badge") or "GET TEMPLATE").strip()[:16],
                    now,
                ),
            )
            added += cur.rowcount
        conn.commit()
    return added


def list_digital_products(site_id: str | None = None, limit: int = 50) -> list[dict]:
    """List digital products for a specific account or all accounts."""
    init_db()
    with _connect() as conn:
        if site_id:
            rows = conn.execute(
                """
                SELECT id, site_id, title, product_url, price, benefits, image_query,
                       cta_badge, status, last_pinned_at, created_at
                FROM digital_products
                WHERE site_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (site_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, site_id, title, product_url, price, benefits, image_query,
                       cta_badge, status, last_pinned_at, created_at
                FROM digital_products
                ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def pop_next_digital_product(site_id: str) -> dict | None:
    """Pick the least-recently-pinned active digital product so all products rotate fairly."""
    init_db()
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT id, site_id, title, product_url, price, benefits, image_query, cta_badge
            FROM digital_products
            WHERE site_id = ? AND status = 'active'
            ORDER BY COALESCE(last_pinned_at, '') ASC, id ASC
            LIMIT 1
            """,
            (site_id,),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE digital_products SET last_pinned_at = ? WHERE id = ?",
            (_utc_now_iso(), row["id"]),
        )
        conn.commit()
        return dict(row)


def has_today_niche_scan() -> bool:
    """Return True if today's (UTC) rising micro-niche scan has already been stored."""
    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM daily_niche_radar WHERE scan_date = ?",
            (today,),
        ).fetchone()
    return bool(row and row["cnt"] > 0)


def save_daily_niches(niches: list[dict]) -> int:
    """Store today's ranked rising micro-niches in SQLite for instant Dashboard display."""
    import json

    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = _utc_now_iso()
    saved = 0
    with _connect() as conn:
        conn.execute("DELETE FROM daily_niche_radar WHERE scan_date = ?", (today,))
        for idx, item in enumerate(niches, start=1):
            name = str(item.get("micro_niche", "")).strip()
            if not name:
                continue
            conn.execute(
                """
                INSERT OR REPLACE INTO daily_niche_radar (
                    scan_date, rank_num, micro_niche, category_key, total_score,
                    estimated_rpm_tier, why_profitable, digital_product_idea,
                    pinterest_boards_json, starter_keywords_json, affiliate_products_json,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    today,
                    int(item.get("rank") or idx),
                    name,
                    str(item.get("category_key") or ""),
                    float(item.get("total_score") or 0.0),
                    str(item.get("estimated_rpm_tier") or ""),
                    str(item.get("why_profitable") or ""),
                    str(item.get("digital_product_idea") or ""),
                    json.dumps(item.get("pinterest_boards") or [], ensure_ascii=False),
                    json.dumps(item.get("starter_keywords") or [], ensure_ascii=False),
                    json.dumps(item.get("affiliate_products") or [], ensure_ascii=False),
                    now,
                ),
            )
            saved += 1
        conn.commit()
    return saved


def get_latest_daily_niches(limit: int = 10) -> dict:
    """Return the most recent daily rising micro-niches batch for the Dashboard UI."""
    import json

    init_db()
    with _connect() as conn:
        date_row = conn.execute(
            "SELECT scan_date FROM daily_niche_radar ORDER BY scan_date DESC LIMIT 1"
        ).fetchone()
        if not date_row:
            return {"scan_date": None, "niches": []}
        scan_date = date_row["scan_date"]
        rows = conn.execute(
            """
            SELECT rank_num, micro_niche, category_key, total_score, estimated_rpm_tier,
                   why_profitable, digital_product_idea, pinterest_boards_json,
                   starter_keywords_json, affiliate_products_json, created_at
            FROM daily_niche_radar
            WHERE scan_date = ?
            ORDER BY rank_num ASC
            LIMIT ?
            """,
            (scan_date, limit),
        ).fetchall()

    niches = []
    for r in rows:
        niches.append(
            {
                "rank": r["rank_num"],
                "micro_niche": r["micro_niche"],
                "category_key": r["category_key"],
                "total_score": r["total_score"],
                "estimated_rpm_tier": r["estimated_rpm_tier"],
                "why_profitable": r["why_profitable"],
                "digital_product_idea": r["digital_product_idea"],
                "pinterest_boards": json.loads(r["pinterest_boards_json"] or "[]"),
                "starter_keywords": json.loads(r["starter_keywords_json"] or "[]"),
                "affiliate_products": json.loads(r["affiliate_products_json"] or "[]"),
                "created_at": r["created_at"],
            }
        )
    return {"scan_date": scan_date, "niches": niches}


def get_related_published_links(site_id: str, keyword: str, limit: int = 4) -> list[dict]:
    """Return related published articles from SQLite for internal linking (no Qdrant needed)."""
    import re

    init_db()
    kw_tokens = {
        t for t in re.findall(r"[a-z0-9]{3,}", keyword.lower())
        if t not in {"the", "and", "for", "with", "how", "best", "guide"}
    }
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT title, post_url, keyword
            FROM published_ledger
            WHERE site_id = ? AND status = 'publish' AND post_url != ''
            ORDER BY id DESC
            LIMIT 30
            """,
            (site_id,),
        ).fetchall()

    scored: list[tuple[int, dict]] = []
    for r in rows:
        url = str(r["post_url"] or "").strip()
        title = str(r["title"] or "").strip()
        if not url or not title:
            continue
        row_tokens = set(re.findall(r"[a-z0-9]{3,}", f"{title} {r['keyword']}".lower()))
        overlap = len(kw_tokens & row_tokens)
        scored.append(
            (overlap, {"title": title, "url": url, "anchor_hint": r["keyword"] or title, "score": float(overlap)})
        )

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:limit]]


def get_published_articles(site_id: str, limit: int = 10) -> list[dict]:
    """Return recent published articles for a site from published_ledger."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, title, post_url, keyword, status, word_count, quality_score, published_at
            FROM published_ledger
            WHERE site_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (site_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def save_arbitrage_campaign(
    site_id: str,
    vertical_key: str,
    topic: str,
    traffic_source: str,
    mode: str,
    ad_spend_usd: float,
    projected_roas_pct: float,
    tagged_url: str,
) -> None:
    """Record a 2026 AdSense / RSOC Arbitrage campaign in SQLite."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO arbitrage_campaigns (
                site_id, vertical_key, topic, traffic_source, mode,
                ad_spend_usd, projected_roas_pct, tagged_url, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id,
                vertical_key,
                topic,
                traffic_source,
                mode,
                ad_spend_usd,
                projected_roas_pct,
                tagged_url,
                _utc_now_iso(),
            ),
        )
        conn.commit()


def list_arbitrage_campaigns(limit: int = 20) -> list[dict]:
    """List recent AdSense / RSOC Arbitrage campaigns."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, vertical_key, topic, traffic_source, mode,
                   ad_spend_usd, projected_roas_pct, tagged_url, created_at
            FROM arbitrage_campaigns
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def record_bot_telemetry(
    site_id: str,
    zone_id: str,
    geo: str,
    device: str,
    is_bot: bool,
    reason: str = "clean",
    dwell_ms: int = 0,
) -> None:
    """Persist per-zone visitor human/bot verification telemetry."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO bot_telemetry (
                site_id, zone_id, geo, device, is_bot, reason, dwell_ms, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id or "site-02",
                (zone_id or "unknown").strip(),
                (geo or "XX").upper()[:4],
                (device or "unknown").lower()[:24],
                1 if is_bot else 0,
                reason[:120],
                max(0, int(dwell_ms)),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def get_zone_bot_summary(limit: int = 50) -> list[dict]:
    """Aggregate total visits, bot hits, and bot rate % per zone_id."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT zone_id,
                   COUNT(*) AS total_visits,
                   SUM(is_bot) AS bot_hits,
                   ROUND(AVG(dwell_ms), 0) AS avg_dwell_ms,
                   MAX(created_at) AS last_seen
            FROM bot_telemetry
            GROUP BY zone_id
            ORDER BY bot_hits DESC, total_visits DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    result: list[dict] = []
    for r in rows:
        total = int(r["total_visits"] or 0)
        bots = int(r["bot_hits"] or 0)
        bot_rate = round((bots / total) * 100.0, 1) if total > 0 else 0.0
        result.append(
            {
                "zone_id": r["zone_id"],
                "total_visits": total,
                "bot_hits": bots,
                "human_hits": max(0, total - bots),
                "bot_rate_pct": bot_rate,
                "avg_dwell_ms": int(r["avg_dwell_ms"] or 0),
                "last_seen": r["last_seen"],
            }
        )
    return result


def record_s2s_postback(
    site_id: str,
    network: str,
    click_id: str,
    zone_id: str,
    qualified: bool,
    dwell_ms: int,
    scroll_pct: int,
    postback_url: str,
    http_status: int,
) -> None:
    """Record an S2S conversion postback attempt for traffic-network AI training."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO s2s_postbacks (
                site_id, network, click_id, zone_id, qualified,
                dwell_ms, scroll_pct, postback_url, http_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id or "site-02",
                network.lower(),
                click_id,
                zone_id or "direct",
                1 if qualified else 0,
                max(0, int(dwell_ms)),
                max(0, min(100, int(scroll_pct))),
                postback_url,
                int(http_status),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def list_s2s_postbacks(limit: int = 30) -> list[dict]:
    """List recent S2S Postback events."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, network, click_id, zone_id, qualified,
                   dwell_ms, scroll_pct, postback_url, http_status, created_at
            FROM s2s_postbacks
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_queue(site_id: str | None = None, limit: int = 30) -> list[dict]:
    """Return queued Evergreen/Trend keywords ordered by newest first."""
    init_db()
    with _connect() as conn:
        if site_id:
            rows = conn.execute(
                """
                SELECT id, site_id, keyword, category, content_type, status, created_at, updated_at
                FROM keyword_queue
                WHERE site_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (site_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, site_id, keyword, category, content_type, status, created_at, updated_at
                FROM keyword_queue
                ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def add_digital_products(site_id: str, products: list[dict]) -> int:
    """Insert digital products into the site's catalog (ignoring duplicate product_url)."""
    init_db()
    now = _utc_now_iso()
    added = 0
    with _connect() as conn:
        for prod in products:
            title = str(prod.get("title") or "").strip()
            url = str(prod.get("product_url") or "").strip()
            if not (title and url):
                continue
            benefits = prod.get("benefits") or ""
            if isinstance(benefits, list):
                benefits = "|".join(str(b).strip() for b in benefits if str(b).strip())
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO digital_products
                (site_id, title, product_url, price, benefits, image_query, cta_badge, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?)
                """,
                (
                    site_id,
                    title,
                    url,
                    str(prod.get("price") or "").strip(),
                    str(benefits),
                    str(prod.get("image_query") or title).strip(),
                    str(prod.get("cta_badge") or "GET TEMPLATE").strip()[:16],
                    now,
                ),
            )
            added += cur.rowcount
        conn.commit()
    return added


def list_digital_products(site_id: str | None = None, limit: int = 50) -> list[dict]:
    """List digital products for a specific account or all accounts."""
    init_db()
    with _connect() as conn:
        if site_id:
            rows = conn.execute(
                """
                SELECT id, site_id, title, product_url, price, benefits, image_query,
                       cta_badge, status, last_pinned_at, created_at
                FROM digital_products
                WHERE site_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (site_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, site_id, title, product_url, price, benefits, image_query,
                       cta_badge, status, last_pinned_at, created_at
                FROM digital_products
                ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def pop_next_digital_product(site_id: str) -> dict | None:
    """Pick the least-recently-pinned active digital product so all products rotate fairly."""
    init_db()
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT id, site_id, title, product_url, price, benefits, image_query, cta_badge
            FROM digital_products
            WHERE site_id = ? AND status = 'active'
            ORDER BY COALESCE(last_pinned_at, '') ASC, id ASC
            LIMIT 1
            """,
            (site_id,),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE digital_products SET last_pinned_at = ? WHERE id = ?",
            (_utc_now_iso(), row["id"]),
        )
        conn.commit()
        return dict(row)


def has_today_niche_scan() -> bool:
    """Return True if today's (UTC) rising micro-niche scan has already been stored."""
    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM daily_niche_radar WHERE scan_date = ?",
            (today,),
        ).fetchone()
    return bool(row and row["cnt"] > 0)


def save_daily_niches(niches: list[dict]) -> int:
    """Store today's ranked rising micro-niches in SQLite for instant Dashboard display."""
    import json

    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = _utc_now_iso()
    saved = 0
    with _connect() as conn:
        conn.execute("DELETE FROM daily_niche_radar WHERE scan_date = ?", (today,))
        for idx, item in enumerate(niches, start=1):
            name = str(item.get("micro_niche", "")).strip()
            if not name:
                continue
            conn.execute(
                """
                INSERT OR REPLACE INTO daily_niche_radar (
                    scan_date, rank_num, micro_niche, category_key, total_score,
                    estimated_rpm_tier, why_profitable, digital_product_idea,
                    pinterest_boards_json, starter_keywords_json, affiliate_products_json,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    today,
                    int(item.get("rank") or idx),
                    name,
                    str(item.get("category_key") or ""),
                    float(item.get("total_score") or 0.0),
                    str(item.get("estimated_rpm_tier") or ""),
                    str(item.get("why_profitable") or ""),
                    str(item.get("digital_product_idea") or ""),
                    json.dumps(item.get("pinterest_boards") or [], ensure_ascii=False),
                    json.dumps(item.get("starter_keywords") or [], ensure_ascii=False),
                    json.dumps(item.get("affiliate_products") or [], ensure_ascii=False),
                    now,
                ),
            )
            saved += 1
        conn.commit()
    return saved


def get_latest_daily_niches(limit: int = 10) -> dict:
    """Return the most recent daily rising micro-niches batch for the Dashboard UI."""
    import json

    init_db()
    with _connect() as conn:
        date_row = conn.execute(
            "SELECT scan_date FROM daily_niche_radar ORDER BY scan_date DESC LIMIT 1"
        ).fetchone()
        if not date_row:
            return {"scan_date": None, "niches": []}
        scan_date = date_row["scan_date"]
        rows = conn.execute(
            """
            SELECT rank_num, micro_niche, category_key, total_score, estimated_rpm_tier,
                   why_profitable, digital_product_idea, pinterest_boards_json,
                   starter_keywords_json, affiliate_products_json, created_at
            FROM daily_niche_radar
            WHERE scan_date = ?
            ORDER BY rank_num ASC
            LIMIT ?
            """,
            (scan_date, limit),
        ).fetchall()

    niches = []
    for r in rows:
        niches.append(
            {
                "rank": r["rank_num"],
                "micro_niche": r["micro_niche"],
                "category_key": r["category_key"],
                "total_score": r["total_score"],
                "estimated_rpm_tier": r["estimated_rpm_tier"],
                "why_profitable": r["why_profitable"],
                "digital_product_idea": r["digital_product_idea"],
                "pinterest_boards": json.loads(r["pinterest_boards_json"] or "[]"),
                "starter_keywords": json.loads(r["starter_keywords_json"] or "[]"),
                "affiliate_products": json.loads(r["affiliate_products_json"] or "[]"),
                "created_at": r["created_at"],
            }
        )
    return {"scan_date": scan_date, "niches": niches}


def get_related_published_links(site_id: str, keyword: str, limit: int = 4) -> list[dict]:
    """Return related published articles from SQLite for internal linking (no Qdrant needed)."""
    import re

    init_db()
    kw_tokens = {
        t for t in re.findall(r"[a-z0-9]{3,}", keyword.lower())
        if t not in {"the", "and", "for", "with", "how", "best", "guide"}
    }
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT title, post_url, keyword
            FROM published_ledger
            WHERE site_id = ? AND status = 'publish' AND post_url != ''
            ORDER BY id DESC
            LIMIT 30
            """,
            (site_id,),
        ).fetchall()

    scored: list[tuple[int, dict]] = []
    for r in rows:
        url = str(r["post_url"] or "").strip()
        title = str(r["title"] or "").strip()
        if not url or not title:
            continue
        row_tokens = set(re.findall(r"[a-z0-9]{3,}", f"{title} {r['keyword']}".lower()))
        overlap = len(kw_tokens & row_tokens)
        scored.append(
            (overlap, {"title": title, "url": url, "anchor_hint": r["keyword"] or title, "score": float(overlap)})
        )

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:limit]]


def get_published_articles(site_id: str, limit: int = 10) -> list[dict]:
    """Return recent published articles for a site from published_ledger."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, title, post_url, keyword, status, word_count, quality_score, published_at
            FROM published_ledger
            WHERE site_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (site_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def save_arbitrage_campaign(
    site_id: str,
    vertical_key: str,
    topic: str,
    traffic_source: str,
    mode: str,
    ad_spend_usd: float,
    projected_roas_pct: float,
    tagged_url: str,
) -> None:
    """Record a 2026 AdSense / RSOC Arbitrage campaign in SQLite."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO arbitrage_campaigns (
                site_id, vertical_key, topic, traffic_source, mode,
                ad_spend_usd, projected_roas_pct, tagged_url, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id,
                vertical_key,
                topic,
                traffic_source,
                mode,
                ad_spend_usd,
                projected_roas_pct,
                tagged_url,
                _utc_now_iso(),
            ),
        )
        conn.commit()


def list_arbitrage_campaigns(limit: int = 20) -> list[dict]:
    """List recent AdSense / RSOC Arbitrage campaigns."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, vertical_key, topic, traffic_source, mode,
                   ad_spend_usd, projected_roas_pct, tagged_url, created_at
            FROM arbitrage_campaigns
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def record_bot_telemetry(
    site_id: str,
    zone_id: str,
    geo: str,
    device: str,
    is_bot: bool,
    reason: str = "clean",
    dwell_ms: int = 0,
) -> None:
    """Persist per-zone visitor human/bot verification telemetry."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO bot_telemetry (
                site_id, zone_id, geo, device, is_bot, reason, dwell_ms, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id or "site-02",
                (zone_id or "unknown").strip(),
                (geo or "XX").upper()[:4],
                (device or "unknown").lower()[:24],
                1 if is_bot else 0,
                reason[:120],
                max(0, int(dwell_ms)),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def get_zone_bot_summary(limit: int = 50) -> list[dict]:
    """Aggregate total visits, bot hits, and bot rate % per zone_id."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT zone_id,
                   COUNT(*) AS total_visits,
                   SUM(is_bot) AS bot_hits,
                   ROUND(AVG(dwell_ms), 0) AS avg_dwell_ms,
                   MAX(created_at) AS last_seen
            FROM bot_telemetry
            GROUP BY zone_id
            ORDER BY bot_hits DESC, total_visits DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    result: list[dict] = []
    for r in rows:
        total = int(r["total_visits"] or 0)
        bots = int(r["bot_hits"] or 0)
        bot_rate = round((bots / total) * 100.0, 1) if total > 0 else 0.0
        result.append(
            {
                "zone_id": r["zone_id"],
                "total_visits": total,
                "bot_hits": bots,
                "human_hits": max(0, total - bots),
                "bot_rate_pct": bot_rate,
                "avg_dwell_ms": int(r["avg_dwell_ms"] or 0),
                "last_seen": r["last_seen"],
            }
        )
    return result


def record_s2s_postback(
    site_id: str,
    network: str,
    click_id: str,
    zone_id: str,
    qualified: bool,
    dwell_ms: int,
    scroll_pct: int,
    postback_url: str,
    http_status: int,
) -> None:
    """Record an S2S conversion postback attempt for traffic-network AI training."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO s2s_postbacks (
                site_id, network, click_id, zone_id, qualified,
                dwell_ms, scroll_pct, postback_url, http_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id or "site-02",
                network.lower(),
                click_id,
                zone_id or "direct",
                1 if qualified else 0,
                max(0, int(dwell_ms)),
                max(0, min(100, int(scroll_pct))),
                postback_url,
                int(http_status),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def list_s2s_postbacks(limit: int = 30) -> list[dict]:
    """List recent S2S Postback events."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, network, click_id, zone_id, qualified,
                   dwell_ms, scroll_pct, postback_url, http_status, created_at
            FROM s2s_postbacks
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{2,}", text.lower()))


def find_local_similar_articles(
    site_id: str, query_text: str, threshold: float = 0.72, limit: int = 4
) -> tuple[bool, float, list[dict]]:
    """Local SQLite fallback for duplicate detection and internal link suggestions when Qdrant is offline."""
    init_db()
    q_norm = query_text.strip().lower()
    q_tokens = _tokenize(q_norm)
    if not q_norm:
        return False, 0.0, []

    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT keyword, title, post_url
            FROM published_ledger
            WHERE site_id = ?
            ORDER BY id DESC LIMIT 200
            """,
            (site_id,),
        ).fetchall()

    scored: list[tuple[float, dict]] = []
    for row in rows:
        kw = str(row["keyword"] or "")
        title = str(row["title"] or "")
        kw_score = SequenceMatcher(None, q_norm, kw.lower()).ratio()
        title_score = SequenceMatcher(None, q_norm, title.lower()).ratio()
        cand_tokens = _tokenize(f"{kw} {title}")
        union = q_tokens | cand_tokens
        jaccard = (len(q_tokens & cand_tokens) / len(union)) if union else 0.0
        sim = max(kw_score, title_score, jaccard)
        if sim > 0.1:
            scored.append(
                (
                    sim,
                    {
                        "title": title or kw,
                        "url": str(row["post_url"] or ""),
                        "anchor_hint": kw or title,
                        "score": round(sim, 3),
                    },
                )
            )

    scored.sort(key=lambda x: x[0], reverse=True)
    top_score = scored[0][0] if scored else 0.0
    is_dup = top_score >= threshold
    links = [item for _, item in scored[:limit] if item.get("url")]
    return is_dup, top_score, links


def get_today_pin_count(site_id: str) -> int:
    """Return how many Pinterest Pins were published today (UTC) for a site."""
    init_db()
    today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM pinterest_pins WHERE site_id = ? AND created_at LIKE ?",
            (site_id, f"{today_prefix}%"),
        ).fetchone()
    return int(row["cnt"]) if row else 0


def record_pin(
    site_id: str,
    pin_id: str | None,
    board_id: str,
    title: str,
    destination_url: str,
    status: str = "published",
) -> None:
    """Record a published Pinterest Pin in SQLite."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO pinterest_pins (site_id, pin_id, board_id, title, destination_url, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (site_id, pin_id, board_id, title, destination_url, status, _utc_now_iso()),
        )
        conn.commit()


def list_site_pins(site_id: str, limit: int = 20) -> list[dict]:
    """List recent Pinterest Pins for a given site."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, pin_id, board_id, title, destination_url, status, created_at
            FROM pinterest_pins
            WHERE site_id = ?
            ORDER BY id DESC LIMIT ?
            """,
            (site_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def add_digital_products(site_id: str, products: list[dict]) -> int:
    """Insert digital products into the site's catalog (ignoring duplicate product_url)."""
    init_db()
    now = _utc_now_iso()
    added = 0
    with _connect() as conn:
        for prod in products:
            title = str(prod.get("title") or "").strip()
            url = str(prod.get("product_url") or "").strip()
            if not (title and url):
                continue
            benefits = prod.get("benefits") or ""
            if isinstance(benefits, list):
                benefits = "|".join(str(b).strip() for b in benefits if str(b).strip())
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO digital_products
                (site_id, title, product_url, price, benefits, image_query, cta_badge, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?)
                """,
                (
                    site_id,
                    title,
                    url,
                    str(prod.get("price") or "").strip(),
                    str(benefits),
                    str(prod.get("image_query") or title).strip(),
                    str(prod.get("cta_badge") or "GET TEMPLATE").strip()[:16],
                    now,
                ),
            )
            added += cur.rowcount
        conn.commit()
    return added


def list_digital_products(site_id: str | None = None, limit: int = 50) -> list[dict]:
    """List digital products for a specific account or all accounts."""
    init_db()
    with _connect() as conn:
        if site_id:
            rows = conn.execute(
                """
                SELECT id, site_id, title, product_url, price, benefits, image_query,
                       cta_badge, status, last_pinned_at, created_at
                FROM digital_products
                WHERE site_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (site_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, site_id, title, product_url, price, benefits, image_query,
                       cta_badge, status, last_pinned_at, created_at
                FROM digital_products
                ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def pop_next_digital_product(site_id: str) -> dict | None:
    """Pick the least-recently-pinned active digital product so all products rotate fairly."""
    init_db()
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT id, site_id, title, product_url, price, benefits, image_query, cta_badge
            FROM digital_products
            WHERE site_id = ? AND status = 'active'
            ORDER BY COALESCE(last_pinned_at, '') ASC, id ASC
            LIMIT 1
            """,
            (site_id,),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE digital_products SET last_pinned_at = ? WHERE id = ?",
            (_utc_now_iso(), row["id"]),
        )
        conn.commit()
        return dict(row)


def has_today_niche_scan() -> bool:
    """Return True if today's (UTC) rising micro-niche scan has already been stored."""
    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM daily_niche_radar WHERE scan_date = ?",
            (today,),
        ).fetchone()
    return bool(row and row["cnt"] > 0)


def save_daily_niches(niches: list[dict]) -> int:
    """Store today's ranked rising micro-niches in SQLite for instant Dashboard display."""
    import json

    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = _utc_now_iso()
    saved = 0
    with _connect() as conn:
        conn.execute("DELETE FROM daily_niche_radar WHERE scan_date = ?", (today,))
        for idx, item in enumerate(niches, start=1):
            name = str(item.get("micro_niche", "")).strip()
            if not name:
                continue
            conn.execute(
                """
                INSERT OR REPLACE INTO daily_niche_radar (
                    scan_date, rank_num, micro_niche, category_key, total_score,
                    estimated_rpm_tier, why_profitable, digital_product_idea,
                    pinterest_boards_json, starter_keywords_json, affiliate_products_json,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    today,
                    int(item.get("rank") or idx),
                    name,
                    str(item.get("category_key") or ""),
                    float(item.get("total_score") or 0.0),
                    str(item.get("estimated_rpm_tier") or ""),
                    str(item.get("why_profitable") or ""),
                    str(item.get("digital_product_idea") or ""),
                    json.dumps(item.get("pinterest_boards") or [], ensure_ascii=False),
                    json.dumps(item.get("starter_keywords") or [], ensure_ascii=False),
                    json.dumps(item.get("affiliate_products") or [], ensure_ascii=False),
                    now,
                ),
            )
            saved += 1
        conn.commit()
    return saved


def get_latest_daily_niches(limit: int = 10) -> dict:
    """Return the most recent daily rising micro-niches batch for the Dashboard UI."""
    import json

    init_db()
    with _connect() as conn:
        date_row = conn.execute(
            "SELECT scan_date FROM daily_niche_radar ORDER BY scan_date DESC LIMIT 1"
        ).fetchone()
        if not date_row:
            return {"scan_date": None, "niches": []}
        scan_date = date_row["scan_date"]
        rows = conn.execute(
            """
            SELECT rank_num, micro_niche, category_key, total_score, estimated_rpm_tier,
                   why_profitable, digital_product_idea, pinterest_boards_json,
                   starter_keywords_json, affiliate_products_json, created_at
            FROM daily_niche_radar
            WHERE scan_date = ?
            ORDER BY rank_num ASC
            LIMIT ?
            """,
            (scan_date, limit),
        ).fetchall()

    niches = []
    for r in rows:
        niches.append(
            {
                "rank": r["rank_num"],
                "micro_niche": r["micro_niche"],
                "category_key": r["category_key"],
                "total_score": r["total_score"],
                "estimated_rpm_tier": r["estimated_rpm_tier"],
                "why_profitable": r["why_profitable"],
                "digital_product_idea": r["digital_product_idea"],
                "pinterest_boards": json.loads(r["pinterest_boards_json"] or "[]"),
                "starter_keywords": json.loads(r["starter_keywords_json"] or "[]"),
                "affiliate_products": json.loads(r["affiliate_products_json"] or "[]"),
                "created_at": r["created_at"],
            }
        )
    return {"scan_date": scan_date, "niches": niches}


def get_related_published_links(site_id: str, keyword: str, limit: int = 4) -> list[dict]:
    """Return related published articles from SQLite for internal linking (no Qdrant needed)."""
    import re

    init_db()
    kw_tokens = {
        t for t in re.findall(r"[a-z0-9]{3,}", keyword.lower())
        if t not in {"the", "and", "for", "with", "how", "best", "guide"}
    }
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT title, post_url, keyword
            FROM published_ledger
            WHERE site_id = ? AND status = 'publish' AND post_url != ''
            ORDER BY id DESC
            LIMIT 30
            """,
            (site_id,),
        ).fetchall()

    scored: list[tuple[int, dict]] = []
    for r in rows:
        url = str(r["post_url"] or "").strip()
        title = str(r["title"] or "").strip()
        if not url or not title:
            continue
        row_tokens = set(re.findall(r"[a-z0-9]{3,}", f"{title} {r['keyword']}".lower()))
        overlap = len(kw_tokens & row_tokens)
        scored.append(
            (overlap, {"title": title, "url": url, "anchor_hint": r["keyword"] or title, "score": float(overlap)})
        )

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:limit]]


def get_published_articles(site_id: str, limit: int = 10) -> list[dict]:
    """Return recent published articles for a site from published_ledger."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, title, post_url, keyword, status, word_count, quality_score, published_at
            FROM published_ledger
            WHERE site_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (site_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def save_arbitrage_campaign(
    site_id: str,
    vertical_key: str,
    topic: str,
    traffic_source: str,
    mode: str,
    ad_spend_usd: float,
    projected_roas_pct: float,
    tagged_url: str,
) -> None:
    """Record a 2026 AdSense / RSOC Arbitrage campaign in SQLite."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO arbitrage_campaigns (
                site_id, vertical_key, topic, traffic_source, mode,
                ad_spend_usd, projected_roas_pct, tagged_url, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id,
                vertical_key,
                topic,
                traffic_source,
                mode,
                ad_spend_usd,
                projected_roas_pct,
                tagged_url,
                _utc_now_iso(),
            ),
        )
        conn.commit()


def list_arbitrage_campaigns(limit: int = 20) -> list[dict]:
    """List recent AdSense / RSOC Arbitrage campaigns."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, vertical_key, topic, traffic_source, mode,
                   ad_spend_usd, projected_roas_pct, tagged_url, created_at
            FROM arbitrage_campaigns
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def record_bot_telemetry(
    site_id: str,
    zone_id: str,
    geo: str,
    device: str,
    is_bot: bool,
    reason: str = "clean",
    dwell_ms: int = 0,
) -> None:
    """Persist per-zone visitor human/bot verification telemetry."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO bot_telemetry (
                site_id, zone_id, geo, device, is_bot, reason, dwell_ms, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id or "site-02",
                (zone_id or "unknown").strip(),
                (geo or "XX").upper()[:4],
                (device or "unknown").lower()[:24],
                1 if is_bot else 0,
                reason[:120],
                max(0, int(dwell_ms)),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def get_zone_bot_summary(limit: int = 50) -> list[dict]:
    """Aggregate total visits, bot hits, and bot rate % per zone_id."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT zone_id,
                   COUNT(*) AS total_visits,
                   SUM(is_bot) AS bot_hits,
                   ROUND(AVG(dwell_ms), 0) AS avg_dwell_ms,
                   MAX(created_at) AS last_seen
            FROM bot_telemetry
            GROUP BY zone_id
            ORDER BY bot_hits DESC, total_visits DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    result: list[dict] = []
    for r in rows:
        total = int(r["total_visits"] or 0)
        bots = int(r["bot_hits"] or 0)
        bot_rate = round((bots / total) * 100.0, 1) if total > 0 else 0.0
        result.append(
            {
                "zone_id": r["zone_id"],
                "total_visits": total,
                "bot_hits": bots,
                "human_hits": max(0, total - bots),
                "bot_rate_pct": bot_rate,
                "avg_dwell_ms": int(r["avg_dwell_ms"] or 0),
                "last_seen": r["last_seen"],
            }
        )
    return result


def record_s2s_postback(
    site_id: str,
    network: str,
    click_id: str,
    zone_id: str,
    qualified: bool,
    dwell_ms: int,
    scroll_pct: int,
    postback_url: str,
    http_status: int,
) -> None:
    """Record an S2S conversion postback attempt for traffic-network AI training."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO s2s_postbacks (
                site_id, network, click_id, zone_id, qualified,
                dwell_ms, scroll_pct, postback_url, http_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id or "site-02",
                network.lower(),
                click_id,
                zone_id or "direct",
                1 if qualified else 0,
                max(0, int(dwell_ms)),
                max(0, min(100, int(scroll_pct))),
                postback_url,
                int(http_status),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def list_s2s_postbacks(limit: int = 30) -> list[dict]:
    """List recent S2S Postback events."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, network, click_id, zone_id, qualified,
                   dwell_ms, scroll_pct, postback_url, http_status, created_at
            FROM s2s_postbacks
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def is_image_used(source_url: str = "", image_hash: str = "") -> bool:
    """Check if an image URL or content SHA256 hash has already been used."""
    init_db()
    with _connect() as conn:
        if source_url:
            row = conn.execute(
                "SELECT 1 FROM used_images WHERE source_url = ? LIMIT 1", (source_url,)
            ).fetchone()
            if row:
                return True
        if image_hash:
            row = conn.execute(
                "SELECT 1 FROM used_images WHERE image_hash = ? LIMIT 1", (image_hash,)
            ).fetchone()
            if row:
                return True
    return False


def mark_image_used(source_url: str, image_hash: str, query: str = "") -> None:
    """Record an image URL and SHA256 hash so it is never reused across articles or pins."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO used_images (source_url, image_hash, query, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (source_url, image_hash, query, _utc_now_iso()),
        )
        conn.commit()


def record_rss_pin(
    site_id: str,
    board_slug: str,
    title: str,
    description: str,
    image_url: str,
    destination_url: str,
    image_bytes_len: int = 0,
    guid: str = "",
) -> dict:
    """Store a Pin item in the site's Pinterest RSS feed table."""
    init_db()
    created_at = _utc_now_iso()
    item_guid = guid or f"{site_id}:{board_slug}:{destination_url}:{created_at}"
    with _connect() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO pinterest_rss_items
            (site_id, board_slug, title, description, image_url, image_bytes_len, destination_url, guid, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id,
                board_slug or "default",
                title,
                description,
                image_url,
                image_bytes_len,
                destination_url,
                item_guid,
                created_at,
            ),
        )
        conn.commit()
    return {"site_id": site_id, "board_slug": board_slug or "default", "guid": item_guid, "image_url": image_url}


def list_rss_pins(site_id: str, board_slug: str | None = None, limit: int = 50) -> list[dict]:
    """List recent Pinterest RSS feed items for a site (optionally filtered by board_slug)."""
    init_db()
    with _connect() as conn:
        if board_slug:
            rows = conn.execute(
                """
                SELECT id, site_id, board_slug, title, description, image_url,
                       image_bytes_len, destination_url, guid, created_at
                FROM pinterest_rss_items
                WHERE site_id = ? AND board_slug = ?
                ORDER BY id DESC LIMIT ?
                """,
                (site_id, board_slug, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, site_id, board_slug, title, description, image_url,
                       image_bytes_len, destination_url, guid, created_at
                FROM pinterest_rss_items
                WHERE site_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (site_id, limit),
            ).fetchall()
    return [dict(r) for r in rows]


def add_digital_products(site_id: str, products: list[dict]) -> int:
    """Insert digital products into the site's catalog (ignoring duplicate product_url)."""
    init_db()
    now = _utc_now_iso()
    added = 0
    with _connect() as conn:
        for prod in products:
            title = str(prod.get("title") or "").strip()
            url = str(prod.get("product_url") or "").strip()
            if not (title and url):
                continue
            benefits = prod.get("benefits") or ""
            if isinstance(benefits, list):
                benefits = "|".join(str(b).strip() for b in benefits if str(b).strip())
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO digital_products
                (site_id, title, product_url, price, benefits, image_query, cta_badge, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?)
                """,
                (
                    site_id,
                    title,
                    url,
                    str(prod.get("price") or "").strip(),
                    str(benefits),
                    str(prod.get("image_query") or title).strip(),
                    str(prod.get("cta_badge") or "GET TEMPLATE").strip()[:16],
                    now,
                ),
            )
            added += cur.rowcount
        conn.commit()
    return added


def list_digital_products(site_id: str | None = None, limit: int = 50) -> list[dict]:
    """List digital products for a specific account or all accounts."""
    init_db()
    with _connect() as conn:
        if site_id:
            rows = conn.execute(
                """
                SELECT id, site_id, title, product_url, price, benefits, image_query,
                       cta_badge, status, last_pinned_at, created_at
                FROM digital_products
                WHERE site_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (site_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, site_id, title, product_url, price, benefits, image_query,
                       cta_badge, status, last_pinned_at, created_at
                FROM digital_products
                ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def pop_next_digital_product(site_id: str) -> dict | None:
    """Pick the least-recently-pinned active digital product so all products rotate fairly."""
    init_db()
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT id, site_id, title, product_url, price, benefits, image_query, cta_badge
            FROM digital_products
            WHERE site_id = ? AND status = 'active'
            ORDER BY COALESCE(last_pinned_at, '') ASC, id ASC
            LIMIT 1
            """,
            (site_id,),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE digital_products SET last_pinned_at = ? WHERE id = ?",
            (_utc_now_iso(), row["id"]),
        )
        conn.commit()
        return dict(row)


def has_today_niche_scan() -> bool:
    """Return True if today's (UTC) rising micro-niche scan has already been stored."""
    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM daily_niche_radar WHERE scan_date = ?",
            (today,),
        ).fetchone()
    return bool(row and row["cnt"] > 0)


def save_daily_niches(niches: list[dict]) -> int:
    """Store today's ranked rising micro-niches in SQLite for instant Dashboard display."""
    import json

    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = _utc_now_iso()
    saved = 0
    with _connect() as conn:
        conn.execute("DELETE FROM daily_niche_radar WHERE scan_date = ?", (today,))
        for idx, item in enumerate(niches, start=1):
            name = str(item.get("micro_niche", "")).strip()
            if not name:
                continue
            conn.execute(
                """
                INSERT OR REPLACE INTO daily_niche_radar (
                    scan_date, rank_num, micro_niche, category_key, total_score,
                    estimated_rpm_tier, why_profitable, digital_product_idea,
                    pinterest_boards_json, starter_keywords_json, affiliate_products_json,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    today,
                    int(item.get("rank") or idx),
                    name,
                    str(item.get("category_key") or ""),
                    float(item.get("total_score") or 0.0),
                    str(item.get("estimated_rpm_tier") or ""),
                    str(item.get("why_profitable") or ""),
                    str(item.get("digital_product_idea") or ""),
                    json.dumps(item.get("pinterest_boards") or [], ensure_ascii=False),
                    json.dumps(item.get("starter_keywords") or [], ensure_ascii=False),
                    json.dumps(item.get("affiliate_products") or [], ensure_ascii=False),
                    now,
                ),
            )
            saved += 1
        conn.commit()
    return saved


def get_latest_daily_niches(limit: int = 10) -> dict:
    """Return the most recent daily rising micro-niches batch for the Dashboard UI."""
    import json

    init_db()
    with _connect() as conn:
        date_row = conn.execute(
            "SELECT scan_date FROM daily_niche_radar ORDER BY scan_date DESC LIMIT 1"
        ).fetchone()
        if not date_row:
            return {"scan_date": None, "niches": []}
        scan_date = date_row["scan_date"]
        rows = conn.execute(
            """
            SELECT rank_num, micro_niche, category_key, total_score, estimated_rpm_tier,
                   why_profitable, digital_product_idea, pinterest_boards_json,
                   starter_keywords_json, affiliate_products_json, created_at
            FROM daily_niche_radar
            WHERE scan_date = ?
            ORDER BY rank_num ASC
            LIMIT ?
            """,
            (scan_date, limit),
        ).fetchall()

    niches = []
    for r in rows:
        niches.append(
            {
                "rank": r["rank_num"],
                "micro_niche": r["micro_niche"],
                "category_key": r["category_key"],
                "total_score": r["total_score"],
                "estimated_rpm_tier": r["estimated_rpm_tier"],
                "why_profitable": r["why_profitable"],
                "digital_product_idea": r["digital_product_idea"],
                "pinterest_boards": json.loads(r["pinterest_boards_json"] or "[]"),
                "starter_keywords": json.loads(r["starter_keywords_json"] or "[]"),
                "affiliate_products": json.loads(r["affiliate_products_json"] or "[]"),
                "created_at": r["created_at"],
            }
        )
    return {"scan_date": scan_date, "niches": niches}


def get_related_published_links(site_id: str, keyword: str, limit: int = 4) -> list[dict]:
    """Return related published articles from SQLite for internal linking (no Qdrant needed)."""
    import re

    init_db()
    kw_tokens = {
        t for t in re.findall(r"[a-z0-9]{3,}", keyword.lower())
        if t not in {"the", "and", "for", "with", "how", "best", "guide"}
    }
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT title, post_url, keyword
            FROM published_ledger
            WHERE site_id = ? AND status = 'publish' AND post_url != ''
            ORDER BY id DESC
            LIMIT 30
            """,
            (site_id,),
        ).fetchall()

    scored: list[tuple[int, dict]] = []
    for r in rows:
        url = str(r["post_url"] or "").strip()
        title = str(r["title"] or "").strip()
        if not url or not title:
            continue
        row_tokens = set(re.findall(r"[a-z0-9]{3,}", f"{title} {r['keyword']}".lower()))
        overlap = len(kw_tokens & row_tokens)
        scored.append(
            (overlap, {"title": title, "url": url, "anchor_hint": r["keyword"] or title, "score": float(overlap)})
        )

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:limit]]


def get_published_articles(site_id: str, limit: int = 10) -> list[dict]:
    """Return recent published articles for a site from published_ledger."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, title, post_url, keyword, status, word_count, quality_score, published_at
            FROM published_ledger
            WHERE site_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (site_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def save_arbitrage_campaign(
    site_id: str,
    vertical_key: str,
    topic: str,
    traffic_source: str,
    mode: str,
    ad_spend_usd: float,
    projected_roas_pct: float,
    tagged_url: str,
) -> None:
    """Record a 2026 AdSense / RSOC Arbitrage campaign in SQLite."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO arbitrage_campaigns (
                site_id, vertical_key, topic, traffic_source, mode,
                ad_spend_usd, projected_roas_pct, tagged_url, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id,
                vertical_key,
                topic,
                traffic_source,
                mode,
                ad_spend_usd,
                projected_roas_pct,
                tagged_url,
                _utc_now_iso(),
            ),
        )
        conn.commit()


def list_arbitrage_campaigns(limit: int = 20) -> list[dict]:
    """List recent AdSense / RSOC Arbitrage campaigns."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, vertical_key, topic, traffic_source, mode,
                   ad_spend_usd, projected_roas_pct, tagged_url, created_at
            FROM arbitrage_campaigns
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def record_bot_telemetry(
    site_id: str,
    zone_id: str,
    geo: str,
    device: str,
    is_bot: bool,
    reason: str = "clean",
    dwell_ms: int = 0,
) -> None:
    """Persist per-zone visitor human/bot verification telemetry."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO bot_telemetry (
                site_id, zone_id, geo, device, is_bot, reason, dwell_ms, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id or "site-02",
                (zone_id or "unknown").strip(),
                (geo or "XX").upper()[:4],
                (device or "unknown").lower()[:24],
                1 if is_bot else 0,
                reason[:120],
                max(0, int(dwell_ms)),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def get_zone_bot_summary(limit: int = 50) -> list[dict]:
    """Aggregate total visits, bot hits, and bot rate % per zone_id."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT zone_id,
                   COUNT(*) AS total_visits,
                   SUM(is_bot) AS bot_hits,
                   ROUND(AVG(dwell_ms), 0) AS avg_dwell_ms,
                   MAX(created_at) AS last_seen
            FROM bot_telemetry
            GROUP BY zone_id
            ORDER BY bot_hits DESC, total_visits DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    result: list[dict] = []
    for r in rows:
        total = int(r["total_visits"] or 0)
        bots = int(r["bot_hits"] or 0)
        bot_rate = round((bots / total) * 100.0, 1) if total > 0 else 0.0
        result.append(
            {
                "zone_id": r["zone_id"],
                "total_visits": total,
                "bot_hits": bots,
                "human_hits": max(0, total - bots),
                "bot_rate_pct": bot_rate,
                "avg_dwell_ms": int(r["avg_dwell_ms"] or 0),
                "last_seen": r["last_seen"],
            }
        )
    return result


def record_s2s_postback(
    site_id: str,
    network: str,
    click_id: str,
    zone_id: str,
    qualified: bool,
    dwell_ms: int,
    scroll_pct: int,
    postback_url: str,
    http_status: int,
) -> None:
    """Record an S2S conversion postback attempt for traffic-network AI training."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO s2s_postbacks (
                site_id, network, click_id, zone_id, qualified,
                dwell_ms, scroll_pct, postback_url, http_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id or "site-02",
                network.lower(),
                click_id,
                zone_id or "direct",
                1 if qualified else 0,
                max(0, int(dwell_ms)),
                max(0, min(100, int(scroll_pct))),
                postback_url,
                int(http_status),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def list_s2s_postbacks(limit: int = 30) -> list[dict]:
    """List recent S2S Postback events."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, network, click_id, zone_id, qualified,
                   dwell_ms, scroll_pct, postback_url, http_status, created_at
            FROM s2s_postbacks
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def add_digital_products(site_id: str, products: list[dict]) -> int:
    """Insert digital products into the site's catalog (ignoring duplicate product_url)."""
    init_db()
    now = _utc_now_iso()
    added = 0
    with _connect() as conn:
        for prod in products:
            title = str(prod.get("title") or "").strip()
            url = str(prod.get("product_url") or "").strip()
            if not (title and url):
                continue
            benefits = prod.get("benefits") or ""
            if isinstance(benefits, list):
                benefits = "|".join(str(b).strip() for b in benefits if str(b).strip())
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO digital_products
                (site_id, title, product_url, price, benefits, image_query, cta_badge, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?)
                """,
                (
                    site_id,
                    title,
                    url,
                    str(prod.get("price") or "").strip(),
                    str(benefits),
                    str(prod.get("image_query") or title).strip(),
                    str(prod.get("cta_badge") or "GET TEMPLATE").strip()[:16],
                    now,
                ),
            )
            added += cur.rowcount
        conn.commit()
    return added


def list_digital_products(site_id: str | None = None, limit: int = 50) -> list[dict]:
    """List digital products for a specific account or all accounts."""
    init_db()
    with _connect() as conn:
        if site_id:
            rows = conn.execute(
                """
                SELECT id, site_id, title, product_url, price, benefits, image_query,
                       cta_badge, status, last_pinned_at, created_at
                FROM digital_products
                WHERE site_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (site_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, site_id, title, product_url, price, benefits, image_query,
                       cta_badge, status, last_pinned_at, created_at
                FROM digital_products
                ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def pop_next_digital_product(site_id: str) -> dict | None:
    """Pick the least-recently-pinned active digital product so all products rotate fairly."""
    init_db()
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT id, site_id, title, product_url, price, benefits, image_query, cta_badge
            FROM digital_products
            WHERE site_id = ? AND status = 'active'
            ORDER BY COALESCE(last_pinned_at, '') ASC, id ASC
            LIMIT 1
            """,
            (site_id,),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE digital_products SET last_pinned_at = ? WHERE id = ?",
            (_utc_now_iso(), row["id"]),
        )
        conn.commit()
        return dict(row)


def has_today_niche_scan() -> bool:
    """Return True if today's (UTC) rising micro-niche scan has already been stored."""
    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM daily_niche_radar WHERE scan_date = ?",
            (today,),
        ).fetchone()
    return bool(row and row["cnt"] > 0)


def save_daily_niches(niches: list[dict]) -> int:
    """Store today's ranked rising micro-niches in SQLite for instant Dashboard display."""
    import json

    init_db()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = _utc_now_iso()
    saved = 0
    with _connect() as conn:
        conn.execute("DELETE FROM daily_niche_radar WHERE scan_date = ?", (today,))
        for idx, item in enumerate(niches, start=1):
            name = str(item.get("micro_niche", "")).strip()
            if not name:
                continue
            conn.execute(
                """
                INSERT OR REPLACE INTO daily_niche_radar (
                    scan_date, rank_num, micro_niche, category_key, total_score,
                    estimated_rpm_tier, why_profitable, digital_product_idea,
                    pinterest_boards_json, starter_keywords_json, affiliate_products_json,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    today,
                    int(item.get("rank") or idx),
                    name,
                    str(item.get("category_key") or ""),
                    float(item.get("total_score") or 0.0),
                    str(item.get("estimated_rpm_tier") or ""),
                    str(item.get("why_profitable") or ""),
                    str(item.get("digital_product_idea") or ""),
                    json.dumps(item.get("pinterest_boards") or [], ensure_ascii=False),
                    json.dumps(item.get("starter_keywords") or [], ensure_ascii=False),
                    json.dumps(item.get("affiliate_products") or [], ensure_ascii=False),
                    now,
                ),
            )
            saved += 1
        conn.commit()
    return saved


def get_latest_daily_niches(limit: int = 10) -> dict:
    """Return the most recent daily rising micro-niches batch for the Dashboard UI."""
    import json

    init_db()
    with _connect() as conn:
        date_row = conn.execute(
            "SELECT scan_date FROM daily_niche_radar ORDER BY scan_date DESC LIMIT 1"
        ).fetchone()
        if not date_row:
            return {"scan_date": None, "niches": []}
        scan_date = date_row["scan_date"]
        rows = conn.execute(
            """
            SELECT rank_num, micro_niche, category_key, total_score, estimated_rpm_tier,
                   why_profitable, digital_product_idea, pinterest_boards_json,
                   starter_keywords_json, affiliate_products_json, created_at
            FROM daily_niche_radar
            WHERE scan_date = ?
            ORDER BY rank_num ASC
            LIMIT ?
            """,
            (scan_date, limit),
        ).fetchall()

    niches = []
    for r in rows:
        niches.append(
            {
                "rank": r["rank_num"],
                "micro_niche": r["micro_niche"],
                "category_key": r["category_key"],
                "total_score": r["total_score"],
                "estimated_rpm_tier": r["estimated_rpm_tier"],
                "why_profitable": r["why_profitable"],
                "digital_product_idea": r["digital_product_idea"],
                "pinterest_boards": json.loads(r["pinterest_boards_json"] or "[]"),
                "starter_keywords": json.loads(r["starter_keywords_json"] or "[]"),
                "affiliate_products": json.loads(r["affiliate_products_json"] or "[]"),
                "created_at": r["created_at"],
            }
        )
    return {"scan_date": scan_date, "niches": niches}


def get_related_published_links(site_id: str, keyword: str, limit: int = 4) -> list[dict]:
    """Return related published articles from SQLite for internal linking (no Qdrant needed)."""
    import re

    init_db()
    kw_tokens = {
        t for t in re.findall(r"[a-z0-9]{3,}", keyword.lower())
        if t not in {"the", "and", "for", "with", "how", "best", "guide"}
    }
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT title, post_url, keyword
            FROM published_ledger
            WHERE site_id = ? AND status = 'publish' AND post_url != ''
            ORDER BY id DESC
            LIMIT 30
            """,
            (site_id,),
        ).fetchall()

    scored: list[tuple[int, dict]] = []
    for r in rows:
        url = str(r["post_url"] or "").strip()
        title = str(r["title"] or "").strip()
        if not url or not title:
            continue
        row_tokens = set(re.findall(r"[a-z0-9]{3,}", f"{title} {r['keyword']}".lower()))
        overlap = len(kw_tokens & row_tokens)
        scored.append(
            (overlap, {"title": title, "url": url, "anchor_hint": r["keyword"] or title, "score": float(overlap)})
        )

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:limit]]


def get_published_articles(site_id: str, limit: int = 10) -> list[dict]:
    """Return recent published articles for a site from published_ledger."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, title, post_url, keyword, status, word_count, quality_score, published_at
            FROM published_ledger
            WHERE site_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (site_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def save_arbitrage_campaign(
    site_id: str,
    vertical_key: str,
    topic: str,
    traffic_source: str,
    mode: str,
    ad_spend_usd: float,
    projected_roas_pct: float,
    tagged_url: str,
) -> None:
    """Record a 2026 AdSense / RSOC Arbitrage campaign in SQLite."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO arbitrage_campaigns (
                site_id, vertical_key, topic, traffic_source, mode,
                ad_spend_usd, projected_roas_pct, tagged_url, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id,
                vertical_key,
                topic,
                traffic_source,
                mode,
                ad_spend_usd,
                projected_roas_pct,
                tagged_url,
                _utc_now_iso(),
            ),
        )
        conn.commit()


def list_arbitrage_campaigns(limit: int = 20) -> list[dict]:
    """List recent AdSense / RSOC Arbitrage campaigns."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, vertical_key, topic, traffic_source, mode,
                   ad_spend_usd, projected_roas_pct, tagged_url, created_at
            FROM arbitrage_campaigns
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def record_bot_telemetry(
    site_id: str,
    zone_id: str,
    geo: str,
    device: str,
    is_bot: bool,
    reason: str = "clean",
    dwell_ms: int = 0,
) -> None:
    """Persist per-zone visitor human/bot verification telemetry."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO bot_telemetry (
                site_id, zone_id, geo, device, is_bot, reason, dwell_ms, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id or "site-02",
                (zone_id or "unknown").strip(),
                (geo or "XX").upper()[:4],
                (device or "unknown").lower()[:24],
                1 if is_bot else 0,
                reason[:120],
                max(0, int(dwell_ms)),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def get_zone_bot_summary(limit: int = 50) -> list[dict]:
    """Aggregate total visits, bot hits, and bot rate % per zone_id."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT zone_id,
                   COUNT(*) AS total_visits,
                   SUM(is_bot) AS bot_hits,
                   ROUND(AVG(dwell_ms), 0) AS avg_dwell_ms,
                   MAX(created_at) AS last_seen
            FROM bot_telemetry
            GROUP BY zone_id
            ORDER BY bot_hits DESC, total_visits DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    result: list[dict] = []
    for r in rows:
        total = int(r["total_visits"] or 0)
        bots = int(r["bot_hits"] or 0)
        bot_rate = round((bots / total) * 100.0, 1) if total > 0 else 0.0
        result.append(
            {
                "zone_id": r["zone_id"],
                "total_visits": total,
                "bot_hits": bots,
                "human_hits": max(0, total - bots),
                "bot_rate_pct": bot_rate,
                "avg_dwell_ms": int(r["avg_dwell_ms"] or 0),
                "last_seen": r["last_seen"],
            }
        )
    return result


def record_s2s_postback(
    site_id: str,
    network: str,
    click_id: str,
    zone_id: str,
    qualified: bool,
    dwell_ms: int,
    scroll_pct: int,
    postback_url: str,
    http_status: int,
) -> None:
    """Record an S2S conversion postback attempt for traffic-network AI training."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO s2s_postbacks (
                site_id, network, click_id, zone_id, qualified,
                dwell_ms, scroll_pct, postback_url, http_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id or "site-02",
                network.lower(),
                click_id,
                zone_id or "direct",
                1 if qualified else 0,
                max(0, int(dwell_ms)),
                max(0, min(100, int(scroll_pct))),
                postback_url,
                int(http_status),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def list_s2s_postbacks(limit: int = 30) -> list[dict]:
    """List recent S2S Postback events."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, site_id, network, click_id, zone_id, qualified,
                   dwell_ms, scroll_pct, postback_url, http_status, created_at
            FROM s2s_postbacks
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]
