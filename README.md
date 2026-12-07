# CampaignFlow AI

Marketing campaign automation and analytics demo for an entry-level software engineering / marketing operations portfolio.

## What works
Customer seed, CSV import, consent management, SQL segmentation, draft creation, personalized Jinja2 email preview, deterministic A/B allocation, simulated campaign execution, schedule, analytics, statistical test, CSV export for Power BI, optional LLM drafting and SendGrid sandbox validation. Local Docker uses PostgreSQL, Redis, Celery and Celery Beat; optional Kafka mirrors simulated events. Free cloud mode uses inline execution and manual due processing.

**All campaign delivery and engagement metrics are synthetic. No live email delivery is implemented.** The SendGrid integration only validates the sandbox payload. AI copy uses a clearly labeled template fallback without a key. The sample MJML file is illustrative (not used by the application). SQL and Python standard library replace Pandas and SciPy in the core runtime to reduce dependencies. Adobe Marketo, Amazon SES, embedded Power BI, paid production workers and genuine campaign attribution are not implemented.

## Windows quick start (recommended)
Prerequisites: Docker Desktop with Docker Compose, Node.js 22 LTS, Git. Extract this ZIP. Open PowerShell inside the `campaignflow-ai` directory (not inside backend).

```powershell
Copy-Item .env.example .env
# Optional: edit .env and choose a new ADMIN_TOKEN
# Start API, Postgres, Redis, worker and scheduler
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://localhost:8000/health
```

In a second PowerShell terminal, from repository root:

```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

Open http://localhost:5173. Sign in using the ADMIN_TOKEN from root `.env` (initial local default: `local-demo-change-me`). API docs: http://localhost:8000/docs. For Swagger Authorize, enter the token without the word Bearer. If port 8000 is already in use, stop the other service or update compose port, frontend API URL and health command as appropriate. Docker backend database persists in a named volume; `docker compose down` stops services, `docker compose down -v` **deletes demo data**.

## Lightweight local mode without Docker
From repository root, open PowerShell:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:ADMIN_TOKEN = 'local-demo-change-me'
$env:TASK_MODE = 'inline'
python -m uvicorn app.main:app --reload --port 8000
```

If PowerShell blocks activation, use `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` or run `.\.venv\Scripts\python.exe` directly. This mode uses a SQLite file, not PostgreSQL. Start the frontend as above. Use Process due campaigns for scheduled jobs.

## Five-minute demo
1. Overview -> Seed demo customers (300 synthetic rows, consent randomized deterministically).
2. Create campaign -> name `Winter Rewards`, Subject A `Hello {{name}}, explore our rewards`, Subject B `Your winter rewards are here`, body `Explore our rewards in {{city}}. Thank you for being part of our community.` Leave city empty and minimum spend zero for a larger A/B sample.
3. Preview audience, Save draft, Campaigns -> Run now. With Celery wait for completion and refresh.
4. Inspect results: personalized preview, variant counts and p-value; open Overview for the funnel. Export Power BI CSV.
5. Create another campaign and schedule a minute ahead; local Beat picks it up every 15 seconds. In cloud inline mode click Process due campaigns after the time arrives.
6. Try AI copy assistant. Without an API key the UI explicitly labels its template output. Optional sandbox validation button does not send a real email.

## Optional integrations
- AI: set `AI_API_KEY` and `AI_MODEL` in root `.env` (Docker) or environment (manual). `AI_BASE_URL` is configurable in backend environment; use a trusted OpenAI-compatible endpoint. In Docker the default endpoint is used unless you add this variable to compose. Costs may apply. Never submit private customer data to the AI assistant.
- SendGrid: set `SENDGRID_API_KEY` and `SENDGRID_FROM_EMAIL` for sandbox validation. No key is necessary for core simulation. The provider may reject the synthetic recipient or unverified sender; the UI reports the provider response status. No live delivery switch exists.
- Kafka: set `KAFKA_BOOTSTRAP=kafka:9092` in root `.env`, then run `docker compose --profile kafka up --build -d` and `docker compose logs -f consumer`. The optional mirror is best effort; wait until broker/consumer startup completes before running a new campaign. Kafka is not required for core analytics.
- Power BI: import exported `campaign-report.csv` with Get Data -> Text/CSV; build cards and a bar chart from the count and rate columns. Weighted rates should be calculated from summed numerators and denominators, not averaged row rates.
- MJML: `examples/promotion.mjml` is an optional design reference; actual preview uses a fixed inline-CSS Jinja2 HTML template.

