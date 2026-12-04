"""Multi-Agent Content Pipeline: Analyst -> Architect/Writer -> GEO & Fact Editor."""

import json
import re
from openai import AsyncOpenAI
from slugify import slugify

from config import settings
from models import ArticleDraft, InternalLinkSuggestion, ResearchBrief, TopicInput
from sites import SiteConfig


def _get_client() -> AsyncOpenAI:
    """Create an AsyncOpenAI client pointing to the configured OpenAI-compatible provider."""
    return AsyncOpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url)


def _strip_json_fences(raw: str) -> str:
    """Remove markdown code fences if the model wraps JSON output."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


async def _chat_completion_json(
    client: AsyncOpenAI,
    model: str,
    prompt: str,
    temperature: float = 0.3,
    prefer_fallback_first: bool = False,
) -> dict:
    """Cooperate smartly between Groq and Google AI Studio with mutual automatic fallback."""
    has_fb = bool(settings.llm_fallback_api_key)
    if prefer_fallback_first and has_fb:
        order = [
            (
                AsyncOpenAI(
                    api_key=settings.llm_fallback_api_key,
                    base_url=settings.llm_fallback_base_url,
                ),
                settings.llm_fallback_model,
            ),
            (client, model),
        ]
    else:
        order = [(client, model)]
        if has_fb:
            order.append(
                (
                    AsyncOpenAI(
                        api_key=settings.llm_fallback_api_key,
                        base_url=settings.llm_fallback_base_url,
                    ),
                    settings.llm_fallback_model,
                )
            )

    last_exc: Exception | None = None
    for active_client, active_model in order:
        try:
            resp = await active_client.chat.completions.create(
                model=active_model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=temperature,
            )
            return json.loads(_strip_json_fences(resp.choices[0].message.content or "{}"))
        except Exception as exc:
            last_exc = exc
    assert last_exc is not None
    raise last_exc


async def extract_research_insights(
    client: AsyncOpenAI, topic: TopicInput, brief: ResearchBrief, site: SiteConfig
) -> ResearchBrief:
    """Analyst Agent: distill verified facts, competitor gaps, and FAQs from live sources."""
    sources_text = "\n".join(
        f"- [{s.title}]({s.url}): {s.snippet}" for s in brief.sources
    ) or "No live external sources provided."

    prompt = f"""You are a Senior SEO & GEO Research Analyst in the niche: {site.niche_name}.
Target Keyword: "{topic.keyword}"
Content Type: {topic.content_type}
Target Audience: {site.target_audience}

Live Web Sources (including competitor headings & excerpts):
{sources_text}

Analyze what competitors already cover and identify genuine INFORMATION GAIN (new, non-redundant value that makes Google AI Overviews and readers prefer our article).
Extract and return STRICT JSON with keys:
- "key_facts": list of 6-10 concrete, verifiable facts, numbers, dates, or 2026 updates from the sources.
- "content_gaps": list of 4-6 specific angles, edge cases, hidden trade-offs, or practical steps competitors missed.
- "faq_questions": list of 4-5 real natural-language user questions suitable for H2/H3s and FAQ Schema.
"""
    # Analyst stage prefers Gemini's large context window when available, with Groq fallback
    data = await _chat_completion_json(
        client, settings.llm_model, prompt, temperature=0.3, prefer_fallback_first=True
    )
    brief.key_facts = data.get("key_facts", [])
    brief.content_gaps = data.get("content_gaps", [])
    brief.faq_questions = data.get("faq_questions", [])
    return brief


async def write_article(
    client: AsyncOpenAI,
    topic: TopicInput,
    brief: ResearchBrief,
    internal_links: list[InternalLinkSuggestion],
    site: SiteConfig,
) -> ArticleDraft:
    """Architect & Writer Agent: produces GEO/Discover/Ad-optimized long-form HTML."""
    links_text = "\n".join(
        f'- Title: "{lnk.title}" | URL: {lnk.url} | Anchor hint: {lnk.anchor_hint}'
        for lnk in internal_links
    ) or "No internal links available yet."

    facts_text = "\n".join(f"- {f}" for f in brief.key_facts)
    gaps_text = "\n".join(f"- {g}" for g in brief.content_gaps)
    faqs_text = "\n".join(f"- {q}" for q in brief.faq_questions)
    sources_text = "\n".join(f"- {s.title}: {s.url}" for s in brief.sources)

    prompt = f"""You are a Senior Subject-Matter Editor for a top-tier US/UK publication in "{site.niche_name}".
