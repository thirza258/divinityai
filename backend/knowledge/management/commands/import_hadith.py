"""
Import one hadith collection as a canonical dataset version.

Accepts the native JSON schema (object with ``hadiths``) or the legacy
``corpus/data/hadith_<collection>.json`` list shape read by ``ingest_hadith``.
Both are documented in ``docs/knowledge-datasets.md``.

Gradings are stored only with a named grading authority.  Legacy ``grade``
values carry no authority, so they are skipped (with a warning) unless
``--grading-authority`` states it.

Usage::

    python manage.py import_hadith --file corpus/data/hadith_bukhari.json --collection bukhari \\
        --identifier <slug> --dataset-version 1.0 --name "..." --provider "..." \\
        --source-url https://... --license "<license>" [--grading-authority "<authority>"]
"""

from pathlib import Path

from django.core.management.base import BaseCommand

from corpus.arabic_utils import normalize_arabic
from knowledge.importing import add_provenance_arguments, create_source_relationships, load_json, run_import
from knowledge.keys import content_hash, hadith_chapter_key, hadith_key, narrator_key
from knowledge.models import (
    HadithBook, HadithChapter, HadithCollection, HadithGrading, HadithRecord, HadithTranslation,
    KnowledgeRelationship, Narrator,
)
from knowledge.validators import (
    arabic_text_issues, find_duplicates, format_character_warnings, length_issues, slug_issues, text_issues,
)

Predicate = KnowledgeRelationship.Predicate


class Command(BaseCommand):
    help = 'Import a hadith collection (native or legacy JSON) as a dataset version'

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True)
        parser.add_argument('--collection', required=True, help='Collection slug, used in canonical keys')
        parser.add_argument('--collection-name-en', default='')
        parser.add_argument('--collection-name-ar', default='')
        parser.add_argument('--source-edition', default='', help='Edition the text was taken from')
        parser.add_argument(
            '--grading-authority', default='',
            help='Authority behind legacy "grade" fields; without it they are not imported',
        )
        add_provenance_arguments(parser)

    def handle(self, *args, **options):
        path = Path(options['file'])
        slug = options['collection']
        run_import(
            self, options, [path],
            validate=lambda report: _validate(path, slug, options, report),
            write=lambda dataset, data: _write(dataset, slug, options, data),
        )


def _from_legacy(item, slug, authority, report):
    if not isinstance(item, dict):
        return item
    if item.get('collection') not in (None, '', slug):
        report.error('collection_mismatch', f"record collection {item.get('collection')!r} is not {slug!r}",
                     f"hadith:{slug}:{item.get('hadith_number')}")
    record = {
        'hadith_number': item.get('hadith_number'),
        'text_ar': item.get('text_ar', ''),
        'narrator': item.get('narrator') or '',
    }
    # JSON numbers are division numbers; strings are division names.
    for field, name_field in (('book', 'name_en'), ('chapter', 'title_en')):
        value = item.get(field)
        if value not in (None, ''):
            record[field] = {'number': str(value)} if isinstance(value, int) else {name_field: str(value)}
    if item.get('text_en'):
        record['translations'] = [{'language': 'en', 'translator': '', 'text': item['text_en']}]
    grade = (item.get('grade') or '').strip()
    if grade and authority:
        record['gradings'] = [{'grade': grade, 'grading_authority': authority, 'source': ''}]
    elif grade:
        record['skipped_grade'] = True
    return record


def _validate(path, slug, options, report):
    for problem in slug_issues(HadithCollection, 'slug', slug):
        report.error('schema', f'--collection: {problem}')
    raw = load_json(path, report)
    if raw is None or report.errors:
        return None
    source_edition = options['source_edition']
    if isinstance(raw, list):
        records = [_from_legacy(item, slug, options['grading_authority'], report) for item in raw]
        skipped = sum(1 for r in records if isinstance(r, dict) and r.pop('skipped_grade', False))
        if skipped:
            report.warning('grade_skipped', f'{skipped} legacy grade(s) not imported: no --grading-authority given')
    elif isinstance(raw, dict) and isinstance(raw.get('hadiths'), list):
        declared = (raw.get('collection') or {}).get('slug')
        if declared and declared != slug:
            report.error('collection_mismatch', f'file declares collection {declared!r}, not {slug!r}')
        records = raw['hadiths']
        source_edition = source_edition or raw.get('source_edition') or ''
    else:
        report.error('schema', 'expected a list (legacy shape) or an object with a "hadiths" list')
        return None

    numbers, narrators = [], {}
    counts = {'translations': 0, 'gradings': 0}
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            report.error('schema', 'record must be an object', f'record {index}')
            continue
        number = str(record.get('hadith_number') or '').strip()
        try:
            key = hadith_key(slug, number)
        except ValueError:
            report.error('invalid_number', f'invalid hadith_number {record.get("hadith_number")!r}', f'record {index}')
            continue
        record['hadith_number'] = number
        numbers.append(number)
        for problem in length_issues(HadithRecord, 'hadith_number', number):
            report.error('schema', problem, key)

        for problem in arabic_text_issues(record.get('text_ar')):
            report.error('invalid_arabic', problem, key)
        for problem in format_character_warnings(record.get('text_ar')):
            report.warning('format_characters', problem, key)
        if record.get('isnad') is not None:
            for problem in text_issues(record['isnad']):
                report.error('invalid_text', f'isnad: {problem}', key)
        if not isinstance(record.get('alternate_numbers', {}), dict):
            report.error('schema', 'alternate_numbers must be an object', key)
        _validate_divisions(record, slug, key, report)

        for field in ('translations', 'gradings', 'chain'):
            if not isinstance(record.get(field, []), list):
                report.error('schema', f'{field} must be a list', key)
                record[field] = []
        for translation in record.get('translations', []):
            counts['translations'] += 1
            if not isinstance(translation, dict) or not translation.get('language'):
                report.error('schema', 'translation needs a language', key)
                continue
            for problem in length_issues(HadithTranslation, 'language', translation['language']):
                report.error('schema', f'translation: {problem}', key)
            for problem in text_issues(translation.get('text')):
                report.error('invalid_text', f'translation: {problem}', key)
        for grading in record.get('gradings', []):
            counts['gradings'] += 1
            if not isinstance(grading, dict) or not str(grading.get('grade') or '').strip() \
                    or not str(grading.get('grading_authority') or '').strip():
                report.error('grading_without_authority', 'each grading needs grade and grading_authority', key)
        for link in record.get('chain', []):
            identifier = str(link.get('id') or '').strip() if isinstance(link, dict) else ''
            name = str(link.get('name') or '').strip() if isinstance(link, dict) else ''
            try:
                narrator_key(identifier)
            except ValueError:
                report.error('schema', 'chain entries need a source narrator id', key)
                continue
            for problem in length_issues(Narrator, 'identifier', identifier):
                report.error('schema', f'narrator: {problem}', key)
            if not name:
                report.error('schema', f'narrator {identifier!r} has no name', key)
            elif narrators.setdefault(identifier, name) != name:
                report.error('narrator_conflict', f'narrator {identifier!r} has conflicting names', key)

    for number in find_duplicates(numbers):
        report.error('duplicate_hadith', 'hadith_number appears more than once', hadith_key(slug, number))
    report.stats.update({'hadiths': len(numbers), 'narrators': len(narrators), **counts})
    return {'records': records, 'source_edition': source_edition, 'narrators': narrators}


