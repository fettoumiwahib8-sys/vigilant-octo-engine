"""2026 Premium Editorial Magazine Theme for GitHub Pages static blogs (fast, responsive, AdSense/E-E-A-T ready)."""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from pathlib import Path
import re

ARTICLE_CSS = """
:root {
  --bg: #f8fafc; --surface: #ffffff; --ink: #0f172a; --muted: #475569;
  --border: #e2e8f0; --accent: #0f766e; --accent-soft: #ccfbf1;
  --accent-dark: #115e59; --amber: #d97706; --radius: 14px;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0; background: var(--bg); color: var(--ink);
  font-family: 'Plus Jakarta Sans', system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
  line-height: 1.78; font-size: 17px; -webkit-font-smoothing: antialiased;
}
.progress-bar {
  position: fixed; top: 0; left: 0; height: 3px; width: 0%;
  background: linear-gradient(90deg, #0f766e, #10b981); z-index: 100;
}
.topbar {
  position: sticky; top: 0; z-index: 50;
  background: rgba(255, 255, 255, 0.92); backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--border);
}
.topbar-inner {
  max-width: 1140px; margin: 0 auto; padding: 14px 20px;
  display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
}
.brand {
  display: inline-flex; align-items: center; gap: 10px;
  font-weight: 800; font-size: 18px; color: var(--ink); text-decoration: none; letter-spacing: -0.02em;
}
.brand-dot {
  width: 10px; height: 10px; border-radius: 999px;
  background: linear-gradient(135deg, #0f766e, #10b981);
}
.nav-links { display: flex; gap: 18px; align-items: center; font-size: 14px; font-weight: 600; }
.nav-links a { color: var(--muted); text-decoration: none; }
.nav-links a:hover { color: var(--accent); }
.hero-wrap {
  background: radial-gradient(circle at top right, #134e4a 0%, #0f172a 60%);
  color: #f8fafc; padding: 54px 20px; border-bottom: 1px solid #1e293b;
}
.hero-inner { max-width: 1140px; margin: 0 auto; }
.pill {
  display: inline-block; padding: 5px 12px; border-radius: 999px;
  font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em;
  background: var(--accent-soft); color: var(--accent-dark);
}
.hero-wrap .pill { background: rgba(16, 185, 129, 0.18); color: #6ee7b7; }
.hero-inner h1 {
  margin: 14px 0 10px; font-size: clamp(28px, 4.5vw, 44px);
  line-height: 1.15; letter-spacing: -0.025em;
}
.hero-inner p { margin: 0; max-width: 680px; color: #cbd5e1; font-size: 17px; }
.container { max-width: 1140px; margin: 0 auto; padding: 32px 20px 60px; }
.card-grid {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 22px;
}
.post-card {
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  overflow: hidden; text-decoration: none; color: inherit;
  display: flex; flex-direction: column; transition: transform 0.18s ease, box-shadow 0.18s ease;
}
.post-card:hover { transform: translateY(-4px); box-shadow: 0 14px 30px rgba(15, 23, 42, 0.08); border-color: #cbd5e1; }
.post-thumb { width: 100%; aspect-ratio: 16/9; object-fit: cover; background: #e2e8f0; display: block; }
.post-body { padding: 18px 20px 20px; display: flex; flex-direction: column; gap: 10px; flex: 1; }
.post-meta { font-size: 12px; font-weight: 700; color: var(--accent); text-transform: uppercase; letter-spacing: 0.04em; }
.post-title { font-size: 19px; font-weight: 700; line-height: 1.35; margin: 0; color: var(--ink); }
.post-cta { margin-top: auto; font-size: 14px; font-weight: 700; color: var(--accent); }
.article-layout {
  max-width: 1140px; margin: 0 auto; padding: 28px 20px 60px;
  display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 36px; align-items: start;
}
.article-main {
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: clamp(20px, 4vw, 42px); box-shadow: 0 4px 20px rgba(15, 23, 42, 0.03);
}
.article-main h1 {
  margin: 12px 0 14px; font-size: clamp(26px, 4vw, 38px);
  line-height: 1.2; letter-spacing: -0.025em;
}
.byline {
  display: flex; flex-wrap: wrap; gap: 12px; align-items: center;
  font-size: 14px; color: var(--muted); padding-bottom: 18px; border-bottom: 1px solid var(--border);
  margin-bottom: 22px;
}
.article-main h2 { margin-top: 32px; font-size: 24px; line-height: 1.3; letter-spacing: -0.015em; color: var(--ink); }
.article-main h3 { margin-top: 22px; font-size: 19px; color: #1e293b; }
.article-main p { margin: 0 0 16px; color: #1e293b; }
.article-main a { color: var(--accent-dark); text-decoration: underline; text-underline-offset: 3px; }
.article-main img { max-width: 100%; height: auto; border-radius: 12px; }
.article-main table {
  width: 100%; border-collapse: collapse; margin: 22px 0; font-size: 15px;
  border-radius: 10px; overflow: hidden; border: 1px solid var(--border);
}
.article-main th, .article-main td { padding: 12px 14px; text-align: left; border-bottom: 1px solid var(--border); }
.article-main th { background: #f1f5f9; font-weight: 700; color: var(--ink); }
.article-main tr:nth-child(even) td { background: #f8fafc; }
.sidebar { position: sticky; top: 82px; display: flex; flex-direction: column; gap: 18px; }
.side-box {
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 18px;
}
.side-box h4 { margin: 0 0 10px; font-size: 14px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); }
.side-box p { margin: 0; font-size: 14px; color: var(--muted); line-height: 1.55; }
.footer {
  border-top: 1px solid var(--border); background: var(--surface);
  padding: 26px 20px; text-align: center; font-size: 13px; color: var(--muted);
}
@media (max-width: 920px) {
  .article-layout { grid-template-columns: 1fr; }
  .sidebar { position: static; }
}
"""


