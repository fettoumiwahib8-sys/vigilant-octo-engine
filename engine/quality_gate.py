"""Automated 2026 GEO, SEO, Google AdSense & E-E-A-T Quality Gate."""

from datetime import datetime, timezone
import json
import re
from bs4 import BeautifulSoup

from config import settings
from models import ArticleDraft, QualityReport

AI_CLICHES = (
    "in today's fast-paced world",
    "in today's digital age",
    "in the ever-evolving landscape",
    "delve into",
    "a testament to",
    "unlock the power of",
    "harness the power of",
    "game-changer",
    "revolutionize",
    "seamless integration",
    "elevate your",
    "it's worth noting that",
    "in conclusion,",
    "tapestry of",
    "let's dive in",
    "look no further",
    "it is important to note",
    "in summary,",
    "navigating the",
    "stands out as",
    "whether you're a beginner or",
)

ADSENSE_RISK_PHRASES = (
    "guaranteed profits",
    "get rich quick",
    "100% guaranteed return",
    "risk-free investment",
    "miracle cure",
    "guaranteed cure",
    "crack software",
    "pirated download",
    "free serial key",
    "bypass paywall",
)


def evaluate_draft(draft: ArticleDraft) -> QualityReport:
    """Validate structural, GEO, E-E-A-T, and Google AdSense policy compliance."""
    issues: list[str] = []
    warnings: list[str] = []
    score = 100

    # 1. Word count check (AdSense Valuable Inventory requires substantial original depth)
    if draft.word_count < settings.min_word_count:
        issues.append(
            f"Word count too low ({draft.word_count} < {settings.min_word_count})."
        )
        score -= 30

    # 2. Structural HTML & Ad Viewability checks
    soup = BeautifulSoup(draft.html_content, "html.parser")
    h2_count = len(soup.find_all("h2"))
    p_tags = soup.find_all("p")
    table_count = len(soup.find_all("table"))
    list_count = len(soup.find_all(["ul", "ol"]))
    ext_links = [
        a for a in soup.find_all("a", href=True)
        if a["href"].startswith("http")
    ]

    if h2_count < 3:
        issues.append(f"Insufficient H2 sections ({h2_count} < 3).")
        score -= 20
    if table_count == 0:
        issues.append("Missing structured HTML <table> (required for GEO & reader value).")
        score -= 10
    if list_count == 0:
        warnings.append("No <ul>/<ol> lists found.")
        score -= 5
    if not ext_links:
        warnings.append("No external source citations found (weakens E-E-A-T).")
        score -= 5

    # Check for walls of text (>95 words in a single paragraph hurts AdSense UX & GEO extraction)
    long_paragraphs = sum(1 for p in p_tags if len(p.get_text(" ", strip=True).split()) > 95)
    if long_paragraphs > 0:
        warnings.append(f"{long_paragraphs} paragraph(s) exceed 95 words; split for better readability.")
        score -= 5

    # Check for balanced E-E-A-T nuance (trade-offs / limitations)
    plain_lower = soup.get_text(" ", strip=True).lower()
    if not any(term in plain_lower for term in ("limitation", "trade-off", "drawback", "avoid", "downside", "cons")):
        warnings.append("Missing explicit limitations/trade-offs section (weakens E-E-A-T objectivity).")
        score -= 5

    # 3. Answer-first check
    if not draft.answer_first_summary or len(draft.answer_first_summary.split()) < 15:
        issues.append("Missing crisp answer-first summary for GEO / AI Overviews.")
        score -= 15

    # 4. AdSense Policy & YMYL Safety Scan
    plain_text = re.sub(r"<[^>]+>", " ", draft.html_content).lower()
    risk_hits = [phrase for phrase in ADSENSE_RISK_PHRASES if phrase in plain_text]
    if risk_hits:
        issues.append(f"AdSense policy risk phrases detected: {', '.join(risk_hits)}")
        score -= 40

    # 5. AI cliché scan (more than 2 clichés fails quality to force humanizer rewrite)
    found_cliches = [phrase for phrase in AI_CLICHES if phrase in plain_text]
    if len(found_cliches) > 2:
        issues.append(f"Too many AI cliché phrases ({len(found_cliches)}): {', '.join(found_cliches[:4])}")
        score -= 15
    elif found_cliches:
        warnings.append(f"AI cliché phrases detected: {', '.join(found_cliches)}")
        score -= 5 * len(found_cliches)

    # 6. Meta checks
    if not draft.meta_description or len(draft.meta_description) < 80:
        warnings.append("Meta description is missing or too short.")
        score -= 5

    passed = len(issues) == 0 and score >= 70
    return QualityReport(passed=passed, score=max(0, score), issues=issues, warnings=warnings)


