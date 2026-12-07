"""
Query rewriting — HyDE, sub-query decomposition, and deterministic
keyword / transliteration variants.

Generates richer query variants before retrieval to improve recall.
"""

import json
import logging

from django.conf import settings

from corpus.arabic_utils import fold_for_search, tokenize
from generation.llm_service import generate

logger = logging.getLogger(__name__)

HYDE_PROMPT = """\
You are a Quran and Hadith scholar.
Given the question: "{query}"
Write a short hypothetical passage (2–3 sentences) that would appear in an
authentic Hadith or Quranic tafsir that directly answers this question.
Ensure the passage is peaceful, tame, and strictly avoids promoting harm or dangerous actions.
Respond in the same language as the query. Arabic terms are welcome."""

SUBQUERY_PROMPT = """\
Decompose this Islamic jurisprudence question into 2–3 atomic sub-questions,
each answerable from Quran or Hadith independently.
Ensure sub-questions remain constructive, peaceful, and safe.
Return as JSON array of strings.
Query: "{query}\""""


def _get_model() -> str:
    return getattr(settings, 'OPENROUTER_CLASSIFIER_MODEL', 'google/gemini-2.5-flash')


def generate_hyde(query: str) -> str:
    """Generate a hypothetical document for HyDE retrieval."""
    try:
        return str(generate(
            prompt=HYDE_PROMPT.format(query=query),
            model=_get_model(),
            temperature=0.3,
        ))
    except Exception as exc:
        logger.warning("HyDE generation failed: %s", exc)
        return ""


def decompose_fiqh(query: str) -> list[str]:
    """Decompose a fiqh query into sub-questions."""
    try:
        result = generate(
            prompt=SUBQUERY_PROMPT.format(query=query),
            model=_get_model(),
            temperature=0.3,
        )
        parsed = json.loads(result)
        if isinstance(parsed, list):
            return parsed[:3]
    except (json.JSONDecodeError, TypeError, Exception) as exc:
        logger.warning("Sub-query decomposition failed: %s", exc)
    return []


def rewrite_queries(query: str, intent: str) -> dict:
    """Return dict with ``hyde`` and ``sub_queries`` lists."""
    result = {'hyde': [], 'sub_queries': []}

    # Always generate HyDE
    hyde = generate_hyde(query)
    if hyde:
        result['hyde'] = [hyde]

    # Sub-query decomposition for fiqh
    if intent == 'fiqh':
        subs = decompose_fiqh(query)
        if subs:
            result['sub_queries'] = subs

    return result


# ---------------------------------------------------------------------------
# Structured expansion with provenance
# ---------------------------------------------------------------------------

# Function words dropped by keyword extraction (English, Indonesian, Arabic).
# Folded with the search tokenizer so they compare equal to query tokens.
_STOPWORDS = frozenset(tokenize(
    'a an the of in on at to for from by with about and or as is are was were be been '
    'what which who whom whose how why when where does do did say says said tell me my i '
    'you your we our us it its this that these those there can could should would will please explain '
    'yang dan di ke dari apa apakah bagaimana mengapa kenapa siapa kapan adalah itu ini untuk '
    'dengan dalam tentang menurut tolong jelaskan ada akan pada oleh atau saya kami kita '
    'ما ماذا من في عن على إلى هل كيف لماذا متى أين هو هي ذلك هذا هذه التي الذي أو ثم '
    'قال يقول عند مع كان إن أن'
))

# Common romanized Islamic terms → Arabic script, so a Latin-script query
# can also match the Arabic text (BM25 indexes hold Arabic only).
# Vocabulary only — never Quran or Hadith text.
TRANSLITERATIONS = {
    'sabr': 'صبر',
    'salah': 'صلاة', 'salat': 'صلاة', 'shalat': 'صلاة', 'sholat': 'صلاة',
    'zakat': 'زكاة', 'zakah': 'زكاة',
    'sawm': 'صوم', 'siyam': 'صيام',
    'hajj': 'حج',
    'tawhid': 'توحيد', 'tauhid': 'توحيد',
    'taqwa': 'تقوى', 'takwa': 'تقوى',
    'iman': 'إيمان',
    'ihsan': 'إحسان',
    'rahmah': 'رحمة', 'rahmat': 'رحمة',
    'jannah': 'جنة',
    'jahannam': 'جهنم',
    'tawbah': 'توبة', 'taubat': 'توبة',
    'doa': 'دعاء',
    'dhikr': 'ذكر', 'zikir': 'ذكر',
    'riba': 'ربا',
    'wudu': 'وضوء', 'wudhu': 'وضوء',
    'sadaqah': 'صدقة', 'sedekah': 'صدقة',
    'nikah': 'نكاح',
    'talaq': 'طلاق',
    'shirk': 'شرك', 'syirik': 'شرك',
    'shukr': 'شكر', 'syukur': 'شكر',
    'ikhlas': 'إخلاص',
    'rizq': 'رزق', 'rezeki': 'رزق',
    'halal': 'حلال',
    'haram': 'حرام',
}


def _variant(text: str, kind: str, origin_query: str) -> dict:
    return {'text': text, 'kind': kind, 'origin_query': origin_query}


def extract_keywords(query: str) -> str:
    """Deterministic keyword variant: search tokens minus function words."""
    keywords = [
        token for token in tokenize(query)
        if token not in _STOPWORDS and (len(token) > 1 or token.isdigit())
    ]
    return ' '.join(dict.fromkeys(keywords))


def transliterate_terms(query: str) -> str:
    """Arabic-script forms of romanized Islamic terms found in *query*."""
    return ' '.join(dict.fromkeys(
        TRANSLITERATIONS[token] for token in tokenize(query) if token in TRANSLITERATIONS
    ))


def expand_query(query: str, intent: str) -> list[dict]:
    """Return retrieval variants with provenance, original first.

    Each variant is ``{text, kind, origin_query}`` with kind ``original``,
    ``hyde``, ``sub_query``, ``keywords`` or ``transliteration``.  Variants
    only steer retrieval; they are never evidence.  Duplicates (after search
    folding) are dropped.
    """
    rewritten = rewrite_queries(query, intent)
    candidates = (
        [_variant(query, 'original', query)]
        + [_variant(text, 'hyde', query) for text in rewritten.get('hyde', [])]
        + [_variant(str(text), 'sub_query', query) for text in rewritten.get('sub_queries', [])]
        + [_variant(extract_keywords(query), 'keywords', query)]
        + [_variant(transliterate_terms(query), 'transliteration', query)]
    )
    variants, seen = [], set()
    for variant in candidates:
        key = fold_for_search(variant['text'])
        if key and key not in seen:
            seen.add(key)
            variants.append(variant)
    return variants