## Tests
From repository root:

```powershell
cd backend
python -m pytest -q
cd ../frontend
npm install
npm run build
```

Use Python 3.12 and a virtual environment as shown above. GitHub Actions runs API tests and the Vite build on push or pull request.

## GitHub
Create an empty GitHub repository called `campaignflow-ai` (do not initialize with README). From project root:

```powershell
git init
git add .
git status
git commit -m "Build CampaignFlow AI marketing automation platform"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/campaignflow-ai.git
git push -u origin main
```

Before pushing, verify `git status` does not list `.env`, `.env.local`, database files, or `node_modules`. Commit `.env.example` only. If npm generated `package-lock.json`, commit it.

## Deploy backend on Render
Option A: New -> Blueprint -> connect GitHub repository, select `render.yaml`. Review the free plan and database lifetime; change plans if necessary. Set CORS_ORIGINS initially to `http://localhost:5173` and later to your exact Vercel URL. AI_API_KEY can be added later in the Render dashboard.

Option B (manual): create a Render PostgreSQL database and a Docker Web Service from GitHub. Set Dockerfile path `./backend/Dockerfile`, Docker build context `./backend` (root directory remains repository root), health check `/health`. Environment variables:

| Key | Value |
|---|---|
| DATABASE_URL | Internal database URL from Render Postgres |
| ADMIN_TOKEN | strong random private value, use Render generate or your password manager |
| TASK_MODE | inline |
| CORS_ORIGINS | exact frontend origin e.g. `https://your-project.vercel.app` |
| AI_API_KEY / SENDGRID_API_KEY / SENDGRID_FROM_EMAIL | optional backend-only secrets |

Copy backend URL, e.g. `https://your-api.onrender.com`. Check `/health` and `/docs`. No live sending, no automatic schedule in inline mode. Free services may sleep and free database may expire; check the current dashboard. See https://render.com/docs/free and https://render.com/docs/docker.

## Deploy frontend on Vercel
New Project -> import your GitHub repo -> Root Directory `frontend` -> Framework Vite -> set `VITE_API_URL` to Render base URL (no `/api` suffix) -> Deploy. Set the exact Vercel production origin in Render CORS_ORIGINS and redeploy Render if required. If frontend env changes, redeploy Vercel. Sign in using the private Render ADMIN_TOKEN (never expose as a VITE_* variable). API and UI are separate. Vercel preview domains require explicit CORS entries. See https://vercel.com/docs/frameworks/frontend/vite.

## Troubleshooting
- `401`: use the same operator token as the backend. Sign out and sign back in if it changed.
- Network/CORS: check API `/health`, exact protocol and origin, VITE_API_URL and rebuild Vite after changes.
- Queued campaign: `docker compose logs worker beat api` and `docker compose ps`. For inline mode, click Process due campaigns.
- Render cold start: free API may be sleeping; retry after the health endpoint responds.
- Database schema changes: demo creates tables automatically; use proper migrations for future versions.

## Portfolio description (only claim what you have actually run)
Built a full-stack marketing automation prototype using React, FastAPI, SQLAlchemy, PostgreSQL and Celery/Redis. Implemented consent-aware audience segmentation, personalized HTML previews, simulated A/B campaigns, statistical evaluation, and CSV analytics export. Designed Dockerized local deployment and separate Vercel/Render hosting configurations. Optional Kafka event mirroring and LLM copy generation are configurable.

See [architecture and limitations](docs/architecture.md). No affiliation with Accenture or its customers is implied.