def render_article_page(
    site_name: str,
    title: str,
    meta_title: str,
    meta_description: str,
    category: str,
    page_url: str,
    og_img_url: str,
    featured_html: str,
    body_html: str,
) -> str:
    """Render a polished, responsive 2026 editorial article page."""
    plain_words = len(re.sub(r"<[^>]+>", " ", body_html).split())
    read_mins = max(3, round(plain_words / 220))
    updated_str = datetime.now(timezone.utc).strftime("%b %d, %Y")
    og_tag = f'  <meta property="og:image" content="{escape(og_img_url)}" />\n' if og_img_url else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="max-image-preview:large" />
  <title>{escape(meta_title or title)}</title>
  <meta name="description" content="{escape(meta_description)}" />
  <meta property="og:type" content="article" />
  <meta property="og:title" content="{escape(title)}" />
  <meta property="og:description" content="{escape(meta_description)}" />
  <meta property="og:url" content="{escape(page_url)}" />
{og_tag}  <link rel="canonical" href="{escape(page_url)}" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>{ARTICLE_CSS}</style>
</head>
<body>
  <div class="progress-bar" id="readProgress"></div>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="index.html"><span class="brand-dot"></span>{escape(site_name)}</a>
      <nav class="nav-links">
        <a href="index.html">All Guides</a>
        <a href="about.html">About</a>
        <a href="contact.html">Contact</a>
        <a href="sitemap.xml">Sitemap</a>
      </nav>
    </div>
  </header>

  <div class="article-layout">
    <main class="article-main">
      <span class="pill">{escape(category)}</span>
      <h1>{escape(title)}</h1>
      <div class="byline">
        <span>By <strong>{escape(site_name)} Editorial</strong></span>
        <span>·</span>
        <span>Updated {escape(updated_str)}</span>
        <span>·</span>
        <span>{read_mins} min read</span>
      </div>
      {featured_html}
      {body_html}
    </main>

    <aside class="sidebar">
      <div class="side-box">
        <h4>Editorial Standards</h4>
        <p>Every guide on <strong>{escape(site_name)}</strong> is researched from verified technical references and structured for practical implementation.</p>
      </div>
      <div class="side-box">
        <h4>Explore More</h4>
        <p><a href="index.html" style="color:var(--accent-dark);font-weight:700;text-decoration:none;">← Browse all guides in {escape(site_name)}</a></p>
      </div>
    </aside>
  </div>

  <footer class="footer">
    © {datetime.now(timezone.utc).year} {escape(site_name)} · <a href="about.html" style="color:inherit;">About</a> · <a href="privacy.html" style="color:inherit;">Privacy Policy</a> · <a href="contact.html" style="color:inherit;">Contact</a> · <a href="sitemap.xml" style="color:inherit;">Sitemap</a>
  </footer>
  <script>
    window.addEventListener('scroll', () => {{
      const h = document.documentElement;
      const pct = (h.scrollTop / (h.scrollHeight - h.clientHeight || 1)) * 100;
      document.getElementById('readProgress').style.width = pct + '%';
    }});
  </script>
