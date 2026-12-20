# Deployment
Docker Compose: pgvector Postgres, Redis, backend (`alembic upgrade head && uvicorn`), Celery worker, nginx-served frontend.
**Verified locally (2026-12-20):** fresh-volume `alembic upgrade head` to `002`, backend `/health` OK,
Celery worker ready (both tasks), and an end-to-end GitHub import (clone → analyse → completed)
through the worker. Migrations create the `vector` extension automatically on Postgres and are
idempotent for the consent/usage columns.

Managed equivalents: frontend on Vercel (`VITE_API_URL` = backend URL, set at build time),
backend+worker on Render/Railway with the same env vars, managed Postgres with the pgvector
extension available + managed Redis. Set a strong `JWT_SECRET`, real `DATABASE_URL`/`REDIS_URL`,
`CELERY_ENABLED=true`, `CORS_ORIGINS=https://<your-frontend-domain>`, and AI keys
(`AI_PROVIDER=groq`, `GROQ_API_KEY`, `GEMINI_API_KEY` for embeddings) only if enabling providers.
Persistent storage: mount `STORAGE_DIR` (shared between API and worker) — repo source trees live there.

Single-VM quickstart: copy `.env.example` → `.env`, fill secrets, `docker compose up -d --build`,
put Caddy/Nginx with HTTPS in front of ports 8000/5173. Health check: `GET /health`.
