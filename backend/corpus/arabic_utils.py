"""
Arabic text normalization for BM25 indexing, search and citation verification.

Two levels, both pure functions that return a *new* string — canonical and
displayed text is never modified in place:

:func:`normalize_arabic` — conservative, used for citation verification and
comparison.  Steps (in order):

1. Unicode NFKD normalization — decompose precomposed characters and
   presentation forms (ligatures such as ﻻ become their base letters)
2. Strip diacritics: tashkeel/harakat (U+064B–U+065F), dagger alef (U+0670),
   Quranic annotation marks (U+0610–U+061A, U+06D6–U+06ED)
3. Normalize alef variants (أ إ آ ٱ → ا)
4. Hamza-seat policy: a hamza carried on a seat (أ إ ؤ ئ) reduces to its seat
   letter (ا ا و ي) — a side effect of step 1 + 2, since NFKD splits the hamza
   into a combining mark.  A standalone hamza (ء) is kept.
5. Persian/Urdu letter variants (ک ی ہ → ك ي ه)
6. Arabic-Indic and Persian digits → ASCII digits
7. Arabic punctuation (، ؛ ؟ « ») → ASCII equivalents
8. Strip tatweel (kashida: ـ)
9. Collapse whitespace

Alif maqsura (ى) and ta marbuta (ة) are kept: they distinguish words and
the citation verifier compares exact spellings.

:func:`fold_for_search` — aggressive, used only for search representations
(BM25 tokens, phrase matching, keyword extraction).  On top of
:func:`normalize_arabic` it folds ى → ي and ة → ه (so either spelling
matches), strips Latin diacritics and apostrophe-like transliteration marks,
casefolds English/Indonesian text, separates Arabic from Latin runs, and
turns punctuation into spaces.
"""

import re
import unicodedata

# Diacritics: Quranic annotation signs (U+0610..U+061A), harakat, shadda,
# sukun and combining hamza/madda (U+064B..U+065F), dagger alef (U+0670),
# Quranic pause marks and small high/low signs (U+06D6..U+06ED).
TASHKEEL_PATTERN = re.compile('[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]')

# Tatweel / kashida character
TATWEEL_PATTERN = re.compile('\u0640+')

# Alef variants → bare alef
ALEF_MAP = str.maketrans({'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا'})

# Persian/Urdu letters, Arabic-Indic/Persian digits, Arabic punctuation
_CHAR_MAP = str.maketrans({
    'ک': 'ك', 'ی': 'ي', 'ہ': 'ه',
    **{chr(0x0660 + i): str(i) for i in range(10)},
    **{chr(0x06F0 + i): str(i) for i in range(10)},
    '،': ',', '؛': ';', '؟': '?', '«': '"', '»': '"',
})

# Search-only folds: alif maqsura → ya, ta marbuta → ha
_SEARCH_FOLD_MAP = str.maketrans({'ى': 'ي', 'ة': 'ه'})

# Apostrophe-like marks used in transliteration (Qur'an, duʿāʾ) are removed
# so "qur'an" and "quran" produce the same token.
_APOSTROPHES = re.compile("['\u2018\u2019`\u02BC\u02BB\u02BE\u02BF]")

_ARABIC_RUN = re.compile('([\u0600-\u06FF]+)')
_NON_WORD = re.compile(r'[\W_]+')


def normalize_arabic(text: str) -> str:
    """Normalize Arabic text for comparison and BM25 tokenization.

    Conservative: keeps ى and ة (see :func:`fold_for_search` for the
    search-only folds) and does not change case.

    Returns the normalized string.
    """
    if not text:
        return ""

    # Step 1: NFKD normalization — decomposes e.g. أ (precomposed) → ا + ◌ٔ
    text = unicodedata.normalize('NFKD', text)

    # Step 2: Strip diacritics, including Quranic annotation marks
    text = TASHKEEL_PATTERN.sub('', text)

    # Step 3: Normalize alef variants
    text = text.translate(ALEF_MAP)

    # Steps 5–7: Persian letters, digits, punctuation
    text = text.translate(_CHAR_MAP)

    # Step 8: Strip tatweel
    text = TATWEEL_PATTERN.sub('', text)

    # Step 9: Collapse whitespace
    text = re.sub(r'\s+', ' ', text).strip()

    return text


def fold_for_search(text: str) -> str:
    """Return the search representation of *text* (any script).

    Never store the result as display text — it is lossy by design.
    """
    text = normalize_arabic(text).translate(_SEARCH_FOLD_MAP)
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    text = _APOSTROPHES.sub('', text.casefold())
    text = _ARABIC_RUN.sub(r' \1 ', text)
    return ' '.join(token for token in _NON_WORD.split(text) if token)


def tokenize(text: str) -> list[str]:
    """Arabic-aware tokenizer for BM25 and keyword matching.

    Handles mixed Arabic/Latin input: ``"meaning of الصبر"`` →
    ``['meaning', 'of', 'الصبر']``.  Idempotent on already-normalized text.
    """
    return fold_for_search(text).split()


def contains_phrase(text: str, phrase: str) -> bool:
    """Whole-word containment of *phrase* in *text*, after search folding."""
    needle = fold_for_search(phrase)
    return bool(needle) and f' {needle} ' in f' {fold_for_search(text)} '
