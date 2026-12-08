"""Computational Arabic analysis.

This module is deliberately a *computational* aid. Affix stripping and root
candidacy are heuristic; the response says so and represents ambiguity rather
than choosing one "correct" analysis. It never changes canonical Quran or
hadith text: search/analysis uses folded copies only.
"""

import re
from functools import lru_cache

from django.core.cache import cache
from django.db.models import Q

from corpus.arabic_utils import fold_for_search, normalize_arabic, tokenize

ARABIC_LETTER = re.compile(r'[ء-ي]')
WEAK = set('اوي')
PREFIXES = ('وال', 'بال', 'كال', 'فال', 'لل', 'ال', 'و', 'ف', 'ب', 'ك', 'ل', 'س')
SUFFIXES = ('هما', 'كما', 'هم', 'هن', 'كم', 'كن', 'نا', 'ها', 'ه', 'ك', 'ي',
            'ون', 'ين', 'ان', 'ات', 'ة', 'ا', 'و')
DICTIONARY_LIMIT = 12
QURAN_OCCURRENCE_LIMIT = 60
CACHE_SECONDS = 60 * 60

DISCLAIMER = (
    'This is computational analysis based on letter patterns and affix rules, '
    'not a scholarly grammatical judgment. Multiple analyses may be possible; '
    'the original Arabic spelling is preserved, and the Quran/hadith text is never modified.'
)


def is_arabic(text: str) -> bool:
    return bool(ARABIC_LETTER.search(text or ''))


def _letters(text: str) -> str:
    return ''.join(ch for ch in normalize_arabic(text) if ARABIC_LETTER.match(ch))


@lru_cache(maxsize=4096)
def affix_analyses(word: str):
    """Return plausible (prefix, stem, suffix) analyses for a normalized word."""
    word = _letters(word)
    results = set()

    def walk(stem, prefix, suffix, prefix_depth, suffix_depth):
        results.add((prefix, stem, suffix))
        if prefix_depth < 2:
            for candidate in PREFIXES:
                if stem.startswith(candidate) and len(stem) - len(candidate) >= 2:
                    walk(stem[len(candidate):], prefix + candidate, suffix,
                         prefix_depth + 1, suffix_depth)
        if suffix_depth < 2:
            for candidate in SUFFIXES:
                if stem.endswith(candidate) and len(stem) - len(candidate) >= 2:
                    walk(stem[:-len(candidate)], prefix, candidate + suffix,
                         prefix_depth, suffix_depth + 1)

    walk(word, '', '', 0, 0)
    return sorted(results)


def _root_forms(letters: str):
    return [letters, ' '.join(letters), '-'.join(letters)]


def _dictionary_lookup(forms):
    """Dictionary entries whose word or lemma matches one of *forms*."""
    try:
        from knowledge.models import ArabicDictionaryEntry

        return list(
            ArabicDictionaryEntry.objects.published()
            .filter(Q(word__in=forms) | Q(lemma__in=forms))
            .select_related('root')
            .order_by('word')[:DICTIONARY_LIMIT]
        )
    except Exception:
        return []


def _dictionary_roots(forms):
    try:
        from knowledge.models import ArabicRoot

        return list(ArabicRoot.objects.published().filter(root__in=forms)[:10])
    except Exception:
        return []


def _root_candidates(stem: str):
    """Candidate roots for a stem, with a base confidence."""
    stem = _letters(stem)
    if len(stem) == 3:
        candidates = [(stem, 0.55, 'three-letter stem')]
        for index, letter in enumerate(stem):
            if letter in WEAK:
                for replacement in WEAK:
                    if replacement != letter:
                        candidate = stem[:index] + replacement + stem[index + 1:]
                        candidates.append((candidate, 0.4, 'weak-letter substitution'))
        # Doubled second/third letter (e.g. مدد → مد)
        if len(set(stem)) < 3:
            candidates.append((stem, 0.45, 'possible doubled root'))
        return candidates
    if len(stem) == 4:
        candidates = [(stem, 0.3, 'four-letter stem')]
        if stem[0] in 'يتنأ':
            candidates.append((stem[1:], 0.35, 'possible verb prefix'))
        if stem[1] in WEAK:
            candidates.append((stem[0] + stem[2] + stem[3], 0.35, 'possible hollow root'))
        if stem[-1] in WEAK:
            candidates.append((stem[:3], 0.35, 'possible defective root'))
        # A hollow pattern such as كِتَاب (kitāb) hides a weak letter inside
        # the root: removing it yields ك-ت-ب.
        for index, letter in enumerate(stem):
            if letter in WEAK:
                candidates.append((stem[:index] + stem[index + 1:], 0.5,
                                   'possible internal weak letter removed'))
        return candidates
    return [(stem, 0.2, 'long stem; dictionary required')] if len(stem) >= 5 else []


