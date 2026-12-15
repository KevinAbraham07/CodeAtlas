# Security
JWT auth (PBKDF2 password hashing), per-repo ownership checks on every endpoint, in-memory rate limiting
on auth/import/chat. ZIP: extension+size caps, expanded-size and file-count caps, `..`/absolute/drive/symlink
rejection, resolved-path containment, single-root unwrapping. GitHub: strict URL/branch validation,
`git clone` via argv list (no shell), tokens server-side only. Uploaded code is never executed.
Secrets: high-confidence patterns redacted before source is sent to LLM providers or returned by the
source endpoint. Repository content is delimited as untrusted data in LLM prompts (prompt-injection hygiene);
answers must cite retrieved chunks or admit insufficient evidence. Rate limits are per-process (move to
Redis-backed limiter in multi-instance production).
