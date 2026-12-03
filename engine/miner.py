"""Deep Web Extraction, Competitor SERP Mining, Long-Tail Keyword Mining & Sitemap Crawling."""

import asyncio
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
import httpx

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


async def scrape_page_structure(url: str, max_chars: int = 6000) -> dict:
    """Fetch a web page and extract clean title, H2/H3 outline, tables count, and body text."""
    try:
        async with httpx.AsyncClient(
            timeout=15.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
    except Exception as exc:
        return {"url": url, "ok": False, "error": str(exc)}

    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
        tag.decompose()

    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    headings = [
        {"tag": h.name, "text": h.get_text(" ", strip=True)}
        for h in soup.find_all(["h2", "h3"])
        if h.get_text(strip=True)
    ]
    tables_count = len(soup.find_all("table"))
    main_node = soup.find("article") or soup.find("main") or soup.body or soup
    text = " ".join(main_node.get_text(" ", strip=True).split())

    return {
        "url": url,
        "ok": True,
        "title": title,
        "word_count": len(text.split()),
        "tables_count": tables_count,
        "headings": headings[:25],
        "excerpt": text[:max_chars],
    }


async def mine_longtail_keywords(seed: str, include_modifiers: bool = True) -> list[str]:
    """Mine real user search queries from Google Autocomplete using question/intent modifiers."""
    queries = [seed]
    if include_modifiers:
        for mod in ("how to", "best", "vs", "why", "what is", "for", "alternatives"):
            queries.append(f"{seed} {mod}")
            queries.append(f"{mod} {seed}")

    discovered: list[str] = []
    seen: set[str] = set()

    async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": USER_AGENT}) as client:
        tasks = [
            client.get(
                "https://suggestqueries.google.com/complete/search",
                params={"client": "firefox", "q": q, "hl": "en"},
            )
            for q in queries
        ]
        responses = await asyncio.gather(*tasks, return_exceptions=True)

    for resp in responses:
        if isinstance(resp, Exception) or resp.status_code != 200:
            continue
        try:
            suggestions = resp.json()[1]
            for s in suggestions:
                clean = str(s).strip()
                if clean and clean.lower() not in seen:
                    seen.add(clean.lower())
                    discovered.append(clean)
        except Exception:
            continue

    return discovered


async def crawl_sitemap_urls(sitemap_url: str, limit: int = 100) -> list[str]:
    """Parse an XML sitemap (including sitemap indexes) and return discovered page URLs."""
    urls: list[str] = []
    async with httpx.AsyncClient(
        timeout=15.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}
    ) as client:
        resp = await client.get(sitemap_url)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)

        locs = [el.text.strip() for el in root.iter() if el.tag.endswith("loc") and el.text]
        if any(loc.endswith(".xml") for loc in locs[:5]):
            for sub_url in locs[:5]:
                try:
                    sub_resp = await client.get(sub_url)
                    if sub_resp.status_code == 200:
                        sub_root = ET.fromstring(sub_resp.text)
                        for el in sub_root.iter():
                            if el.tag.endswith("loc") and el.text:
                                urls.append(el.text.strip())
                                if len(urls) >= limit:
                                    return urls
                except Exception:
                    continue
        else:
            urls.extend(locs[:limit])

    return urls[:limit]


async def build_topic_cluster(seed: str, spoke_count: int = 5) -> dict:
    """Build a 1 Pillar + N Spokes Topic Cluster from Google Autocomplete with smart fallbacks."""
    clean_seed = seed.strip()
    pillar = f"Complete {clean_seed} Guide 2026"
    spokes: list[str] = []
    seen = {clean_seed.lower(), pillar.lower()}

    try:
        mined = await mine_longtail_keywords(clean_seed, include_modifiers=True)
        for kw in mined:
            c = kw.strip()
            if c and c.lower() not in seen:
                seen.add(c.lower())
                spokes.append(c)
            if len(spokes) >= spoke_count:
                break
    except Exception:
        pass

    fallback_templates = (
        f"best {clean_seed} tools",
        f"how to use {clean_seed}",
        f"{clean_seed} vs alternatives",
        f"{clean_seed} setup checklist",
        f"{clean_seed} common mistakes to avoid",
    )
    for tpl in fallback_templates:
        if len(spokes) >= spoke_count:
            break
        if tpl.lower() not in seen:
            seen.add(tpl.lower())
            spokes.append(tpl)

    return {
        "seed": clean_seed,
        "pillar": pillar,
        "spokes": spokes[:spoke_count],
        "all_keywords": [pillar, *spokes[:spoke_count]],
    }
