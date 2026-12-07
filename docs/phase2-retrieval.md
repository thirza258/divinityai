# Phase 2 — Retrieval Intelligence

This document covers hybrid retrieval, Arabic search, multi-query expansion,
cross-encoder reranking and the retrieval evaluation framework.

## Architecture

```
query ──► expand_query (qa/query_rewriter.py)          phase ≥ 2, intent ≠ quran_verse
            original │ hyde │ sub_query │ keywords │ transliteration
                     ▼
          retrieve_evidence (retrieval/orchestrator.py)
            1. dense per variant    — one batched retrieve_dense_all_corpora call
            2. sparse BM25 per variant — Quran + Hadith indexes, skipped if missing
            3. dedup by source_tag → Reciprocal Rank Fusion (k = 60)
            4. cross-encoder rerank vs the ORIGINAL query (optional)
            5. exact Arabic phrase promotion
            6. diversification: cap per surah / collection + near-duplicate demotion
            7. top_k
                     ▼
          fused chunks ──► citation verification ──► generation (unchanged)
```

`qa/pipeline.py` calls the orchestrator in place of the old "Query
Rewriting" + "Dense-Only Retrieval" block. The rest of the pipeline gets the
same `fused` list as before.

### Files

| File | Role |
|---|---|
| `backend/retrieval/orchestrator.py` | `retrieve_evidence`, RRF fusion, phrase promotion, `diversify` |
| `backend/retrieval/config.py` | `RetrievalConfig` with env-driven flags |
| `backend/retrieval/reranker.py` | HTTP / local / none cross-encoder providers |
| `backend/retrieval/dense_rag.py` | adds `variant_ranks` to dense hits; `fetch_chunks` hydrates BM25 hits from Chroma |
| `backend/qa/query_rewriter.py` | `expand_query`, `extract_keywords`, `transliterate_terms` (`rewrite_queries` is unchanged) |
| `backend/corpus/arabic_utils.py` | `normalize_arabic`, `fold_for_search`, `tokenize`, `contains_phrase` |
| `backend/corpus/bm25_index.py` | uses `tokenize` for both documents and queries |
| `backend/evaluation/` | metrics, runner, CLI, seed benchmark |

### Interface

```python
from retrieval.config import RetrievalConfig
from retrieval.orchestrator import retrieve_evidence

result = retrieve_evidence(
    query,                 # the (resolved) user question — the reranker scores against this
    variants,              # [{text, kind, origin_query}], [] = original only
    RetrievalConfig.from_env(),
    intent='general',      # 'quran_verse' skips diversification
    dense_retriever=None,  # defaults to retrieve_dense_all_corpora
)
result = {
    'chunks': [...],       # existing chunk shape + matched_variants + retrieval_scores
    'variants': [...],
    'mode': 'dense+sparse+rerank',  # retrievers that actually contributed
    'status': {'dense': 'ok', 'sparse': 'unavailable'},  # ok | disabled | unavailable | error
    'rerank_status': 'disabled',    # applied | disabled | unavailable | error
    'rerank_error': '',
    'timings': {'dense': s, 'sparse': s, 'fusion': s, 'rerank': s, 'total': s},
    'counts': {'dense': n, 'sparse': n, 'fused': n, 'returned': n},
}
```

Each chunk keeps `id`, `text`, `metadata` and `distance`. Two keys are added:

- `matched_variants` — `[{index, kind}]`, the variants that retrieved this
  passage. It holds the index and kind only, never the variant text.
- `retrieval_scores` — `{dense_rank, sparse_rank, rrf, rerank}` and, for
  queries that contain an Arabic phrase, `phrase_match`. A rank is the best
  1-based rank across that retriever's lists. A score is `None` when that
  stage did not score the chunk.

`distance` is `None` for passages found only by BM25.

**Expansions are never evidence.** Only stored passages are returned. HyDE
passages, sub-queries, keywords and transliterations steer retrieval only.
The chunk's text and metadata are exactly what Chroma stored. Tests check
that HyDE text never appears in chunks, sources or the generation prompt.

**Failure handling.** BM25 is skipped when an index file is missing
(`status.sparse = 'unavailable'`). If BM25 or Chroma hydration fails, the
status is `'error'` and dense results are still used. A failed reranker keeps
the fused order. If dense retrieval fails and nothing else produced a
candidate, the dense exception is re-raised. The view then shows its error
message instead of a misleading "no grounded source" answer.

### `pipeline_meta['retrieval']`

