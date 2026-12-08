"""Import the user-supplied DivinityAI Quran and Hadith CSV files.

The CSVs are the same files used to build the Chroma collections:

- ``The Quran Dataset.csv`` — one row per ayah, Arabic + English + division
  metadata.
- ``all_hadiths_clean.csv`` — one row per transmission, with source, chapter,
  Arabic text and English narration.

The import is provenance-aware and versioned.  Duplicate hadith numbers within
a collection are skipped (the same records the vector ingest kept), empty
Arabic rows are skipped with a warning, and no authenticity grading is
inferred because the CSV contains none.

Usage::

    python manage.py import_divinityai_csv \\
        --quran-csv "/path/The Quran Dataset.csv" \\
        --hadith-csv /path/all_hadiths_clean.csv \\
        --dataset-version csv-2026-12-08 \\
        --provider "User-supplied DivinityAI dataset" \\
        --source-url https://github.com/thirza258/divinityai \\
        --license "User-supplied; operator confirms distribution rights" \\
        --approve
"""

import csv
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from corpus.arabic_utils import normalize_arabic
from knowledge.importing import create_source_relationships, run_import
from knowledge.keys import content_hash, hadith_key, quran_key
from knowledge.models import (
    DatasetVersion, HadithBook, HadithCollection, HadithRecord, HadithTranslation,
    KnowledgeRelationship, QuranSurah, QuranTranslation, QuranVerse, ingestion_context,
)
from knowledge.validators import (
    arabic_text_issues, find_duplicates, length_issues, text_issues,
)

QURAN_COLUMNS = {
    'surah_no', 'surah_name_en', 'surah_name_ar', 'surah_name_roman',
    'ayah_no_surah', 'ayah_no_quran', 'ayah_ar', 'ayah_en', 'juz_no',
    'hizb_quarter', 'total_ayah_surah', 'place_of_revelation', 'sajdah_no',
    'no_of_word_ayah',
}
HADITH_COLUMNS = {'id', 'source', 'chapter_no', 'hadith_no', 'chapter', 'text_ar', 'text_en'}

COLLECTIONS = {
    'Sahih Bukhari': ('bukhari', 'Sahih al-Bukhari', 'صحيح البخاري'),
    'Sahih Muslim': ('muslim', 'Sahih Muslim', 'صحيح مسلم'),
    "Sunan Abi Da'ud": ('abu-dawud', 'Sunan Abi Dawud', 'سنن أبي داود'),
    "Jami' al-Tirmidhi": ('tirmidhi', "Jami' at-Tirmidhi", 'جامع الترمذي'),
    "Sunan an-Nasa'i": ('nasai', "Sunan an-Nasa'i", 'سنن النسائي'),
    'Sunan Ibn Majah': ('ibn-majah', 'Sunan Ibn Majah', 'سنن ابن ماجه'),
}
_NARRATED = re.compile(r'^\s*Narrated\s+(.+?):', re.IGNORECASE)
_PREDICATE = KnowledgeRelationship.Predicate


def _int(value, default=0):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _read_csv(path: Path, required: set[str], report):
    try:
        with open(path, encoding='utf-8-sig', newline='') as handle:
            reader = csv.DictReader(handle)
            missing = required - set(reader.fieldnames or [])
            if missing:
                report.error('schema', f"missing columns: {', '.join(sorted(missing))}")
                return []
            return list(reader)
    except (OSError, UnicodeDecodeError) as exc:
        report.error('unreadable_input', f'{path}: {exc}')
        return []


# ---------------------------------------------------------------------------
# Quran
# ---------------------------------------------------------------------------

