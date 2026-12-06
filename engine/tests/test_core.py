"""Automated offline unit tests for Smart Blogging & Traffic Beast."""

from io import BytesIO
import sys
from pathlib import Path
import unittest
from PIL import Image

ENGINE_DIR = Path(__file__).resolve().parent.parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from distributor import build_social_promo_pack
from digital_products import export_digital_products_pinterest_csv
from media import build_visual_scene_query, generate_pinterest_pin, generate_pinterest_pin_pack
from miner import build_topic_cluster
from models import ArticleDraft
from pinterest_radar import (
    _pinterest_fit_score,
    _select_board,
    analyze_winning_pins,
    build_pin_destination_url,
    build_pinterest_rss_xml,
    score_topic_profitability,
)
from pruner import analyze_gsc_opportunities
from publisher import STATIC_SITES_DIR, publish_article
from quality_gate import (
    enhance_article_ux,
    evaluate_draft,
    extract_h2_queries,
    inject_affiliate_links,
    inject_faq_schema,
    inject_in_article_images,
)
from sites import MAX_SITES, SiteConfig, load_sites
import storage


class BeastPlatformTests(unittest.TestCase):
    def test_sites_cap_enforced(self) -> None:
        sites = load_sites()
        self.assertGreaterEqual(len(sites), 1)
        self.assertLessEqual(len(sites), MAX_SITES)

    def test_quality_gate_pass_and_adsense_block(self) -> None:
        good_html = (
            "<h2>What Changed in 2026?</h2><p>Direct fact with 40% measurable gain.</p>"
            "<h2>Comparison</h2><table><tr><th>Tool</th><th>Price</th></tr><tr><td>A</td><td>$10</td></tr></table>"
            "<ul><li>Fast setup</li></ul>"
            "<h2>Limitations and Trade-offs</h2><p>Avoid this if you need offline-only mode.</p>"
            "<a href='https://example.com'>Primary source</a> " + ("word " * 1200)
        )
        draft = ArticleDraft(
            title="AI Automation Guide 2026",
            slug="ai-automation-guide-2026",
            meta_title="AI Automation Guide 2026",
            meta_description="A" * 120,
            focus_keyword="ai automation",
            answer_first_summary=(
                "This 2026 guide explains how teams automate repetitive workflows while keeping "
                "editorial quality, reader trust, and AdSense compliance consistently high."
            ),
            html_content=good_html,
            image_query="modern laptop workspace",
            word_count=1260,
        )
        res = evaluate_draft(draft)
        self.assertTrue(res.passed, res.issues)
        self.assertEqual(res.score, 100)

        bad_draft = draft.model_copy(
            update={"html_content": good_html + " This offers guaranteed profits right now."}
        )
        bad_res = evaluate_draft(bad_draft)
        self.assertFalse(bad_res.passed)
        self.assertTrue(any("AdSense policy" in i for i in bad_res.issues))

    def test_affiliate_injection_and_schemas(self) -> None:
        html = "<h2>Zapier Review</h2><p>We tested Zapier and Zapier alternatives.</p>"
        out = inject_affiliate_links(html, {"Zapier": "https://aff.test/zapier"})
        self.assertIn("<h2>Zapier Review</h2>", out)
        self.assertIn('rel="sponsored nofollow noopener"', out)
        self.assertEqual(out.count("https://aff.test/zapier"), 1)

        draft = ArticleDraft(
            title="Zapier Guide",
            slug="zapier-guide",
            meta_title="Zapier Guide",
            meta_description="A" * 120,
            focus_keyword="zapier",
            answer_first_summary="Direct answer summary with enough words to pass validation cleanly.",
            html_content=out,
            faq_schema=[{"question": "Is Zapier free?", "answer": "It has a free tier."}],
            image_query="workflow automation",
            word_count=1300,
        )
        schema_html = inject_faq_schema(draft, "example.com", category="Automation")
        self.assertIn('"@type": "Article"', schema_html)
        self.assertIn('"@type": "BreadcrumbList"', schema_html)
        self.assertIn('"@type": "FAQPage"', schema_html)

    def test_pinterest_pin_dimensions(self) -> None:
        buf = BytesIO()
        Image.new("RGB", (1280, 720), (20, 40, 80)).save(buf, "PNG")
        pin = generate_pinterest_pin(buf.getvalue(), "Best AI Workflow Tools 2026", "example.com")
        img = Image.open(BytesIO(pin))
        self.assertEqual(img.size, (1000, 1500))
        self.assertEqual(img.format, "WEBP")

    def test_social_promo_pack(self) -> None:
        pack = build_social_promo_pack(
            title="Best AI Tools",
            summary="A concise summary of top tools.",
            post_url="https://example.com/ai",
            keyword="ai tools",
        )
        self.assertEqual(len(pack["x_thread"]), 4)
        self.assertIn("https://example.com/ai", pack["linkedin_post"])
        self.assertIn("[0-5s Hook]", pack["short_video_script"])

    def test_gsc_analyzer(self) -> None:
        res = analyze_gsc_opportunities(
            rows_override=[
                {"keys": ["https://example.com/p1", "ai tools"], "impressions": 400, "clicks": 10, "position": 8.5},
                {"keys": ["https://example.com/p2", "vpn guide"], "impressions": 500, "clicks": 4, "position": 4.0},
            ]
        )
        self.assertEqual(len(res["striking_distance"]), 1)
        self.assertEqual(len(res["low_ctr_opportunities"]), 1)

    def test_pinterest_fit_and_winner_analyzer(self) -> None:
        import asyncio
        from sites import get_site

        score, angle = _pinterest_fit_score("Best AI Automation Setup Ideas 2026", base_heat=30.0)
        self.assertGreater(score, 60.0)
        self.assertTrue(len(angle) > 5)

        site = get_site("site-01")
        winners = asyncio.run(
            analyze_winning_pins(
                site,
                metrics_override=[
                    {"pin_id": "111", "title": "AI Setup", "destination_url": "https://ex.com/1", "impressions": 1200, "saves": 15, "outbound_clicks": 20},
                    {"pin_id": "222", "title": "Old Pin", "destination_url": "https://ex.com/2", "impressions": 100, "saves": 0, "outbound_clicks": 1},
                ],
            )
        )
        self.assertEqual(winners["winners"][0]["pin_id"], "111")
        self.assertIn("2 fresh", winners["winners"][0]["next_action"])

    def test_scene_query_dedup_and_pro_pin_styles(self) -> None:
        scene = build_visual_scene_query("Amazon Launches New Legal-Specific AI Tools - Law.com")
        self.assertNotIn("Law.com", scene)
        self.assertIn("Legal", scene)

        storage.mark_image_used("https://img.test/unique-1.jpg", "hash_unique_test_001", "ai")
        self.assertTrue(storage.is_image_used(source_url="https://img.test/unique-1.jpg"))
        self.assertTrue(storage.is_image_used(image_hash="hash_unique_test_001"))

        buf = BytesIO()
        Image.new("RGB", (1280, 720), (40, 80, 140)).save(buf, "PNG")
        for st in ("editorial_gradient", "split_magazine", "framed_poster"):
            pin = generate_pinterest_pin(buf.getvalue(), "Smart Home Automation Ideas", "example.com", fmt="JPEG", style=st)
            im = Image.open(BytesIO(pin))
            self.assertEqual(im.size, (1000, 1500))
            self.assertEqual(im.format, "JPEG")

        pack = generate_pinterest_pin_pack(buf.getvalue(), "Smart Home Automation Ideas", "example.com")
        self.assertEqual(len(pack), 3)
        self.assertEqual({p["style"] for p in pack}, {"editorial_gradient", "split_magazine", "framed_poster"})

    def test_niche_profitability_scorer(self) -> None:
        prof = score_topic_profitability("Best Smart Home Security Kit Comparison Ideas", "Smart Home")
        self.assertGreaterEqual(prof["profit_score"], 40.0)
        self.assertEqual(prof["monetization_bucket"], "High-RPM Affiliate + Evergreen Pin")

    def test_multi_board_routing_utm_and_checklist_pin(self) -> None:
        site = SiteConfig(
            site_id="site-test",
            domain="example.com",
            wp_url="https://example.com",
            wp_username="admin",
            niche_name="AI Tools",
            target_audience="Creators",
            qdrant_collection="test",
            pinterest_board_id="default-board",
            pinterest_boards=[
                {"board_id": "b-ideas", "board_name": "AI Ideas", "topics": ["ideas", "setup"]},
                {"board_id": "b-tools", "board_name": "Best Tools", "topics": ["comparison", "tools", "best"]},
            ],
        )
        board_id, board_name = _select_board(site, "Best AI Tools Comparison 2026")
        self.assertEqual(board_id, "b-tools")
        self.assertEqual(board_name, "Best Tools")

        utm_url = build_pin_destination_url(
            "https://example.com/post?ref=home",
            "Best AI Tools",
            "Best Tools",
            "checklist_infographic",
        )
        self.assertIn("ref=home", utm_url)
        self.assertIn("utm_source=pinterest", utm_url)
        self.assertIn("utm_medium=organic", utm_url)
        self.assertIn("utm_campaign=best-ai-tools", utm_url)
        self.assertIn("utm_content=checklist_infographic-best-tools", utm_url)

        buf = BytesIO()
        Image.new("RGB", (1280, 720), (30, 50, 90)).save(buf, "PNG")
        pin = generate_pinterest_pin(
            buf.getvalue(),
            "AI Workflow Checklist 2026",
            "example.com",
            fmt="JPEG",
            style="checklist_infographic",
            bullets=["Audit manual tasks", "Pick top 2 integrations", "Measure weekly time saved"],
        )
        im = Image.open(BytesIO(pin))
        self.assertEqual(im.size, (1000, 1500))
        self.assertEqual(im.format, "JPEG")

    def test_pinterest_rss_feed_generation(self) -> None:
        import xml.etree.ElementTree as ET

        site = SiteConfig(
            site_id="site-rss-test",
            domain="example.com",
            wp_url="https://example.com",
            wp_username="admin",
            niche_name="AI Tools",
            target_audience="Creators",
            qdrant_collection="test",
        )
        storage.record_rss_pin(
            site_id="site-rss-test",
            board_slug="best-tools",
            title="Best AI Tools & Workflow 2026",
            description="Top tools for creators & teams",
            image_url="/media/pins/site-rss-test/demo.jpg",
            destination_url="https://example.com/ai?utm_source=pinterest&utm_medium=organic",
            image_bytes_len=54321,
            guid="rss-test-guid-001",
        )
        xml_str = build_pinterest_rss_xml(site, board_slug="best-tools", base_url="https://cdn.example.com")
        root = ET.fromstring(xml_str)
        items = root.findall("./channel/item")
        self.assertGreaterEqual(len(items), 1)
        first = items[0]
        self.assertEqual(first.findtext("title"), "Best AI Tools & Workflow 2026")
        enclosure = first.find("enclosure")
        self.assertIsNotNone(enclosure)
        self.assertEqual(enclosure.attrib["url"], "https://cdn.example.com/media/pins/site-rss-test/demo.jpg")
        media_el = first.find("{http://search.yahoo.com/mrss/}content")
        self.assertIsNotNone(media_el)
        self.assertEqual(media_el.attrib["width"], "1000")
        self.assertEqual(media_el.attrib["height"], "1500")

    def test_digital_products_section_and_bulk_csv(self) -> None:
        self.assertEqual(MAX_SITES, 20)
        site = SiteConfig(
            site_id="site-dp-test",
            account_type="digital_product",
            domain="templates.example.com",
            niche_name="Notion Templates",
            target_audience="Creators",
        )
        added = storage.add_digital_products(
            site.site_id,
            [
                {
                    "title": "Ultimate Notion Content OS",
                    "product_url": "https://gumroad.com/l/notion-os-test",
                    "price": "$29",
                    "benefits": ["15 Dashboards", "AI Prompts", "Lifetime Access"],
                }
            ],
        )
        self.assertGreaterEqual(added, 0)
        prod = storage.pop_next_digital_product(site.site_id)
        self.assertIsNotNone(prod)
        self.assertEqual(prod["title"], "Ultimate Notion Content OS")

        storage.record_rss_pin(
            site_id=site.site_id,
            board_slug="notion-templates",
            title="Ultimate Notion Content OS ($29)",
            description="Organize your content workflow",
            image_url="/media/pins/site-dp-test/pin1.jpg",
            destination_url="https://gumroad.com/l/notion-os-test?utm_source=pinterest",
            guid="dp-csv-test-001",
        )
        csv_text = export_digital_products_pinterest_csv(site, base_url="https://cdn.example.com")
        self.assertIn("Title,Media URL,Pinterest board", csv_text)
        self.assertIn("Ultimate Notion Content OS ($29)", csv_text)
        self.assertIn("https://cdn.example.com/media/pins/site-dp-test/pin1.jpg", csv_text)

    def test_blogging_ux_in_article_images_and_topic_cluster(self) -> None:
        import asyncio

        raw_html = (
            "<h2>Smart Home Sensors Overview</h2><p>Details about sensors.</p>"
            "<h2>Best Hubs in 2026</h2><p>Hub comparison details.</p>"
            "<h2>Limitations and Trade-offs</h2><p>Battery trade-offs.</p>"
        )
        ux_html = enhance_article_ux(raw_html, "Smart sensors cut energy bills by 20%.")
        self.assertIn("beast-takeaways", ux_html)
        self.assertIn("beast-toc", ux_html)
        self.assertIn('id="smart-home-sensors-overview"', ux_html)

        queries = extract_h2_queries(ux_html, max_images=2)
        self.assertEqual(queries, ["Smart Home Sensors Overview", "Best Hubs in 2026"])

        img_html = inject_in_article_images(
            ux_html,
            [
                {"url": "https://ex.com/s1.webp", "alt": "Sensor setup", "caption": "Sensor setup"},
                {"url": "https://ex.com/s2.webp", "alt": "Hub comparison", "caption": "Hub comparison"},
            ],
        )
        self.assertEqual(img_html.count("beast-inline-fig"), 2)
        self.assertIn("https://ex.com/s1.webp", img_html)

        cluster = asyncio.run(build_topic_cluster("smart home automation", spoke_count=5))
        self.assertEqual(cluster["pillar"], "Complete smart home automation Guide 2026")
        self.assertEqual(len(cluster["spokes"]), 5)
        self.assertEqual(len(cluster["all_keywords"]), 6)

    def test_static_site_github_pages_publisher(self) -> None:
        import asyncio

        site = SiteConfig(
            site_id="site-gh-test",
            publish_platform="github_pages",
            domain="demo.github.io/wellness",
            niche_name="Wellness Routines",
            target_audience="Readers",
        )
        draft = ArticleDraft(
            title="Morning Routine Guide 2026",
            slug="morning-routine-guide-2026",
            meta_title="Morning Routine Guide 2026",
            meta_description="A" * 100,
            focus_keyword="morning routine",
            answer_first_summary="A concise 15-minute morning routine boosts energy.",
            html_content="<h2>Step 1</h2><p>Hydrate first.</p>",
            image_query="morning coffee sunlight",
            word_count=1250,
        )
        buf = BytesIO()
        Image.new("RGB", (1200, 675), (30, 60, 120)).save(buf, "WEBP")
        post_id, url = asyncio.run(
            publish_article(
                site=site,
                draft=draft,
                html_with_schema=draft.html_content,
                category="Routines",
                status="publish",
                image_data=(buf.getvalue(), "morning sunlight"),
            )
        )
        self.assertGreaterEqual(post_id, 0)
        self.assertEqual(url, "https://demo.github.io/wellness/morning-routine-guide-2026.html")
        site_dir = STATIC_SITES_DIR / "site-gh-test"
        self.assertTrue((site_dir / "morning-routine-guide-2026.html").is_file())
        self.assertTrue((site_dir / "index.html").is_file())
        self.assertTrue((site_dir / "about.html").is_file())
        self.assertTrue((site_dir / "privacy.html").is_file())
        self.assertTrue((site_dir / "contact.html").is_file())
        self.assertTrue((site_dir / "sitemap.xml").is_file())
        self.assertTrue((site_dir / "images" / "morning-routine-guide-2026.webp").is_file())

    def test_blogger_token_auto_refresh(self) -> None:
        import asyncio
        import os
        from unittest.mock import AsyncMock, MagicMock, patch
        from publisher import _resolve_blogger_token

        site = SiteConfig(
            site_id="site-ref-test",
            domain="ref-test.blogspot.com",
            publish_platform="blogger",
            blogger_blog_id="12345",
            niche_name="Test",
            target_audience="Readers",
        )
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.json.return_value = {"access_token": "ya29.fresh-mock-token"}

        with patch.dict(
            os.environ,
            {
                "BLOGGER_TOKEN_SITE_REF_TEST": "ya29.expired",
                "BLOGGER_REFRESH_TOKEN_SITE_REF_TEST": "1//04mock-refresh",
                "BLOGGER_CLIENT_ID": "mock-client-id",
                "BLOGGER_CLIENT_SECRET": "mock-client-secret",
            },
            clear=False,
        ):
            with patch("publisher.httpx.AsyncClient.post", new=AsyncMock(return_value=mock_resp)):
                token = asyncio.run(_resolve_blogger_token(site, force_refresh=True))
                self.assertEqual(token, "ya29.fresh-mock-token")
                self.assertEqual(os.environ.get("BLOGGER_TOKEN_SITE_REF_TEST"), "ya29.fresh-mock-token")

    def test_micro_niche_radar_and_scoring(self) -> None:
        from niche_radar import score_micro_niche

        res = score_micro_niche(
            micro_niche="small pantry pull out drawer organization",
            category_key="home_organization",
            suggest_count=12,
            pinterest_count=20,
            amazon_count=10,
            youtube_count=8,
            hn_engagement=300,
            wiki_hits=10,
            starter_keywords=[
                "best pull out pantry organizer for narrow cabinets",
                "how to organize deep pantry shelves without baskets",
                "small apartment pantry storage ideas 2026",
                "affordable spice rack drawer insert guide",
            ],
        )
        self.assertGreaterEqual(res["total_score"], 90.0)
        self.assertEqual(res["estimated_rpm_tier"], "$10-$22")
        self.assertEqual(res["pinterest_fit_score"], 25)
        self.assertTrue(len(res["monetization_paths"]) >= 2)

    def test_seo_audit_and_eeat_internal_links(self) -> None:
        from models import InternalLinkSuggestion
        from seo_optimizer import (
            audit_article_seo,
            inject_contextual_internal_links,
            inject_eeat_and_related_box,
        )

        html = (
            "<p>Morning sunlight routine improves circadian rhythm and sleep quality for better rest.</p>"
            "<h2>How Morning Sunlight Routine Works</h2><p>Details on sunlight exposure benefits here.</p>"
            "<h2>Step 2</h2><p>Hydration.</p><h2>Step 3</h2><p>Movement.</p>"
            "<h2>Limitations</h2><p>Consult a doctor if needed.</p>"
            "<table><tr><th>Step</th><th>Time</th></tr><tr><td>Light</td><td>10m</td></tr></table>"
            '<p>Read <a href="https://nih.gov/study">NIH study</a>.</p>'
        ) + (" word" * 1200)
        links = [
            InternalLinkSuggestion(
                title="Better Sleep Guide",
                url="https://example.com/sleep",
                anchor_hint="sleep quality",
                score=0.9,
            )
        ]
        enriched = inject_contextual_internal_links(html, links, max_links=2)
        self.assertIn('href="https://example.com/sleep"', enriched)
        enriched = inject_eeat_and_related_box(enriched, "Daily Wellness & Routines", links)
        self.assertIn("beast-related-guides", enriched)
        self.assertIn("beast-eeat-box", enriched)

        draft = ArticleDraft(
            title="Morning Sunlight Routine: Complete 2026 Guide",
            slug="morning-sunlight-routine",
            meta_title="Morning Sunlight Routine Guide",
            meta_description="Learn how a morning sunlight routine boosts sleep and focus with science-backed steps.",
            focus_keyword="morning sunlight routine",
            answer_first_summary="A 10-minute morning sunlight routine resets circadian rhythm.",
            html_content=enriched,
            faq_schema=[{"question": f"Q{i}", "answer": "A"} for i in range(4)],
            image_query="morning sunlight",
            word_count=1260,
        )
        audit = audit_article_seo(
            draft,
            site_domain="example.com",
            semantic_entities=["circadian rhythm", "sunlight exposure benefits"],
        )
        self.assertEqual(audit["seo_score"], 100)
        self.assertEqual(audit["grade"], "A+")

    def test_add_site_to_registry_enforces_cap(self) -> None:
        import json
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        import sites

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_sites = Path(tmpdir) / "sites.json"
            tmp_sites.write_text(json.dumps({"sites": []}), encoding="utf-8")
            with patch.object(sites, "SITES_FILE", tmp_sites), patch.object(sites, "FALLBACK_SITES_FILE", tmp_sites):
                created = sites.add_site_to_registry(
                    SiteConfig(
                        site_id="site-99",
                        domain="niche99.blogspot.com",
                        publish_platform="blogger",
                        niche_name="Smart Pantry Systems",
                        target_audience="Homeowners",
                    )
                )
                self.assertEqual(created.site_id, "site-99")
                loaded = sites.load_sites()
                self.assertEqual(len(loaded), 1)
                with self.assertRaises(ValueError):
                    sites.add_site_to_registry(created)

    def test_competitor_spy_page_dissection(self) -> None:
        import asyncio
        from unittest.mock import AsyncMock, MagicMock
        from competitor_spy import _scrape_competitor_page

        html = (
            "<html><head><title>Top Solar Guide</title></head><body>"
            "<h2>Panel Sizing</h2><h2>MPPT Setup</h2><h2>Inverter</h2><h2>Costs</h2><h2>FAQs</h2>"
            "<table><tr><th>Item</th><th>Price</th></tr><tr><td>Panel</td><td>$200</td></tr></table>"
            "<p>" + ("solar " * 1600) + "</p></body></html>"
        )
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.headers = {"content-type": "text/html; charset=utf-8"}
        mock_resp.text = html

        mock_client = MagicMock()
        mock_client.get = AsyncMock(return_value=mock_resp)

        res = asyncio.run(_scrape_competitor_page(mock_client, "https://example.com/solar", "Fallback"))
        self.assertIsNotNone(res)
        self.assertEqual(res["title"], "Top Solar Guide")
        self.assertEqual(res["h2_count"], 5)
        self.assertEqual(res["table_count"], 1)
        self.assertGreaterEqual(res["word_count"], 1500)

    def test_easy_win_forum_gap_radar(self) -> None:
        from competitor_spy import score_easy_win_from_serp

        res = score_easy_win_from_serp(
            serp_urls=[
                "https://www.reddit.com/r/SolarDIY/comments/123/tiny_home/",
                "https://www.quora.com/Can-you-run-a-tiny-house-without-batteries",
            ],
            competitors=[
                {"word_count": 450, "table_count": 0},
                {"word_count": 620, "table_count": 0},
            ],
        )
        self.assertGreaterEqual(res["easy_win_score"], 70)
        self.assertEqual(res["forum_ugc_hits"], 2)
        self.assertIn("Easy Win", res["difficulty_label"])

    def test_arbitrage_economics_and_2026_compliance(self) -> None:
        from arbitrage import (
            build_arbitrage_campaign_pack,
            calculate_arbitrage_economics,
            evaluate_arbitrage_compliance,
        )
        import storage

        storage.init_db()

        display_econ = calculate_arbitrage_economics(
            ad_spend_usd=100.0,
            paid_cpc_usd=0.02,
            mode="display",
            estimated_rpm_usd=25.0,
            pages_per_session=1.6,
        )
        self.assertEqual(display_econ["visitors_bought"], 5000)
        self.assertEqual(display_econ["total_pageviews"], 8000)
        self.assertEqual(display_econ["gross_revenue_usd"], 200.0)
        self.assertEqual(display_econ["roas_pct"], 200.0)
        self.assertIn("SAFE TO SCALE", display_econ["verdict"])

        rsoc_econ = calculate_arbitrage_economics(
            ad_spend_usd=100.0,
            paid_cpc_usd=0.05,
            mode="rsoc",
            rsoc_ctr_pct=20.0,
            rsoc_rpc_usd=0.50,
        )
        self.assertEqual(rsoc_econ["visitors_bought"], 2000)
        self.assertEqual(rsoc_econ["gross_revenue_usd"], 200.0)
        self.assertEqual(rsoc_econ["roas_pct"], 200.0)

        bad_comp = evaluate_arbitrage_compliance(
            ad_headline="Get Approved Instantly for Solar",
            landing_url="http://example.com/solar",
            pages_per_session=3.2,
            rsoc_terms_count=6,
            rsoc_blocks_per_page=2,
        )
        self.assertFalse(bad_comp["compliant"])
        self.assertGreaterEqual(len(bad_comp["issues"]), 5)

        pack = build_arbitrage_campaign_pack(
            site_id="site-02",
            vertical_key="home_solar_improvement",
            topic="Battery-Free Direct Solar Kit",
            landing_url="https://example.com/solar-kit",
            traffic_source="facebook",
            mode="rsoc",
        )
        self.assertEqual(len(pack["creatives"]), 3)
        self.assertTrue(pack["compliance"]["compliant"])
        self.assertIn("utm_source=facebook", pack["creatives"][0]["tagged_url"])

        saved = storage.list_arbitrage_campaigns(limit=5)
        self.assertTrue(any(c["topic"] == "Battery-Free Direct Solar Kit" for c in saved))

    def test_whale_arbitrage_radars(self) -> None:
        import asyncio
        from unittest.mock import AsyncMock, patch
        from arbitrage_radars import (
            build_whale_spy_urls,
            evaluate_subsource_kill_switch,
            scan_arbitrage_spread_radar,
            score_keyword_arbitrage_spread,
        )

        spy = build_whale_spy_urls("solar panel quotes", country="US")
        self.assertIn("facebook.com/ads/library", spy["spy_links"]["meta_ad_library"])
        self.assertIn("adstransparency.google.com", spy["spy_links"]["google_ads_transparency"])
        self.assertGreaterEqual(len(spy["whale_checklist"]), 3)

        spread = score_keyword_arbitrage_spread("home solar panel quotes 2026", "home_solar_improvement")
        self.assertIn("quotes", spread["matched_intent_modifiers"])
        self.assertGreater(spread["est_display_rpm_usd"], 18.0)

        with patch(
            "arbitrage_radars._fetch_google_suggest",
            new=AsyncMock(return_value=["solar panel quotes 2026", "solar tax credit cost", "best solar rebate"]),
        ):
            radar_res = asyncio.run(scan_arbitrage_spread_radar("solar panel", "home_solar_improvement", limit=5))
        self.assertLessEqual(len(radar_res["rsoc_compliant_5_terms"]), 5)
        self.assertGreaterEqual(radar_res["opportunities_count"], 1)

        ks = evaluate_subsource_kill_switch(
            [
                {"sub_id": "winner_ad", "spend_usd": 40.0, "revenue_usd": 72.0, "ctr_pct": 2.0, "avg_dwell_sec": 45.0},
                {"sub_id": "ivt_bomb", "spend_usd": 20.0, "revenue_usd": 15.0, "ctr_pct": 7.5, "avg_dwell_sec": 20.0},
                {"sub_id": "loser_ad", "spend_usd": 30.0, "revenue_usd": 20.0, "ctr_pct": 1.5, "avg_dwell_sec": 30.0},
            ]
        )
        actions = {d["sub_id"]: d["action"] for d in ks["decisions"]}
        self.assertEqual(actions["winner_ad"], "SCALE_WINNER")
        self.assertEqual(actions["ivt_bomb"], "PAUSE_IVT")
        self.assertEqual(actions["loser_ad"], "KILL_LOSS")

    def test_pro_super_radar_multi_geo_and_rpm_scoring(self) -> None:
        import asyncio
        from unittest.mock import patch
        import radar

        comm = radar.score_trend_commercial_potential("Solar Battery Tax Credit Cost 2026", 40.0)
        self.assertEqual(comm["rpm_tier"], "$$$ High-RPM Arbitrage")
        self.assertEqual(comm["recommended_format"], "Arbitrage / RSOC Bridge")
        self.assertGreaterEqual(comm["commercial_bonus"], 24.0)

        async def fake_fetch_feed(client, url: str):
            if "geo=US" in url:
                return url, [
                    {"title": "Solar Battery Rebate Cost 2026", "link": "https://example.com/us-solar"},
                    {"title": "NBA Lakers Box Score Highlights", "link": "https://example.com/nba"},
                ]
            if "geo=GB" in url:
                return url, [
                    {"title": "Solar Battery Rebate Cost 2026", "link": "https://example.com/gb-solar"},
                ]
            return url, []

        with patch("radar._fetch_feed", side_effect=fake_fetch_feed):
            results = asyncio.run(
                radar.scan_super_radar(
                    rss_urls=[],
                    niche_keywords=["solar", "battery"],
                    include_google_trends=True,
                    limit_per_feed=5,
                )
            )

        self.assertEqual(len(results), 1)
        top = results[0]
        self.assertEqual(top["keyword"], "Solar Battery Rebate Cost 2026")
        self.assertEqual(top["geos"], ["GB", "US"])
        self.assertEqual(top["rpm_tier"], "$$$ High-RPM Arbitrage")
        self.assertGreaterEqual(top["heat_score"], 60.0)

    def test_cloudflare_ivt_worker_and_2026_bridge_builder(self) -> None:
        from pathlib import Path
        from arbitrage_shield import (
            build_2026_arbitrage_bridge_html,
            generate_cloudflare_ivt_worker,
        )

        worker = generate_cloudflare_ivt_worker(
            domain="https://myarbitragesite.com/test",
            block_datacenter_asns=True,
            require_utm_on_paid=True,
        )
        self.assertEqual(worker["domain"], "myarbitragesite.com")
        self.assertIn("X-IVT-Shield", worker["worker_js"])
        self.assertIn("BLOCKED_ASNS", worker["worker_js"])
        self.assertIn("utm_source", worker["worker_js"])
        self.assertIn('main = "worker.js"', worker["wrangler_toml"])
        self.assertIn("compatibility_date", worker["wrangler_toml"])

        bridge = build_2026_arbitrage_bridge_html(
            site_id="site-02",
            topic="Solar Battery Cost 2026",
            vertical_label="Home Solar",
            rsoc_terms=["t1", "t2", "t3", "t4", "t5", "t6_should_be_capped"],
            adsense_pub_id="ca-pub-1234567890",
        )
        self.assertEqual(bridge["rsoc_blocks_per_page"], 1)
        self.assertEqual(len(bridge["rsoc_terms_used"]), 5)
        self.assertNotIn("t6_should_be_capped", bridge["rsoc_terms_used"])
        out_path = Path(bridge["file_path"])
        self.assertTrue(out_path.exists())
        html = out_path.read_text(encoding="utf-8")
        self.assertIn("min-height: 100px", html)
        self.assertIn("ca-pub-1234567890", html)

    def test_funnel_and_hook_dissector(self) -> None:
        import asyncio
        from unittest.mock import AsyncMock, patch
        from arbitrage_radars import dissect_competitor_funnel

        fake_html = """
        <html><head><title>2026 Solar Rebate Guide</title></head>
        <body>
          <h1>2026 Solar Panel Costs Explained</h1>
          <h2>Average System Cost</h2><h2>Tax Credit Rules</h2>
          <div class="adsbygoogle"></div><div class="adsbygoogle"></div>
          <div class="adsbygoogle"></div><div class="taboola"></div>
          <div class="outbrain"></div><div class="ad-slot"></div>
          <a href="?page=2">Next Page</a>
        </body></html>
        """
        with patch("arbitrage_radars._fetch_competitor_html", new=AsyncMock(return_value=fake_html)), patch(
            "arbitrage_radars.settings.llm_api_key", ""
        ):
            res = asyncio.run(
                dissect_competitor_funnel(
                    competitor_url="https://competitor.example.com/solar",
                    competitor_ad_text="Guaranteed Instant Solar Savings Secret Trick",
                    vertical_key="home_solar_improvement",
                )
            )

        self.assertTrue(res["page_structure"]["fetched"])
        self.assertTrue(res["page_structure"]["pagination_trap_detected"])
        self.assertIn("Heavy / MFA Risk", res["page_structure"]["estimated_ad_density"])
        self.assertIn("guaranteed", res["mfa_policy_risks"])
        self.assertIn("instant", res["mfa_policy_risks"])
        self.assertEqual(len(res["superior_2026_angles"]), 3)

    def test_bot_geo_shield_and_zone_analyzer(self) -> None:
        from pathlib import Path
        from bot_geo_shield import (
            analyze_zone_ids,
            build_protected_adsterra_bridge,
            recommend_geos_for_budget,
        )
        import storage

        storage.init_db()

        geo_res = recommend_geos_for_budget(budget_usd=50.0, network="monetag", traffic_type="in_page_push", limit=5)
        self.assertEqual(len(geo_res["recommendations"]), 5)
        top_geo = geo_res["recommendations"][0]
        self.assertGreater(top_geo["projected_roas_pct"], 130.0)
        self.assertLess(top_geo["max_safe_bid_usd"], top_geo["break_even_cpc_usd"])

        bridge = build_protected_adsterra_bridge(
            site_id="site-02",
            title="2026 Solar Savings Estimator",
            template_type="utility",
            ad_network="adsterra",
            ad_script_url="https://cdn.example.com/socialbar.js",
        )
        html_path = Path(bridge["file_path"])
        self.assertTrue(html_path.exists())
        html = html_path.read_text(encoding="utf-8")
        self.assertIn("navigator.webdriver", html)
        self.assertIn("bot-honeypot-trap", html)
        self.assertIn("cdn.example.com/socialbar.js", html)

        storage.record_bot_telemetry("site-02", "zone_999_bot", "BR", "mobile", True, "webdriver_flag", 120)
        storage.record_bot_telemetry("site-02", "zone_999_bot", "BR", "mobile", True, "honeypot_clicked", 90)
        storage.record_bot_telemetry("site-02", "zone_111_clean", "MX", "mobile", False, "verified_human_interaction", 2400)

        analysis = analyze_zone_ids(
            [
                {"zone_id": "zone_999_bot", "clicks": 300, "spend_usd": 1.50, "revenue_usd": 0.20},
                {"zone_id": "zone_111_clean", "clicks": 500, "spend_usd": 2.50, "revenue_usd": 4.20},
            ]
        )
        self.assertIn("zone_999_bot", analysis["blacklist_csv"])
        self.assertIn("zone_111_clean", analysis["whitelist_csv"])

    def test_s2s_postback_qualified_visit_trainer(self) -> None:
        import asyncio
        from unittest.mock import AsyncMock, MagicMock, patch
        from bot_geo_shield import fire_qualified_visit_postback
        import storage

        storage.init_db()

        rejected = asyncio.run(
            fire_qualified_visit_postback(
                site_id="site-02",
                network="propellerads",
                click_id="cid_bounce_1",
                zone_id="zone_10",
                is_bot=False,
                dwell_ms=2500,
                scroll_pct=10,
                postback_template="https://pb.example.com/conv?visitor_id={click_id}&payout={payout}",
            )
        )
        self.assertFalse(rejected["qualified"])
        self.assertFalse(rejected["fired"])

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = False
        mock_client.get.return_value = mock_resp

        with patch("bot_geo_shield.httpx.AsyncClient", return_value=mock_client):
            accepted = asyncio.run(
                fire_qualified_visit_postback(
                    site_id="site-02",
                    network="propellerads",
                    click_id="cid_human_99",
                    zone_id="zone_22",
                    is_bot=False,
                    dwell_ms=14500,
                    scroll_pct=60,
                    postback_template="https://pb.example.com/conv?visitor_id={click_id}&payout={payout}",
                )
            )

        self.assertTrue(accepted["qualified"])
        self.assertTrue(accepted["fired"])
        self.assertEqual(accepted["http_status"], 200)
        self.assertIn("cid_human_99", accepted["postback_url"])
        logs = storage.list_s2s_postbacks(limit=10)
        self.assertTrue(any(row["click_id"] == "cid_human_99" and row["qualified"] == 1 for row in logs))

    def test_dual_csv_profit_reconciler(self) -> None:
        from bot_geo_shield import reconcile_dual_csv_profit

        buyer_csv = "Zone ID,Clicks,Cost\n5001,600,$3.00\n5002,500,$3.50\n"
        monetizer_csv = "SubID,Revenue\n5001,$5.40\n5002,$1.50\n"
        res = reconcile_dual_csv_profit(buyer_csv, monetizer_csv, min_spend_for_kill_usd=3.0)

        self.assertEqual(res["revenue_mode"], "exact_per_zone_match")
        self.assertEqual(res["pnl"]["total_spend_usd"], 6.5)
        self.assertEqual(res["pnl"]["total_revenue_usd"], 6.9)
        self.assertEqual(res["pnl"]["net_profit_usd"], 0.4)
        self.assertIn("5001", res["whitelist_csv"])
        self.assertIn("5002", res["blacklist_csv"])

        agg_monetizer = "Date,Earnings\n2026-12-06,$10.00\n"
        res2 = reconcile_dual_csv_profit(buyer_csv, agg_monetizer)
        self.assertEqual(res2["revenue_mode"], "proportional_bot_weighted")
        self.assertEqual(res2["pnl"]["total_revenue_usd"], 10.0)


if __name__ == "__main__":
    unittest.main()
