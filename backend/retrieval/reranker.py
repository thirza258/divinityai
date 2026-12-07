"""
Cross-encoder reranking of retrieved passages against the original query.

Providers (``RetrievalConfig.rerank_provider``):

- ``http``  — a ``/rerank`` JSON API.  ``rerank_api_style='tei'`` sends
  ``{query, texts}`` (HuggingFace Text Embeddings Inference);
  ``'cohere'`` sends ``{model, query, documents, top_n}`` (Cohere, Jina and
  other Cohere-compatible servers).  Both response shapes are accepted:
  ``[{index, score}]`` and ``{results: [{index, relevance_score}]}``.
- ``local`` — ``sentence_transformers.CrossEncoder``, imported lazily and
  only if installed.
- ``none``  — reranking disabled.

A reranker never decides what is evidence: it only reorders passages that
were already retrieved.  Any failure falls back to the fused order.
"""

import logging
import time
from dataclasses import dataclass

import requests

from .config import RetrievalConfig

logger = logging.getLogger(__name__)

_local_models: dict = {}


@dataclass
class RerankResult:
    scores: list[float] | None
    status: str  # 'applied' | 'disabled' | 'unavailable' | 'error'
    latency: float  # seconds
    error: str = ''


def rerank(query: str, documents: list[str], config: RetrievalConfig) -> RerankResult:
    """Score each document against *query*; ``scores`` is None unless applied."""
    if not config.use_rerank or config.rerank_provider == 'none':
        return RerankResult(None, 'disabled', 0.0)
    if not documents:
        return RerankResult([], 'applied', 0.0)

    t0 = time.time()
    try:
        if config.rerank_provider == 'http':
            if not config.rerank_url:
                return RerankResult(None, 'unavailable', 0.0, 'RERANK_URL is not set')
            scores = _rerank_http(query, documents, config)
        elif config.rerank_provider == 'local':
            try:
                from sentence_transformers import CrossEncoder
            except ImportError:
                return RerankResult(None, 'unavailable', 0.0, 'sentence-transformers is not installed')
            scores = _rerank_local(CrossEncoder, query, documents, config)
        else:
            return RerankResult(None, 'unavailable', 0.0, f'unknown provider {config.rerank_provider!r}')
    except Exception as exc:
        logger.warning("Reranker failed, keeping fused order: %s", exc)
        return RerankResult(None, 'error', round(time.time() - t0, 3), str(exc)[:200])
    return RerankResult(scores, 'applied', round(time.time() - t0, 3))


def _rerank_http(query: str, documents: list[str], config: RetrievalConfig) -> list[float]:
    headers = {'Content-Type': 'application/json'}
    if config.rerank_api_key:
        headers['Authorization'] = f'Bearer {config.rerank_api_key}'

    scores: list[float | None] = [None] * len(documents)
    batch_size = max(1, config.rerank_batch_size)
    for start in range(0, len(documents), batch_size):
        batch = documents[start:start + batch_size]
        if config.rerank_api_style == 'cohere':
            payload = {'model': config.rerank_model, 'query': query, 'documents': batch, 'top_n': len(batch)}
        else:
            payload = {'query': query, 'texts': batch, 'truncate': True}
        resp = requests.post(config.rerank_url, json=payload, headers=headers, timeout=config.rerank_timeout)
        resp.raise_for_status()
        data = resp.json()
        items = data['results'] if isinstance(data, dict) else data
        for item in items:
            index = int(item['index'])
            if not 0 <= index < len(batch):
                raise ValueError(f'reranker returned out-of-range index {index}')
            score = item['relevance_score'] if 'relevance_score' in item else item['score']
            scores[start + index] = float(score)

    if any(score is None for score in scores):
        raise ValueError('reranker response is missing scores')
    return scores


def _rerank_local(cross_encoder_cls, query: str, documents: list[str], config: RetrievalConfig) -> list[float]:
    model = _local_models.get(config.rerank_model)
    if model is None:
        model = cross_encoder_cls(config.rerank_model)
        _local_models[config.rerank_model] = model
    scores = model.predict([(query, doc) for doc in documents], batch_size=config.rerank_batch_size)
    return [float(score) for score in scores]
