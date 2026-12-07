# Phase 4 backend — Quran & Hadith Explorer

Backend for the explorer described in `docs/phase4-api-contract.md` (the
API contract). This file covers models, commands, settings and behavior
that the contract does not spell out.

## Modules

| Path | Purpose |
|---|---|
| `backend/knowledge/explorer.py` | Shared read helpers: which published dataset versions are served, dataset reference objects, Arabic search folding, canonical-key lookup, pagination and the search throttle |
| `backend/knowledge/public_views.py`, `public_urls.py` | Public read-only API under `/api/v1/` (Quran, audio, tafsir, hadith, topics, cross-references) |
| `backend/knowledge/models.py` (`Reciter`) | Reciter audio URL template, one per dataset version |
| `backend/knowledge/management/commands/import_reciter.py` | Reciter importer |
| `backend/library/` | Private user data: bookmark collections, bookmarks, reading progress (`/api/v1/library/`) |

## Which data is served

- Public endpoints use `.published()` querysets only: the dataset must be
  `ingested` and approved in the admin. Nothing approved → empty lists or
  404. No placeholder text is ever returned.
- **Active Quran text dataset**: the most recently approved dataset that has
  `QuranVerse` rows. Set `KNOWLEDGE_QURAN_DATASET=<identifier>` to pin an
  identifier; its most recently approved version is used. If that
  identifier has no approved version, no Quran text is served (no fallback).
- Translations are listed only if they translate the verses of the active
  Quran dataset.
- For translations, tafsir works, hadith records and reciters, only the
  **most recently approved version of each dataset identifier** is served.
  "Most recently approved" orders by `approved_at` (missing values last),
  then `ingested_at`, then id.
- Cross-references never include `rejected` relationships, nor relationships
  whose dataset is not published. Editorial and AI relationships without a
  dataset are included, with their `provenance` and `status`.

## Arabic search

`QuranVerse.text_search` and `HadithRecord.text_search` hold
`corpus.arabic_utils.normalize_arabic` output: diacritics removed, alef
variants unified, but ة and ى kept. Search queries use `fold_for_search`,
which also folds ة → ه and ى → ي. The query applies the same two folds to the
stored column in SQL (`REPLACE`), so both sides compare equal. Each word of
the folded query must occur in the folded text (substring match).
`text_uthmani` and `text_ar` are never changed and are returned as stored.

A query is Arabic when it contains a character in U+0600–U+06FF. Other
queries match translation text case-insensitively.

## Models

`knowledge.Reciter` (`DatasetRecord`, unique per dataset + slug): `slug`,
`name`, `style`, `license`, `attribution`, `source_url`, `url_template`,
`offline_download_allowed`, `dataset`. `Reciter.audio_url(surah, verse)`
builds a verse URL from the template. DivinityAI hosts no audio.

`library` app (all rows are deleted with their user):

| Model | Fields | Constraints |
|---|---|---|
| `BookmarkCollection` | `user`, `name` (≤100), `description` (≤1000 via API), `created_at` | — |
| `Bookmark` | `user`, `target_key`, `kind` (`quran_verse`/`hadith`/`tafsir`), `label`, `collection` (nullable, set to null when the collection is deleted), `note` (≤5000 via API), `created_at`, `updated_at` | unique (`user`, `target_key`) |
| `ReadingProgress` | `user`, `kind` (`quran`/`hadith`), `position_key`, `updated_at` | unique (`user`, `kind`) |

`kind` and `label` are derived from published data when the bookmark is
created and stored, so `q` can search labels. Labels: verse
`"<surah transliteration> <surah>:<verse>"`, hadith
`"<collection slug> <number>"`, tafsir `"<work title> <surah>:<start>-<end>"`.
Only verse, hadith and tafsir keys can be bookmarked.

Migrations: `knowledge/migrations/0002_reciter.py`,
`library/migrations/0001_initial.py`.

## Library API behavior

- Session authentication with the existing CSRF flow; anonymous requests get
  403. Responses are `Cache-Control: no-store`.
- Every object lookup is filtered by the requesting user: another user's
  collection or bookmark id returns 404. A bookmark's `collection` must be
  one of the user's own collections (400 otherwise), on create and on
  `PATCH`.