def _pos_hint(word: str, stem: str, prefix: str, suffix: str):
    hints = []
    if prefix.endswith('ال'):
        hints.append('definite article — likely a noun or adjective')
    if stem.startswith('ي'):
        hints.append('possible present-tense verb prefix (yāʾ)')
    if stem.startswith(('ت', 'ن', 'أ')):
        hints.append('possible present-tense or first-person verb prefix')
    if suffix in ('ون', 'ين', 'ان', 'ات'):
        hints.append('possible plural or dual ending')
    if suffix in ('ه', 'ها', 'هم', 'كم', 'نا', 'ي'):
        hints.append('possible attached pronoun')
    if word.endswith('ة'):
        hints.append('tāʾ marbūṭa — often feminine noun')
    return hints


def _entry_view(entry):
    return {
        'word': entry.word,
        'lemma': entry.lemma,
        'part_of_speech': entry.part_of_speech,
        'root': entry.root.root if entry.root_id and entry.root else '',
        'definitions': entry.definitions,
        'examples': entry.examples,
        'attribution': entry.attribution,
        'dataset': entry.dataset.identifier if entry.dataset_id else None,
    }


def analyze(word: str) -> dict:
    original = (word or '').strip()
    normalized = normalize_arabic(original)
    letters = _letters(original)
    if not letters:
        return {
            'word': original,
            'normalized': normalized,
            'script': 'latin' if original else 'unknown',
            'candidates': [],
            'dictionary_matches': [],
            'part_of_speech_hints': [],
            'notes': ['Arabic analysis requires an Arabic-script word.'],
            'disclaimer': DISCLAIMER,
        }

    forms = {letters, normalized, original}
    candidates = {}
    for prefix, stem, suffix in affix_analyses(letters):
        for root, confidence, reason in _root_candidates(stem):
            key = root
            if key not in candidates or candidates[key]['confidence'] < confidence:
                candidates[key] = {
                    'root': root,
                    'stem': stem,
                    'prefix': prefix,
                    'suffix': suffix,
                    'confidence': confidence,
                    'evidence': [reason],
                }
            elif reason not in candidates[key]['evidence']:
                candidates[key]['evidence'].append(reason)

    dictionary_roots = _dictionary_roots(
        [form for candidate in list(candidates) + [letters] for form in _root_forms(candidate)]
    )
    root_objects = {}
    for root in dictionary_roots:
        letters_root = _letters(root.root)
        root_objects[letters_root] = root

    dictionary_entries = _dictionary_lookup(sorted(forms | {candidate for candidate in candidates}))
    for entry in dictionary_entries:
        if entry.root_id and entry.root:
            root_letters = _letters(entry.root.root)
            candidate = candidates.setdefault(root_letters, {
                'root': root_letters, 'stem': _letters(entry.word), 'prefix': '', 'suffix': '',
                'confidence': 0.9, 'evidence': [],
            })
            if candidate['confidence'] < 0.9:
                candidate['confidence'] = 0.9
            candidate['evidence'].append('matches the published dictionary')
            candidate['part_of_speech'] = entry.part_of_speech
            candidate['lemma'] = entry.lemma
            candidate['definitions'] = entry.definitions[:4]
    for root in dictionary_roots:
        root_letters = _letters(root.root)
        candidate = candidates.setdefault(root_letters, {
            'root': root_letters, 'stem': letters, 'prefix': '', 'suffix': '',
            'confidence': 0.85, 'evidence': [],
        })
        candidate['confidence'] = max(candidate['confidence'], 0.85)
        candidate['evidence'].append('listed as a published Arabic root')

    ordered = sorted(candidates.values(), key=lambda item: (-item['confidence'], item['root']))[:6]
    hints = sorted({hint for _p, stem, suffix in affix_analyses(letters)
                    for hint in _pos_hint(letters, stem, _p, suffix)})
    notes = [
        'Analyses are ranked heuristically; a dictionary match is stronger than pattern alone.',
        'Affix stripping can produce more than one valid segmentation.',
    ]
    if not dictionary_entries:
        notes.append('No published dictionary entry matched this word, so roots are pattern-based only.')
    return {
        'word': original,
        'normalized': normalized,
        'script': 'arabic',
        'candidates': ordered,
        'dictionary_matches': [_entry_view(entry) for entry in dictionary_entries],
        'part_of_speech_hints': hints,
        'notes': notes,
        'disclaimer': DISCLAIMER,
    }


