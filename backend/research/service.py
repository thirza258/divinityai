"""Multi-step research execution.

The workflow is deliberately bounded:

- the plan is deterministic and user-approved;
- retrieval happens per sub-question with a hard source cap;
- one model call drafts the synthesis, and only when budget remains;
- citations and claims are audited afterwards;
- every step's outcome is persisted so the user can inspect it;
- the report is built from retrieved passages, never from chat history.

Research agents organise and summarise evidence. They do not issue rulings
or invent scholarly positions.
"""

import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

from .models import ResearchReport, ResearchSource, ResearchStep, ResearchTask
from .planner import build_plan, normalise_budget

logger = logging.getLogger(__name__)

RESEARCH_SYSTEM_PROMPT = (
    'You are an Islamic research assistant. Use ONLY the numbered passages from the '
    'retrieved corpus. Every factual sentence must cite its passage tag exactly as given, '
    'for example [Q 2:255] or [C Bukhari/52]. Do not add Quran verses, hadith, narrators, '
    'book references, scholarly quotations or rulings that are not in the passages. Do not '
    'claim consensus. Distinguish primary text from interpretation. If the passages are '
    'insufficient, say clearly what is missing. Write concise, neutral research prose in '
    'the language of the question.'
)

CITATION_RE = re.compile(r'\[(?:Q\s+\d+:\d+|C\s+[^\]]+)\]')
_EXECUTOR = None
_EXECUTOR_LOCK = threading.Lock()


def _run_inline():
    return bool(getattr(settings, 'RESEARCH_RUN_INLINE', False))


def _executor():
    global _EXECUTOR
    with _EXECUTOR_LOCK:
        if _EXECUTOR is None:
            _EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix='research')
    return _EXECUTOR


def start_task(task_id):
    """Run a task in the background (or inline when configured for tests/CLI)."""
    if _run_inline():
        run_task(task_id)
        return 'inline'
    _executor().submit(run_task, task_id)
    return 'background'


# ---------------------------------------------------------------------------
# Evidence helpers
# ---------------------------------------------------------------------------

def _chunk_texts(chunk: dict):
    meta = chunk.get('metadata') or {}
    arabic = (meta.get('text_ar') or '').strip()
    english = (meta.get('text_en') or '').strip()
    if not arabic and not english:
        body = (chunk.get('text') or '').strip()
        if re.search(r'[؀-ۿ]', body):
            arabic = body
        else:
            english = body
    return arabic, english


def _source_kind(reference: str) -> str:
    reference = (reference or '').strip()
    if reference.startswith('Q ') or reference.startswith('quran:'):
        return ResearchSource.Kind.QURAN
    if reference.startswith('C ') or reference.startswith('hadith:'):
        return ResearchSource.Kind.HADITH
    if reference.lower().startswith('tafsir'):
        return ResearchSource.Kind.TAFSIR
    return ResearchSource.Kind.EXTERNAL


def evidence_rows(chunks: list[dict], max_sources: int = 24) -> list[dict]:
    """Convert retrieval chunks into deduplicated, source-labelled rows."""
    rows = []
    seen = set()
    for chunk in chunks:
        meta = chunk.get('metadata') or {}
        reference = (meta.get('source_tag') or chunk.get('id') or '').strip()
        if not reference:
            reference = f"passage:{len(rows) + 1}"
        if reference in seen:
            continue
        seen.add(reference)
        arabic, english = _chunk_texts(chunk)
        if not arabic and not english:
            continue
        metadata = {
            key: meta.get(key)
            for key in ('corpus', 'surah', 'ayah', 'collection', 'hadith_number', 'book',
                        'chapter', 'narrator', 'grading', 'dataset_identifier', 'dataset_version')
            if meta.get(key) not in (None, '')
        }
        if chunk.get('distance') is not None:
            metadata['distance'] = chunk.get('distance')
        rows.append({
            'reference': reference,
            'kind': _source_kind(reference),
            'text_ar': arabic,
            'text_en': english,
            'metadata': metadata,
        })
        if len(rows) >= max_sources:
            break
    return rows


def _retrieve(sub_question: str) -> list[dict]:
    from retrieval.config import RetrievalConfig
    from retrieval.orchestrator import retrieve_evidence

    config = RetrievalConfig.from_env()
    variants = [{'text': sub_question, 'kind': 'original', 'origin_query': sub_question}]
    result = retrieve_evidence(sub_question, variants, config, intent='general')
    return result.get('chunks') or []


