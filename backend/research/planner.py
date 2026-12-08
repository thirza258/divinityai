"""Deterministic research planning.

Planning itself makes no model call. The plan is a visible, editable list of
sub-questions, and the user must approve it before any retrieval or
generation begins.
"""

import re

DEFAULT_BUDGET = {
    'max_seconds': 120,
    'max_llm_calls': 4,
    'max_sources': 24,
    'max_subquestions': 4,
}
HARD_CAPS = {
    'max_seconds': 300,
    'max_llm_calls': 12,
    'max_sources': 40,
    'max_subquestions': 6,
}
class PlanError(ValueError):
    pass


def normalise_budget(raw: dict | None) -> dict:
    budget = dict(DEFAULT_BUDGET)
    for key, cap in HARD_CAPS.items():
        if raw and key in raw and raw[key] is not None:
            try:
                value = int(raw[key])
            except (TypeError, ValueError) as exc:
                raise PlanError(f'{key} must be an integer.') from exc
            if value < 1:
                raise PlanError(f'{key} must be at least 1.')
            budget[key] = min(value, cap)
    return budget


def _topic(question: str) -> str:
    text = ' '.join((question or '').split())
    text = re.sub(r'[?.!]+$', '', text).strip()
    if len(text) > 300:
        text = text[:297] + '...'
    return text or 'the research question'


def build_plan(question: str, budget: dict | None = None) -> dict:
    """Return a plan for *question* within *budget*.

    Sub-questions steer retrieval only; they are never evidence.
    """
    budget = normalise_budget(budget)
    topic = _topic(question)
    sub_questions = [
        f'Which Quranic passages address {topic}?',
        f'Which hadith passages address {topic}?',
        f'What interpretations, conditions or qualifications do the retrieved passages state about {topic}?',
    ][: budget['max_subquestions']]
    return {
        'scope': (
            'Evidence-grounded review of the available Quran, hadith and tafsir corpus. '
            'The report organises retrieved passages; it does not issue a ruling or claim consensus.'
        ),
        'question': question,
        'sub_questions': sub_questions,
        'methods': [
            'Hybrid dense and sparse retrieval over the published corpus',
            'Source identity retained for every passage',
            'Claim and citation audit before export',
        ],
        'limits': budget,
        'approval_required': True,
    }


def normalise_plan(raw: dict, *, question: str, budget: dict | None = None) -> dict:
    """Validate a user-edited plan. Unknown fields are discarded."""
    if not isinstance(raw, dict):
        raise PlanError('The plan must be an object.')
    budget = normalise_budget(budget or raw.get('limits'))
    plan = build_plan(question, budget)
    scope = raw.get('scope')
    if scope is not None:
        if not isinstance(scope, str) or len(scope) > 2000:
            raise PlanError('scope must be a string of at most 2000 characters.')
        plan['scope'] = scope.strip() or plan['scope']
    questions = raw.get('sub_questions')
    if questions is not None:
        if not isinstance(questions, list) or not questions:
            raise PlanError('sub_questions must be a non-empty list.')
        if len(questions) > budget['max_subquestions']:
            raise PlanError(f'At most {budget["max_subquestions"]} sub-questions are allowed.')
        cleaned = []
        for item in questions:
            if not isinstance(item, str) or not item.strip():
                raise PlanError('Each sub-question must be a non-empty string.')
            text = ' '.join(item.split())
            if len(text) > 500:
                raise PlanError('Each sub-question must be at most 500 characters.')
            cleaned.append(text)
        plan['sub_questions'] = cleaned
    plan['limits'] = budget
    return plan


def steps_for_plan() -> list[tuple[str, str]]:
    return [
        ('scope', 'Confirm scope and research plan'),
        ('retrieve', 'Retrieve evidence for each sub-question'),
        ('verify', 'Verify sources and deduplicate evidence'),
        ('compare', 'Group documented passages by source'),
        ('draft', 'Draft the research summary from retrieved evidence'),
        ('audit', 'Audit citations and unsupported claims'),
    ]