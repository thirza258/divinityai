# Knowledge Datasets

The `knowledge` Django app (`backend/knowledge/`) is the canonical,
provenance-aware store for Quran, hadith, tafsir and Arabic dictionary data.
ChromaDB and the BM25 indexes are derived from it and can be rebuilt.

This repository contains **no scripture data**. Download source files from
their publishers, check their licenses, then import them with the commands
below. Test fixtures are synthetic.

## Principles

- **Every record belongs to one `DatasetVersion`.** A dataset version is one
  `--identifier` plus one `--dataset-version`. Old versions are kept, so an
  earlier state can be reproduced.
- **Canonical text is immutable.** Verse text, hadith text and isnad,
  translation text and tafsir text cannot be changed by `save()`,
  `QuerySet.update()`, `bulk_update()` or upserting `bulk_create()`. These
  raise `CanonicalTextChanged`. Only importers write inside
  `knowledge.models.ingestion_context()`. In the admin, source records are
  view-only. To correct text, import a new dataset version.
- **Nothing is published until approved.** Imported versions start with
  `publication_approved=False`. Use the admin action **Approve selected
  datasets for publication**, which records who approved and when. Public
  consumers must use `.published()` querysets. The vector index sync uses
  only published records.
- **Gradings are never inferred.** A `HadithGrading` row always names its
  `grading_authority`. If a hadith has no grading row, its grading is
  unknown. `HadithCollection` has no authenticity attribute.
- **Works are never merged.** Each translation edition and each tafsir work
  is its own dataset, with its own rows.

## Canonical key scheme

A key identifies a scholarly unit across dataset versions. The version is
stored next to the key (`dataset_version`), never inside it. Key segments
may not be empty and may not contain `:` or whitespace.

| Unit | Key | Example |
|---|---|---|
| Surah | `quran:<surah>` | `quran:2` |
| Verse | `quran:<surah>:<verse>` | `quran:2:255` |
| Hadith collection | `hadith:<collection_slug>` | `hadith:bukhari` |
| Hadith | `hadith:<collection_slug>:<number>` | `hadith:bukhari:52` |
| Hadith chapter | `hadith-chapter:<collection>:<book_no>:<chapter_no>` | `hadith-chapter:bukhari:2:39` |
| Tafsir passage | `tafsir:<work_slug>:<surah>:<start>-<end>` | `tafsir:my-work:2:255-257` |
| Narrator | `narrator:<source_identifier>` | `narrator:provider-1234` |
| Topic | `topic:<slug>` | `topic:prayer` |

Narrator identifiers come from the source dataset. Prefix them with the
provider (for example `provider-1234`) so that identifiers from different
providers cannot collide. Narrators are never matched by name.

`content_hash` is the SHA-256 of the exact canonical text (UTF-8, no
normalization). For verses and hadith, this is the Arabic text that is also
embedded in the vector index. `knowledge.keys` is the single implementation
of keys and hashes.

## Provenance flags (all import commands)

| Flag | Required | Meaning |
|---|---|---|
| `--identifier` | yes | Dataset slug, for example `tanzil-quran-uthmani` |
| `--dataset-version` | yes | Version label of the source release |
| `--name` | yes | Human-readable name |
| `--provider` | yes | Publisher of the source data |
| `--source-url` | yes | Where the files were obtained (http/https) |
| `--license` | yes | License of the source data. Placeholders such as `unknown` are rejected. |
| `--attribution` | no | Attribution text that the license requires |
| `--downloaded-at` | no | ISO 8601 date or datetime the files were fetched |

## Import lifecycle

1. The command hashes the input files: SHA-256 over each file's SHA-256, in
   argument order. The result is stored as `DatasetVersion.content_hash`.
2. If the same identifier and version is already `ingested` with the same
   hash, the command does nothing. If it was ingested from **different**
   files, the command stops with an error. Corrections need a new
   `--dataset-version`.
3. The command validates the input and stores a structured report in
   `DatasetVersion.validation_report`. The report has `valid`,
   `error_count`, `warning_count`, `errors`, `warnings`, `stats` and
   `checked_at`. Each error or warning is `{code, message, ref}`. If there
   is any error, the status becomes `invalid` and no records are written.
