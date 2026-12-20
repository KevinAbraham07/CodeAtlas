# CodeAtlas

**Live demo:** https://code-atlas28.vercel.app · API: https://codeatlas-api-419l.onrender.com (free tier — first load after idle may take ~1 minute while the backend wakes)

AI-powered codebase intelligence: deterministic static analysis builds a file dependency graph for
Python / JavaScript / TypeScript repositories; LLMs (optional) only interpret already-extracted facts.

## Quick start (local, no Postgres needed)
```bash
cp .env.example .env   # defaults: SQLite, AI_PROVIDER=none
cd backend && pip install -r requirements.txt
python run.py --reload   # scoped-reload dev launcher: http://localhost:8000/docs
# NOTE: never use plain `uvicorn --reload` from backend/ — watching the whole
# folder makes the reloader restart the worker mid-analysis (data/ clones and
# *.db-wal churn). run.py scopes reload to app/ only. Opening
# http://localhost:8000/ shows service info; /docs is the API reference.
cd ../frontend && npm install && npm run dev # http://localhost:5173
```
Register, import a GitHub URL or ZIP on the landing page, wait for analysis, then explore:
dashboard/explorer, dependency graph, impact analysis, grounded assistant, architecture report.

## Docker (Postgres+pgvector, Redis, worker, frontend)
```bash
cp .env.example .env   # set a real JWT_SECRET; set DATABASE_URL only for non-docker use
docker compose up --build
```
Backend runs `alembic upgrade head` then uvicorn; a Celery worker consumes analysis jobs from Redis.

## Live deployment (free tier)
Frontend on Vercel (`frontend/`, `VITE_API_URL` = backend URL), backend on Render
(`render.yaml` blueprint, Docker), database on Neon Postgres with pgvector.
Render's free tier has no background workers, so the API runs jobs in-process
(`CELERY_ENABLED=false`); cloned sources lost on spin-down are lazily re-cloned
for GitHub repos. See `docs/deployment.md` for the step-by-step.

## Environment variables
See `.env.example`: `DATABASE_URL`, `REDIS_URL`, `CELERY_ENABLED`, `JWT_SECRET`, `STORAGE_DIR`,
`AI_PROVIDER` (`none|groq|openai|gemini|fake`), `AI_EMBEDDING_PROVIDER` (`auto|gemini|openai|local`),
provider keys/models, upload limits, `CORS_ORIGINS`, `VITE_API_URL`.

Without an AI key everything still works: profiles are generated deterministically from AST/symbols
with line evidence, and retrieval uses local hashing embeddings. Set `AI_PROVIDER=groq` (recommended,
free tier — `openai/gpt-oss-20b` by default, strict structured outputs) plus `GROQ_API_KEY`, or
`openai|gemini`, to let the provider rewrite profiles/answers — validated with Pydantic,
evidence-checked against real symbols, cached by content hash, and falling back deterministically
on any failure. See `docs/ai-engine.md`. `AI_PROVIDER=fake` runs the full pipeline offline for tests/demos.

## Testing
```bash
cd backend && python -m pytest tests -q        # parsers, resolver, graph, security, full ZIP flow
cd frontend && npm run build                   # type-check + production build
```

## Docs
`docs/architecture.md`, `docs/api.md`, `docs/database.md`, `docs/static-analysis.md`,
`docs/security.md`, `docs/testing.md`, `docs/deployment.md`

## Known deviations / limitations
- JS/TS parsing uses a line-aware lexical extractor instead of tree-sitter (portability on Windows);
  covers ESM/CJS/require/dynamic/re-exports/type-only. Complex computed imports become DYNAMIC/unresolved, never fabricated.
- `code_chunks.embedding` is pgvector `VECTOR(768)` on PostgreSQL (indexed cosine ordering), JSON fallback on SQLite with in-process cosine (fine for MVP scale).
- Alembic initial migration creates schema from SQLAlchemy metadata; production boot also `create_all` (idempotent) — see docs/database.md.
- Auth tokens are stateless JWTs (logout = client discards token; no server blocklist in MVP).

## License
MIT — see [LICENSE](LICENSE).
