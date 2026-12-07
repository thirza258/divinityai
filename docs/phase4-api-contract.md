# Phase 4 API contract — Quran & Hadith Explorer

Shared contract between the backend (Django/DRF) and the frontend explorer
(`frontend/library.html`). Field names are exact. Changes must be made here
first and reported, never silently.

## Conventions

- JSON, no envelope (matches the existing API). Lists that can grow are
  paginated with DRF page-number pagination:
  `{"count": n, "next": url|null, "previous": url|null, "results": [...]}`,
  query params `page` and `page_size` (default 50, max 100).
- Canonical keys follow `knowledge/keys.py`: `quran:<surah>:<verse>`,
  `quran:<surah>`, `hadith:<collection>:<number>`,
  `tafsir:<work>:<surah>:<start>-<end>`, `topic:<slug>`.
- Public endpoints (`AllowAny`) serve only published data
  (`.published()`: dataset `publication_approved=True`). When nothing is
  published they return empty lists / 404 — never placeholder content.
- Dataset reference objects: `{"identifier", "version", "name", "license",
  "attribution", "source_url"}` (called `dataset` below).
- Active Quran text dataset: the most recently approved dataset that has
  `QuranVerse` rows; override with env `KNOWLEDGE_QURAN_DATASET=<identifier>`.
- Private endpoints require session auth (existing CSRF cookie flow in
  `frontend/src/api.js`) and enforce ownership: another user's object is a 404.

## Quran (public)

`GET /api/v1/quran/surahs/` → list (not paginated) of
`{"number", "key", "name_ar", "transliteration", "translation",
"revelation_type", "verse_count"}`; response also includes the text dataset:
`{"dataset": dataset, "results": [...]}`.

`GET /api/v1/quran/juz/` → `{"results": [{"juz", "start_key", "end_key",
"verse_count"}]}` (from `QuranVerse.juz`).

`GET /api/v1/quran/translations/` → `{"results": [{"identifier", "language",
"translator", "publisher", "edition", "publication_year", "license",
"source_url", "dataset": dataset}]}` — one entry per published translation
dataset identifier (latest approved version).

`GET /api/v1/quran/surahs/<n>/verses/?translations=<id>,<id>` and
`GET /api/v1/quran/juz/<n>/verses/?translations=...` → paginated verses:

```json
{"key": "quran:2:255", "surah": 2, "number": 255, "global_number": 262,
 "text_uthmani": "...", "juz": 3, "hizb": 5, "rub": 17, "sajdah": null,
 "page": 42,
 "translations": [{"identifier": "...", "language": "en", "translator": "...",
                   "text": "..."}]}
```
(numbers above are illustrative of types only.) `translations` contains only
the requested identifiers that exist for that verse, in request order; up to 3.

`GET /api/v1/quran/verses/<surah>/<verse>/?translations=...` → one verse
(same shape) plus `"surah_info": {number, name_ar, transliteration}`,
`"tafsir_works": [slug, ...]` (published works with an entry covering it),
`"dataset": dataset`.

`GET /api/v1/quran/search/?q=<text>&translation=<id>&surah=<n>` → paginated
`{"key", "surah", "number", "text_uthmani", "translation": {identifier, text}|null,
"match": "arabic"|"translation"}`. Arabic queries match `text_search` with the
search folding from `corpus.arabic_utils` (normalization never alters
`text_uthmani`); Latin queries match the chosen translation's text
(case-insensitive). `q` shorter than 2 characters, or with nothing left after
folding (e.g. only punctuation or diacritics) → 400. Backend clarifications:
an Arabic query matches when every folded query word occurs in the verse;
without `translation`, a Latin query searches every published translation and
`translation` is the first matching one (by identifier); an Arabic query
returns `translation` only when `translation` is given. Rate-limited per
client IP (throttle scope `quran_search`) → 429 when exceeded.

## Audio (public)

Model `Reciter` (new): `slug, name, style, license, attribution, source_url,
url_template, offline_download_allowed, dataset`. `url_template` uses
`{surah}`, `{verse}`, `{surah3}`, `{verse3}` (zero-padded to 3) placeholders and
must be `https://`. Imported with `import_reciter` (provenance flags as the
other importers). No audio is hosted by DivinityAI.

`GET /api/v1/quran/reciters/` → `{"results": [{"slug", "name", "style",
"license", "attribution", "source_url", "offline_download_allowed"}]}`.

`GET /api/v1/quran/surahs/<n>/audio/?reciter=<slug>` →
`{"reciter": {...}, "results": [{"key": "quran:<n>:<v>", "url": "https://..."}]}`
for every published verse of the surah, in order.

## Tafsir (public)

`GET /api/v1/tafsir/works/` → `{"results": [{"slug", "title", "author",
"edition", "language", "license", "attribution", "dataset": dataset}]}`.

