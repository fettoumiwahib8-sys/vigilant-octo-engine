# Smart Blogging & Traffic Beast (2026 Architecture)

An end-to-end, self-hosted **AI Blogging, GEO (Generative Engine Optimization), Google Discover, and Traffic Automation** stack targeting Tier-1 English markets.

---

## Architecture Overview

1. **WordPress + MariaDB + Redis (`docker-compose.yml`)**: High-speed CMS ready for Mediavine/Raptive, Core Web Vitals, and Google Discover.
2. **Qdrant Vector Memory (`engine/memory.py`)**:
   - **Cannibalization Guard**: Rejects topics too semantically similar to already-published posts.
   - **Auto Internal Linking**: Retrieves top 4 related articles so the writer weaves in natural internal links.
3. **Live Web Research & Trend Radar (`engine/research.py`)**:
   - Queries **Tavily** or **Brave Search** for real-time 2026 facts before writing.
   - Polls RSS / Reddit / Hacker News feeds for fast-moving Discover trends.
4. **Multi-Agent Writer (`engine/agents.py`)**:
   - **Analyst Agent**: Extracts concrete facts, competitor gaps (Information Gain), and FAQs.
   - **Architect & Writer Agent**: Produces Answer-First (GEO) HTML with comparison tables, short paragraphs for Ad Viewability, and external citations.
5. **Quality Gate (`engine/quality_gate.py`)**:
   - Enforces minimum word count, H2 structure, answer-first summary, AI-cliché scanning, and injects `FAQPage` JSON-LD Schema.
6. **Media Pipeline (`engine/media.py`)**:
   - Fetches landscape images from Pexels/Unsplash, resizes to `>=1200px` wide (required for Google Discover), and converts to **WebP**.
7. **Publisher & IndexNow (`engine/publisher.py`)**:
   - Publishes via WordPress REST API (categories, tags, WebP featured image) and pings **IndexNow** for instant indexing.
8. **n8n Orchestrator (`n8n/workflows/autoblog-pipeline.json`)**:
   - Runs drip-fed schedules (e.g., 1 article every 2 hours) and connects to social distribution (Postiz / Mixpost / Shorts).

---

## Quick Start (From Zero to Running)

### Step 1: Prepare Domain & VPS
1. Register a clean `.com` domain (recommended: **Cloudflare Registrar** or **Porkbun**).
2. Provision a Linux VPS (recommended: **Hetzner 4 vCPU / 8 GB RAM / 80 GB NVMe**) with Docker & Docker Compose installed.
3. Point your domain's DNS (`A` record) to your VPS IP via Cloudflare.

### Step 2: Configure Environment
1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Fill in your API keys (`LLM_API_KEY`, `TAVILY_API_KEY` or `BRAVE_API_KEY`, `PEXELS_API_KEY`), WordPress credentials, and `INDEXNOW_KEY`.

### Step 3: Launch the Stack
```bash
docker compose up -d --build
```
- **WordPress**: `http://YOUR_VPS_IP:8080` (complete the 1-minute WP setup, then generate an **Application Password** under *Users -> Profile* and put it in `.env` as `WP_APP_PASSWORD`, then restart `engine`: `docker compose restart engine`).
- **n8n**: `http://YOUR_VPS_IP:5678` (import `n8n/workflows/autoblog-pipeline.json`).
- **Engine API Docs**: `http://YOUR_VPS_IP:8000/docs`.

### Step 4: Upload 2026 GEO Files to WordPress Root
Copy `wordpress/robots.txt` and `wordpress/llms.txt` to your WordPress web root (updating `example.com` to your real domain).

### Step 5: Connect via MCP (Model Context Protocol)
You can connect Claude Desktop, Cursor, or any MCP-compatible AI agent directly to `engine/mcp_server.py` (via `python engine/mcp_server.py`) to expose:
- `list_configured_sites`
- `scan_fresh_trends`
- `check_topic_cannibalization`
- `research_live_serp`
- `generate_and_publish_article`
- `refresh_aging_article`

### Step 6: Manage Your 10-Site Portfolio (`sites.json`)
Edit `sites.json` in the project root to configure up to **10 isolated WordPress sites** (`site-01` through `site-10`). Each site has:
- Its own `domain`, `wp_url`, `wp_username`, and `wp_app_password`
- Its own `niche_name`, `target_audience`, and `rss_feeds`
- Its own isolated `qdrant_collection` (so internal links and duplicate checks never cross between niches)
- Its own `enabled` flag (`true`/`false`) so you can launch sites progressively.


