# Deployment
Docker Compose: pgvector Postgres, Redis, backend (`alembic upgrade head && uvicorn`), Celery worker, nginx-served frontend.
Managed equivalents: frontend on Vercel (`VITE_API_URL` = backend URL), backend+worker on Render/Railway with the same env vars,
managed Postgres (enable pgvector extension) + managed Redis. Set a strong `JWT_SECRET`, real `DATABASE_URL`/`REDIS_URL`,
`CELERY_ENABLED=true`, and AI keys only if enabling LLM providers. Persistent storage: mount `STORAGE_DIR` (shared between API and worker).