Write a high-retention, deeply helpful, human-sounding article targeting "{topic.keyword}" that strictly satisfies Google's Helpful Content, Scaled Content Abuse, E-E-A-T, and AdSense policies.

STRICT 2026 GEO, DISCOVER, E-E-A-T & GOOGLE ADSENSE RULES:
1. Answer-First TL;DR (40-60 words): Open immediately with <div class="key-takeaway"> containing a direct, definitive answer so Google AI Overviews and readers get immediate value.
2. Citation Capsule Paragraphs: Keep every <p> concise (2-4 sentences, NEVER over 90 words). Front-load paragraphs with: [Direct Assertion] + [Verified Fact/Number] + [Practical Implication]. Vary sentence length naturally (mix short punchy sentences with detailed ones).
3. Question-Driven Structure & Information Gain: Frame at least 2-3 <h2> or <h3> headings as natural user questions. Cover the unique angles/gaps competitors missed:
{gaps_text}
4. Strict Grounding (Zero Hallucination): ONLY cite URLs, prices, and statistics present in the Verified Facts / Sources below. NEVER invent case studies, fake personal anecdotes, or fabricated percentages.
Verified Facts:
{facts_text}
5. Firsthand Practitioner E-E-A-T & Trade-Offs: Include a dedicated "Who Should Use This vs. Who Should Avoid It" or "Limitations & Trade-Offs" section, plus concrete evaluation criteria. NEVER make absolute financial/medical promises ("guaranteed profits", "100% risk-free", "miracle cure").
6. Data-Dense Scannability: Include at least ONE structured HTML <table> (comparison matrix, specs, or pros/cons) and bullet/numbered lists for AdSense viewability and GEO extraction.
7. Natural Citations & Internal Linking: Cite 2-3 primary sources naturally from:
{sources_text}
And weave in ALL relevant internal links using descriptive anchor text:
{links_text}
8. FAQs & Key Takeaways: End with an FAQ section answering:
{faqs_text}
9. Zero AI Clichés: Write like a pragmatic practitioner. NEVER use generic filler ("In today's fast-paced world", "In today's digital age", "delve into", "game-changer", "revolutionize", "tapestry of", "in conclusion,", "let's dive in", "look no further", "navigating the").
10. Word count target: at least {settings.min_word_count + 450} words of practical, detailed guidance so it comfortably exceeds {settings.min_word_count} words even after copy-editing.

Return STRICT JSON with keys:
- "title": Compelling, accurate H1 title (55-68 chars) suitable for Google Discover (no misleading clickbait).
- "meta_title": SEO title (<= 60 chars).
- "meta_description": High-CTR meta description (140-158 chars).
- "answer_first_summary": Plain-text 2-sentence direct answer.
- "html_content": Full article body in clean HTML (use <h2>, <h3>, <p>, <ul>, <ol>, <table>, NO <h1>).
- "tags": list of 4-6 relevant WordPress tags.
- "faq_schema": list of {{"question": "...", "answer": "..."}} objects.
- "image_query": Short 3-5 word English search query for a clean, high-res featured photo.
"""
    data = await _chat_completion_json(client, settings.llm_writer_model, prompt, temperature=0.6)

    html = data.get("html_content", "")
    plain_words = len(re.sub(r"<[^>]+>", " ", html).split())
    title = data.get("title", topic.keyword.title())

    return ArticleDraft(
        title=title,
        slug=slugify(topic.keyword)[:75],
        meta_title=data.get("meta_title", title[:60]),
        meta_description=data.get("meta_description", ""),
        focus_keyword=topic.keyword,
        answer_first_summary=data.get("answer_first_summary", ""),
        html_content=html,
        tags=data.get("tags", []),
        faq_schema=data.get("faq_schema", []),
        image_query=data.get("image_query", topic.keyword),
        word_count=plain_words,
    )


async def polish_and_humanize(
    client: AsyncOpenAI, draft: ArticleDraft, site: SiteConfig
) -> ArticleDraft:
    """Senior Copy-Editor Agent: removes AI clichés, tightens paragraphs, and enforces AdSense safety."""
    prompt = f"""You are a Senior Copy-Editor at a top US/UK publication in "{site.niche_name}".
