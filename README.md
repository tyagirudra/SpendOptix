# SpendOptix

SpendOptix is a FastAPI inventory explorer and campaign-planning prototype for
Indian digital advertising. It separates evidence-backed planning decisions
from exploratory records and an isolated fictional demo workflow.

## What the project demonstrates

- Filter inventory by environment, format, geography, language, audience
  segment, quality, eligibility, and supplied or estimated CPM.
- Inspect source records, provenance, data-quality limitations, and why filters
  return no results.
- See source-record counts separately from candidate canonical-entity counts.
- Explore unverified source records without treating them as confirmed campaign
  matches or changing planning eligibility.
- Switch to a separate synthetic demo dataset to demonstrate brief
  interpretation, filtering, budget planning, and labeled CSV export.
- Keep a browser-local shortlist of real or demo records.
- Interpret campaign briefs with Gemini when configured, or the deterministic
  local parser otherwise. Suggestions must be reviewed before they are applied.

## Evidence and data-integrity safeguards

The supplied source file, `data/raw/inventory.csv`, contains 30 records and
four columns: property name, type, CPM, and `monthly_users`. The existing
transformation groups those into 26 candidate entities. Neither a source CPM
nor a source label is treated as independently verified.

All 30 real source rows remain separate and auditable. The app does not infer
audience demographics, geography, language targeting, premium classification,
advertising eligibility, or unique reach. Audience overlap is unmeasured.
Planning eligibility continues to require the existing eligibility flag,
Eligible/Conditional advertising status, and a positive Verified/Estimated
CPM. The synthetic demo dataset is served by separate APIs and is never added
to real inventory counts, exports, or planning results.

See [docs/methodology.md](docs/methodology.md) for field definitions, data
limitations, scoring, demo assumptions, and the zero-results evidence model.

## Architecture

- `app/main.py` defines the FastAPI application and real, exploratory, demo,
  AI, and export APIs.
- `app/data.py` transforms the supplied real CSV into
  `data/processed/inventory.json`.
- `app/demo_data.py` validates and labels the separate fictional demo records
  in `data/demo/inventory.json`.
- `app/ai.py` contains Gemini integration, the deterministic local parser, and
  filter validation.
- `app/static/` contains the existing HTML/CSS/JavaScript interface and the
  localStorage shortlist helper.
- `tests/` contains API, data-integrity, AI/planning, and shortlist tests.

## Requirements and local setup

Python 3.10 or newer is required. Node.js is only needed to run the focused
shortlist JavaScript tests.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m app.data
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open <http://localhost:8000>. On Windows PowerShell, activate the environment
with `.\.venv\Scripts\Activate.ps1`. `run.sh` and `run.ps1` are also provided.

## Gemini configuration

Copy `.env.example` to `.env`, then set `GEMINI_API_KEY` using a key from
[Google AI Studio](https://aistudio.google.com/apikey). Keep `.env` private; it
is excluded from Git and Docker build context. Set `SPENDOPTIX_AI_PROVIDER` to
`gemini` and `GEMINI_MODEL` to a model available to your Google AI Studio
account. Without a configured key, use `SPENDOPTIX_AI_PROVIDER=mock` for the
deterministic local parser. The active provider is shown in the app and at
`/api/ai/status`.

When Gemini is selected, the campaign brief is sent to Google's Gemini API for
interpretation; the synthetic demo records themselves are not sent to Gemini.
The response is a filter proposal and is not applied until the user reviews
and accepts it. Never put API keys in frontend code, source control, or a ZIP.

## Synthetic demo workflow

Select **Synthetic demo** or choose **Load synthetic demo sample**. The sample
brief is:

> Reach women aged 25–34 in metro cities across India, using Hindi and English
> premium video inventory, with a maximum CPM of ₹250. Prioritize OTT and CTV
> environments.

Review the proposed filters, apply them explicitly, and then inspect the
fictional records or generate a demo-only budget scenario. Every demo row,
audience segment, price, quality tier, and eligibility value is a synthetic
assumption. The interface and CSV label this clearly. Demo audience values are
shown only per record; unique reach is never summed because overlap is
unmeasured.

The real inventory and exploratory candidate endpoints are unchanged by demo
requests. Switching between real and demo modes preserves each mode's filter
state. The shortlist is stored only in the current browser's localStorage and
is not sent to the server.

## API overview

Real inventory and planning:

- `GET /api/health`
- `GET /api/options`
- `GET /api/inventory`
- `GET /api/candidates` — separate exploratory source records
- `GET /api/inventory/{item_id}`
- `GET /api/export`
- `POST /api/ai/parse`
- `POST /api/ai/analyze`
- `POST /api/ai/plan`
- `GET /api/ai/status`

Isolated synthetic demo:

- `GET /api/demo/options`
- `GET /api/demo/inventory`
- `POST /api/demo/analyze`
- `POST /api/demo/plan`
- `GET /api/demo/export`

Zero-results responses include exact-match, planning-eligibility, known
source-value mismatch, and missing-evidence counts. A record can contribute to
more than one evidence-gap count. Those counts never alter filters or
eligibility.

## Tests and checks

```bash
python -m pytest -q
node --test tests/test_shortlist_store.cjs
node --check app/static/app.js
```

## GitHub and Render deployment

The project repository is <https://github.com/tyagirudra/SpendOptix>. After
reviewing the local changes and confirming `.env` is not staged, push from the
project directory:

```bash
git status --short
git add README.md docs/methodology.md Dockerfile .dockerignore \
  app/main.py app/demo_data.py app/static/app.js app/static/index.html \
  app/static/style.css app/static/shortlist_store.js data/demo/inventory.json \
  tests/test_demo.py tests/test_quality_api.py tests/test_shortlist_store.cjs
git commit -m "Add isolated demo planning and shortlist"
git push origin main
```

Render can redeploy the connected GitHub branch automatically after the push.
For a new native Python web service, connect the repository and configure:

- **Build command:** `pip install -r requirements.txt && python -m app.data`
- **Start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health check path:** `/api/health`
- **Environment:** `SPENDOPTIX_AI_PROVIDER=gemini`, `GEMINI_API_KEY` as a
  Render secret, and `GEMINI_MODEL` set to an available model. Use
  `SPENDOPTIX_AI_PROVIDER=mock` if Gemini is not configured.

Render provides `PORT`; do not hardcode it in the start command. After deploy,
check `/api/health`, `/api/demo/inventory`, and the dashboard. The existing
service URL supplied for this project is
<https://spendoptix.onrender.com/>.

For Docker, `.dockerignore` excludes local credentials, virtual environments,
build artifacts, and archives. Build with `docker build -t spendoptix .`; run
locally with `docker run --rm -p 8000:8000 --env-file .env spendoptix`.
