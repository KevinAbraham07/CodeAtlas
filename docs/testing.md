# Testing
`backend/tests/test_analysis.py`: Python/JS/TS parser extraction, resolver (Python packages, JS relative/alias/external/unresolved), graph cycles+impact, ZIP traversal, GitHub URL/branch validation.
`backend/tests/test_api.py`: register → ZIP upload → job completed → statistics → file profile evidence → dependents → impact → graph → chat citations → cross-user 404 → report → delete; traversal upload 422; bad GitHub URL 422.
Run: `cd backend && python -m pytest tests -q` and `cd frontend && npm run build`.
Not yet covered (honest gaps): real GitHub clone integration (network-dependent; URL validation unit-tested), large-repo performance benchmark, browser E2E.
