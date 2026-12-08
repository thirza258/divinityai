# Architecture Audit — Phase 1 Baseline

Date: 2026-12-07

This audit was completed before adding the new platform modules. It records
what existed, what was preserved, what was changed, and why.

## 1. What existed

### Backend

- Django 5.2 / DRF 3.17 project in `backend/backend`.
- Apps: `accounts`, `chroma`, `corpus`, `generation`, `knowledge`, `library`,
  `qa`, `retrieval`, `router`, `utilities`, plus the `evaluation` package.
- Retrieval pipeline: Ollama embeddings → ChromaDB dense retrieval + BM25,
  RRF fusion, optional cross-encoder reranking, Arabic phrase promotion and
  diversification (`retrieval/orchestrator.py`).
- Grounded generation: OpenRouter-compatible providers, citation verification,
  claim-level verification, contradiction detection and fatwa boundary checks
  (`qa/`, `generation/`).
- Provenance-aware knowledge models and dataset registry (`knowledge/`),
  Quran/Hadith/Tafsir public explorer APIs, bookmarks and progress
  (`library/`), zakat and inheritance calculation modules (`utilities/`).
- Session-cookie authentication, conversations, memories, paginated history.
- SQLite by default, PostgreSQL via `DATABASE_URL`.
- A versioned retrieval evaluation runner (`evaluation/`).

### Frontend

- React 19 + Vite + Tailwind.
- Static landing page (`index.html`), React chat (`chat.html`), React library
  (`library.html`), static salah page and legal pages.
- Shared API helper with CSRF token handling, account dialog and tests using
  Vitest + Testing Library.

### Deployment

- Docker Compose: backend, Vite dev server, nginx reverse proxy.
- ChromaDB and Ollama assumed to run on the host and reached through
  `host.docker.internal`.
- GitHub Actions ran backend and frontend tests and a compose smoke test.

## 2. Critical findings

| Area | Finding | Resolution |
|---|---|---|
| Authentication | No email verification, password reset or session revocation. | Added token-based email verification and reset, DB-session listing/revocation, account deletion with password confirmation. |
| Authorization | Conversations/memories/libraries were owner-filtered, but new private domains needed the same review. | Research workspaces hide private objects (404) and allow shared read-only access; learning data is always owner-scoped. |
| API contract | No schema, inconsistent error metadata, no request correlation. | Added request IDs, a shared exception handler, `/api/v1/docs/`, `/api/v1/schema/`, and versioned health/readiness. |
| Deployment | Compose ran `runserver` and the Vite dev server; no health check; static admin assets served by the dev server. | Backend now runs Gunicorn + WhiteNoise; migrations and collectstatic run on start; compose has a health check. |
| Observability | Text logs only; no latency or token/cost records. | Structured JSON request logs with request IDs and durations; `LLMUsage` records tokens, cost, model, latency and errors. |
| Testing | Strong QA/retrieval tests; no auth-security, research, learning or utility coverage. | Added 66 backend tests and 19 frontend tests (plus existing suites). |
| Secrets | `DEBUG` defaulted to true and the secret key had a production-looking fallback. | Production is the default; missing `SECRET_KEY`/`ALLOWED_HOSTS` fail closed. |
| Dependencies | Unpinned new platform libraries. | New dependencies are range-pinned in `requirements.txt`; CI builds the image before testing. |
| Data governance | Dataset registry existed; no admin review dashboard for new modules. | Research/learning admin registrations expose evidence, reports, reviewed quizzes and attempts to staff. |

## 3. Architectural decisions

- **Keep the modular monolith.** The Django project is split by domain app
  rather than microservices. This matches the current scale and keeps
  transactions and provenance joins simple.
- **Add `core` and `analytics`.** Cross-cutting middleware, permissions,
  pagination, error handling and telemetry live outside domain apps.
- **Extend the existing knowledge schema.** No destructive rewrite of
  `knowledge/`; research sources reference canonical keys and copy excerpts
  with provenance, never mutate canonical text.
- **New apps for research and learning.** Both depend on existing retrieval
  and knowledge APIs rather than duplicating them.
- **Background research without a new broker.** A bounded worker thread runs
  approved tasks and persists every step. Celery/Redis remain the scale-up
  path; `RESEARCH_RUN_INLINE` supports tests and CLI runs.
- **API versioning.** New routes live under `/api/v1/`; legacy `/api/chroma`
  and `/api/generate` debug routes remain for compatibility but are not part
  of the documented public contract.

## 4. Performance notes

- Health and readiness are dependency-free or DB-only; the detailed health
  endpoint still probes Ollama/Chroma on demand.
- Quran metadata and root-occurrence scans are cached.
- Research comparison and retrieval are explicitly user-initiated and capped.
- Private responses are never cached across users; caches are keyed by
  dataset/root and contain source metadata only.

## 5. Migration strategy

1. Add migrations for new fields/apps; never rewrite existing source tables.
2. Seed reviewed learning content through a data migration, idempotently.
3. Run research/learning in parallel with existing chat and library routes.
4. Keep the existing API response shapes for chat/library; new endpoints use
   documented request/response schemas and request IDs.
5. Move to PostgreSQL and a hosted worker when concurrent research or
   ingestion exceeds the modular monolith's limits.

## 6. Verification

- `python manage.py check` — no issues.
- `makemigrations --check --dry-run` — clean.
- Backend test suite passes including the new coverage.
- Frontend tests and production build pass.