"""
Benchmark runner — compares retrieval modes and, optionally, the full
pipeline end to end.  Writes a JSON report and a markdown table.

Retrieval modes:

- ``existing``  — pre-Phase-2 path: HyDE/sub-query rewriting + dense-only
  ``retrieve_dense_all_corpora`` (top 10, sorted by distance)
- ``dense_only`` / ``sparse_only`` / ``hybrid`` / ``hybrid_rerank`` /
  ``hybrid_rerank_expansion`` — :func:`retrieval.orchestrator.retrieve_evidence`
  with the matching flags

Modes that expand queries or rerank call the configured LLM / reranker.
"""

import json
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from qa.query_rewriter import expand_query, rewrite_queries
from retrieval.config import RetrievalConfig
from retrieval.dense_rag import retrieve_dense_all_corpora
from retrieval.orchestrator import retrieve_evidence

from . import metrics

MODES = {
    'existing': None,
    'dense_only': dict(use_dense=True, use_sparse=False, use_rerank=False, use_expansion=False),
    'sparse_only': dict(use_dense=False, use_sparse=True, use_rerank=False, use_expansion=False),
    'hybrid': dict(use_dense=True, use_sparse=True, use_rerank=False, use_expansion=False),
    'hybrid_rerank': dict(use_dense=True, use_sparse=True, use_rerank=True, use_expansion=False),
    'hybrid_rerank_expansion': dict(use_dense=True, use_sparse=True, use_rerank=True, use_expansion=True),
}

# Benchmark category → the intent the pipeline would route it to.  Drives
# the same expansion / diversification rules the pipeline applies.
CATEGORY_INTENTS = {'quran_lookup': 'quran_verse', 'hadith_lookup': 'hadith', 'fiqh': 'fiqh'}

REQUIRED_ITEM_KEYS = (
    'id', 'query', 'language', 'category', 'expected_source_tags', 'relevant_passages',
    'expected_answer_characteristics', 'should_abstain', 'notes', 'review_status',
)

VERIFIED_STATUSES = frozenset({'exact', 'normalized', 'fuzzy'})
ABSTAIN_ANSWER_MODES = frozenset({'out_of_scope', 'no_evidence'})


def load_dataset(path: str | Path) -> dict:
    """Load and validate a versioned benchmark file."""
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not data.get('dataset_version'):
        raise ValueError('dataset_version is required')
    for item in data.get('items') or []:
        missing = [key for key in REQUIRED_ITEM_KEYS if key not in item]
        if missing:
            raise ValueError(f"item {item.get('id', '?')} is missing {', '.join(missing)}")
    return data


def _tags(chunks: list[dict], key=lambda c: (c.get('metadata') or {}).get('source_tag')) -> list[str]:
    return list(dict.fromkeys(tag for tag in map(key, chunks) if tag))


def _retrieve(item: dict, mode: str, base_config: RetrievalConfig) -> tuple[list[dict], str, str]:
    """Return ``(chunks, retrieval mode that actually ran, rerank status)``."""
    intent = CATEGORY_INTENTS.get(item['category'], 'general')
    if mode == 'existing':
        texts = [item['query']]
        if intent != 'quran_verse':
            rewritten = rewrite_queries(item['query'], intent)
            texts += rewritten.get('hyde', []) + rewritten.get('sub_queries', [])
        chunks = retrieve_dense_all_corpora(query_variants=texts, dense_k=10, top_n=10, max_distance=None)
        return chunks, 'dense', 'disabled'

    config = replace(base_config, **MODES[mode])
    variants = expand_query(item['query'], intent) if config.use_expansion and intent != 'quran_verse' else []
    result = retrieve_evidence(item['query'], variants, config, intent=intent)
    return result['chunks'], result['mode'], result['rerank_status']


def _gains(item: dict) -> dict[str, float]:
    graded = {p['source_tag']: float(p.get('grade', 1)) for p in item['relevant_passages']}
    return graded or {tag: 1.0 for tag in item['expected_source_tags']}


