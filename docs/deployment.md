# Deployment
Docker Compose: pgvector Postgres, Redis, backend (`alembic upgrade head && uvicorn`), Celery worker, nginx-served frontend.
**Verified locally (2026-12-20):** fresh-volume `alembic upgrade head` to `002`, backend `/health` OK,
Celery worker ready (both tasks), and an end-to-end GitHub import (clone → analyse → completed)
through the worker. Migrations create the `vector` extension automatically on Postgres and are
idempotent for the consent/usage columns.

## Free tier: Vercel + Render + Neon (no credit card)
Render free has **no background workers** and **no persistent disks**: web services spin down
after 15 idle minutes (waking takes ~1 min) and lose local files on every restart. The app is
designed for this: set `CELERY_ENABLED=false` (in-process detached dispatch, no Redis needed),
use **Neon free Postgres** (pgvector supported, no 30-day expiry like Render's free Postgres)
as `DATABASE_URL`, and GitHub repo sources are **lazily re-cloned** when files were wiped by a
spin-down (source endpoint + re-analyse handle this transparently). Profiles/graph/chat data
persist in Postgres; only the clone cache is ephemeral.

1. **Neon**: create a project, enable pgvector (the app's migrations also create it),
   copy the connection string → `postgresql+psycopg://…` (keep `?sslmode=require` if present).
2. **Render**: New Web Service from this repo (or apply `render.yaml`), runtime Docker
   (`./backend/Dockerfile`), health check `/health`. Env: `DATABASE_URL` (Neon), `JWT_SECRET`
   (generated), `AI_PROVIDER=groq`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `CELERY_ENABLED=false`,
   `AI_PROFILE_WORKERS=2`, `STORAGE_DIR=/tmp/codeatlas-repos`, and after deploying the frontend
   set `CORS_ORIGINS=https://<your-vercel-domain>`.
3. **Vercel**: import the repo, Root Directory `frontend`, env `VITE_API_URL=https://<your-render-service>.onrender.com`,
   deploy. Then set the Render `CORS_ORIGINS` to the Vercel domain and redeploy/restart the backend.

Managed equivalents: frontend on Vercel (`VITE_API_URL` = backend URL, set at build time),
backend+worker on Render/Railway with the same env vars, managed Postgres with the pgvector
extension available + managed Redis. Set a strong `JWT_SECRET`, real `DATABASE_URL`/`REDIS_URL`,
`CELERY_ENABLED=true`, `CORS_ORIGINS=https://<your-frontend-domain>`, and AI keys
(`AI_PROVIDER=groq`, `GROQ_API_KEY`, `GEMINI_API_KEY` for embeddings) only if enabling providers.
Persistent storage: mount `STORAGE_DIR` (shared between API and worker) — repo source trees live there.

Single-VM quickstart: copy `.env.example` → `.env`, fill secrets, `docker compose up -d --build`,
put Caddy/Nginx with HTTPS in front of ports 8000/5173. Health check: `GET /health`.