def _chunks_from_rows(rows):
    return [
        {
            'id': row['reference'],
            'text': row['text_en'] or row['text_ar'],
            'metadata': {
                **(row.get('metadata') or {}),
                'source_tag': row['reference'],
                'text_ar': row['text_ar'],
                'text_en': row['text_en'],
            },
        }
        for row in rows
    ]


def _group_by_source(rows):
    groups = {}
    for row in rows:
        reference = row['reference']
        if reference.startswith('Q '):
            key = 'Quran'
            label = 'Quran passages'
        elif reference.startswith('C '):
            collection = reference.split(' ', 1)[1].split('/', 1)[0] if ' ' in reference else 'Hadith'
            key = f'Hadith: {collection}'
            label = key
        elif reference.lower().startswith('tafsir'):
            key = 'Tafsir'
            label = 'Tafsir passages'
        else:
            key = 'Other retrieved passages'
            label = key
        group = groups.setdefault(key, {'source': label, 'provenance': 'retrieved_source', 'passages': []})
        if len(group['passages']) < 8:
            group['passages'].append({
                'reference': reference,
                'text_ar': row['text_ar'],
                'text_en': row['text_en'],
            })
    return list(groups.values())


COMPARISON_NOTE = (
    'Passages are grouped by the source they were retrieved from. Grouping is not a '
    'comparison of scholarly positions, and it does not establish consensus, dominance '
    'or a majority view. Where the corpus does not contain a scholarly discussion, the '
    'report says so instead of filling the gap.'
)


def _format_passages(rows, limit=16):
    lines = []
    for row in rows[:limit]:
        arabic = row['text_ar'][:1200]
        english = row['text_en'][:1200]
        passage = f"{arabic} | {english}" if arabic and english else (arabic or english)
        lines.append(f"[{row['reference']}] {passage}")
    return '\n'.join(lines)


def _extractive_draft(rows, reason):
    if not rows:
        return (
            'The retrieved corpus did not yield usable passages for this question. '
            'No factual synthesis is offered; the question may need a different scope or '
            'additional published sources.'
        )
    tags = ', '.join(f"[{row['reference']}]" for row in rows[:8])
    return (
        f'{reason} The retrieved evidence is listed below and should be read directly. '
        f'Relevant references include {tags}. The available passages may not fully '
        'answer the question, and this draft makes no claim beyond them.'
    )


def _llm_draft(task, rows, budget, usage, started):
    if not rows:
        return _extractive_draft(rows, 'No passages were retrieved.'), 'extractive'
    if usage['llm_calls'] >= budget['max_llm_calls']:
        return _extractive_draft(rows, 'The model-call budget was reached.'), 'extractive'
    if time.monotonic() - started >= budget['max_seconds']:
        return _extractive_draft(rows, 'The time budget was reached.'), 'extractive'
    usage['llm_calls'] += 1
    prompt = (
        f'Research question: {task.question}\n\n'
        f'Plan scope: {(task.plan or {}).get("scope", "")}\n\n'
        'Retrieved passages:\n'
        f'{_format_passages(rows)}\n\n'
        'Draft a structured research summary with these sections: summary, primary '
        'evidence, interpretations or qualifications stated in the passages, and '
        'limitations. Cite every factual sentence with its passage tag. Do not claim '
        'consensus and do not go beyond the passages.'
    )
    try:
        from generation.llm_service import generate

        answer = generate(
            prompt=prompt,
            system=RESEARCH_SYSTEM_PROMPT,
            temperature=0.2,
            max_tokens=1800,
        )
        if isinstance(answer, str) and answer.strip():
            return answer.strip(), 'model'
        return _extractive_draft(rows, 'The model returned no draft.'), 'extractive'
    except Exception as exc:
        logger.warning('Research draft generation failed: %s', exc)
        return _extractive_draft(rows, 'Automated drafting was unavailable.'), 'extractive'


def _looks_like_claim(sentence: str) -> bool:
    text = sentence.strip().strip('*-_ ')
    if len(text.split()) < 6 or text.endswith(':'):
        return False
    lowered = text.lower()
    disclaimers = (
        'this report', 'this draft', 'the retrieved', 'the available', 'no claim',
        'cannot', 'does not', 'may not', 'insufficient', 'for guidance', 'consult',
    )
    return not any(marker in lowered for marker in disclaimers)


