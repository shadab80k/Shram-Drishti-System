# Live Demo Deployment Guide — Shram-Drishti AI

Goal: a portfolio-ready live link — backend on Railway/Render, frontend on Vercel —
using the **free tiers**. The demo data is synthetic, so nothing sensitive ships.

> Reminder: the deployed demo uses demo tokens and synthetic data only. Keep
> `EXTERNAL_AI_ENABLED=false` (it is the default and the app refuses external modes anyway).

---

## 1. Backend → Railway (or Render)

### Railway

1. Push the repo to GitHub.
2. New Project → **Deploy from GitHub repo**.
3. Settings:
   - **Root Directory**: `/` (the app expects repo-root-relative `./data` paths)
   - **Start command**: `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Build command**: `pip install .`
   - Python 3.13 (Railway picks it from `pyproject.toml`).
4. Generate + seed the demo data once (Railway → your service → shell):
   ```bash
   python scripts/dev/bootstrap.py --reset
   ```
   Attach a small persistent volume mounted at `/app/data` (or wherever you run from) so the
   SQLite DB and storage survive restarts. If you skip the volume, re-run bootstrap after
   each redeploy — that is acceptable for a demo.
5. Note the public URL, e.g. `https://shram-drishti-api.up.railway.app`.

### Render (alternative)

- Web Service → repo, **Root directory** `.` — same start command, build `pip install .`.
- Free tier sleeps on idle; first request is slow — mention that in your portfolio notes.

### Environment variables

```
APP_ENV=dev
AI_MODE=mock
EXTERNAL_AI_ENABLED=false
CORS_ORIGINS=https://your-frontend.vercel.app
```
(Add the Vercel preview URLs too if you want previews to work.)

---

## 2. Frontend → Vercel

1. Import the repo into Vercel.
2. **Root Directory**: `frontend`
3. Framework preset: Next.js (auto-detected).
4. Environment variable:
   - `NEXT_PUBLIC_API_URL = https://shram-drishti-api.up.railway.app/api/v1`
5. Deploy.

The dashboard is a pure client-side consumer of the API — no server-side data fetching —
so only `NEXT_PUBLIC_API_URL` matters.

---

## 3. Post-deploy checklist

```bash
# health
curl https://<api>/api/v1/health
curl https://<api>/api/v1/health/ready
# data present
curl -H "Authorization: Bearer inspector-token-1" https://<api>/api/v1/metrics
# audit chain
curl -H "Authorization: Bearer auditor-token-1" https://<api>/api/v1/audit/verify
```

Then in the browser:
- Overview loads KPIs and charts (not zeros).
- EST-0005 detail shows factor decomposition.
- A finding detail page shows evidence images (auth fetches the page PNG — verify CORS
  is allowing the Vercel origin).
- Record a decision → Audit Trail shows the new chain entry and `intact: true`.

## 4. Portfolio presentation tips

- Put the live link **and** the one-command local bootstrap in the README side by side:
  recruiters who run things locally are already impressed.
- Link `evaluation/reports/report.md` and the charts directly from the repo README.
- Show the §35 contract screenshot (finding detail page) — it's the whole product in one frame.
- State the honest positioning up front: production-architected reference implementation,
  synthetic data, external AI disabled — reviewers trust what doesn't overclaim.
