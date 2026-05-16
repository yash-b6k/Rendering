# Conversational SHL Assessment Recommender

FastAPI service for the SHL AI Intern take-home assignment.

## What it does

- `GET /health` returns `{ "status": "ok" }`.
- `POST /chat` accepts a stateless message history and returns exactly:
  - `reply`
  - `recommendations`
  - `end_of_conversation`
- Clarifies vague requests before recommending.
- Recommends 1-10 catalog-only assessments when enough context is available.
- Refines recommendations using the full conversation history.
- Compares assessments only from scraped catalog fields.
- Refuses off-topic and prompt-injection requests.

## Local setup

```bash
python -m venv .venv
. .venv/Scripts/activate  # Windows
# source .venv/bin/activate  # macOS/Linux
pip install -r requirements.txt
python scripts/scrape_shl_catalog.py
uvicorn app.main:app --reload
```

The bootstrap catalog is only for smoke testing. For final submission, run the scraper and confirm `data/catalog.json` contains the full Individual Test Solutions catalog.

## Smoke test

```bash
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hiring a mid-level Java developer who works with stakeholders. Add personality too."}]}'
```

## Deploy on Render

- Build command: `pip install -r requirements.txt && python scripts/scrape_shl_catalog.py`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health endpoint: `/health`

If the hosting build cannot scrape due to network restrictions, run the scraper locally, commit `data/catalog.json`, and deploy again.