def _audit_draft(draft, rows, budget, usage, started):
    """Deterministic citation checks plus optional claim-level verification."""
    allowed = {row['reference'] for row in rows}
    citations = sorted(set(CITATION_RE.findall(draft or '')))
    unknown = sorted(tag for tag in citations if tag.strip('[]') not in allowed)

    uncited = []
    try:
        from qa.claim_verifier import segment_claims

        for sentence in segment_claims(draft or ''):
            if not CITATION_RE.search(sentence) and _looks_like_claim(sentence):
                uncited.append(sentence[:500])
    except Exception:
        uncited = []

    verification = None
    if rows and budget['max_llm_calls'] > usage['llm_calls'] and time.monotonic() - started < budget['max_seconds']:
        try:
            from qa.claim_verifier import claim_verification_enabled, verify_claims

            if claim_verification_enabled():
                usage['llm_calls'] += 1
                verification = verify_claims(draft or '', _chunks_from_rows(rows))
        except Exception as exc:
            logger.warning('Claim verification unavailable: %s', exc)

    unsupported = []
    if verification and verification.get('checked'):
        unsupported = [
            claim['text'] for claim in verification.get('claims', [])
            if claim.get('status') in ('unsupported', 'contradicted')
        ]
    limitations = []
    if not rows:
        limitations.append('No usable passages were retrieved for this question.')
    if unknown:
        limitations.append('The draft cites references that are not in the retrieved evidence: '
                           + ', '.join(unknown) + '.')
    if unsupported:
        limitations.append('Claims marked unsupported by the verification pass: '
                           + ' | '.join(text[:200] for text in unsupported[:5]))
    if uncited:
        limitations.append('Sentences without a citation that may state facts: '
                           + ' | '.join(text[:200] for text in uncited[:5]))
    if not limitations:
        limitations.append('No citation or claim issues were detected by the automated checks. '
                           'This is not a certification of religious correctness.')
    return {
        'checked': bool(verification and verification.get('checked')),
        'verification': verification,
        'citations': citations,
        'unknown_citations': unknown,
        'unsupported_claims': unsupported[:10],
        'uncited_sentences': uncited[:10],
        'limitations': limitations,
        'summary': (verification or {}).get('summary', {}),
        'note': ('Automated audit only. It checks references and claim support against the '
                 'retrieved passages; it does not rule on religious correctness.'),
    }


# ---------------------------------------------------------------------------
# Report construction
# ---------------------------------------------------------------------------

def _dataset_info():
    try:
        from knowledge.models import DatasetVersion

        return [
            {'identifier': item.identifier, 'version': item.version}
            for item in DatasetVersion.objects.published().order_by('identifier')[:10]
        ]
    except Exception:
        return []


def report_markdown(workspace, task, *, draft, draft_mode, rows, comparison, audit):
    title = (workspace.title or task.question or 'Research report').strip()
    plan = task.plan or {}
    lines = [
        f'# {title}',
        '',
        f'**Research question:** {task.question}',
        f'**Generated:** {timezone.now().strftime("%Y-%m-%d %H:%M UTC")}',
        f'**Draft mode:** {"AI-assisted synthesis" if draft_mode == "model" else "extractive summary"}',
        '**Status:** AI-assisted research draft. Verify every reference against the cited source '
        'before relying on it. This is not a fatwa.',
        '',
        '## Scope and methodology',
        '',
        plan.get('scope') or 'Evidence-grounded review of the published corpus.',
        '',
    ]
    if plan.get('sub_questions'):
        lines += ['Sub-questions used for retrieval:', '']
        lines += [f'- {question}' for question in plan['sub_questions']]
        lines += ['']
    lines += [
        'The plan and its sub-questions steer retrieval only; they are not evidence.',
        '',
        '## Summary',
        '',
        draft.strip() if draft else 'No synthesis was produced.',
        '',
        '## Relevant primary sources',
        '',
    ]
    if rows:
        for row in rows[:24]:
            lines.append(f"### [{row['reference']}]")
            if row['text_ar']:
                lines.append('')
                lines.append(row['text_ar'])
            if row['text_en']:
                lines.append('')
                lines.append(row['text_en'])
            metadata = row.get('metadata') or {}
            if metadata:
                detail = ', '.join(f'{key}: {value}' for key, value in metadata.items())
                lines.append('')
                lines.append(f'*Source metadata: {detail}*')
            lines.append('')
    else:
        lines += ['No published passage was retrieved for this question.', '']

    lines += ['## Documented passages by source', '', comparison.get('note', COMPARISON_NOTE), '']
    for group in comparison.get('groups', []):
        lines += [f"### {group['source']} ({group['provenance'].replace('_', ' ')})", '']
        for passage in group['passages']:
            text = passage['text_en'] or passage['text_ar']
            lines.append(f"- [{passage['reference']}] {text[:800]}")
        lines.append('')

    lines += ['## Evidence limitations', '']
    lines += [f'- {item}' for item in audit.get('limitations', [])]
    lines += ['', '## References', '']
    if rows:
        lines += [f"- {row['reference']}" for row in rows]
    else:
        lines += ['- None retrieved.']
    datasets = _dataset_info()
    if datasets:
        lines += ['', '## Dataset versions consulted', '']
        lines += [f"- {item['identifier']} @ {item['version']}" for item in datasets]
    lines += [
        '',
        '## Generation note',
        '',
        'This report was assembled by an automated research workflow from the passages '
        'listed above. AI-generated summaries and comparisons of retrieved passages are '
        'not authoritative religious rulings, do not establish scholarly consensus, and '
        'should be reviewed with a qualified scholar before being relied upon.',
        '',
    ]
    return '\n'.join(lines)