def _validate_divisions(record, slug, key, report):
    book, chapter = record.get('book'), record.get('chapter')
    for name, value in (('book', book), ('chapter', chapter)):
        if value is not None and not isinstance(value, dict):
            report.error('schema', f'{name} must be an object', key)
            return
        if value and value.get('number') not in (None, ''):
            try:
                hadith_key(slug, value['number'])
            except ValueError:
                report.error('schema', f'invalid {name} number {value["number"]!r}', key)
            for problem in length_issues(HadithBook, 'number', value['number']):
                report.error('schema', f'{name}: {problem}', key)
    if chapter and not book:
        report.error('schema', 'chapter given without book', key)


def _write(dataset, slug, options, data) -> int:
    collection, _ = HadithCollection.objects.get_or_create(
        slug=slug, defaults={'name_en': options['collection_name_en'], 'name_ar': options['collection_name_ar']},
    )
    books, chapters, rows, edges = {}, {}, [], []
    for record in data['records']:
        book = chapter = None
        if record.get('book'):
            b = record['book']
            book_id = (str(b.get('number') or ''), b.get('name_en') or '')
            if book_id not in books:
                books[book_id] = HadithBook.objects.create(
                    dataset=dataset, collection=collection, number=book_id[0], name_en=book_id[1],
                    name_ar=b.get('name_ar') or '',
                )
            book = books[book_id]
        if record.get('chapter'):
            c = record['chapter']
            chapter_id = (book.pk, str(c.get('number') or ''), c.get('title_en') or '')
            if chapter_id not in chapters:
                chapters[chapter_id] = HadithChapter.objects.create(
                    dataset=dataset, book=book, number=chapter_id[1], title_en=chapter_id[2],
                    title_ar=c.get('title_ar') or '',
                )
            chapter = chapters[chapter_id]
        text_ar = record['text_ar']
        rows.append(HadithRecord(
            dataset=dataset, collection=collection, book=book, chapter=chapter,
            hadith_number=record['hadith_number'], alternate_numbers=record.get('alternate_numbers') or {},
            text_ar=text_ar, text_search=normalize_arabic(text_ar), narrator=record.get('narrator') or '',
            isnad=record.get('isnad'), source_edition=data['source_edition'], content_hash=content_hash(text_ar),
        ))
        key = hadith_key(slug, record['hadith_number'])
        edges.append((key, Predicate.HADITH_IN_COLLECTION, hadith_key(slug)))
        if book and chapter and book.number and chapter.number:
            edges.append((key, Predicate.HADITH_IN_CHAPTER, hadith_chapter_key(slug, book.number, chapter.number)))
        for link in record.get('chain', []):
            edges.append((narrator_key(str(link['id']).strip()), Predicate.NARRATOR_IN_CHAIN, key))

    HadithRecord.objects.bulk_create(rows, batch_size=500)
    ids = dict(HadithRecord.objects.filter(dataset=dataset).values_list('hadith_number', 'pk'))

    HadithTranslation.objects.bulk_create(
        [
            HadithTranslation(
                dataset=dataset, record_id=ids[r['hadith_number']], language=t['language'],
                translator=t.get('translator') or '', text=t['text'],
            )
            for r in data['records'] for t in r.get('translations', [])
        ],
        batch_size=500,
    )
    HadithGrading.objects.bulk_create(
        [
            HadithGrading(
                dataset=dataset, record_id=ids[r['hadith_number']], grade=str(g['grade']).strip(),
                grading_authority=str(g['grading_authority']).strip(), source=g.get('source') or '',
            )
            for r in data['records'] for g in r.get('gradings', [])
        ],
        batch_size=500,
    )
    Narrator.objects.bulk_create(
        [Narrator(dataset=dataset, identifier=i, name=n) for i, n in sorted(data['narrators'].items())],
        batch_size=500,
    )
    create_source_relationships(dataset, edges)
    return len(rows)
