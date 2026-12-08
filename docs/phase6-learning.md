# Phase 6 — Arabic Intelligence & Learning

## Arabic analysis

`learning/arabic.py` provides conservative, computationally labelled analysis:

- Unicode/Arabic normalization reuses `corpus.arabic_utils` (diacritic
  stripping, alef/ya/ta-marbuta folding for search only). Displayed and
  canonical text is never modified.
- Affix stripping explores definite articles, conjunction/preposition
  prefixes, pronoun/plural/dual suffixes and up to two layers of each.
- Root candidates include three-letter stems, weak-letter substitutions,
  hollow/defective patterns and dictionary-backed roots. Each candidate keeps
  its stem, prefix, suffix, evidence and a heuristic confidence.
- Several analyses are returned; none is declared a scholarly grammar
  judgment.
- Root exploration scans the published Quran once per root, caches the result
  and returns canonical `text_uthmani` with `quran:surah:verse` keys. It is a
  word-level heuristic, not a complete morphological index.

Endpoints (public, rate-limited):

```
GET /api/v1/learning/arabic/analyze?word=...
GET /api/v1/learning/arabic/roots                  # root catalogue
GET /api/v1/learning/arabic/roots?root=كتب
GET /api/v1/learning/arabic/word?word=...
```

## Vocabulary and spaced repetition

- `VocabularyDeck` may belong to a user or be a starter deck (user null).
- `VocabularyItem` keeps Arabic, transliteration, English/Indonesian
  translations, root, example and attribution.
- `VocabularyReview` uses an SM-2-style schedule: successful reviews increase
  the interval 1 → 6 → interval×ease; failed reviews reset repetitions,
  increment lapses and return in four hours.
- Daily queue prioritises due reviews, then unseen items from the user's decks
  and starter decks.

```
GET|POST /api/v1/learning/vocabulary/decks
GET|PATCH|DELETE /api/v1/learning/vocabulary/decks/<id>
GET|POST /api/v1/learning/vocabulary/decks/<id>/items
DELETE   /api/v1/learning/vocabulary/decks/<id>/items/<item_id>
GET      /api/v1/learning/vocabulary/daily?language=ar-en&limit=10
POST     /api/v1/learning/vocabulary/review       {item, quality 0–5}
GET      /api/v1/learning/vocabulary/summary
```

## Memorization

Plans cover at most 100 verses, validated against the standard surah verse
counts. Progress rows are created for every verse. Reviewing a verse with
`again`, `good` or `easy` schedules it and tracks lapses; weak verses are
those marked learning or with at least two lapses.

```
GET|POST /api/v1/learning/memorization/plans
GET|PATCH|DELETE /api/v1/learning/memorization/plans/<id>
GET      /api/v1/learning/memorization/plans/<id>/verses
POST     /api/v1/learning/memorization/plans/<id>/review
```

No speech-recognition certification is claimed. The UI explicitly frames
tracking as assistive practice and recommends a qualified teacher.

## Learning paths and quizzes

- Seven published paths are seeded: Quran reading, Quran vocabulary, Arabic
  fundamentals, Nahwu, Sarf, Hadith terminology and Islamic knowledge basics.
- Lessons include Markdown content, references and estimated minutes.
- Completion is per lesson; path progress is derived.
- Quizzes expose only reviewed questions. The answer key (correct index,
  explanation, references) is returned only after submission.
- Every seeded review question has an explanation and at least one reference.

```
GET  /api/v1/learning/paths
GET  /api/v1/learning/paths/<slug>
POST /api/v1/learning/lessons/<id>/complete
GET  /api/v1/learning/progress
GET  /api/v1/learning/quizzes
GET  /api/v1/learning/quizzes/<slug>
POST /api/v1/learning/quizzes/<slug>/submit
GET  /api/v1/learning/quizzes/<slug>/attempts
```

## Frontend

`learn.html` (`src/learn/`) provides Arabic tools, vocabulary decks/review,
memorization plans, learning paths and quizzes. Personal surfaces prompt for
sign-in and never cache data across accounts.

## Limitations

- Arabic morphology is heuristic, not a parser. Ambiguity is surfaced.
- Root occurrence scanning is cached and bounded; very large deployments
  should precompute a word/root index.
- Seed quiz keys were editorially checked against their cited references.
  New questions, and any religious-knowledge content beyond the introductory
  seed, should be marked `reviewed` only after appropriate specialist review.