def _root_letter_set(value: str) -> str:
    return re.sub(r'[^' + 'ء-ي' + ']', '', normalize_arabic(value or ''))


def _token_root_candidates(token: str):
    letters = _letters(token)
    found = set()
    for _prefix, stem, _suffix in affix_analyses(letters):
        for root, _confidence, _reason in _root_candidates(stem):
            found.add(root)
        if len(stem) == 3:
            found.add(stem)
    return found


def _published_verses():
    from knowledge.models import QuranVerse

    return (
        QuranVerse.objects.published().select_related('surah')
        .only('number', 'surah__number', 'surah__transliteration', 'text_uthmani', 'text_search',
              'global_number')
        .order_by('global_number')
    )


def quran_root_occurrences(root: str):
    """Verses containing a word that heuristically derives from *root*.

    Scans the published Quran once per root and caches the result.
    """
    letters = _root_letter_set(root)
    if len(letters) < 2:
        return [], 'Enter at least two root letters.'
    cache_key = f'learning:root-occurrences:{letters}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached['occurrences'], cached.get('note', '')
    occurrences = []
    try:
        for verse in _published_verses():
            tokens = tokenize(verse.text_search or verse.text_uthmani or '')
            if any(letters in _token_root_candidates(token) for token in tokens):
                occurrences.append({
                    'key': f'quran:{verse.surah.number}:{verse.number}',
                    'surah': verse.surah.number,
                    'verse': verse.number,
                    'surah_name': verse.surah.transliteration,
                    'text_uthmani': verse.text_uthmani,
                })
                if len(occurrences) >= QURAN_OCCURRENCE_LIMIT:
                    break
        note = '' if occurrences else 'No published Quran verse matched this root heuristically.'
    except Exception:
        note = 'Quran data is not available in this deployment yet.'
    payload = {'occurrences': occurrences, 'note': note}
    try:
        cache.set(cache_key, payload, CACHE_SECONDS)
    except Exception:
        pass
    return occurrences, note


def quran_word_occurrences(word: str, limit: int = QURAN_OCCURRENCE_LIMIT):
    """Exact search-folded token occurrences of *word* in the published Quran."""
    from knowledge.explorer import filter_folded

    try:
        from knowledge.models import QuranVerse

        verses = (
            QuranVerse.objects.published().select_related('surah')
            .order_by('global_number')
        )
        if is_arabic(word):
            verses = filter_folded(verses, 'text_search', word)
        else:
            verses = verses.filter(text_search__icontains=word)
        occurrences = [
            {
                'key': f'quran:{verse.surah.number}:{verse.number}',
                'surah': verse.surah.number,
                'verse': verse.number,
                'surah_name': verse.surah.transliteration,
                'text_uthmani': verse.text_uthmani,
            }
            for verse in verses[:limit]
        ]
        return occurrences, ('' if occurrences else 'No published verse matched this word.')
    except Exception:
        return [], 'Quran data is not available in this deployment yet.'


def root_explorer(root: str):
    letters = _root_letter_set(root)
    if not letters or len(letters) > 5:
        return {'root': root, 'valid': False, 'note': 'Enter a root of two to five Arabic letters.'}
    forms = _root_forms(letters)
    dictionary_entries = _dictionary_lookup(sorted(set(forms) | {letters}))
    roots = _dictionary_roots(forms)
    occurrences, note = quran_root_occurrences(letters)
    return {
        'root': letters,
        'display': ' '.join(letters),
        'valid': True,
        'dictionary_roots': [
            {
                'root': item.root,
                'dataset': item.dataset.identifier if item.dataset_id else None,
                'attribution': item.dataset.attribution_requirements if item.dataset_id else '',
            }
            for item in roots
        ],
        'dictionary_entries': [_entry_view(entry) for entry in dictionary_entries],
        'quran_occurrences': occurrences,
        'occurrence_note': note,
        'analysis_note': (
            'Occurrences are word-level heuristic matches for root exploration. '
            'They are not a complete morphological index. Always read the canonical verse text.'
        ),
        'disclaimer': DISCLAIMER,
    }