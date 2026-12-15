# API (base `/api/v1`, OpenAPI at `/docs`)
Auth: `POST /auth/register|login|logout`, `GET /auth/me` (Bearer JWT).
Repos: `POST /repositories/github`, `POST /repositories/upload` (multipart ZIP), `GET /repositories`, `GET|DELETE /repositories/{id}`.
Analysis: `GET /repositories/{id}/analysis`, `POST /repositories/{id}/analyze`, `GET /jobs/{job_id}`, `GET /repositories/{id}/statistics`.
Files: `GET /repositories/{id}/files?search&language&page&page_size`, `GET .../files/{fid}`, `.../source`, `.../dependencies`, `.../dependents`, `POST .../impact`.
Graph: `GET .../graph?language&relationship_type&search&page&page_size`, `.../graph/neighborhood/{fid}?depth`, `.../graph/metrics`.
Chat: `POST .../chat {message,session_id?}`, `GET .../chat/sessions`, `GET /chat/sessions/{id}` — responses include `citations[]` with valid file paths + line ranges.
Reports: `GET`/`POST .../report`.

All repository-scoped endpoints enforce `user_id` ownership (404 for other users' repos).