4. The command writes all records and source-backed relationships in one
   transaction. The status becomes `ingested`. If writing fails, the
   transaction is rolled back and the status becomes `failed`.

Statuses are `pending`, `valid`, `invalid`, `ingested` and `failed`.
Only `ingested` versions can be approved.

Names, titles and other free text have no length limit. Identity fields do
have one, and validation checks it, because PostgreSQL enforces the limit
and SQLite does not:

| Field | Limit |
|---|---|
| Dataset `--identifier` (slug) | 100 |
| `--dataset-version` | 64 |
| Collection slug | 64 |
| Hadith, book and chapter numbers | 32 |
| Language codes | 16 |
| Narrator ids | 100 |
| Tafsir work slug | 100 |
| Arabic roots | 32 |

## Commands

### `import_quran_tanzil`

```bash
python manage.py import_quran_tanzil \
  --text quran-uthmani.txt --metadata quran-data.xml \
  --identifier tanzil-quran-uthmani --dataset-version 1.1 \
  --name "Tanzil Quran Text (Uthmani)" --provider Tanzil.net \
  --source-url https://tanzil.net/download/ --license "<license as published>" \
  --attribution "<notice the license requires>" --downloaded-at 2026-01-15 \
  --expect-standard
```

The text file has one `sura|aya|text` line per verse. The command skips
lines that start with `#` and blank lines, and accepts a UTF-8 BOM. The
metadata file is Tanzil `quran-data.xml`. The command reads these sections:

```xml
<quran>
  <suras>  <sura index="" ayas="" start="" name="" tname="" ename="" type="Meccan|Medinan"/> </suras>
  <juzs>   <juz index="" sura="" aya=""/> </juzs>                  <!-- required -->
  <hizbs>  <quarter index="" sura="" aya=""/> </hizbs>             <!-- required: rub' al-hizb markers -->
  <pages>  <page index="" sura="" aya=""/> </pages>                <!-- optional -->
  <sajdas> <sajda index="" sura="" aya="" type="recommended|obligatory"/> </sajdas>  <!-- optional -->
</quran>
```

If the structure is unexpected, validation fails. The command never guesses.
The command checks the following:

- Surah indices run 1..N without gaps.
- Each surah's `start` equals the total of the previous surahs' `ayas`
  (global numbering).
- Each surah's verse count equals `ayas`.
- No verse is duplicated, missing, or outside the metadata.
- Division markers are contiguous, start at the first verse, are in order
  and point at existing verses.
- Text is valid Arabic: it contains Arabic letters and has no U+FFFD, no
  control characters (other than tab and newline), no surrogates, no
  private-use and no unassigned code points.

Invisible format characters (ZWJ, ZWNJ and others) produce warnings, not
errors. With `--expect-standard`, the command also requires 114 surahs and
6236 verses. Per-surah counts always come from the metadata file.

The command stores `juz`, `hizb` (1..60), `rub` (the quarter number across
the mushaf, 1..240 in the standard layout), `page`, `sajdah`, `word_count`,
`char_count`, `text_search` (`corpus.arabic_utils.normalize_arabic`) and
`content_hash`. It also creates one `verse_in_chapter` edge per verse.

### `import_quran_translation`

```bash
python manage.py import_quran_translation --text en.translator.txt \
  --quran-dataset tanzil-quran-uthmani:1.1 --language en --translator "<translator>" \
  [--publisher "..."] [--edition "..."] [--publication-year 2004] \
  --identifier tanzil-en-<translator> --dataset-version 1.0 --name "..." \
  --provider Tanzil.net --source-url https://tanzil.net/trans/ --license "<license>"
```

The input uses the same `sura|aya|text` format. Every line must match a
verse of the given Quran dataset, and every verse must have a line.
`--quran-dataset` takes `identifier:version`. With only `identifier`, the
command uses the latest ingested version. The command copies `license` and
`source_url` onto each translation row.

### `import_hadith`

```bash
python manage.py import_hadith --file hadith_bukhari.json --collection bukhari \
  [--collection-name-en "..."] [--collection-name-ar "..."] [--source-edition "..."] \
  [--grading-authority "<authority behind legacy grade fields>"] \
  --identifier <slug> --dataset-version 1.0 --name "..." --provider "..." \
  --source-url https://... --license "<license>"
```