```json
{
  "mode": "dense",
  "variants": [{"kind": "original", "text": "..."}, {"kind": "hyde", "text": "..."}],
  "status": {"dense": "ok", "sparse": "unavailable"},
  "rerank_status": "disabled",
  "timings": {"expansion": 0.81, "dense": 0.42, "sparse": 0.0, "fusion": 0.0, "rerank": 0.0, "total": 0.43},
  "counts": {"dense": 31, "sparse": 0, "fused": 31, "returned": 10}
}
```

### Query variants

`expand_query(query, intent)` returns the original query first, followed by:

| kind | source | LLM call |
|---|---|---|
| `hyde` | `rewrite_queries` (unchanged prompt) | yes |
| `sub_query` | `rewrite_queries`, `fiqh` intent only | yes |
| `keywords` | search tokens minus English/Indonesian/Arabic function words | no |
| `transliteration` | known romanized terms mapped to Arabic script (e.g. `sabr` → `صبر`, `zakat` → `زكاة`) | no |

Variants that are empty, or that equal an earlier variant after search
folding, are dropped. Phase 1 and `quran_verse` lookups use the original
query only, as before. The transliteration table contains vocabulary only,
never Quran or Hadith text.

### Diversification

At most `RETRIEVAL_MAX_PER_GROUP` passages per surah (`Q 2`) or hadith
collection (`C Bukhari`) stay in place. Further passages from the same group
move behind more diverse evidence. So do near-duplicates: passages whose
token-set Jaccard with an already selected passage is 0.8 or more, such as
the same matn in two collections. Nothing is dropped, so moved passages still
fill any remaining slots. Diversification is skipped for `quran_verse`
intents, because a surah lookup needs contiguous ayat.

Phase 1 has no intent router, so the exemption never applies there. A surah
lookup in phase 1 can show only 3 ayat of that surah among the top sources.
Production defaults to phase 2. Set `RETRIEVAL_DIVERSIFY=false` to restore
pure relevance order.

## Arabic processing

Normalization only builds search representations. Canonical and displayed
text is never modified, and tests check this for BM25 builds and
orchestrator output.

`normalize_arabic(text)` is conservative. The citation verifier and the
claim verifier use it, and its signature is unchanged. It applies:

- NFKD normalization, which also expands presentation-form ligatures (ﻻ, ﷲ)
- removal of harakat and tanween (U+064B–065F), the dagger alef (U+0670),
  Quranic annotation marks (U+0610–061A, U+06D6–06ED) and tatweel
- alef variants أ إ آ ٱ → ا
- hamza-seat policy: أ إ ؤ ئ reduce to their seat letter (ا ا و ي). A
  standalone ء is kept.
- Persian/Urdu letters ک ی ہ → ك ي ه
- Arabic-Indic (٠–٩) and Persian (۰–۹) digits → ASCII
- ، ؛ ؟ « » → `, ; ? " "`
- whitespace collapsing

It keeps ى and ة, and it does not change case.

`fold_for_search(text)` is aggressive and used only for search. On top of
`normalize_arabic` it applies:

- ى → ي and ة → ه, so either spelling matches
- removal of Latin diacritics
- removal of transliteration apostrophes (`Qur'an` and `quran` become the
  same token)
- casefolding of English and Indonesian
- a space between Arabic and Latin runs
- punctuation → space

`tokenize(text)` splits the folded text. BM25 uses it for both documents and
queries.

`contains_phrase(text, phrase)` checks whole-word containment of the folded
phrase in folded text. The orchestrator uses it for exact-phrase promotion:
any Arabic span of two or more words in the query is matched against each
candidate's canonical `text_ar`.

Known limitations:

- There is no stemming. `صبر` does not match `الصبر` in BM25. Dense retrieval
  covers morphology.
- Dropping the dagger alef turns Uthmani `ٱلْعَـٰلَمِينَ` into `العلمين`, while
  imlaei spelling gives `العالمين`. Index and query in the same script where
  possible.
- The BM25 indexes hold Arabic text only. Latin-script queries reach them
  through the transliteration variant.

## BM25 indexes

The orchestrator loads `{BM25_INDEX_DIR}/quran_collection.pkl` and
`hadith_collection.pkl`, and caches them per process. Build them from Chroma
with:

```bash
cd backend && python manage.py build_indexes
```

**Rebuild indexes that were pickled before this change.** Document tokens
now go through `tokenize`. The command and ingest code are unchanged, and
`BM25Index.build` applies the tokenizer itself.

