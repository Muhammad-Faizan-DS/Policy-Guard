# Local API guide

The v3 FastAPI service listens on `127.0.0.1:8765`; its interactive OpenAPI page is `/docs`. All business endpoints use `/api/v1`. The OpenAPI schema served by the running application is authoritative for exact request/response fields.

## Session and access rules

- `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, and `POST /api/v1/auth/logout` manage the browser session. Sessions are cookie based; they are not API keys.
- Business data is restricted by live organization membership, role, contract party and explicit assignment. Knowing an identifier does not grant access. Unauthorized and revoked users are denied when records/jobs/citations are read again.
- Mutations require the session's CSRF header and an allowed loopback origin. Keep the cookie in the browser; do not copy credentials into scripts or logs.
- Cloud use has separate operator, organization, party and document consent gates. The default is cloud disabled. The prototype is not a public production API.

## Endpoint groups

| Workflow | Route examples |
| --- | --- |
| Organizations, profiles, staff and memberships | `GET/POST /organizations`, `GET/PUT /organizations/{id}/profile`, office, employee and membership routes |
| Contracts and parties | `GET/POST /contracts`, `GET /contracts/{id}`, party acceptance/consent and assignment routes |
| Registration evidence | `/organizations/{id}/registration-evidence` upload, original download and manual review |
| Documents and immutable versions | `POST /contracts/{id}/documents`, list documents, original/version/source reads, and reindex |
| Search and jobs | `POST /contracts/{id}/search`; authorized job read, cancel, resume and persisted SSE events at `/jobs/{id}/events` |
| Audit | `GET/POST /contracts/{id}/versions`, `POST /contracts/{id}/audits`, audit list/detail |
| Review and decisions | `GET /versions/{id}/review`, decision creation, approval request and party approval |
| Revision | `POST /versions/{id}/revisions` creates a queued job; adopt a reviewed revision at `/revisions/{id}/adopt` |
| Exports | `GET /versions/{id}/exports/{format}` for authorized formats on that exact version |
| Contract chat | `POST /contracts/{id}/chat/jobs`, scoped history and standard authorized job status/events |

Use the route docs for exact bodies, status codes, upload limits and response models. Most job-creating actions return `202`; poll the returned job ID or subscribe to its persisted event stream. This overview intentionally omits any private demo password or token.