Native schema:

```json
{
  "collection": {"slug": "bukhari"},
  "source_edition": "optional edition label",
  "hadiths": [
    {
      "hadith_number": "52",
      "alternate_numbers": {"<scheme>": "<number>"},
      "book": {"number": "2", "name_en": "...", "name_ar": "..."},
      "chapter": {"number": "39", "title_en": "...", "title_ar": "..."},
      "text_ar": "<Arabic text>",
      "narrator": "<narrator text exactly as given>",
      "isnad": "<optional chain text>",
      "chain": [{"id": "<provider-narrator-id>", "name": "<name>"}],
      "translations": [{"language": "en", "translator": "<name>", "text": "..."}],
      "gradings": [{"grade": "<as stated>", "grading_authority": "<who>", "source": "<where>"}]
    }
  ]
}
```

Only `hadith_number` and `text_ar` are required. `chapter` requires `book`.
Each grading needs both `grade` and `grading_authority`.

Legacy shape: the list that `ingest_hadith` reads from
`corpus/data/hadith_<collection>.json`. Each item has `collection`,
`hadith_number`, `book`, `chapter`, `narrator`, `grade`, `text_ar` and
`text_en`. The command maps these fields as follows:

- `collection` must equal `--collection`.
- A JSON number in `book` or `chapter` becomes the division number. A
  string becomes the name or title.
- `text_en` becomes an English translation with no translator. The quality
  check reports the missing translator.
- `grade` has no stated authority. The command imports it only when
  `--grading-authority` is given. Otherwise it skips the grade and adds a
  `grade_skipped` warning.

The command creates `hadith_in_collection` edges, `hadith_in_chapter`
edges (when both book and chapter have numbers) and `narrator_in_chain`
edges.

### `import_tafsir`

```bash
python manage.py import_tafsir --file tafsir.json --quran-dataset tanzil-quran-uthmani \
  --identifier <slug> --dataset-version 1.0 --name "..." --provider "..." \
  --source-url https://... --license "<license>" --attribution "..."
```

```json
{
  "work": {"slug": "my-tafsir", "title": "...", "author": "...", "edition": "...", "language": "ar"},
  "entries": [
    {"surah": 2, "verse_start": 255, "verse_end": 257, "volume": "1", "page": "300",
     "text_original": "...", "text_translation": null}
  ]
}
```

Each verse range must exist in the Quran dataset. When `language` is `ar`,
`text_original` must be Arabic. The command creates one
`tafsir_explains_verse` edge per verse in each range.

### `import_arabic_dictionary`

```bash
python manage.py import_arabic_dictionary --file lexicon.json \
  --identifier <slug> --dataset-version 1.0 --name "..." --provider "..." \
  --source-url https://... --license "<license>" --attribution "..."
```

```json
{
  "entries": [
    {"word": "...", "root": "...", "lemma": "...", "part_of_speech": "noun",
     "morphology": {"pattern": "..."}, "definitions": ["..."], "examples": ["..."]}
  ]
}
```

`word` is required and must be Arabic. Within a dataset, the combination
`(word, lemma, part_of_speech)` must be unique. Dictionary data is stored
in separate tables from scripture.

### `check_knowledge_quality`

```bash
python manage.py check_knowledge_quality [--skip-index] [--translation-dataset <identifier>[:version]]
```

The command prints a JSON report with `generated_at`, `summary` and
`checks`. Each check reports `{status: ok|issues|not_checked,
issue_count, issues: [{code, ref, message}]}`, and the issue list is capped
at 200 entries. The checks are:

| Check | What it finds |
|---|---|
| `missing_references` | Relationship keys that resolve to no record |
| `duplicates` | A canonical key published by several datasets; duplicate edges without a dataset |
| `invalid_verse_references` | Verses beyond their surah, wrong verse counts, invalid tafsir ranges |
| `invalid_hadith_collection_references` | Book or chapter from another collection or dataset; unknown collection slugs in keys |
| `missing_translation_attribution` | Translations without translator or source URL; tafsir works without author or attribution |
| `corrupted_arabic_unicode` | Stored Arabic text that fails the Arabic validator |
| `missing_provenance` | Datasets without provider, a valid source URL, or a content hash; editorial or AI edges without `provenance_detail` |
| `license_metadata` | Missing or placeholder licenses on datasets, translations and tafsir works |
| `index_sync` | Index entries missing, stale, unpublished, duplicated or without `canonical_id`. Reported as `not_checked` when Chroma is unreachable |