`GET /api/v1/tafsir/entries/?verse=<surah>:<verse>&works=<slug>,<slug>` →
`{"results": [{"key", "work": {slug, title, author, edition, language},
"surah", "verse_start", "verse_end", "volume", "page", "text_original",
"text_translation"}]}` — entries whose range covers the verse; works filter
optional. Original source text only; nothing generated.

## Hadith (public)

`GET /api/v1/hadith/collections/` → `{"results": [{"slug", "name_en", "name_ar",
"book_count", "hadith_count"}]}` (published records only).

`GET /api/v1/hadith/collections/<slug>/books/` → `{"results": [{"number",
"name_en", "name_ar", "hadith_count"}]}`.

`GET /api/v1/hadith/collections/<slug>/books/<book>/chapters/` →
`{"results": [{"number", "title_en", "title_ar"}]}`.

`GET /api/v1/hadith/?collection=&book=&chapter=&number=&q=&narrator=&grade=&topic=`
→ paginated summaries:

```json
{"key": "hadith:<slug>:<number>", "collection": "<slug>", "book": "<number>|null",
 "chapter": "<number>|null", "hadith_number": "...", "text_ar": "...",
 "translation": {"language", "translator", "text"}|null,
 "gradings": [{"grade", "grading_authority"}], "narrator": "..."}
```
`q` searches Arabic (folded) or translation text; `grade` matches attributed
gradings only; `topic` is a topic slug via `hadith_mentions_topic` relationships
that are not `rejected`. When `q` is given it must have at least 2
searchable characters (400 otherwise) and the request is rate-limited (scope
`hadith_search`, 429). `grade` is a case-insensitive exact match; `narrator`
a case-insensitive substring match. `translation` is the record's first
published translation in source order.

`GET /api/v1/hadith/<slug>/<number>/` → full record:
`{"key", "collection": {slug, name_en, name_ar}, "book": {number, name_en, name_ar}|null,
"chapter": {number, title_en, title_ar}|null, "hadith_number", "alternate_numbers",
"text_ar", "narrator", "isnad", "source_edition", "translations": [{language,
translator, text}], "gradings": [{grade, grading_authority, source}],
"dataset": dataset}`. An absent grading stays an empty list — the UI must say
"No grading recorded in this dataset", never infer authenticity.

## Topics and cross-references (public)

`GET /api/v1/topics/?q=` → `{"results": [{"slug", "name", "description"}]}`.

`GET /api/v1/xref/?key=<canonical key>` → paginated (deviation: a key such as
`hadith:<collection>` can have thousands of edges)
`{"key", "count", "next", "previous", "results": [{"subject_key",
"predicate", "object_key", "direction": "outgoing"|"incoming", "provenance":
"source"|"editorial"|"ai_inferred", "status", "provenance_detail",
"dataset": dataset|null}]}`. `rejected` relationships are excluded. UI labels:
source → "Stated in the source", editorial → "Editorial metadata",
ai_inferred → "AI suggestion — not reviewed". AI suggestions are never shown
as established references.

## Library (private, authenticated)

`GET/POST /api/v1/library/collections/`, `PATCH/DELETE /api/v1/library/collections/<id>/`
→ `{"id", "name", "description", "created_at"}`. The `GET` list (not
paginated) is `{"results": [...]}`.

`GET /api/v1/library/bookmarks/?q=&kind=&collection=` (paginated),
`POST /api/v1/library/bookmarks/` with
`{"target_key", "collection": id|null, "note": ""}`,
`PATCH/DELETE /api/v1/library/bookmarks/<id>/` (collection, note) →
`{"id", "target_key", "kind": "quran_verse"|"hadith"|"tafsir", "collection": id|null,
"note", "label", "created_at", "updated_at"}`. `kind` and `label` (e.g.
"Al-Baqarah 2:255", "bukhari 52") are derived server-side; `target_key` must
exist in published data (400 otherwise); one bookmark per user and key
(posting again returns the existing one with 200). `q` searches note and label.

`GET /api/v1/library/bookmarks/export/?format=json|csv` → file download of the
user's bookmarks with notes, labels, keys and collection names. JSON:
`{"bookmarks": [{"target_key", "kind", "label", "note", "collection": name|null,
"created_at", "updated_at"}]}`; CSV: the same columns, with cells starting
`= + - @` (or tab/CR) prefixed with `'`. Default format `json`; other → 400.

`GET /api/v1/library/progress/` → `{"results": [{"kind": "quran"|"hadith",
"position_key", "updated_at", "percent": number|null}]}`;
`PUT /api/v1/library/progress/<kind>/` with `{"position_key"}` → saves last-read
position (validated against published data). `percent` for Quran =
global_number / total published verses × 100.
