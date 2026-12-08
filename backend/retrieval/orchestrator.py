"""
Evidence retrieval orchestrator (PRD Phase 2 — RAG Intelligence).

:func:`retrieve_evidence` runs, for a query and its variants:

1. dense retrieval per variant (one batched ``retrieve_dense_all_corpora`` call)
2. sparse BM25 per variant over the Quran and Hadith indexes — skipped when
   the index files are missing
3. dedup by source (``source_tag``, else ``id``) and Reciprocal Rank Fusion
   over every per-variant, per-retriever ranked list
4. optional cross-encoder rerank against the ORIGINAL query
5. exact Arabic phrase promotion: passages whose canonical Arabic text
   contains an Arabic phrase from the query move to the front
6. diversification — cap per surah / hadith collection and near-duplicate
   demotion (MMR-lite); overflow is moved back, never dropped
7. top_k

Only retrieved passages are returned.  Variants (HyDE passages, sub-queries,
keywords, transliterations) steer retrieval but never become evidence: a
chunk records the variants that matched it by index and kind only, and its
text and metadata are the stored passage, unchanged.
"""

import logging
import re
import time
from pathlib import Path

from corpus.arabic_utils import contains_phrase, tokenize
from corpus.bm25_index import BM25Index
from .config import RetrievalConfig
from .dense_rag import (
    HADITH_COLLECTION, QURAN_COLLECTION, fetch_chunks, retrieve_dense_all_corpora,
    retrieve_surah_verses,
)
from .reranker import rerank
from .surah_lookup import detect_surah

logger = logging.getLogger(__name__)

# Token-set Jaccard at or above which a passage counts as a near-duplicate
# of one already selected (e.g. the same matn in two hadith collections).
NEAR_DUPLICATE_JACCARD = 0.8

# A run of Arabic script (letters, marks, Arabic punctuation) and spaces.
_ARABIC_SPAN = re.compile(f'[{chr(0x0600)}-{chr(0x06FF)}][{chr(0x0600)}-{chr(0x06FF)}\\s]*')

_bm25_cache: dict[str, BM25Index] = {}


def retrieve_evidence(
    query: str,
    variants: list[dict],
    config: RetrievalConfig | None = None,
    *,
    intent: str = 'general',
    dense_retriever=None,
    surah_retriever=None,
) -> dict:
    """Retrieve, fuse, rerank and diversify evidence for *query*.

    *variants* are ``{text, kind, origin_query}`` dicts (empty means the
    original query only).  *dense_retriever* defaults to
    ``retrieve_dense_all_corpora``; the pipeline passes its own reference so
    tests that patch it keep working.  Diversification is skipped for
    ``quran_verse`` lookups, which need contiguous ayat.

    Raises the dense retriever's exception when dense retrieval failed and
    nothing else produced a candidate — an outage must not look like
    "no evidence".
    """
    config = config or RetrievalConfig.from_env()
    dense_retriever = dense_retriever or retrieve_dense_all_corpora
    surah_retriever = surah_retriever or retrieve_surah_verses
    surah_match = detect_surah(query)
    variants = list(variants) or [{'text': query, 'kind': 'original', 'origin_query': query}]
    texts = [v['text'] for v in variants]
    t_start = time.time()
    timings: dict[str, float] = {}
    status: dict[str, str] = {}
    counts: dict[str, int] = {}
    ranked_lists: list[tuple[str, tuple[int, ...], list[dict]]] = []

    dense_error = None
    if config.use_dense:
        t0 = time.time()
        try:
            dense = dense_retriever(
                query_variants=texts,
                dense_k=config.dense_k,
                # Keep every hit: ranking happens in fusion, not here.
                top_n=config.dense_k * 2 * len(texts),
                max_distance=None,
            )
            ranked_lists += _dense_lists(dense, len(texts))
            status['dense'] = 'ok'
            counts['dense'] = len(dense)
        except Exception as exc:
            dense_error = exc
            status['dense'] = 'error'
            logger.warning("dense retrieval failed: %s", exc)
        timings['dense'] = round(time.time() - t0, 3)
    else:
        status['dense'] = 'disabled'

    if config.use_sparse:
        t0 = time.time()
        known = {chunk['id']: chunk for _, _, chunks in ranked_lists for chunk in chunks}
        sparse_lists, status['sparse'] = _sparse_lists(texts, config, known)
        ranked_lists += sparse_lists
        counts['sparse'] = len({chunk['id'] for _, _, chunks in sparse_lists for chunk in chunks})
        timings['sparse'] = round(time.time() - t0, 3)
    else:
        status['sparse'] = 'disabled'

    # An explicitly named surah is a retrieval hint: pull verses from that
    # surah through a metadata filter so the surah name (which lives in
    # metadata, not the embedded English text) cannot be missed.
    surah_chunks: list[dict] = []
    if surah_match:
        if config.use_dense:
            t0 = time.time()
            try:
                surah_chunks = surah_retriever(
                    surah_match.number, query, max(config.top_k, 7),
                )
                status['surah'] = 'ok'
                counts['surah'] = len(surah_chunks)
            except Exception as exc:
                status['surah'] = 'error'
                logger.warning("surah retrieval failed: %s", exc)
            timings['surah'] = round(time.time() - t0, 3)
        else:
            status['surah'] = 'disabled'
            counts['surah'] = 0

    if dense_error is not None and not any(chunks for _, _, chunks in ranked_lists) and not surah_chunks:
        raise dense_error

    t0 = time.time()
    fused = _rrf_fuse(ranked_lists, [v['kind'] for v in variants], config.rrf_k)
    counts['fused'] = len(fused)
    fused = fused[:max(config.candidate_k, config.top_k)]
    timings['fusion'] = round(time.time() - t0, 3)

    fused, rerank_result = _apply_rerank(query, fused, config)
    timings['rerank'] = rerank_result.latency

    if surah_chunks:
        fused = _promote_surah(surah_chunks, fused)
        counts['fused'] = len(fused)
    fused = _promote_phrase_matches(query, fused)
    if config.diversify and intent != 'quran_verse' and not surah_match:
        fused = diversify(fused, config.max_per_group)

    chunks = fused[:config.top_k]
    counts['returned'] = len(chunks)
    timings['total'] = round(time.time() - t_start, 3)

    parts = [name for name in ('dense', 'sparse') if status[name] == 'ok']
    if surah_chunks:
        parts.append('surah')
    if rerank_result.status == 'applied':
        parts.append('rerank')
    return {
        'chunks': chunks,
        'variants': variants,
        'mode': '+'.join(parts) or 'none',
        'status': status,
        'rerank_status': rerank_result.status,
        'rerank_error': rerank_result.error,
        'surah': ({
            'number': surah_match.number,
            'name': surah_match.name,
            'method': surah_match.method,
            'count': len(surah_chunks),
        } if surah_match else None),
        'timings': timings,
        'counts': counts,
    }


