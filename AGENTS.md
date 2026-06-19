# Repository Guidelines

## Project Structure & Module Organization

This repository is a small Flask single-page app for A-share stock screening. The backend lives in `app.py`, which defines the Flask app, REST routes, caching, and `pywencai` integration. Frontend assets are in `static/`: `index.html` for the page shell, `app.js` for client-side state, sorting, modals, and API calls, and `style.css` for all visual styling including dark mode. Runtime/cache data is stored in `data/`; treat JSON files there as local state unless a change is intentional. Deployment files are at the root: `Dockerfile`, `docker-compose.yml`, and `deploy.sh`.

## Build, Test, and Development Commands

Install dependencies:

```bash
pip install -r requirements.txt
```

Run locally on port 5000 with debug reload:

```bash
python app.py
```

Run a production-like server:

```bash
gunicorn --bind 0.0.0.0:5000 --workers 2 --timeout 90 app:app
```

Build and start with Docker:

```bash
bash deploy.sh
```

Node.js must be available at runtime because `pywencai` uses it for request signing.

## Coding Style & Naming Conventions

Follow the existing single-file backend style in `app.py`: 4-space indentation, descriptive function names, and explicit JSON response shapes. Keep API field names in camelCase when they are consumed by `static/app.js`, such as `stockCode` and `cumulativeChange`. Frontend code uses vanilla JavaScript with global state and helper functions; avoid adding a framework or bundler unless the project direction changes. Keep CSS selectors readable and aligned with existing class names.

## Testing Guidelines

There is currently no automated test suite. Before opening a change, run `python app.py`, visit `http://localhost:5000`, and manually verify the main stock query flow, table sorting, dark mode, export modal, and AI prompt modal. For backend changes, also check relevant API endpoints such as `/api/screener?period=5&min=33`.

## Commit & Pull Request Guidelines

Recent commits use short, descriptive messages in Chinese or English, often summarizing the feature or fix directly, for example `Docker deploy: Python+Node.js image and deploy.sh`. Keep commits focused and imperative or summary-style. Pull requests should include a concise description, affected areas (`app.py`, `static/app.js`, etc.), manual test results, and screenshots or screen recordings for UI changes.

## Security & Configuration Tips

Do not commit real credentials, session cookies, or private tokens. Be careful with files under `data/`, especially cookie or token JSON files. Preserve the backend query lock and cache behavior unless you have verified that concurrent `iwencai` calls remain reliable.
