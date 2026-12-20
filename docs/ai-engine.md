# AI Engine

Provider abstraction in `backend/app/analysis/ai.py`. The LLM never creates dependencies;
it only interprets parser/graph facts. Every failure path falls back to deterministic profiles
and local hashing embeddings, and analysis still completes.

## Providers (`AI_PROVIDER`)
| Provider | Transport | Default model | Structured output |
|---|---|---|---|
| `groq` (recommended) | `https://api.groq.com/openai/v1` (OpenAI-compatible) | `openai/gpt-oss-20b` profiles, `GROQ_CHAT_MODEL` for chat | Strict JSON-schema mode (gpt-oss-20b/120b support it) |
| `openai` | OpenAI API | `gpt-4o-mini` | Strict JSON-schema |
| `gemini` | Gemini API | `gemini-1.5-flash` | JSON mode + Pydantic validation |
| `fake` | Offline deterministic stub | — | Tests/demos only |
| `none` (default) | — | — | Deterministic fallback profiles |

Groq has no embeddings endpoint. Embeddings are configured independently via
`AI_EMBEDDING_PROVIDER` (`auto` default): Gemini `gemini-embedding-001` (free tier,
768-dim, batchEmbedContents, manually normalized) when `GEMINI_API_KEY` is set, else OpenAI
(`OPENAI_EMBED_MODEL`), else local 256-dim hashing. Chunk and query embeddings always use the
same embedder (query uses the RETRIEVAL_QUERY task type); cosine returns 0 on dimension mismatch.
On PostgreSQL the `code_chunks.embedding` column is `VECTOR(768)` (migration 002); on SQLite it
is JSON and chat falls back to an in-process scan.

Per-repository consent: `llm_enabled` (import-time checkbox, `AI: On/Off` toggle in the repo
header, `PATCH /repositories/{id}/settings`). When off, profiles/chat/report use no LLM and
embeddings are forced local. Usage is accounted in-process (provider-reported tokens where
available, chars/4 estimate otherwise) and persisted per repo (`llm_calls_total`,
`llm_tokens_total`, surfaced in statistics/report and the Report screen).

## Configuration
Copy `.env.example` to `.env` (repo root or `backend/.env` both load) and set e.g.:
```
AI_PROVIDER=groq
GROQ_API_KEY=<your-groq-key>
GROQ_MODEL=openai/gpt-oss-20b
GROQ_CHAT_MODEL=openai/gpt-oss-120b
```
Real environment variables take precedence over `.env`. Check status anytime at
`GET /api/v1/ai/status` (shows provider/models, never keys).

## Profile generation (v2 prompt)
1. Graph built first (existing pipeline). Profiles generated in dependency order
   (condensation topological order, leaves first) so explanations can reference what
   dependencies actually do.
2. Context per file: symbol list, resolved deps, dependents, dependency purposes,
   symbol-sliced source (12k char budget) between untrusted-data delimiters.
3. Output validated: evidence symbols must exist in the parser output and line ranges
   are clamped to real symbol spans; hallucinated evidence is dropped.
4. Cached across re-analyses by `content_hash + llm:{provider}:{model}:{prompt_version}`
   — unchanged files are never re-billed. `AI_MAX_FILES` caps LLM calls per analysis
   (0 = unlimited); files beyond the cap use deterministic profiles (`deterministic-cap`).
5. `generation_method` records provenance: `deterministic`, `deterministic-fallback`,
   `llm:groq:openai/gpt-oss-20b:v2`, `…-cached`, `deterministic-cap`, `failed`, `skipped-large`.

Retry policy: up to `AI_MAX_RETRIES` attempts with exponential backoff honouring
`Retry-After` on 429/5xx and network errors. Exhaustion → deterministic fallback for that file.

## Speed knobs
Profile generation runs in parallel (`AI_PROFILE_WORKERS`, default 4), with `reasoning_effort=low`
for GPT-OSS models, a 6000-char context budget (`AI_CONTEXT_CHARS`), and only
`AI_PROFILE_RETRIES` (default 2) attempts per file before fallback. A circuit breaker stops
LLM calls for the rest of a job after 5 consecutive provider failures (remaining files finish
deterministically as `deterministic-circuit`). Set `GROQ_RPM`/`GROQ_TPM` from your Groq
console limits to pace requests proactively instead of reacting to 429s. Avoid running two
analyses concurrently against the same API key — they share one quota.

## Chat
Hybrid retrieval (embedding cosine + identifier-overlap boost) over symbol-window chunks,
deterministic graph answers for dependency questions, last-6-turn history, and path
validation: if the model's answer mentions a file path that wasn't retrieved, the answer
is discarded in favour of the grounded template. Citations are computed server-side from
retrieved chunks, never from model output.

## Report overview
`POST /repositories/{id}/report/generate` rewrites only the overview prose (and hotspot
notes) via the chat model, validated against the deterministic stats — hotspot notes must
mention actual hotspots. Numbers always come from the graph; any failure falls back to the
templated overview. `GET /report` stays deterministic and instant.

## Testing
`AI_PROVIDER=fake` exercises the full pipeline offline. `backend/tests/test_ai.py` covers
fake-provider profiles, evidence hallucination dropping/clamping, 429 retry behaviour
(mock transport), unconfigured-Groq detection, and answer-path validation.
