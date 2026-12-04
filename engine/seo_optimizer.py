"""2026 Google SEO Dominance Engine: PAA & Semantic Entity Mining, Contextual Internal Linking, Auto-Audit & E-E-A-T."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from html import escape
import re
from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup
import httpx

from models import ArticleDraft, InternalLinkSuggestion

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"


async def fetch_paa_questions(keyword: str, limit: int = 6) -> list[str]:
    """Mine real-time Google Autocomplete question queries (People Also Ask proxies) for a keyword."""
    prefixes = [f"how {keyword}", f"what {keyword}", f"why {keyword}", f"best {keyword}"]

    async def _one(client: httpx.AsyncClient, q: str) -> list[str]:
        url = f"https://suggestqueries.google.com/complete/search?client=firefox&q={quote_plus(q)}"
        try:
            r = await client.get(url)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
                    return [str(x).strip() for x in data[1] if str(x).strip()]
        except Exception:
            pass
        return []

    async with httpx.AsyncClient(
        timeout=8.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    ) as client:
        batches = await asyncio.gather(*(_one(client, p) for p in prefixes))

    seen: set[str] = set()
    questions: list[str] = []
    for batch in batches:
        for item in batch:
            low = item.lower()
            if low in seen or low == keyword.lower():
                continue
            seen.add(low)
            questions.append(item)
            if len(questions) >= limit:
                return questions
    return questions


async def fetch_semantic_entities(keyword: str, limit: int = 12) -> list[str]:
    """Mine NLP/Semantic subtopics via Google modifier expansions + Wikipedia OpenSearch."""
    core_tokens = [t for t in keyword.split() if t.lower() not in {"for", "the", "and", "with", "how", "to", "best"}]
    core = " ".join(core_tokens[:2]) if len(core_tokens) > 2 else keyword
    modifiers = [
        f"{core} benefits",
        f"{core} mistakes",
        f"{core} checklist",
        f"{core} ",
    ]

    async def _suggest(client: httpx.AsyncClient, q: str) -> list[str]:
        url = f"https://suggestqueries.google.com/complete/search?client=firefox&q={quote_plus(q)}"
        try:
            r = await client.get(url)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
                    return [str(x).strip() for x in data[1] if str(x).strip()]
        except Exception:
            pass
        return []

    async def _wiki_terms(client: httpx.AsyncClient, q: str) -> list[str]:
        url = f"https://en.wikipedia.org/w/api.php?action=opensearch&search={quote_plus(q)}&limit=6&format=json"
        try:
            r = await client.get(url)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
                    return [str(x).strip() for x in data[1] if str(x).strip()]
        except Exception:
            pass
        return []

    async with httpx.AsyncClient(
        timeout=8.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    ) as client:
        s_batches, wiki_list = await asyncio.gather(
            asyncio.gather(*(_suggest(client, m) for m in modifiers)),
            _wiki_terms(client, core),
        )

    entities: list[str] = []
    seen: set[str] = set()
    for item in [x for b in s_batches for x in b] + wiki_list:
        low = item.lower()
        if low in seen or low == keyword.lower():
            continue
        seen.add(low)
        entities.append(item)
        if len(entities) >= limit:
            break
    return entities


def _keyword_tokens(keyword: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{3,}", keyword.lower()) if t not in {"the", "and", "for", "with"}}


def inject_contextual_internal_links(
    html: str, related_links: list[InternalLinkSuggestion], max_links: int = 2
) -> str:
    """Weave up to `max_links` contextual internal links naturally into body <p> paragraphs."""
    if not related_links or max_links <= 0:
        return html

    soup = BeautifulSoup(html, "html.parser")
    placed = 0
    used_urls: set[str] = set()

    for p in soup.find_all("p"):
        if placed >= max_links:
            break
        if p.find_parent(["a", "h1", "h2", "h3", "h4", "table"]):
            continue
        for node in list(p.contents):
            if getattr(node, "name", None) is not None:
                continue
            text = str(node)
            for lnk in related_links:
                if not lnk.url or lnk.url in used_urls:
                    continue
                anchor = (lnk.anchor_hint or lnk.title or "").strip()
                if len(anchor) < 4:
                    continue
                m = re.search(rf"\b({re.escape(anchor)})\b", text, re.IGNORECASE)
                if m:
                    used_urls.add(lnk.url)
                    a_tag = soup.new_tag("a", href=lnk.url)
                    a_tag.string = m.group(1)
                    node.replace_with(text[: m.start()], a_tag, text[m.end() :])
                    placed += 1
                    break
            if placed >= max_links:
                break

    return str(soup)


def audit_article_seo(
    draft: ArticleDraft,
    site_domain: str = "",
    semantic_entities: list[str] | None = None,
) -> dict[str, Any]:
    """Run a strict Google On-Page SEO, Semantic Entity & E-E-A-T audit (0..100)."""
    soup = BeautifulSoup(draft.html_content or "", "html.parser")
    plain = soup.get_text(" ", strip=True)
    plain_low = plain.lower()
    words = plain.split()
    first_100 = " ".join(words[:100]).lower()
    kw_tokens = _keyword_tokens(draft.focus_keyword)

    def _has_kw(text: str) -> bool:
        low = text.lower()
        if draft.focus_keyword.lower() in low:
            return True
        if not kw_tokens:
            return False
        hits = sum(1 for t in kw_tokens if t in low)
        return hits >= max(1, len(kw_tokens) - 1)

    h2_texts = [h.get_text(" ", strip=True) for h in soup.find_all("h2")]
    links = [a.get("href", "") for a in soup.find_all("a", href=True)]
    internal_links = [
        u for u in links if (site_domain and site_domain.lower() in u.lower()) or u.startswith("/")
    ]
    external_links = [
        u for u in links if u.startswith("http") and (not site_domain or site_domain.lower() not in u.lower())
    ]

    entity_hits = 0
    if semantic_entities:
        for ent in semantic_entities:
            ent_tokens = _keyword_tokens(ent)
            if ent.lower() in plain_low or (ent_tokens and all(t in plain_low for t in list(ent_tokens)[:2])):
                entity_hits += 1
        entity_coverage_ok = entity_hits >= max(1, min(3, len(semantic_entities) // 3))
    else:
        entity_coverage_ok = True

    checks = {
        "keyword_in_title": _has_kw(draft.title),
        "keyword_in_meta_description": _has_kw(draft.meta_description),
        "keyword_in_first_100_words": _has_kw(first_100),
        "keyword_in_h2": any(_has_kw(h) for h in h2_texts),
        "h2_count_ok": len(h2_texts) >= 4,
        "has_comparison_table": len(soup.find_all("table")) >= 1,
        "has_faq_schema": len(draft.faq_schema or []) >= 3,
        "has_internal_links": len(internal_links) >= 1,
        "has_external_citations": len(external_links) >= 1,
        "word_count_1200_plus": draft.word_count >= 1200,
        "semantic_entities_covered": entity_coverage_ok,
    }

    weights = {
        "keyword_in_title": 12,
        "keyword_in_meta_description": 8,
        "keyword_in_first_100_words": 10,
        "keyword_in_h2": 10,
        "h2_count_ok": 8,
        "has_comparison_table": 8,
        "has_faq_schema": 8,
        "has_internal_links": 10,
        "has_external_citations": 8,
        "word_count_1200_plus": 10,
        "semantic_entities_covered": 8,
    }
    score = sum(w for k, w in weights.items() if checks[k])
    recommendations = [f"Improve: {k.replace('_', ' ')}" for k, ok in checks.items() if not ok]

    return {
        "seo_score": score,
        "grade": "A+" if score >= 90 else ("A" if score >= 80 else ("B" if score >= 70 else "Needs Work")),
        "checks": checks,
        "internal_link_count": len(internal_links),
        "external_link_count": len(external_links),
        "semantic_entity_hits": entity_hits,
        "recommendations": recommendations,
    }


def inject_eeat_and_related_box(
    html: str,
    site_name: str,
    related_links: list[InternalLinkSuggestion] | None = None,
) -> str:
    """Append an E-E-A-T editorial freshness box and Related Guides internal link mesh."""
    blocks: list[str] = []

    if related_links and "beast-related-guides" not in html:
        items_html = "".join(
            f'<li style="margin:6px 0;"><a href="{escape(lnk.url)}" style="color:#1d4ed8;font-weight:600;text-decoration:none;">'
            f'{escape(lnk.title)}</a></li>'
            for lnk in related_links[:4]
            if lnk.url and lnk.title
        )
        if items_html:
            blocks.append(
                '<div class="beast-related-guides" style="background:#f8fafc;border:1px solid #cbd5e1;'
                'border-radius:10px;padding:16px 20px;margin:22px 0;">'
                '<strong style="display:block;margin-bottom:8px;font-size:16px;">Related Guides Worth Reading</strong>'
                f'<ul style="margin:0;padding-left:18px;">{items_html}</ul></div>'
            )

    if "beast-eeat-box" not in html:
        updated_str = datetime.now(timezone.utc).strftime("%B %d, %Y")
        blocks.append(
            '<div class="beast-eeat-box" style="border-top:1px solid #e2e8f0;margin-top:24px;padding-top:14px;'
            'font-size:13px;color:#475569;">'
            f'<strong>Editorial Review:</strong> Published by <em>{escape(site_name)}</em> · '
            f'Last verified &amp; updated: {escape(updated_str)}. Information is researched from primary references '
            'for educational purposes.'
            '</div>'
        )

    if not blocks:
        return html
    return html + "\n" + "\n".join(blocks)