def build_report(task, *, force=False):
    """Create (or return) the report for a completed task's stored result."""
    existing = task.reports.order_by('-generated_at').first()
    if existing and not force:
        return existing
    result = task.result or {}
    workspace = task.workspace
    content = report_markdown(
        workspace, task,
        draft=result.get('draft', ''),
        draft_mode=result.get('draft_mode', 'extractive'),
        rows=result.get('evidence') or [],
        comparison=result.get('comparison') or {'note': COMPARISON_NOTE, 'groups': []},
        audit=result.get('audit') or {'limitations': ['No audit is available for this task.']},
    )
    values = {
        'workspace': workspace,
        'task': task,
        'created_by': task.created_by,
        'title': (workspace.title or task.question)[:300],
        'content_md': content,
        'citations': result.get('audit', {}).get('citations', []),
        'audit': result.get('audit', {}),
        'status': ResearchReport.Status.READY,
    }
    if existing:
        for key, value in values.items():
            setattr(existing, key, value)
        existing.save()
        return existing
    return ResearchReport.objects.create(**values)


# ---------------------------------------------------------------------------
# Task runner
# ---------------------------------------------------------------------------

def _step(task, key):
    return task.steps.filter(key=key).first()


def _mark(task, key, *, status, detail=None):
    step = _step(task, key)
    if not step:
        return
    step.status = status
    step.detail = detail or step.detail
    if status == ResearchStep.Status.RUNNING:
        step.started_at = timezone.now()
    if status in (ResearchStep.Status.COMPLETED, ResearchStep.Status.FAILED,
                  ResearchStep.Status.SKIPPED, ResearchStep.Status.CANCELLED):
        step.finished_at = timezone.now()
    step.save(update_fields=['status', 'detail', 'started_at', 'finished_at'])


def _cancelled(task_id):
    return ResearchTask.objects.filter(pk=task_id, status=ResearchTask.Status.CANCELLED).exists()


def _cancel_remaining(task, *, reason):
    now = timezone.now()
    task.steps.filter(status__in=[ResearchStep.Status.PENDING, ResearchStep.Status.RUNNING]).update(
        status=ResearchStep.Status.CANCELLED, detail={'reason': reason}, finished_at=now,
    )
    task.status = ResearchTask.Status.CANCELLED
    task.finished_at = now
    task.save(update_fields=['status', 'finished_at'])