- `POST /bookmarks/` with a key the user already bookmarked returns the
  existing bookmark with 200 and leaves it unchanged. `PATCH` changes only
  `collection` and `note`.
- `PUT /progress/<kind>/` accepts `quran` or `hadith` (other kinds 404). The
  key must be a published verse key for `quran` and a published hadith key
  for `hadith` (400 otherwise). Quran `percent` is
  `global_number / verses in the active Quran dataset × 100`, rounded to 2
  decimals; it is `null` for hadith or when the verse is no longer
  published.
- Export: `?format=json` (default) or `csv`. CSV cells that start with
  `=`, `+`, `-`, `@`, tab or carriage return are prefixed with `'` so
  spreadsheet apps do not run them as formulas.

## Throttling

Search endpoints use the DRF scoped throttle `knowledge.explorer.SearchRateThrottle`.
It counts only requests that carry `q`, per client IP (the public API does
not authenticate). Other endpoints are not throttled: no
`DEFAULT_THROTTLE_CLASSES` is set.

| Scope | Endpoint | Env var | Default |
|---|---|---|---|
| `quran_search` | `GET /api/v1/quran/search/` | `QURAN_SEARCH_THROTTLE_RATE` | `60/min` |
| `hadith_search` | `GET /api/v1/hadith/?q=...` | `HADITH_SEARCH_THROTTLE_RATE` | `60/min` |

Rates use DRF syntax (`<n>/sec|min|hour|day`). Throttle state is kept in
the default Django cache (local memory unless `CACHES` is configured), so
with several processes each process counts separately.

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `KNOWLEDGE_QURAN_DATASET` | empty | Pin the active Quran text dataset identifier |
| `QURAN_SEARCH_THROTTLE_RATE` | `60/min` | Rate for `quran_search` |
| `HADITH_SEARCH_THROTTLE_RATE` | `60/min` | Rate for `hadith_search` |

## Importing a reciter

1. Get the provider's verse-audio URL pattern and license. Check that the
   license allows linking to (and, if you set `offline_download_allowed`,
   downloading) the files.
2. Write a JSON file:

   ```json
   {
     "slug": "provider-reciter",
     "name": "<reciter name as published by the provider>",
     "style": "<optional, e.g. murattal>",
     "url_template": "https://<provider host>/<path>/{surah3}{verse3}.mp3",
     "offline_download_allowed": false
   }
   ```

   `url_template` must be an absolute `https://` URL. It may use only
   `{surah}`, `{verse}`, `{surah3}` and `{verse3}` (the last two are
   zero-padded to 3 digits), with no format specs, and it needs one surah
   and one verse placeholder. The host may not contain placeholders.
3. Import it:

   ```sh
   python manage.py import_reciter --file reciter.json \
       --identifier provider-reciter-audio --dataset-version 1.0 \
       --name "<dataset name>" --provider "<provider>" \
       --source-url https://<provider page> --license "<license>" \
       [--attribution "<required notice>"] [--downloaded-at 2026-01-01]
   ```

   The provenance flags, validation report and idempotency are the same as
   for the other importers (`docs/knowledge-datasets.md`).
4. Approve the dataset version in the admin. Until then the reciter is not
   listed.

## Contract deviations and clarifications

- **Deviation:** `GET /api/v1/xref/` is paginated:
  `{"key", "count", "next", "previous", "results"}`. Collection keys can have
  thousands of edges. The `key` and `results` fields are unchanged.
- Clarifications (now written into the contract): default `page_size` 50;
  `GET /library/collections/` returns `{"results": [...]}`; search query
  validation and Latin search without `translation`; hadith `q`, `grade`,
  `narrator` and `translation` semantics; export file shapes.
- More than 3 `translations` → 400. `surah` (search) must be an integer
  (400). `reciter` is required for surah audio (400); an unknown reciter → 404.
  A juz without verses → 404. `verse` for tafsir entries must be
  `<surah>:<verse>` (400).
- Hadith books without a `number` (legacy sources that name books only) are
  listed, but their chapters cannot be addressed by URL.
