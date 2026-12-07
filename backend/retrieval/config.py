"""
Retrieval configuration — env-driven flags for the evidence orchestrator.

Defaults keep the pre-Phase-2 behaviour working: dense retrieval and query
expansion stay on, BM25 runs only when its index files exist, and the
cross-encoder reranker is off until a provider is configured.
"""

import os
from dataclasses import dataclass
from pathlib import Path


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name, '').strip().lower()
    return default if not value else value in ('1', 'true', 'yes', 'on')


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name, '').strip()
    return int(value) if value else default


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name, '').strip()
    return float(value) if value else default


@dataclass(frozen=True)
class RetrievalConfig:
    use_dense: bool = True
    use_sparse: bool = True
    use_rerank: bool = False
    use_expansion: bool = True
    diversify: bool = True
    # Fused candidates kept for reranking and diversification.
    candidate_k: int = 30
    # Chunks returned to the pipeline.
    top_k: int = 10
    # Per corpus, per variant, per retriever.
    dense_k: int = 10
    sparse_k: int = 10
    rrf_k: int = 60
    # Diversification: chunks per surah / hadith collection before the rest
    # are moved behind more diverse evidence (never dropped).
    max_per_group: int = 3
    bm25_index_dir: str = str(Path.home() / '.divinityai' / 'bm25_indexes')
    # Reranker: 'none' | 'http' | 'local'
    rerank_provider: str = 'none'
    rerank_url: str = ''
    rerank_model: str = 'BAAI/bge-reranker-v2-m3'
    rerank_api_key: str = ''
    # HTTP request body: 'tei' ({query, texts}) or 'cohere' ({model, query, documents}; also Jina)
    rerank_api_style: str = 'tei'
    rerank_timeout: float = 10.0
    rerank_batch_size: int = 32

    @classmethod
    def from_env(cls) -> 'RetrievalConfig':
        default = cls()
        return cls(
            use_dense=_env_bool('RETRIEVAL_USE_DENSE', default.use_dense),
            use_sparse=_env_bool('RETRIEVAL_USE_SPARSE', default.use_sparse),
            use_rerank=_env_bool('RETRIEVAL_USE_RERANK', default.use_rerank),
            use_expansion=_env_bool('RETRIEVAL_USE_EXPANSION', default.use_expansion),
            diversify=_env_bool('RETRIEVAL_DIVERSIFY', default.diversify),
            candidate_k=_env_int('RETRIEVAL_CANDIDATE_K', default.candidate_k),
            top_k=_env_int('RETRIEVAL_TOP_K', default.top_k),
            dense_k=_env_int('RETRIEVAL_DENSE_K', default.dense_k),
            sparse_k=_env_int('RETRIEVAL_SPARSE_K', default.sparse_k),
            max_per_group=_env_int('RETRIEVAL_MAX_PER_GROUP', default.max_per_group),
            bm25_index_dir=os.getenv('BM25_INDEX_DIR', '').strip() or default.bm25_index_dir,
            rerank_provider=os.getenv('RERANK_PROVIDER', '').strip().lower() or default.rerank_provider,
            rerank_url=os.getenv('RERANK_URL', '').strip(),
            rerank_model=os.getenv('RERANK_MODEL', '').strip() or default.rerank_model,
            rerank_api_key=os.getenv('RERANK_API_KEY', '').strip(),
            rerank_api_style=os.getenv('RERANK_API_STYLE', '').strip().lower() or default.rerank_api_style,
            rerank_timeout=_env_float('RERANK_TIMEOUT', default.rerank_timeout),
            rerank_batch_size=_env_int('RERANK_BATCH_SIZE', default.rerank_batch_size),
        )
