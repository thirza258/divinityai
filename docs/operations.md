# Operations Guide

## Environment

Required in production:

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Strong Django secret. The app refuses to start without it when `DEBUG=false`. |
| `ALLOWED_HOSTS` | Comma-separated public hostnames. |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated HTTPS origins, e.g. `https://muslim.nevatal.id`. |
| `DATABASE_PATH` | SQLite path (default `backend/db.sqlite3`; production compose uses `/data/db.sqlite3`). |
| `DATABASE_URL` | Optional PostgreSQL URL; takes precedence over SQLite. |
| `OLLAMA_BASE_URL`, `OLLAMA_EMBED_MODEL` | Embedding service. |
| `CHROMA_HOST`, `CHROMA_PORT` | Vector database. |
| `OPENROUTER_API_KEY` | Generation/classification provider. |
| `FRONTEND_URL` | Base URL used in account emails. |

Useful optional variables: `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`, `LOG_FORMAT`
(`json`/`simple`), `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`,
`RESEARCH_RUN_INLINE`, `INHERITANCE_CALCULATOR_ENABLED`,
`LLM_COST_INPUT_PER_MILLION`, `LLM_COST_OUTPUT_PER_MILLION`, `CACHE_TIMEOUT`,
`REDIS_URL`, `PDF_FONT_PATH`.

See `.env.example` for the full list.

## Development

```bash
docker compose up -d --build
# app: http://localhost:5899, API direct: http://localhost:8899
docker compose logs -f backend
```

## Production deployment

The production stack bakes the code into images, runs Django under Gunicorn,
serves the built Vite bundle through nginx, persists SQLite through
`./backend`, and exposes only nginx on host port 5899.

```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps
curl -fsS http://localhost:5899/api/v1/health/
```

The backend container runs, in order:

1. `python manage.py migrate --noinput`
2. `python manage.py collectstatic --noinput`
3. `gunicorn backend.wsgi:application`

Do not use `runserver` in production.

## Health and readiness

- `GET /api/v1/health/` — liveness only; used by the container health check.
- `GET /api/v1/ready/` — database readiness; 503 when not ready.
- `GET /api/v1/health` — legacy detailed check (Ollama/Chroma/AI services).
- `GET /api/v1/version/` — deployed version.

## Logs and tracing

Logs are JSON by default. Each request has an `X-Request-ID` response header
and a matching `request_completed` line with method, path, status, duration
and user id. Error responses include `request_id`. Never log prompts or
conversation content.

Model usage is recorded in `analytics_llmusage`; staff can read
`/api/v1/analytics/usage/`.

## Database migrations

```bash
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py makemigrations --check --dry-run
```

CI fails when model changes are missing a migration.

## Backup and restore

### SQLite

```bash
# consistent backup while running
docker compose exec -T backend python - <<'PY'
import sqlite3
src = sqlite3.connect('/data/db.sqlite3')
dst = sqlite3.connect('/data/backup-divinityai.sqlite3')
src.backup(dst)
dst.close(); src.close()
PY
cp backend/backup-divinityai.sqlite3 /secure/location/divinityai-$(date +%F).sqlite3
```

Restore to a staging path and verify before replacing the live file:

```bash
cp /secure/location/divinityai-YYYY-MM-DD.sqlite3 backend/db.sqlite3
docker compose -f docker-compose.prod.yml restart backend
docker compose -f docker-compose.prod.yml exec backend python manage.py check
```

Always verify a restored copy by running `migrate --check`, `check` and a
read-only library request before promoting it.

### PostgreSQL

```bash
pg_dump "$DATABASE_URL" -Fc -f divinityai-$(date +%F).dump
pg_restore -d "$RESTORE_DATABASE_URL" --clean --if-exists divinityai-YYYY-MM-DD.dump
```

### Vector storage

ChromaDB is external to the compose stack. Back up its persistence directory
(`CHROMA_PERSIST_DIR` / server data volume) together with the relational
database; embeddings can be rebuilt with `python manage.py sync_vector_index`
after restoring canonical records. Keep the dataset version and content hash
so an index can be traced to its source.

## Security boundaries

- Never publish ChromaDB, PostgreSQL, Redis or Ollama ports directly.
- Keep `DEBUG=false`, `ENABLE_DEBUG_API=false`.
- Restrict `/admin/` to trusted networks or staff SSO where possible.
- Use HTTPS at the host proxy; session and CSRF cookies are secure when
  `DEBUG=false`.
- Rotate `OPENROUTER_API_KEY` and SMTP credentials outside the repository.
- Uploaded files: no public upload surface is enabled; keep it that way until
  file validation and isolated storage are implemented.

## Troubleshooting

| Symptom | Check |
|---|---|
| Backend exits on start | `SECRET_KEY`, `ALLOWED_HOSTS`, database path permissions. |
| Login succeeds but session is lost | HTTPS/proxy headers; `SESSION_COOKIE_SECURE` requires HTTPS. |
| Chat says no grounded source | Ollama embeddings, Chroma collections, corpus ingestion. |
| PDF export returns 503 | Arabic-capable font missing; install `fonts-dejavu-core` or set `PDF_FONT_PATH`. |
| Research task stuck running | Worker restarted mid-task; cancel/restart the task. Move to Celery for durable workers. |
| 429 on login | Rate limit; wait or adjust throttle configuration. |