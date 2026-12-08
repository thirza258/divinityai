# Phase 1 — Foundation & Engineering Quality

## Modules

| Module | Purpose |
|---|---|
| `core/` | Request IDs, structured logging, exception metadata, permissions, pagination, response envelope, liveness/readiness/version. |
| `analytics/` | `LLMUsage` telemetry, staff-only usage summary and recent-call API. |
| `accounts/` | Registration, email verification, password reset, session list/revocation, account deletion, ownership-filtered conversations/memories. |

## API versioning and documentation

All platform endpoints are under `/api/v1/`.

- `GET /api/v1/health/` — liveness, no dependency checks.
- `GET /api/v1/ready/` — database readiness, 503 when not ready.
- `GET /api/v1/version/` — version and API generation.
- `GET /api/v1/schema/` — OpenAPI schema (drf-spectacular).
- `GET /api/v1/docs/` — Swagger UI.

Every response carries `X-Request-ID`. Validation errors keep the existing
DRF field format and add `request_id`. New platform endpoints may use the
envelope `{success, data, error, meta}` via `core.responses.envelope`.

## Authentication and account security

| Method | Endpoint | Notes |
|---|---|---|
| POST | `/api/v1/auth/register` | Creates an unverified profile and sends a verification email. |
| POST | `/api/v1/auth/email/verify` | Signed, 7-day token; rejects a token whose email no longer matches. |
| POST | `/api/v1/auth/email/resend` | Signed-in, 5/hour per IP. |
| POST | `/api/v1/auth/password/reset` | Enumeration-safe response; sends a link only when the account exists. |
| POST | `/api/v1/auth/password/reset/confirm` | Token checked with Django's password-reset generator; revokes all sessions. |
| GET | `/api/v1/auth/sessions` | Hashed session ids, current flag, expiry, created time. |
| DELETE | `/api/v1/auth/sessions/<id>` | Revokes that session; logs out if it is the current one. |
| POST | `/api/v1/auth/sessions/revoke-others` | Keeps the current session. |
| DELETE | `/api/v1/auth/account` | Requires the password; cascades to conversations, memories, research and learning data. |

Passwords use Django's configured hashers and validators. Login and reset
attempts are rate-limited by IP. Sessions use the database backend, so
revocation is immediate.

Email defaults to the console backend in development and to a dummy backend
in production unless `EMAIL_HOST` is configured. Verification/reset tokens
are never written to production logs.

## Production hardening

- `DEBUG` defaults to false; production requires `SECRET_KEY` and
  `ALLOWED_HOSTS`.
- Secure cookies, HSTS (configurable), nosniff, referrer policy and frame
  denial are enabled. HTTPS redirect is opt-in because the frontend nginx
  terminates TLS on the host.
- Django runs under Gunicorn with WhiteNoise for static assets; the compose
  command runs migrations and `collectstatic` before starting.
- The compose backend has a health check against `/api/v1/health/`.
- ChromaDB, PostgreSQL, Redis and Ollama are not exposed by the compose file;
  keep them on a private network or host loopback.

## Observability

- JSON logs by default (`LOG_FORMAT=simple` for human-readable local runs).
- Request logs: request id, method, path, status, duration, user id. Query
  text, prompts and conversation content are never logged.
- `LLMUsage` records provider/model/purpose, prompt/completion/total tokens,
  estimated cost, latency, status and error type. Rates are configured with
  `LLM_COST_INPUT_PER_MILLION` and `LLM_COST_OUTPUT_PER_MILLION`.
- Staff summary: `GET /api/v1/analytics/usage/?days=7`.

## Automated testing

- Backend: Django test runner; CI runs migrations check, unit/integration tests.
- New coverage: `core/tests.py`, `accounts/tests_security.py`,
  `research/tests.py`, `learning/tests.py`,
  `utilities/tests/test_prayer_qibla_hijri.py`.
- Frontend: Vitest + Testing Library, including navigation, session controls,
  Markdown safety, research/learning/tool logic and page smoke tests.
- CI: `.github/workflows/test.yml` builds the images, checks migrations, runs
  backend and frontend tests and the production frontend build, then a compose
  smoke test.

## Acceptance status

- Existing chat/library functionality preserved; tests pass.
- Security settings and object ownership enforced.
- API docs available; request IDs trace errors.
- Migrations and seed data run reliably.
- Core backend and frontend tests pass in CI configuration.