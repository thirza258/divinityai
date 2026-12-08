# Phase 5 — Islamic Research Assistant

## Workflow

```
Workspace question
   → deterministic plan (scope + sub-questions)
   → user edits / approves the plan
   → bounded evidence retrieval per sub-question
   → deduplicate and save sources with provenance
   → group documented passages by source
   → one grounded draft synthesis (if budget remains)
   → citation + claim audit
   → editable report → Markdown / DOCX / PDF export
```

Planning makes no model call. The user must start an `awaiting_plan` task,
which is the approval action. Sub-questions steer retrieval only and never
become evidence.

## Models

| Model | Purpose |
|---|---|
| `ResearchWorkspace` | Private by default; `SHARED` adds explicit users; `PUBLIC` only through the publish action. |
| `ResearchSource` | Attached or retrieved source with canonical key, excerpt, metadata and provenance (`source`, `editorial`, `user`). |
| `ResearchNote` | User annotation/highlight; may link to a source key; never edits canonical content. |
| `ResearchTask` | Question, visible plan, budget, usage, status, result and error. |
| `ResearchStep` | Per-step status and detail (scope, retrieve, verify, compare, draft, audit). |
| `ResearchReport` | Structured Markdown, citation list, audit and `edited` flag. |

Budget hard caps: 300 s, 12 model calls, 40 sources, 6 sub-questions
(defaults 120 s, 4 calls, 24 sources, 4 sub-questions). Execution checks
cancellation and the time budget between steps.

## Endpoints

```
GET|POST      /api/v1/research/workspaces/
GET|PATCH|DEL /api/v1/research/workspaces/<id>/
POST          /api/v1/research/workspaces/<id>/share/
POST          /api/v1/research/workspaces/<id>/publish/
GET|POST      /api/v1/research/workspaces/<id>/sources/
DEL           /api/v1/research/workspaces/<id>/sources/<source_id>/
GET|POST      /api/v1/research/workspaces/<id>/notes/
PATCH|DEL     /api/v1/research/workspaces/<id>/notes/<note_id>/
GET|POST      /api/v1/research/workspaces/<id>/tasks/
GET|PATCH|DEL /api/v1/research/workspaces/<id>/tasks/<task_id>/
POST          /api/v1/research/workspaces/<id>/tasks/<task_id>/start/
POST          /api/v1/research/workspaces/<id>/tasks/<task_id>/cancel/
POST          /api/v1/research/workspaces/<id>/tasks/<task_id>/report/
GET           /api/v1/research/workspaces/<id>/reports/
POST          /api/v1/research/workspaces/<id>/comparison/
GET|PATCH|DEL /api/v1/research/reports/<workspace_id>/<report_id>/
GET           /api/v1/research/reports/<workspace_id>/<report_id>/export/?format=md|docx|pdf
```

## Reports

The generated Markdown always contains: research question, scope and
methodology, summary, primary sources with canonical references and metadata,
passages grouped by source, evidence limitations, references and dataset
versions. AI-assisted drafts are marked; the report is never presented as a
ruling.

DOCX uses python-docx with RTL paragraphs for Arabic. PDF uses ReportLab with
DejaVu fonts, `arabic-reshaper` and `python-bidi`; if no Arabic-capable font
is installed the export returns 503 rather than silently corrupting Arabic.
Compose images install `fonts-dejavu-core`; `PDF_FONT_PATH` can override the
font.

## Claim audit

- Every citation tag in the draft must match a retrieved source tag.
- Sentences without citations that look like factual claims are flagged.
- Claim-level verification runs only when budget remains and
  `CLAIM_VERIFICATION_ENABLED` is true.
- Unsupported claims and unknown citations are listed under **Evidence
  limitations**; they are not silently deleted.
- Consensus is never asserted automatically.

## Comparison

`POST .../comparison/` retrieves a capped set of passages and groups them by
Quran/Hadith collection/Tafsir. It explicitly states that grouping is not a
determination of scholarly positions, majority views or consensus. If the
corpus lacks a scholarly discussion, the response says so.

## Operational notes

- The web process uses a bounded `ThreadPoolExecutor` for research. Tasks are
  persisted, so a restart leaves them inspectable (a running task may need to
  be restarted).
- `RESEARCH_RUN_INLINE=true` executes synchronously for tests/CLI.
- Celery/Redis are the intended scale-up path; the service internal API
  (`run_task`, `build_report`) is already separated from HTTP.