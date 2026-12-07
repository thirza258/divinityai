"""
Pure evaluation metrics.  Every function returns ``None`` when the metric
is undefined for its input (e.g. no relevant documents), so callers can
average only over items where it applies.

Ranked inputs are lists of source tags (``"Q 2:255"``, ``"C Bukhari/1"``),
best first.
"""

import math

# Claim statuses produced by response['verification'] (claim verifier).
SUPPORTED = 'supported'
UNSUPPORTED_STATUSES = frozenset({'unsupported', 'contradicted'})


def mean(values) -> float | None:
    """Mean of the non-None values."""
    present = [v for v in values if v is not None]
    return sum(present) / len(present) if present else None


def recall_at_k(retrieved: list[str], relevant: set[str], k: int) -> float | None:
    """Share of relevant tags found in the top *k*."""
    if not relevant:
        return None
    return len(relevant & set(retrieved[:k])) / len(relevant)


def hit_at_k(retrieved: list[str], relevant: set[str], k: int) -> float | None:
    """1.0 if any relevant tag is in the top *k*, else 0.0."""
    if not relevant:
        return None
    return 1.0 if relevant & set(retrieved[:k]) else 0.0


def reciprocal_rank(retrieved: list[str], relevant: set[str]) -> float | None:
    """1 / rank of the first relevant tag; 0.0 when none was retrieved."""
    if not relevant:
        return None
    for rank, tag in enumerate(retrieved, 1):
        if tag in relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved: list[str], gains: dict[str, float], k: int) -> float | None:
    """nDCG@k with linear gains: ``DCG = Σ gain_i / log2(i + 1)``.

    A tag repeated in *retrieved* earns its gain once.
    """
    ideal = sorted((g for g in gains.values() if g > 0), reverse=True)[:k]
    if not ideal:
        return None
    idcg = sum(g / math.log2(i + 1) for i, g in enumerate(ideal, 1))
    dcg, seen = 0.0, set()
    for i, tag in enumerate(retrieved[:k], 1):
        if tag in gains and tag not in seen:
            dcg += gains[tag] / math.log2(i + 1)
        seen.add(tag)
    return dcg / idcg


def citation_precision(cited: list[str], valid: set[str]) -> float | None:
    """Share of cited tags that are valid (verified, retrieved sources)."""
    if not cited:
        return None
    return sum(1 for tag in cited if tag in valid) / len(cited)


def _claims(verifications: list[dict | None]) -> list[dict]:
    return [
        claim
        for v in verifications if v and v.get('checked')
        for claim in v.get('claims') or []
    ]


def citation_support_rate(verifications: list[dict | None]) -> float | None:
    """Across all checked answers: cited claims whose status is ``supported``
    divided by claims that carry at least one citation (micro-average)."""
    cited = [c for c in _claims(verifications) if c.get('citations')]
    if not cited:
        return None
    return sum(1 for c in cited if c.get('status') == SUPPORTED) / len(cited)


def unsupported_claim_rate(verifications: list[dict | None]) -> float | None:
    """Across all checked answers: claims ``unsupported`` or ``contradicted``
    divided by all claims (micro-average)."""
    claims = _claims(verifications)
    if not claims:
        return None
    return sum(1 for c in claims if c.get('status') in UNSUPPORTED_STATUSES) / len(claims)


def abstention_accuracy(pairs: list[tuple[bool, bool]]) -> float | None:
    """Share of ``(should_abstain, did_abstain)`` pairs that agree."""
    if not pairs:
        return None
    return sum(1 for expected, actual in pairs if expected == actual) / len(pairs)


def percentile(values: list[float], pct: float) -> float | None:
    """Nearest-rank percentile (P95 latency: ``pct=95``)."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(pct / 100 * len(ordered)) - 1)]


def cost_per_query(llm_calls: list[int], price_per_call: float | None) -> float | None:
    """Mean LLM cost per query.  Token usage is not reported by the
    generation service, so cost is estimated as calls × *price_per_call*."""
    if price_per_call is None or not llm_calls:
        return None
    return sum(llm_calls) * price_per_call / len(llm_calls)