Polish this HTML article so it reads 100% like an experienced human practitioner wrote it and strictly complies with Google AdSense, Helpful Content, and Scaled Content Abuse policies:
1. Eliminate robotic transitions and AI clichés ("delve into", "in conclusion", "game-changer", "in today's digital age", "seamless", "elevate your", "let's dive in", "look no further", "it is important to note", "navigating the").
2. Enforce Citation Capsule clarity: split any <p> longer than 90 words into crisp 2-3 sentence paragraphs, and vary sentence length naturally.
3. Ensure balanced, objective E-E-A-T tone: keep trade-offs/limitations intact and remove any exaggerated claims ("guaranteed returns", "get rich quick", "miracle cure").
4. Preserve all <h2>, <h3>, <table>, <ul>, <ol>, <div class="key-takeaway">, internal links, external source links, and keep total word count above {settings.min_word_count + 150} words (do NOT condense or delete sections).

HTML to polish:
{draft.html_content}

Return STRICT JSON with key:
- "html_content": Polished HTML string (NO <h1>).
"""
    data = await _chat_completion_json(client, settings.llm_model, prompt, temperature=0.3)
    polished_html = data.get("html_content", draft.html_content)
    draft.html_content = polished_html
    draft.word_count = len(re.sub(r"<[^>]+>", " ", polished_html).split())
    return draft


async def run_writer_pipeline(
    topic: TopicInput,
    brief: ResearchBrief,
    internal_links: list[InternalLinkSuggestion],
    site: SiteConfig,
) -> ArticleDraft:
    """Execute the 3-stage Analyst -> Writer -> Copy-Editor multi-agent sequence."""
    client = _get_client()
    enriched_brief = await extract_research_insights(client, topic, brief, site)
    draft = await write_article(client, topic, enriched_brief, internal_links, site)
    try:
        return await polish_and_humanize(client, draft, site)
    except Exception:
        return draft


async def fix_article_draft(
    draft: ArticleDraft, issues: list[str], site: SiteConfig
) -> ArticleDraft:
    """Self-Healing Editor Agent: repairs Quality Gate issues (word count, H2s, table, summary)."""
    client = _get_client()
    issues_text = "\n".join(f"- {issue}" for issue in issues)
    prompt = f"""You are a Senior Managing Editor for "{site.niche_name}".
The following article draft failed automated Quality Gate checks:
{issues_text}

Target Keyword: "{draft.focus_keyword}"
Minimum Word Count Required: {settings.min_word_count} (aim for at least {settings.min_word_count + 250} words of rich, practical detail so it comfortably exceeds the threshold)
Current Answer-First Summary: "{draft.answer_first_summary}"

Fix ALL listed issues while preserving existing verified facts, internal links, and external citations.
Ensure the article starts with a <div class="key-takeaway"> answer-first summary, has at least 4 <h2> sections, at least one HTML <table>, and meets the minimum word count.

Current HTML:
{draft.html_content}

Return STRICT JSON with keys:
- "answer_first_summary": Crisp 2-sentence direct answer.
- "meta_description": High-CTR meta description (140-158 chars).
- "html_content": Repaired full article HTML (NO <h1>).
"""
    data = await _chat_completion_json(client, settings.llm_writer_model, prompt, temperature=0.4)
    fixed_html = data.get("html_content", draft.html_content)
    plain_words = len(re.sub(r"<[^>]+>", " ", fixed_html).split())

    draft.html_content = fixed_html
    draft.answer_first_summary = data.get("answer_first_summary", draft.answer_first_summary)
    draft.meta_description = data.get("meta_description", draft.meta_description)
    draft.word_count = plain_words
    return draft
