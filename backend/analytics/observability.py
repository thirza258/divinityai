"""Helpers that record model usage without ever affecting a request.

Recording must be best-effort: if analytics storage is unavailable the AI
pipeline continues normally.
"""

import logging
import os
import time
from decimal import Decimal, InvalidOperation

logger = logging.getLogger('divinityai.analytics')


def _rate(name: str, default: str) -> Decimal:
    try:
        return Decimal(os.getenv(name, default))
    except (InvalidOperation, ValueError):
        return Decimal(default)


def _tokens(usage) -> tuple[int, int, int]:
    """Extract prompt/completion/total from provider usage metadata."""
    if not isinstance(usage, dict):
        return 0, 0, 0
    prompt = usage.get('prompt_tokens') or usage.get('input_tokens') or 0
    completion = usage.get('completion_tokens') or usage.get('output_tokens') or 0
    total = usage.get('total_tokens') or (prompt + completion)
    try:
        return int(prompt), int(completion), int(total)
    except (TypeError, ValueError):
        return 0, 0, 0


def record_llm_usage(*, provider='openrouter', model='', purpose='generation', usage=None,
                     latency_ms=0, status='ok', error_type=''):
    """Persist one usage row. Returns the row or ``None`` on any failure."""
    try:
        from .models import LLMUsage

        prompt, completion, total = _tokens(usage)
        input_rate = _rate('LLM_COST_INPUT_PER_MILLION', '0')
        output_rate = _rate('LLM_COST_OUTPUT_PER_MILLION', '0')
        cost = (Decimal(prompt) * input_rate + Decimal(completion) * output_rate) / Decimal(1_000_000)
        return LLMUsage.objects.create(
            provider=provider[:40], model=(model or '')[:120], purpose=purpose[:40],
            prompt_tokens=prompt, completion_tokens=completion, total_tokens=total,
            estimated_cost_usd=cost.quantize(Decimal('0.000001')),
            latency_ms=max(0, int(latency_ms or 0)), status=status, error_type=(error_type or '')[:120],
        )
    except Exception as exc:  # pragma: no cover - defensive by design
        logger.warning('Could not record LLM usage: %s', exc)
        return None


class Timer:
    def __enter__(self):
        self.start = time.monotonic()
        return self

    def __exit__(self, *exc_info):
        self.elapsed_ms = round((time.monotonic() - self.start) * 1000)
        return False