def run_task(task_id):
    """Execute an approved research task. Safe to call from a worker thread."""
    close_old_connections()
    try:
        task = ResearchTask.objects.select_related('workspace').filter(pk=task_id).first()
        if task is None:
            return
        if task.status in (ResearchTask.Status.READY, ResearchTask.Status.AWAITING_PLAN):
            task.status = ResearchTask.Status.RUNNING
            task.started_at = timezone.now()
            task.save(update_fields=['status', 'started_at'])
        elif task.status != ResearchTask.Status.RUNNING:
            return

        started = time.monotonic()
        budget = normalise_budget(task.budget)
        plan = task.plan or build_plan(task.question, budget)
        usage = {'llm_calls': 0, 'sub_questions': 0, 'sources': 0, 'seconds': 0}
        task.usage = usage
        task.save(update_fields=['usage'])

        _mark(task, 'scope', status=ResearchStep.Status.COMPLETED,
              detail={'scope': plan.get('scope'), 'sub_questions': plan.get('sub_questions', [])})

        all_chunks = []
        errors = []
        for number, sub_question in enumerate(plan.get('sub_questions', []), 1):
            if _cancelled(task_id):
                _cancel_remaining(task, reason='Cancelled by the user.')
                return
            if time.monotonic() - started >= budget['max_seconds']:
                errors.append('The time budget ended before every sub-question was retrieved.')
                break
            _mark(task, 'retrieve', status=ResearchStep.Status.RUNNING,
                  detail={'current_sub_question': sub_question, 'completed': number - 1})
            try:
                chunks = _retrieve(sub_question)
                all_chunks.extend(chunks)
                usage['sub_questions'] += 1
            except Exception as exc:
                logger.warning('Research retrieval failed for sub-question %s: %s', number, exc)
                errors.append(f'Retrieval failed for sub-question {number}.')

        _mark(task, 'retrieve', status=ResearchStep.Status.COMPLETED if not errors else ResearchStep.Status.FAILED,
              detail={'retrieved_chunks': len(all_chunks), 'errors': errors})

        if _cancelled(task_id):
            _cancel_remaining(task, reason='Cancelled by the user.')
            return

        rows = evidence_rows(all_chunks, budget['max_sources'])
        usage['sources'] = len(rows)
        for row in rows:
            ResearchSource.objects.get_or_create(
                workspace=task.workspace,
                kind=row['kind'],
                source_key=row['reference'],
                reference=row['reference'],
                defaults={
                    'added_by': task.created_by,
                    'label': row['reference'],
                    'snippet': (row['text_ar'] + '\n\n' + row['text_en'])[:12000],
                    'metadata': row.get('metadata') or {},
                    'provenance': 'source',
                },
            )
        _mark(task, 'verify', status=ResearchStep.Status.COMPLETED,
              detail={'unique_sources': len(rows), 'duplicates_removed': len(all_chunks) - len(rows)})

        comparison = {'note': COMPARISON_NOTE, 'groups': _group_by_source(rows)}
        _mark(task, 'compare', status=ResearchStep.Status.COMPLETED,
              detail={'groups': len(comparison['groups'])})

        if _cancelled(task_id):
            _cancel_remaining(task, reason='Cancelled by the user.')
            return
        _mark(task, 'draft', status=ResearchStep.Status.RUNNING)
        draft, draft_mode = _llm_draft(task, rows, budget, usage, started)
        usage['seconds'] = round(time.monotonic() - started, 2)
        _mark(task, 'draft', status=ResearchStep.Status.COMPLETED,
              detail={'mode': draft_mode, 'characters': len(draft)})

        _mark(task, 'audit', status=ResearchStep.Status.RUNNING)
        audit = _audit_draft(draft, rows, budget, usage, started)
        usage['seconds'] = round(time.monotonic() - started, 2)
        _mark(task, 'audit', status=ResearchStep.Status.COMPLETED,
              detail={'checked': audit['checked'], 'unknown_citations': len(audit['unknown_citations']),
                      'unsupported_claims': len(audit['unsupported_claims'])})

        task.result = {
            'draft': draft,
            'draft_mode': draft_mode,
            'evidence': rows,
            'comparison': comparison,
            'audit': audit,
            'errors': errors,
        }
        task.usage = usage
        task.status = ResearchTask.Status.COMPLETED
        task.finished_at = timezone.now()
        task.error = ' '.join(errors)
        task.save(update_fields=['result', 'usage', 'status', 'finished_at', 'error'])
        build_report(task)
    except Exception as exc:
        logger.exception('Research task %s failed', task_id)
        try:
            task = ResearchTask.objects.filter(pk=task_id).first()
            if task:
                task.status = ResearchTask.Status.FAILED
                task.error = str(exc)[:2000]
                task.finished_at = timezone.now()
                task.save(update_fields=['status', 'error', 'finished_at'])
                task.steps.filter(status__in=[ResearchStep.Status.PENDING, ResearchStep.Status.RUNNING]).update(
                    status=ResearchStep.Status.FAILED, finished_at=timezone.now(),
                )
        except Exception:
            logger.exception('Could not record research task failure')
    finally:
        close_old_connections()


def compare_question(question, max_sources=12):
    """Retrieve passages for an ad-hoc comparison. No position is inferred."""
    chunks = _retrieve(question)
    rows = evidence_rows(chunks, max(1, min(int(max_sources or 12), 24)))
    return {
        'question': question,
        'evidence_count': len(rows),
        'groups': _group_by_source(rows),
        'note': COMPARISON_NOTE,
        'corpus_note': (
            'Only passages present in the published corpus are grouped here. The corpus '
            'may not contain a scholarly comparison; when it does not, this response '
            'does not invent one.'
        ),
        'evidence': rows,
    }