</body>
</html>"""


def render_index_page(
    site_name: str,
    target_audience: str,
    article_files: list[Path],
    verify_meta: str = "",
) -> str:
    """Render a magazine-grade responsive homepage grid with article thumbnails."""
    cards: list[str] = []
    for p in article_files:
        slug = p.stem
        nice_title = slug.replace("-", " ").title()
        img_path = p.parent / "images" / f"{slug}.webp"
        thumb_html = (
            f'<img class="post-thumb" src="images/{escape(slug)}.webp" alt="{escape(nice_title)}" loading="lazy" />'
            if img_path.is_file()
            else '<div class="post-thumb" style="display:flex;align-items:center;justify-content:center;color:#64748b;font-weight:700;">Guide</div>'
        )
        cards.append(
            f'<a class="post-card" href="{escape(p.name)}">'
            f"{thumb_html}"
            '<div class="post-body">'
            '<span class="post-meta">Featured Guide</span>'
            f'<h2 class="post-title">{escape(nice_title)}</h2>'
            '<span class="post-cta">Read full guide →</span>'
            "</div></a>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  {verify_meta}
  <title>{escape(site_name)} — Practical Guides &amp; Reviews</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>{ARTICLE_CSS}</style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="index.html"><span class="brand-dot"></span>{escape(site_name)}</a>
      <nav class="nav-links">
        <a href="index.html">Home</a>
        <a href="about.html">About</a>
        <a href="privacy.html">Privacy</a>
        <a href="contact.html">Contact</a>
        <a href="sitemap.xml">Sitemap</a>
      </nav>
    </div>
  </header>

  <section class="hero-wrap">
    <div class="hero-inner">
      <span class="pill">2026 Editorial Hub · {len(article_files)} Published Guides</span>
      <h1>{escape(site_name)}</h1>
      <p>Actionable, research-backed guides crafted for {escape(target_audience)}.</p>
    </div>
  </section>

  <main class="container">
    <div class="card-grid">
      {"".join(cards)}
    </div>
  </main>

  <footer class="footer">
    © {datetime.now(timezone.utc).year} {escape(site_name)} · <a href="about.html" style="color:inherit;">About</a> · <a href="privacy.html" style="color:inherit;">Privacy Policy</a> · <a href="contact.html" style="color:inherit;">Contact</a> · <a href="sitemap.xml" style="color:inherit;">Sitemap</a>
  </footer>
</body>
</html>"""


TRUST_PAGE_NAMES = ("index.html", "about.html", "privacy.html", "contact.html")


def render_trust_pages(site_dir: Path, site_name: str, target_audience: str, base_url: str) -> None:
    """Generate AdSense & E-E-A-T compliant About, Privacy Policy, and Contact pages."""
    year = datetime.now(timezone.utc).year
    pages = {
        "about.html": (
            f"About {site_name}",
            f"<h2>Our Mission</h2><p><strong>{escape(site_name)}</strong> publishes practical, research-backed guides for {escape(target_audience)}. Every article is structured from verified references, real-world constraints, and transparent trade-offs.</p>"
            "<h2>Editorial &amp; Review Standards</h2><p>We update guides regularly to reflect current product specs, safety guidelines, and pricing. Articles may include affiliate links at zero extra cost to readers.</p>",
        ),
        "privacy.html": (
            f"Privacy Policy — {site_name}",
            f"<h2>Information We Collect</h2><p>{escape(site_name)} operates as an informational static publication. We do not sell personal data or require account registration to read guides.</p>"
            "<h2>Cookies &amp; Analytics</h2><p>Third-party advertising or analytics partners (such as Google AdSense or Pinterest tags) may use cookies in accordance with their respective privacy policies. You can disable cookies in your browser settings at any time.</p>"
            "<h2>Affiliate Disclosure</h2><p>Some outbound links on this site may be affiliate links, meaning we may earn a small commission if you purchase through them.</p>",
        ),
        "contact.html": (
            f"Contact {site_name}",
            f"<h2>Get in Touch</h2><p>Have a correction, question, or partnership inquiry for <strong>{escape(site_name)}</strong>? Reach our editorial team via our <a href='{escape(base_url)}/index.html'>main publication hub</a>.</p>"
            "<p>We review reader feedback and technical corrections within 48 business hours.</p>",
        ),
    }
    for fname, (heading, body) in pages.items():
        html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{escape(heading)}</title><style>{ARTICLE_CSS}</style></head>