### `sync_vector_index`

```bash
python manage.py sync_vector_index --corpus quran --translation-dataset tanzil-en-<translator>   # dry run
python manage.py sync_vector_index --corpus quran --translation-dataset tanzil-en-<translator> --apply
python manage.py build_indexes   # rebuild BM25 from the updated collection
```

The source set is the latest published version of each dataset
identifier. If two identifiers publish the same key, the key is a
conflict, and `--apply` refuses to run. The command matches index entries
by `canonical_id`:

| Plan action | Condition |
|---|---|
| `add` | Key not in the index |
| `update` / `content_changed` | `content_hash` differs; the document is re-embedded |
| `update` / `metadata_changed` | `dataset_version` or `translation_version` differs; metadata only, no re-embedding |
| `update` / `untracked_doc_id` | The default doc id (`q_<s>_<a>` or `h_<collection>_<n>`) holds an entry without `canonical_id`; the command adopts and re-embeds it |
| `delete` | `canonical_id` not published (`not_published`), or extra docs for one key (`duplicate`) |
| `untracked` | Other entries without `canonical_id`. Reported only, never deleted |

The plan is JSON, sorted, and does not depend on index order. Dry run is the
default and writes nothing. With `--apply`, the command computes vectors
with `OllamaEmbeddingFunction` and passes them to Chroma explicitly.

`--apply` refuses to run in these cases:

- Keys are in conflict.
- No published records exist for the corpus but the plan deletes entries.
- The index holds untracked entries and the plan adds records. Adding
  would duplicate the untracked entries. First re-ingest with
  `ingest_quran --reindex` / `ingest_hadith --reindex`, which write
  `canonical_id`, or remove those entries.

`--translation-dataset` must be a published English translation of the
active Quran version. The command writes its text as `text_en`. Chroma
merges metadata on update, so the command omits `text_en` when no
translation is known, and an existing value is kept. The command always
writes hadith `grade` from attributed gradings, as `grade (authority)`. If
a record has none, the value becomes empty, even when an older value
exists.

## Vector traceability

`ingest_quran` and `ingest_hadith` keep their existing document ids. They
add `canonical_id` (when a key can be built) and `content_hash` to each
Chroma record's metadata. `sync_vector_index` also writes
`dataset_version` and `translation_version`. BM25 pickles store only doc
ids (`corpus/bm25_index.py`). To get from a BM25 hit to its canonical
record, use the doc id's Chroma metadata.

## Knowledge graph

`KnowledgeRelationship` stores typed edges between canonical keys. Edges
are indexed by `(subject_key, predicate)` and by `(object_key, predicate)`.

Predicates: `verse_in_chapter`, `hadith_in_collection`,
`hadith_in_chapter`, `hadith_mentions_topic`, `verse_references_topic`,
`tafsir_explains_verse`, `source_cites_source` and `narrator_in_chain`.

A database check constraint enforces the allowed `provenance` and `status`
combinations:

| Provenance | Allowed status | Notes |
|---|---|---|
| `source` | `established`, `rejected` | Must reference a dataset |
| `editorial` | `editorial`, `rejected` | Set `provenance_detail` to the editor |
| `ai_inferred` | `ai_suggested_unreviewed`, `rejected` | Can never be `established` |

## Staff API

`GET /api/v1/knowledge/datasets/` and
`GET /api/v1/knowledge/datasets/<id>/` return dataset versions. The detail
response includes `validation_report`. Both endpoints require a staff
session (`IsAdminUser`).

## Database

SQLite at `DATABASE_PATH` stays the default. To use PostgreSQL, set
`DATABASE_URL=postgres://user:password@host:5432/dbname?sslmode=require`.
Percent-encode special characters in the password. Query parameters are
passed to psycopg as connection options.