Note: `build_indexes` reads `metadata['text_ar']`. Collections created by
the external `ingest_divinityai_to_chroma.py` store Quran Arabic under
`ayah_ar` (see `_normalize_metadata`). Their Quran index can come out empty
until that command maps the field. The command is owned by the corpus
management code.

## Configuration

These env vars are read by `RetrievalConfig.from_env()`. The defaults keep
the previous behaviour working.

| Variable | Default | Meaning |
|---|---|---|
| `RETRIEVAL_USE_DENSE` | `true` | dense (Chroma + Ollama) retrieval |
| `RETRIEVAL_USE_SPARSE` | `true` | BM25; skipped automatically when index files are missing |
| `RETRIEVAL_USE_RERANK` | `false` | cross-encoder reranking |
| `RETRIEVAL_USE_EXPANSION` | `true` | HyDE / sub-query / keyword / transliteration variants (phase ≥ 2) |
| `RETRIEVAL_DIVERSIFY` | `true` | surah/collection cap + near-duplicate demotion |
| `RETRIEVAL_CANDIDATE_K` | `30` | fused candidates kept for rerank and diversification |
| `RETRIEVAL_TOP_K` | `10` | chunks returned; the pipeline uses `max(top_k, max_sources)` |
| `RETRIEVAL_DENSE_K` | `10` | dense hits per corpus per variant |
| `RETRIEVAL_SPARSE_K` | `10` | BM25 hits per corpus per variant |
| `RETRIEVAL_MAX_PER_GROUP` | `3` | diversification cap per surah / collection |
| `BM25_INDEX_DIR` | `~/.divinityai/bm25_indexes` | BM25 pickle directory |
| `RERANK_PROVIDER` | `none` | `none`, `http` or `local` |
| `RERANK_URL` | — | full `/rerank` endpoint URL (`http` provider) |
| `RERANK_MODEL` | `BAAI/bge-reranker-v2-m3` | model name (Cohere-style body and `local`) |
| `RERANK_API_KEY` | — | sent as `Authorization: Bearer …` |
| `RERANK_API_STYLE` | `tei` | `tei` sends `{query, texts}`; `cohere` sends `{model, query, documents, top_n}` (Cohere, Jina) |
| `RERANK_TIMEOUT` | `10` | seconds per HTTP request |
| `RERANK_BATCH_SIZE` | `32` | documents per request or predict batch |

Reranking runs only when `RETRIEVAL_USE_RERANK=true` **and**
`RERANK_PROVIDER` is not `none`.

## Reranker setup

The reranker only reorders passages that were already retrieved. It scores
`source_tag + text_ar + text_en` against the original question.

**Self-hosted with Text Embeddings Inference (TEI).** Pick a current image tag
from the TEI documentation.

```bash
docker run -p 8080:80 ghcr.io/huggingface/text-embeddings-inference:<cpu-tag> \
    --model-id BAAI/bge-reranker-v2-m3
```

```env
RETRIEVAL_USE_RERANK=true
RERANK_PROVIDER=http
RERANK_URL=http://localhost:8080/rerank
RERANK_API_STYLE=tei
```

Inside Docker, use `http://host.docker.internal:8080/rerank`.

**Hosted, Cohere-compatible (Cohere, Jina, …):**

```env
RETRIEVAL_USE_RERANK=true
RERANK_PROVIDER=http
RERANK_URL=https://api.jina.ai/v1/rerank          # or https://api.cohere.com/v2/rerank
RERANK_API_STYLE=cohere
RERANK_MODEL=jina-reranker-v2-base-multilingual    # or the provider's multilingual rerank model
RERANK_API_KEY=...
```

Check the endpoint and model names against the provider's documentation. The
parser accepts both `[{index, score}]` and `{results: [{index, relevance_score}]}`.

**Local, in process.** This provider needs `sentence-transformers`, which is
not in `requirements.txt`. It is imported lazily. If the package is missing,
`rerank_status` is `unavailable` and nothing else changes.

```bash
pip install sentence-transformers
```

```env
RETRIEVAL_USE_RERANK=true
RERANK_PROVIDER=local
RERANK_MODEL=BAAI/bge-reranker-v2-m3
```

## Evaluation

`backend/evaluation/` is a plain package, not an installed app. Run it as a
module from `backend/`. It needs the same environment as the server: Ollama,
Chroma, BM25 files, an LLM provider for expansion modes, and a reranker for
rerank modes.

