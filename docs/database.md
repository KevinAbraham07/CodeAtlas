# Database
SQLAlchemy 2 models in `backend/app/models.py` implement the spec tables: users, repositories,
analysis_jobs, files (unique repo+path), file_profiles, dependencies (unique edge, nullable target for
unresolved/external rows with `raw_specifier` preserved), code_chunks (pgvector VECTOR(256) on Postgres,
JSON fallback on SQLite via `VectorType`), chat_sessions, chat_messages. Cascading deletes throughout.

Migrations: `backend/alembic/` — run `alembic upgrade head` with `DATABASE_URL` set (Docker backend does this).
The initial migration builds tables from model metadata to avoid drift between models and migration.
For local SQLite evaluation the app also runs idempotent `create_all` at startup. Never treat that as
the production migration path; use Alembic + managed Postgres in production.