# ---------------------------------------------------------------------------
# Ranked lists
# ---------------------------------------------------------------------------

def _dense_lists(results: list[dict], n_variants: int) -> list[tuple[str, tuple[int, ...], list[dict]]]:
    """Split dense results into one ranked list per variant.

    A retriever that does not report ``variant_ranks`` yields a single list
    credited to every variant it was given.
    """
    if any('variant_ranks' not in r for r in results):
        return [('dense', tuple(range(n_variants)), list(results))]
    lists = []
    for idx in range(n_variants):
        hits = sorted((r for r in results if idx in r['variant_ranks']), key=lambda r: r['variant_ranks'][idx])
        if hits:
            lists.append(('dense', (idx,), hits))
    return lists


def _load_bm25(index_dir: str, name: str) -> BM25Index | None:
    path = Path(index_dir) / f'{name}.pkl'
    key = str(path)
    if key not in _bm25_cache:
        if not path.exists():
            return None
        index = BM25Index(index_dir)
        index.load(name)
        _bm25_cache[key] = index
    return _bm25_cache[key]


def _sparse_lists(
    texts: list[str], config: RetrievalConfig, known: dict[str, dict],
) -> tuple[list[tuple[str, tuple[int, ...], list[dict]]], str]:
    """BM25 ranked lists per (corpus, variant), hydrated into chunk dicts.

    Status is ``'unavailable'`` when no index file exists and ``'error'`` when
    loading, querying or hydration fails.
    """
    hits: list[tuple[str, int, list[str]]] = []
    try:
        loaded = 0
        for collection in (QURAN_COLLECTION, HADITH_COLLECTION):
            index = _load_bm25(config.bm25_index_dir, collection)
            if index is None:
                continue
            loaded += 1
            for idx, text in enumerate(texts):
                ids = [doc_id for doc_id, _ in index.retrieve(text, k=config.sparse_k)]
                if ids:
                    hits.append((collection, idx, ids))
        if not loaded:
            return [], 'unavailable'

        chunk_by_id = dict(known)
        for collection in (QURAN_COLLECTION, HADITH_COLLECTION):
            missing = list(dict.fromkeys(
                doc_id for coll, _, ids in hits if coll == collection
                for doc_id in ids if doc_id not in chunk_by_id
            ))
            chunk_by_id.update({chunk['id']: chunk for chunk in fetch_chunks(missing, collection)})
    except Exception as exc:
        logger.warning("sparse retrieval failed: %s", exc)
        return [], 'error'

    lists = [
        ('sparse', (idx,), [chunk_by_id[doc_id] for doc_id in ids if doc_id in chunk_by_id])
        for _, idx, ids in hits
    ]
    return [entry for entry in lists if entry[2]], 'ok'


# ---------------------------------------------------------------------------
# Fusion, rerank, phrase promotion, diversification
# ---------------------------------------------------------------------------

def _source_key(chunk: dict) -> str:
    return (chunk.get('metadata') or {}).get('source_tag') or chunk['id']