def summarize_retrieval(records: list[dict], items: list[dict]) -> dict:
    """Ranking metrics over items that expect sources; latency over all."""
    by_id = {item['id']: item for item in items}
    scored = [
        (r, by_id[r['id']]) for r in records
        if not by_id[r['id']]['should_abstain'] and by_id[r['id']]['expected_source_tags']
    ]

    def avg(fn, pairs=scored):
        return metrics.mean(fn(r['retrieved'], set(item['expected_source_tags']), item) for r, item in pairs)

    return {
        'recall@5': avg(lambda got, rel, _: metrics.recall_at_k(got, rel, 5)),
        'recall@10': avg(lambda got, rel, _: metrics.recall_at_k(got, rel, 10)),
        'mrr': avg(lambda got, rel, _: metrics.reciprocal_rank(got, rel)),
        'ndcg@10': avg(lambda got, _, item: metrics.ndcg_at_k(got, _gains(item), 10)),
        'arabic_hit@10': avg(
            lambda got, rel, _: metrics.hit_at_k(got, rel, 10),
            [(r, item) for r, item in scored if item['language'] == 'ar'],
        ),
        'p95_latency_s': metrics.percentile([r['latency'] for r in records], 95),
        'items': len(records),
        'scored_items': len(scored),
        'errors': sum(1 for r in records if r['error']),
    }


def run_retrieval_eval(items: list[dict], modes: list[str], base_config: RetrievalConfig | None = None) -> dict:
    """Run every item through each retrieval mode."""
    base_config = base_config or RetrievalConfig.from_env()
    results = {}
    for mode in modes:
        if mode not in MODES:
            raise ValueError(f'unknown mode {mode!r}; choose from {", ".join(MODES)}')
        records = []
        for item in items:
            t0 = time.time()
            try:
                chunks, ran, rerank_status = _retrieve(item, mode, base_config)
                error = None
            except Exception as exc:
                chunks, ran, rerank_status, error = [], 'none', 'n/a', str(exc)[:300]
            records.append({
                'id': item['id'],
                'retrieved': _tags(chunks),
                'latency': round(time.time() - t0, 3),
                'ran': ran,
                'rerank_status': rerank_status,
                'error': error,
            })
        summary = summarize_retrieval(records, items)
        # What actually ran — a mode whose BM25 files or reranker are missing
        # silently degrades, and the table must show it.
        summary['ran'] = ','.join(sorted({r['ran'] for r in records}))
        summary['rerank'] = ','.join(sorted({r['rerank_status'] for r in records}))
        results[mode] = {'metrics': summary, 'records': records}
    return results


def run_e2e_eval(items: list[dict], price_per_call: float | None = None, phase: int | None = None) -> dict:
    """Run the full pipeline per item and score answers.

    Claim metrics read ``response['verification']`` when the pipeline
    provides it; without it they are reported as ``None``.
    """
    from django.conf import settings
    from qa.hallucination_detector import extract_citations
    from qa.pipeline import PipelineService

    phase = phase or getattr(settings, 'RAG_PHASE', 2)
    records = []
    for item in items:
        t0 = time.time()
        try:
            response = PipelineService(phase=phase).run(query=item['query'], language=item['language'])
            error = None
        except Exception as exc:
            response, error = None, str(exc)[:300]
        sources = (response or {}).get('sources') or []
        meta = (response or {}).get('pipeline_meta') or {}
        records.append({
            'id': item['id'],
            'retrieved': _tags(sources, key=lambda s: s.get('source_tag')),
            'cited': extract_citations((response or {}).get('answer') or ''),
            'valid_citations': sorted({
                s['source_tag'] for s in sources if s.get('verification_status') in VERIFIED_STATUSES
            }),
            'verification': (response or {}).get('verification'),
            'abstained': meta.get('answer_mode') in ABSTAIN_ANSWER_MODES,
            'llm_calls': meta.get('llm_calls', 0),
            'answer_mode': meta.get('answer_mode'),
            'latency': round(time.time() - t0, 3),
            'error': error,
        })

    summary = summarize_retrieval(records, items)
    by_id = {item['id']: item for item in items}
    summary.update({
        'citation_precision': metrics.mean(
            metrics.citation_precision(r['cited'], set(r['valid_citations'])) for r in records
        ),
        'citation_support_rate': metrics.citation_support_rate([r['verification'] for r in records]),
        'unsupported_claim_rate': metrics.unsupported_claim_rate([r['verification'] for r in records]),
        'abstention_accuracy': metrics.abstention_accuracy(
            [(by_id[r['id']]['should_abstain'], r['abstained']) for r in records if not r['error']]
        ),
        'llm_calls_per_query': metrics.mean(r['llm_calls'] for r in records),
        'cost_per_query': metrics.cost_per_query([r['llm_calls'] for r in records], price_per_call),
        'verification_available': any(r['verification'] is not None for r in records),
    })
    return {'metrics': summary, 'records': records}


