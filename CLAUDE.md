# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

pstocks is a single-page Flask app that queries 同花顺问财 (iwencai.com) for A-share stocks meeting cumulative-return thresholds across 5 periods (3/5/10/30/60 day), displays results in a sortable table, and generates AI analysis prompts with cross-period resonance detection.

## Development

```bash
# Install
pip install -r requirements.txt
# pywencai requires Node.js for hexin-v request signing — must be on PATH

# Run (dev, port 5000, debug reload)
python app.py

# Run with gunicorn (production)
gunicorn --bind 0.0.0.0:5000 --workers 2 --timeout 90 app:app
```

No test suite, no linter, no build step. The frontend is vanilla HTML/CSS/JS — no bundler.

## Architecture

```
app.py                  # Flask server: WencaiService, cache, REST API
docker-compose.yml      # Single-service Docker Compose config (port 5000, unless-stopped)
Dockerfile              # python:3.11-slim + Node.js 22 + gunicorn
deploy.sh               # docker compose build && docker compose up -d wrapper
requirements.txt        # flask, flask-cors (unused), pywencai, gunicorn
static/
  index.html            # Single-page app shell
  app.js                # All frontend logic — categories, periods, table, sort, AI modal, export modal, dark mode
  style.css             # All styles including dark theme
data/
  cookies.json          # Futu login cookies (legacy, not used by current backend)
```

### Backend (`app.py`)

**WencaiService** wraps `pywencai.get()` with a threading lock. It normalizes Chinese column names from the DataFrame into English keys for the frontend (`stockCode`, `name`, `cumulativeChange`, `markcap`, `volume`, `turnover`, `heat`, `sector`, `concepts`). Stock codes have exchange suffixes stripped (e.g. `688549.SH` → `688549`).

Default thresholds: `{3: 18, 5: 33, 10: 50, 30: 50, 60: 80}` (int key = period in days, value = minimum cumulative return %). These are defined in `DEFAULT_THRESHOLDS` in `app.py` and mirrored in `PERIODS` in `app.js`.

A `_SuppressTLSLogs` filter on the `werkzeug` logger silences "Bad request version" noise from TLS/HTTPS probes hitting the dev server.

**Cache**: In-memory dict keyed by `screener:{period}:{min_pct}`, 120s TTL, thread-locked. The `force=1` query param bypasses cache.

**Routes:**
- `GET /` — serves `static/index.html`
- `GET /api/screener?period=N&min=M` — query single period
- `GET /api/fetch-all?min_3=M&min_5=M...` — fetch all 5 periods concurrently via ThreadPoolExecutor
- `POST /api/export` — accepts `{thresholds, data}` and returns formatted markdown with period tables, short-term resonance (≥2 of 3/5/10), mid-term resonance (≥2 of 10/30/60), and a structured AI analysis prompt
- All responses have `Cache-Control: no-cache` headers (dev convenience)

### Frontend (`app.js`)

State held in globals: `activeCategory`, `currentPeriod`, `currentData` (array), `allData` (keyed by period string). Categories defined statically (surge/sector/dividend/value — only `surge` is implemented; others show placeholder).

Sort is fully client-side. Click table headers to toggle asc/desc via `SORT_PARSERS` which convert display strings like `"3.70亿"` to numbers. Sort state (`sortKey`, `sortDir`) resets on data change.

Two modals:
- **Export modal** (`buildExportText`): single-tab markdown table export of the currently displayed period. Copy/download.
- **AI modal** (`buildAIPrompt`): cross-period resonance analysis prompt built client-side from `allData`, computing short-term resonance (≥2 of 3/5/10) and mid-term resonance (≥2 of 10/30/60), with stock lists per period (top 20 each). Includes copy/download/jump-to-DeepSeek/jump-to-Doubao actions. Jumping to DeepSeek copies the prompt first.

Dark mode toggles via `data-theme` attribute + `localStorage`.

### Docker

`Dockerfile` uses `python:3.11-slim`, installs Node.js 22 (required by pywencai's `hexin-v` signature module), installs Python deps, copies app + static, runs gunicorn.

`deploy.sh` is a thin wrapper around `docker compose build && docker compose up -d`.

### External dependency: `pywencai`

Queries iwencai.com with natural-language questions like "5日累计涨幅>=33%的股票，市值，成交额，所属行业，换手率，所属概念，个股热度". The library handles the iwencai protocol internally. Requires Node.js at runtime for request signing.

### Key behaviors to preserve

- The `_lock` in WencaiService prevents concurrent iwencai queries (the site rate-limits aggressively)
- `ThreadPoolExecutor(max_workers=5)` is used for `/api/fetch-all` and `/api/export` — one thread per period
- The cache is bypassed when the user changes thresholds and clicks "查询" — each new threshold is a fresh API call
- Stock code links in the table open iwencai search results directly