def _validate_quran(path: Path, report):
    rows = _read_csv(path, QURAN_COLUMNS, report)
    if report.errors:
        return None

    verses, surahs = [], {}
    global_numbers, identities = [], []
    for index, row in enumerate(rows):
        where = f'row {index + 2}'
        surah_no = _int(row.get('surah_no'))
        ayah_no = _int(row.get('ayah_no_surah'))
        global_no = _int(row.get('ayah_no_quran'))
        text_ar = (row.get('ayah_ar') or '').strip()
        if not 1 <= surah_no <= 114:
            report.error('invalid_surah', f'invalid surah number {row.get("surah_no")!r}', where)
            continue
        if ayah_no < 1 or global_no < 1:
            report.error('invalid_verse', 'verse/global number must be positive', where)
            continue
        for problem in arabic_text_issues(text_ar):
            report.error('invalid_arabic', problem, where)
        translation = (row.get('ayah_en') or '').strip()
        if translation:
            for problem in text_issues(translation):
                report.warning('invalid_translation', problem, where)
        surahs.setdefault(surah_no, {
            'number': surah_no,
            'name_ar': (row.get('surah_name_ar') or '').strip(),
            'transliteration': (row.get('surah_name_roman') or '').strip(),
            'translation': (row.get('surah_name_en') or '').strip(),
            'revelation_type': (row.get('place_of_revelation') or '').strip().lower(),
            'verse_count': _int(row.get('total_ayah_surah')),
        })
        global_numbers.append(global_no)
        identities.append((surah_no, ayah_no))
        hizb_quarter = _int(row.get('hizb_quarter'), 0)
        sajdah_no = (row.get('sajdah_no') or '').strip()
        verses.append({
            'surah': surah_no,
            'number': ayah_no,
            'global_number': global_no,
            'text_ar': text_ar,
            'text_en': translation,
            'juz': _int(row.get('juz_no'), 1),
            'hizb': max(1, (hizb_quarter + 3) // 4),
            'rub': max(1, hizb_quarter),
            'sajdah': '' if sajdah_no.upper() == 'NA' else sajdah_no,
            'word_count': _int(row.get('no_of_word_ayah')) or len(text_ar.split()),
        })

    for number in find_duplicates(global_numbers):
        report.error('duplicate_verse', f'global verse number {number} appears more than once')
    for surah, ayah in find_duplicates(identities):
        report.error('duplicate_verse', f'Quran {surah}:{ayah} appears more than once')
    if len(surahs) != 114:
        report.error('surah_count', f'expected 114 surahs, found {len(surahs)}')
    if len(verses) and len(verses) != 6236:
        report.warning('verse_count', f'expected 6236 verses, found {len(verses)}')
    for number, surah in surahs.items():
        actual = sum(1 for verse in verses if verse['surah'] == number)
        if surah['verse_count'] and surah['verse_count'] != actual:
            report.error(
                'surah_verse_count',
                f"surah {number}: metadata says {surah['verse_count']} verses, found {actual}",
            )
    report.stats.update({'surahs': len(surahs), 'verses': len(verses)})
    return {'surahs': surahs, 'verses': verses}


def _write_quran(dataset, data) -> int:
    surahs = {
        number: QuranSurah.objects.create(dataset=dataset, **surah)
        for number, surah in sorted(data['surahs'].items())
    }
    QuranVerse.objects.bulk_create(
        [
            QuranVerse(
                dataset=dataset, surah=surahs[verse['surah']],
                number=verse['number'], global_number=verse['global_number'],
                text_uthmani=verse['text_ar'],
                text_search=normalize_arabic(verse['text_ar']),
                juz=verse['juz'], hizb=verse['hizb'], rub=verse['rub'],
                sajdah=verse['sajdah'] or None, page=None,
                word_count=verse['word_count'], char_count=len(verse['text_ar']),
                content_hash=content_hash(verse['text_ar']),
            )
            for verse in data['verses']
        ],
        batch_size=500,
    )
    verse_ids = {
        (surah_number, verse_number): pk
        for surah_number, verse_number, pk in QuranVerse.objects.filter(dataset=dataset).values_list(
            'surah__number', 'number', 'pk',
        )
    }
    QuranTranslation.objects.bulk_create(
        [
            QuranTranslation(
                dataset=dataset, verse_id=verse_ids[(verse['surah'], verse['number'])],
                language='en', translator='Not specified in source CSV',
                publisher='', edition='The Quran Dataset.csv',
                publication_year=None, license=dataset.license,
                source_url=dataset.source_url, text=verse['text_en'],
            )
            for verse in data['verses'] if verse['text_en']
        ],
        batch_size=500,
    )
    create_source_relationships(dataset, [
        (quran_key(verse['surah'], verse['number']), _PREDICATE.VERSE_IN_CHAPTER,
         quran_key(verse['surah']))
        for verse in data['verses']
    ])
    return len(data['verses'])


# ---------------------------------------------------------------------------
# Hadith
# ---------------------------------------------------------------------------

def _collection_meta(source: str):
    cleaned = ' '.join(source.split())
    if cleaned in COLLECTIONS:
        return COLLECTIONS[cleaned]
    from django.utils.text import slugify
    slug = slugify(cleaned) or 'hadith-collection'
    return slug, cleaned, ''


def _split_chapter(value: str):
    cleaned = ' '.join((value or '').split())
    if ' - ' in cleaned:
        english, arabic = cleaned.split(' - ', 1)
        return english.strip(), arabic.strip()
    return cleaned, ''


def _narrator(text_en: str) -> str:
    match = _NARRATED.match(text_en or '')
    return match.group(1).strip() if match else ''


def _validate_hadith(path: Path, report):
    rows = _read_csv(path, HADITH_COLUMNS, report)
    if report.errors:
        return None

    records, seen = [], set()
    skipped = {'duplicate': 0, 'empty_arabic': 0, 'invalid': 0}
    for index, row in enumerate(rows):
        where = f'row {index + 2}'
        source = (row.get('source') or '').strip()
        number = (row.get('hadith_no') or '').strip()
        text_ar = (row.get('text_ar') or '').strip()
        if not source or not number:
            skipped['invalid'] += 1
            report.warning('invalid_row', 'missing source or hadith number', where)
            continue
        if not text_ar:
            skipped['empty_arabic'] += 1
            continue
        slug, name_en, name_ar = _collection_meta(source)
        identity = (slug, number)
        if identity in seen:
            skipped['duplicate'] += 1
            continue
        seen.add(identity)
        for problem in arabic_text_issues(text_ar):
            skipped['invalid'] += 1
            report.warning('invalid_arabic', problem, where)
            break
        else:
            if len(number) > 32:
                skipped['invalid'] += 1
                report.warning('invalid_number', 'hadith number longer than 32 characters', where)
                continue
            text_en = (row.get('text_en') or '').strip()
            chapter_en, chapter_ar = _split_chapter(row.get('chapter'))
            records.append({
                'source': source,
                'slug': slug,
                'collection_name_en': name_en,
                'collection_name_ar': name_ar,
                'number': number,
                'text_ar': text_ar,
                'text_en': text_en,
                'narrator': _narrator(text_en),
                'book_number': (row.get('chapter_no') or '').strip()[:32],
                'book_name_en': chapter_en,
                'book_name_ar': chapter_ar,
                'source_row_id': (row.get('id') or '').strip(),
            })

    if skipped['duplicate'] or skipped['empty_arabic'] or skipped['invalid']:
        report.warning(
            'skipped_rows',
            f"{skipped['duplicate']} duplicate, {skipped['empty_arabic']} empty-Arabic and "
            f"{skipped['invalid']} invalid row(s) were skipped",
        )
    report.stats.update({'hadiths': len(records), **{f'skipped_{k}': v for k, v in skipped.items()}})
    return {'records': records}


def _write_hadith(dataset, data) -> int:
    collections = {}
    books = {}
    rows, edges = [], []
    for record in data['records']:
        slug = record['slug']
        collection = collections.get(slug)
        if collection is None:
            collection, _ = HadithCollection.objects.get_or_create(
                slug=slug,
                defaults={'name_en': record['collection_name_en'], 'name_ar': record['collection_name_ar']},
            )
            collections[slug] = collection
        book_key = (slug, record['book_number'], record['book_name_en'])
        book = books.get(book_key)
        if book is None:
            book, _ = HadithBook.objects.get_or_create(
                dataset=dataset, collection=collection,
                number=record['book_number'], name_en=record['book_name_en'],
                defaults={'name_ar': record['book_name_ar']},
            )
            books[book_key] = book
        rows.append({
            **record,
            'collection': collection,
            'book': book,
        })

    HadithRecord.objects.bulk_create(
        [
            HadithRecord(
                dataset=dataset, collection=row['collection'], book=row['book'], chapter=None,
                hadith_number=row['number'],
                alternate_numbers=(
                    {'source_row_id': row['source_row_id']} if row['source_row_id'] else {}
                ),
                text_ar=row['text_ar'], text_search=normalize_arabic(row['text_ar']),
                narrator=row['narrator'], isnad=None,
                source_edition='all_hadiths_clean.csv',
                content_hash=content_hash(row['text_ar']),
            )
            for row in rows
        ],
        batch_size=500,
    )
    record_ids = {
        (collection_id, number): pk
        for collection_id, number, pk in HadithRecord.objects.filter(dataset=dataset).values_list(
            'collection_id', 'hadith_number', 'pk',
        )
    }
    HadithTranslation.objects.bulk_create(
        [
            HadithTranslation(
                dataset=dataset,
                record_id=record_ids[(row['collection'].pk, row['number'])],
                language='en', translator='', text=row['text_en'],
            )
            for row in rows if row['text_en']
        ],
        batch_size=500,
    )
    for row in rows:
        key = hadith_key(row['slug'], row['number'])
        edges.append((key, _PREDICATE.HADITH_IN_COLLECTION, hadith_key(row['slug'])))
    create_source_relationships(dataset, edges)
    return len(rows)


# ---------------------------------------------------------------------------
# Command
# ---------------------------------------------------------------------------

class Command(BaseCommand):
    help = 'Import the user-supplied DivinityAI Quran/Hadith CSV files'

    def add_arguments(self, parser):
        parser.add_argument('--quran-csv', required=True)
        parser.add_argument('--hadith-csv', required=True)
        parser.add_argument('--dataset-version', required=True,
                            help='Version label for both CSV datasets (e.g. csv-2026-12-08)')
        parser.add_argument('--quran-identifier', default='divinityai-quran-csv')
        parser.add_argument('--hadith-identifier', default='divinityai-hadith-csv')
        parser.add_argument('--provider', required=True)
        parser.add_argument('--source-url', required=True)
        parser.add_argument('--license', required=True)
        parser.add_argument('--attribution', default='')
        parser.add_argument('--downloaded-at', default=None)
        parser.add_argument(
            '--approve', action='store_true',
            help='Publish the imported dataset versions after ingest. Only use when '
                 'the licence and distribution rights have been confirmed.',
        )

    def handle(self, *args, **options):
        quran_path = Path(options['quran_csv'])
        hadith_path = Path(options['hadith_csv'])
        if not quran_path.is_file():
            raise CommandError(f'Quran CSV not found: {quran_path}')
        if not hadith_path.is_file():
            raise CommandError(f'Hadith CSV not found: {hadith_path}')

        imported = []
        imported.append(run_import(
            self, {
                'identifier': options['quran_identifier'],
                'dataset_version': options['dataset_version'],
                'name': 'DivinityAI Quran CSV (The Quran Dataset.csv)',
                'provider': options['provider'],
                'source_url': options['source_url'],
                'license': options['license'],
                'attribution': options['attribution'],
                'downloaded_at': options['downloaded_at'],
            },
            [quran_path],
            validate=lambda report: _validate_quran(quran_path, report),
            write=_write_quran,
        ))
        imported.append(run_import(
            self, {
                'identifier': options['hadith_identifier'],
                'dataset_version': options['dataset_version'],
                'name': 'DivinityAI Hadith CSV (all_hadiths_clean.csv)',
                'provider': options['provider'],
                'source_url': options['source_url'],
                'license': options['license'],
                'attribution': options['attribution'],
                'downloaded_at': options['downloaded_at'],
            },
            [hadith_path],
            validate=lambda report: _validate_hadith(hadith_path, report),
            write=_write_hadith,
        ))

        if options['approve']:
            with ingestion_context():
                DatasetVersion.objects.filter(
                    pk__in=[dataset.pk for dataset in imported],
                ).update(publication_approved=True, approved_at=timezone.now())
            self.stdout.write(self.style.WARNING(
                'Datasets approved for publication. The operator remains responsible for '
                'source licensing, attribution and scholarly review.'
            ))
        else:
            self.stdout.write(
                'Datasets are ingested but not published. Approve them in the admin when '
                'the licence and content review are complete.'
            )