def build_report(dataset: dict, modes: dict, e2e: dict | None = None) -> dict:
    return {
        'dataset_version': dataset['dataset_version'],
        'dataset_review_status': dataset.get('review_status', 'unknown'),
        'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'item_count': len(dataset['items']),
        # Items the pipeline would expand (rewrite) — 0 means the expansion
        # modes, and `existing` vs `dense_only`, cannot differ on this set.
        'expansion_eligible_items': sum(
            1 for item in dataset['items']
            if not item['should_abstain'] and CATEGORY_INTENTS.get(item['category'], 'general') != 'quran_verse'
        ),
        'modes': modes,
        'e2e': e2e,
    }


RETRIEVAL_COLUMNS = (
    'recall@5', 'recall@10', 'mrr', 'ndcg@10', 'arabic_hit@10', 'p95_latency_s', 'errors', 'ran', 'rerank',
)
E2E_COLUMNS = (
    'recall@5', 'mrr', 'citation_precision', 'citation_support_rate', 'unsupported_claim_rate',
    'abstention_accuracy', 'p95_latency_s', 'llm_calls_per_query', 'cost_per_query', 'errors',
)


def _cell(value) -> str:
    if value is None:
        return 'n/a'
    return f'{value:.3f}' if isinstance(value, float) else str(value)


def render_markdown(report: dict) -> str:
    lines = [
        f"# Retrieval evaluation — dataset {report['dataset_version']}",
        '',
        f"Generated {report['generated_at']} over {report['item_count']} items. "
        f"Dataset review status: **{report['dataset_review_status']}**.",
        '',
    ]
    if report['modes']:
        lines += ['| mode | ' + ' | '.join(RETRIEVAL_COLUMNS) + ' |',
                  '|---' * (len(RETRIEVAL_COLUMNS) + 1) + '|']
        for mode, result in report['modes'].items():
            lines.append(f'| {mode} | ' + ' | '.join(_cell(result['metrics'][c]) for c in RETRIEVAL_COLUMNS) + ' |')
        lines += ['', '`ran` lists the retrievers that actually contributed; `rerank` the reranker statuses seen.', '']
        if not report['expansion_eligible_items']:
            lines += ['No item is eligible for query expansion (all are verse lookups or abstentions): '
                      '`hybrid_rerank_expansion` cannot differ from `hybrid_rerank`, and `existing` runs '
                      'no rewriting either.', '']
    if report['e2e']:
        lines += ['## End to end', '',
                  '| ' + ' | '.join(E2E_COLUMNS) + ' |',
                  '|---' * len(E2E_COLUMNS) + '|',
                  '| ' + ' | '.join(_cell(report['e2e']['metrics'][c]) for c in E2E_COLUMNS) + ' |', '']
        if not report['e2e']['metrics']['verification_available']:
            lines += ["Claim metrics are n/a: responses carried no `verification` block.", '']
    return '\n'.join(lines)


def write_report(report: dict, out_dir: str | Path) -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"retrieval_eval_{report['dataset_version']}_{report['generated_at'].replace(':', '')}"
    json_path = out / f'{stem}.json'
    md_path = out / f'{stem}.md'
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    md_path.write_text(render_markdown(report), encoding='utf-8')
    return json_path, md_path