def inject_affiliate_links(html: str, affiliate_rules: dict[str, str]) -> str:
    """Safely inject rel='sponsored nofollow' affiliate links for configured brand terms (first occurrence each)."""
    if not affiliate_rules:
        return html

    soup = BeautifulSoup(html, "html.parser")
    used_terms: set[str] = set()

    for tag in soup.find_all(["p", "li"]):
        if tag.find_parent(["a", "h1", "h2", "h3", "h4", "code", "script"]):
            continue
        for node in list(tag.contents):
            if getattr(node, "name", None) is not None:
                continue
            text = str(node)
            for brand, aff_url in affiliate_rules.items():
                key = brand.lower().strip()
                if not key or not aff_url or key in used_terms:
                    continue
                pattern = re.compile(rf"\b({re.escape(brand)})\b", re.IGNORECASE)
                m = pattern.search(text)
                if m:
                    used_terms.add(key)
                    before = text[: m.start()]
                    matched = m.group(1)
                    after = text[m.end() :]
                    a_tag = soup.new_tag(
                        "a",
                        href=aff_url,
                        rel="sponsored nofollow noopener",
                        target="_blank",
                    )
                    a_tag.string = matched
                    new_nodes = []
                    if before:
                        new_nodes.append(before)
                    new_nodes.append(a_tag)
                    if after:
                        new_nodes.append(after)
                    node.replace_with(*new_nodes)
                    break

    return str(soup)


def inject_faq_schema(
    draft: ArticleDraft, site_domain: str = "", category: str = "Guides"
) -> str:
    """Append Article, BreadcrumbList, and FAQPage JSON-LD structured data to the article HTML."""
    domain = site_domain or settings.domain
    base_url = f"https://{domain}" if not domain.startswith("http") else domain.rstrip("/")
    schemas: list[dict] = [
        {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": draft.title,
            "description": draft.meta_description,
            "datePublished": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "publisher": {
                "@type": "Organization",
                "name": domain,
            },
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Home", "item": base_url},
                {"@type": "ListItem", "position": 2, "name": category, "item": f"{base_url}/category/{category.lower().replace(' ', '-')}"},
                {"@type": "ListItem", "position": 3, "name": draft.title},
            ],
        },
    ]

    if draft.faq_schema:
        main_entity = [
            {
                "@type": "Question",
                "name": item.get("question", ""),
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": item.get("answer", ""),
                },
            }
            for item in draft.faq_schema
            if item.get("question") and item.get("answer")
        ]
        if main_entity:
            schemas.append(
                {
                    "@context": "https://schema.org",
                    "@type": "FAQPage",
                    "mainEntity": main_entity,
                }
            )

    scripts = "".join(
        '\n<script type="application/ld+json">\n'
        + json.dumps(s, ensure_ascii=False, indent=2)
        + "\n</script>"
        for s in schemas
    )
    return draft.html_content + scripts