```bash
cd backend
python -m evaluation                                    # all retrieval modes, seed dataset
python -m evaluation --modes existing,dense_only,hybrid
python -m evaluation --e2e --price-per-call 0.0004      # also run PipelineService per item
python -m evaluation --dataset path/to/benchmark.json --out evaluation_results
```

Each run writes `retrieval_eval_<version>_<timestamp>.json`, which includes
per-item records, and a `.md` table to `--out` (default
`evaluation_results/`). Do not commit the results directory.

A mode degrades silently when its BM25 files or reranker are missing. Check
two columns before comparing modes:

- `ran` — the retrievers that actually contributed
- `rerank` — the reranker statuses seen

For example, `sparse_only` showing `ran: none` means no BM25 index was
loaded. The report also warns when no item is eligible for query expansion.
This is true of the seed set, where every ranked item is a verse lookup. In
that case `hybrid_rerank_expansion` cannot differ from `hybrid_rerank`, and
`existing` runs no rewriting.

### Modes

| Mode | What runs |
|---|---|
| `existing` | Previous behaviour: `rewrite_queries` (HyDE/sub-queries) + `retrieve_dense_all_corpora`, top 10 by distance |
| `dense_only` | orchestrator, dense only, original query |
| `sparse_only` | orchestrator, BM25 only |
| `hybrid` | dense + BM25 + RRF |
| `hybrid_rerank` | + cross-encoder |
| `hybrid_rerank_expansion` | + `expand_query` variants |

Item categories map to the intent the pipeline would route them to
(`quran_lookup` → `quran_verse`, `hadith_lookup` → `hadith`, `fiqh` → `fiqh`,
anything else → `general`). The same expansion and diversification rules as
the pipeline then apply.

### Metrics (`evaluation/metrics.py`, pure functions)

| Metric | Definition |
|---|---|
| Recall@5 / @10 | relevant tags found in the top k ÷ relevant tags |
| MRR | mean of 1 / rank of the first relevant tag (0 if none) |
| nDCG@10 | linear gains `Σ gain / log2(i+1)`. Gains come from `relevant_passages[].grade`, else 1 per expected tag |
| Arabic hit@10 | share of `language == "ar"` items with any relevant tag in the top 10 |
| P95 latency | nearest-rank 95th percentile of per-item seconds |
| Citation precision (e2e) | answer citations that are verified sources (`exact` / `normalized` / `fuzzy`) ÷ all answer citations |
| Citation support rate (e2e) | cited claims with status `supported` ÷ claims that carry a citation, micro-averaged |
| Unsupported claim rate (e2e) | claims `unsupported` or `contradicted` ÷ all claims, micro-averaged |
| Abstention accuracy (e2e) | `should_abstain` matches `answer_mode ∈ {out_of_scope, no_evidence}` |
| Cost per query (e2e) | mean `llm_calls` × `--price-per-call`. The LLM service reports no token usage. |

Items with `should_abstain: true` or no expected tags are excluded from the
ranking metrics.

The claim metrics read `response['verification']`:

```
{checked, claims: [{text, status, citations, supporting_sources}], summary, contradictions}
```

If responses carry no `verification` block, these metrics are `n/a` and the
report says so.

### Dataset format

```json
{
  "dataset_version": "0.1.0-seed",
  "review_status": "unreviewed_seed",
  "items": [{
    "id": "seed-001",
    "query": "What is Ayat al-Kursi?",
    "language": "en",
    "category": "quran_lookup",
    "expected_source_tags": ["Q 2:255"],
    "relevant_passages": [{"source_tag": "Q 2:255", "grade": 2}],
    "expected_answer_characteristics": ["cites [Q 2:255]"],
    "should_abstain": false,
    "notes": "...",
    "review_status": "unreviewed_seed"
  }]
}
```

`relevant_passages` holds references and grades only. Never store Quran or
Hadith text in a benchmark file.

### Seed dataset review status

`backend/evaluation/datasets/seed_v1.json` contains 8 items. Every item is
**`unreviewed_seed`**. A qualified reviewer must confirm each item before its
numbers inform decisions. The seed set contains:

- Ayat al-Kursi → Q 2:255, in English, Arabic and Indonesian
- Surah al-Ikhlas → Q 112:1–4, in English and Arabic
- Surah al-Fatiha → Q 1:1–7 (Hafs numbering)
- two off-domain abstention controls

There are no hadith items, because hadith tags are built as
`C {source}/{hadith_no}` from corpus metadata. Reviewers should add hadith
items once the collection names in the live corpus are confirmed. When an
item is reviewed, set its `review_status` to `reviewed` and bump
`dataset_version`.
