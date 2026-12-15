# Architecture
Modular monolith: React frontend → FastAPI API → ingestion → static analysis (parsers+resolver) →
PostgreSQL graph/profile store → NetworkX graph ops → optional LLM interpretation → UI.
Background analysis via Celery/Redis when `CELERY_ENABLED=true`, else in-process BackgroundTasks (same `run_analysis` code path, idempotent: prior files/dependencies are cleared and rebuilt per run).

Key invariant: **static analysis owns structural facts**. Parsers extract imports/symbols with line numbers;
the resolver maps specifiers to real repo files (RESOLVED/UNRESOLVED/AMBIGUOUS/EXTERNAL/DYNAMIC);
NetworkX computes reachability/centrality/components/impact. The AI layer never creates edges.
