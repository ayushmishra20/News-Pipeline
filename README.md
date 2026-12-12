# News Digest Pipeline

A lightweight FastAPI + Pydantic pipeline that gathers tech and startup news from RSS feeds and Hacker News, merges duplicate stories, extracts structured summaries with an LLM, checks key facts against the source text, and outputs `edition.md` and `edition.json`.

## How It Works

1. **Ingest & Clean (`app/ingestion/`, `cleaner.py`)** — Pulls articles from 3 RSS feeds (TechCrunch, Crunchbase News, YC Blog) and Hacker News, stripping HTML noise and tracking params (`utm_*`, `ref`, etc.).
2. **Deduplicate (`deduplicator.py`)** — Drops exact URL duplicates and clusters stories covering the same event using headline similarity.
3. **Extract & Verify (`extractor.py`, `verifier.py`)** — Uses an LLM in JSON mode to classify stories into Fundraising, Talent Moves, Startups Hiring, or Company Spotlight. Source URLs are attached in Python, and a grounding check flags unverified names or numbers with `needs_review: true`.
4. **Build & Serve (`builder.py`, `storage.py`, `main.py`)** — Ranks items by signal, multi-source coverage, and recency, saves editions to SQLite, and exports `edition.md` and `edition.json`.

## Quick Start

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1   # Windows PowerShell
# source .venv/bin/activate  # macOS / Linux

pip install -r requirements.txt
cp .env.example .env
```

Add your API key to `.env`, then start the server:

```bash
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` to test the endpoints:

* `POST /editions/generate` — Run the pipeline and save a new edition to `data/`.
* `GET /editions/latest` — Fetch the latest saved edition from SQLite.

## Running Tests

Tests run completely offline using saved RSS/HTML fixtures (`tests/fixtures/`) and mocked LLM responses—no API key needed:

```bash
pytest -v
```

## Sample Outputs

Check `examples/edition.md` and `examples/edition.json` for outputs from an end-to-end run.