def _rrf_fuse(
    ranked_lists: list[tuple[str, tuple[int, ...], list[dict]]], kinds: list[str], rrf_k: int,
) -> list[dict]:
    """Reciprocal Rank Fusion: ``RRF(doc) = Σ 1 / (k + rank)`` over all lists.

    Within each list a source counts once, at its best rank.  Returns new
    chunk dicts (the retrieved ones, shallow-copied) with ``matched_variants``
    and ``retrieval_scores`` added.
    """
    entries: dict[str, dict] = {}
    for retriever, variant_idxs, chunks in ranked_lists:
        seen: set[str] = set()
        for chunk in chunks:
            key = _source_key(chunk)
            if key in seen:
                continue
            seen.add(key)
            rank = len(seen)
            entry = entries.setdefault(key, {
                'chunk': chunk, 'rrf': 0.0, 'dense': None, 'sparse': None, 'variants': set(),
            })
            entry['rrf'] += 1.0 / (rrf_k + rank)
            if entry[retriever] is None or rank < entry[retriever]:
                entry[retriever] = rank
            entry['variants'].update(variant_idxs)

    fused = []
    for entry in sorted(entries.values(), key=lambda e: -e['rrf']):
        chunk = {k: v for k, v in entry['chunk'].items() if k != 'variant_ranks'}
        chunk['matched_variants'] = [{'index': i, 'kind': kinds[i]} for i in sorted(entry['variants'])]
        chunk['retrieval_scores'] = {
            'dense_rank': entry['dense'],
            'sparse_rank': entry['sparse'],
            'rrf': round(entry['rrf'], 6),
            'rerank': None,
        }
        fused.append(chunk)
    return fused


def _canonical_text(chunk: dict) -> str:
    meta = chunk.get('metadata') or {}
    return meta.get('text_ar') or meta.get('text_en') or chunk.get('text') or ''


def _apply_rerank(query: str, chunks: list[dict], config: RetrievalConfig):
    meta = [chunk.get('metadata') or {} for chunk in chunks]
    documents = [
        '\n'.join(filter(None, [m.get('source_tag'), m.get('text_ar'), m.get('text_en')])) or chunk.get('text') or ''
        for m, chunk in zip(meta, chunks)
    ]
    result = rerank(query, documents, config)
    if result.scores is None:
        return chunks, result
    for chunk, score in zip(chunks, result.scores):
        chunk['retrieval_scores']['rerank'] = round(score, 6)
    return sorted(chunks, key=lambda c: -c['retrieval_scores']['rerank']), result


def _promote_surah(surah_chunks: list[dict], fused: list[dict]) -> list[dict]:
    """Put explicitly requested surah verses first, without duplicates."""
    surah = list(surah_chunks)
    seen = {_source_key(chunk) for chunk in surah}
    rest = [chunk for chunk in fused if _source_key(chunk) not in seen]
    for rank, chunk in enumerate(surah, 1):
        scores = chunk.setdefault('retrieval_scores', {})
        scores.setdefault('dense_rank', None)
        scores.setdefault('sparse_rank', None)
        scores.setdefault('rrf', 0.0)
        scores.setdefault('rerank', None)
        scores['surah_rank'] = rank
        chunk.setdefault('matched_variants', [{'index': 0, 'kind': 'surah'}])
    return surah + rest


def _promote_phrase_matches(query: str, chunks: list[dict]) -> list[dict]:
    """Move passages containing an Arabic phrase (2+ words) of the query first."""
    phrases = [span for span in _ARABIC_SPAN.findall(query) if len(tokenize(span)) >= 2]
    if not phrases:
        return chunks
    matched, rest = [], []
    for chunk in chunks:
        text = (chunk.get('metadata') or {}).get('text_ar') or chunk.get('text') or ''
        hit = any(contains_phrase(text, phrase) for phrase in phrases)
        chunk['retrieval_scores']['phrase_match'] = hit
        (matched if hit else rest).append(chunk)
    return matched + rest


def _group(chunk: dict) -> str | None:
    """Diversification group: ``Q <surah>`` or ``C <collection>``."""
    tag = (chunk.get('metadata') or {}).get('source_tag') or ''
    if tag.startswith('Q ') and ':' in tag:
        return tag.split(':', 1)[0]
    if tag.startswith('C ') and '/' in tag:
        return tag.rsplit('/', 1)[0]
    return None


def diversify(chunks: list[dict], max_per_group: int) -> list[dict]:
    """Reorder so no surah/collection exceeds *max_per_group* near the top.

    Passages over the cap, or near-duplicates of an already selected passage,
    move behind the diverse ones in their original order — nothing is
    dropped, so they still fill remaining slots.
    """
    selected, overflow = [], []
    counts: dict[str, int] = {}
    seen_tokens: list[set[str]] = []
    for chunk in chunks:
        group = _group(chunk)
        tokens = set(tokenize(_canonical_text(chunk)))
        over_cap = group is not None and counts.get(group, 0) >= max_per_group
        duplicate = bool(tokens) and any(
            len(tokens & other) / len(tokens | other) >= NEAR_DUPLICATE_JACCARD for other in seen_tokens
        )
        if over_cap or duplicate:
            overflow.append(chunk)
            continue
        selected.append(chunk)
        if group is not None:
            counts[group] = counts.get(group, 0) + 1
        if tokens:
            seen_tokens.append(tokens)
    return selected + overflow