def enhance_article_ux(html: str, answer_first_summary: str = "") -> str:
    """Inject a Key Takeaways box and an auto-generated Table of Contents from H2 headings."""
    soup = BeautifulSoup(html, "html.parser")
    if soup.find(class_="beast-toc") or soup.find(class_="beast-takeaways"):
        return html

    h2_tags = soup.find_all("h2")
    toc_items: list[tuple[str, str]] = []
    used_ids: set[str] = set()
    for idx, h2 in enumerate(h2_tags, start=1):
        text = h2.get_text(" ", strip=True)
        if not text:
            continue
        slug_id = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50] or f"section-{idx}"
        if slug_id in used_ids:
            slug_id = f"{slug_id}-{idx}"
        used_ids.add(slug_id)
        h2["id"] = slug_id
        toc_items.append((slug_id, text))

    prefix_blocks: list[str] = []
    clean_summary = (answer_first_summary or "").strip()
    if clean_summary:
        prefix_blocks.append(
            '<aside class="beast-takeaways" style="background:#f8fafc;border-left:4px solid #2563eb;padding:14px 18px;margin:16px 0;border-radius:8px;">'
            '<strong>Key Takeaways</strong>'
            f'<p style="margin:6px 0 0 0;">{clean_summary}</p>'
            "</aside>"
        )

    if len(toc_items) >= 2:
        links_html = "".join(
            f'<li><a href="#{anchor}">{label}</a></li>' for anchor, label in toc_items
        )
        prefix_blocks.append(
            '<nav class="beast-toc" aria-label="Table of Contents" style="background:#f1f5f9;padding:14px 18px;margin:16px 0;border-radius:8px;">'
            '<strong>Table of Contents</strong>'
            f'<ul style="margin:8px 0 0 18px;">{links_html}</ul>'
            "</nav>"
        )

    if not prefix_blocks:
        return str(soup)

    # Style tables cleanly so Blogger/WordPress themes render crisp 2026 comparison tables
    for tbl in soup.find_all("table"):
        tbl["style"] = "width:100%;border-collapse:collapse;margin:18px 0;font-size:0.95em;"
        for th in tbl.find_all("th"):
            th["style"] = "background:#0f172a;color:#f8fafc;padding:10px 12px;text-align:left;border:1px solid #cbd5e1;"
        for td in tbl.find_all("td"):
            td["style"] = "padding:10px 12px;border:1px solid #cbd5e1;"

    return "\n".join(prefix_blocks) + "\n" + str(soup)


def extract_h2_queries(html: str, max_images: int = 2) -> list[str]:
    """Select up to max_images descriptive H2 headings to use as in-article image queries."""
    soup = BeautifulSoup(html, "html.parser")
    skip_terms = ("faq", "frequently asked", "limitation", "trade-off", "conclusion", "summary")
    queries: list[str] = []
    for h2 in soup.find_all("h2"):
        text = h2.get_text(" ", strip=True)
        if not text or any(term in text.lower() for term in skip_terms):
            continue
        queries.append(text)
        if len(queries) >= max_images:
            break
    return queries


def inject_in_article_images(html: str, images: list[dict]) -> str:
    """Insert unique <figure> images cleanly after H2 headings inside the article body."""
    if not images:
        return html
    soup = BeautifulSoup(html, "html.parser")
    h2_tags = soup.find_all("h2")
    if not h2_tags:
        return html

    # Space images after the 2nd and 4th H2 (or available H2s)
    target_indices = [idx for idx in (1, 3, 0, 2) if idx < len(h2_tags)]
    for img_data, h2_idx in zip(images, target_indices):
        url = str(img_data.get("url") or "").strip()
        if not url:
            continue
        alt = str(img_data.get("alt") or "Article illustration").strip()
        caption = str(img_data.get("caption") or alt).strip()

        fig = soup.new_tag("figure", attrs={"class": "beast-inline-fig", "style": "margin:20px 0;"})
        img_tag = soup.new_tag(
            "img",
            src=url,
            alt=alt,
            loading="lazy",
            decoding="async",
            style="width:100%;height:auto;border-radius:8px;",
        )
        fig.append(img_tag)
        if caption:
            cap_tag = soup.new_tag("figcaption", style="font-size:0.9em;color:#64748b;margin-top:6px;")
            cap_tag.string = caption[:140]
            fig.append(cap_tag)

        anchor = h2_tags[h2_idx]
        next_el = anchor.find_next_sibling()
        if next_el:
            next_el.insert_after(fig)
        else:
            anchor.insert_after(fig)

    return str(soup)