<body>
  <header class="topbar"><div class="topbar-inner">
    <a class="brand" href="index.html"><span class="brand-dot"></span>{escape(site_name)}</a>
    <nav class="nav-links"><a href="index.html">Home</a><a href="about.html">About</a><a href="privacy.html">Privacy</a><a href="contact.html">Contact</a></nav>
  </div></header>
  <main class="container" style="max-width:860px;">
    <div class="article-main"><h1>{escape(heading)}</h1>{body}</div>
  </main>
  <footer class="footer">© {year} {escape(site_name)} · <a href="index.html" style="color:inherit;">Home</a> · <a href="sitemap.xml" style="color:inherit;">Sitemap</a></footer>
</body></html>"""
        (site_dir / fname).write_text(html, encoding="utf-8")


def restyle_existing_site(site_id: str = "site-02") -> list[str]:
    """Re-render an existing docs/sites/<site_id> blog with the 2026 editorial theme."""
    from bs4 import BeautifulSoup
    from sites import get_site

    site = get_site(site_id)
    site_dir = Path(__file__).resolve().parent.parent / "docs" / "sites" / site_id
    article_files = sorted(
        (p for p in site_dir.glob("*.html") if p.name not in TRUST_PAGE_NAMES),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    updated: list[str] = []
    for p in article_files:
        soup = BeautifulSoup(p.read_text(encoding="utf-8"), "html.parser")
        h1 = soup.find("h1")
        title = h1.get_text(strip=True) if h1 else p.stem.replace("-", " ").title()
        meta_desc_el = soup.find("meta", attrs={"name": "description"})
        meta_desc = meta_desc_el.get("content", "") if meta_desc_el else ""
        fig = soup.find("figure")
        featured_html = str(fig) if fig else ""

        main_el = soup.find("main") or soup.body
        body_parts: list[str] = []
        past_h1 = False
        for el in (main_el.children if main_el else []):
            name = getattr(el, "name", None)
            if name == "h1":
                past_h1 = True
                continue
            if not past_h1:
                continue
            if name == "div" and "byline" in (el.get("class") or []):
                continue
            if name == "figure" and fig and el == fig:
                continue
            body_parts.append(str(el))

        body_html = "\n".join(body_parts).strip()
        if body_html:
            base_url = f"https://{site.domain}".rstrip("/")
            img_exists = (site_dir / "images" / f"{p.stem}.webp").is_file()
            p.write_text(
                render_article_page(
                    site_name=site.niche_name,
                    title=title,
                    meta_title=title[:60],
                    meta_description=meta_desc,
                    category="Solar Guides",
                    page_url=f"{base_url}/{p.name}",
                    og_img_url=f"{base_url}/images/{p.stem}.webp" if img_exists else "",
                    featured_html=featured_html,
                    body_html=body_html,
                ),
                encoding="utf-8",
            )
            updated.append(p.name)

    verify_tags = {
        "site-02": '<meta name="p:domain_verify" content="8582136f16a76f5e73573d6889490aeb"/>',
        "site-03": '<meta name="p:domain_verify" content="303ce0378bf42762021d661b827ebdfa"/>',
    }
    verify_meta = verify_tags.get(site_id, "")
    (site_dir / "index.html").write_text(
        render_index_page(
            site_name=site.niche_name,
            target_audience=site.target_audience,
            article_files=article_files,
            verify_meta=verify_meta,
        ),
        encoding="utf-8",
    )
    render_trust_pages(site_dir, site.niche_name, site.target_audience, f"https://{site.domain}".rstrip("/"))
    return updated
