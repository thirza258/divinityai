"""
Import one tafsir work (JSON, see ``docs/knowledge-datasets.md``) as a
dataset version.  Verse ranges are validated against an ingested Quran
dataset.  Each work is stored separately; works are never merged.

Usage::

    python manage.py import_tafsir --file tafsir.json --quran-dataset tanzil-quran-uthmani \\
        --identifier <slug> --dataset-version 1.0 --name "..." --provider "..." \\
        --source-url https://... --license "<license>" [--attribution "..."]
"""

from pathlib import Path

from django.core.management.base import BaseCommand

from knowledge.importing import (
    add_provenance_arguments, create_source_relationships, load_json, resolve_dataset, run_import,
)
from knowledge.keys import quran_key, tafsir_key
from knowledge.models import KnowledgeRelationship, QuranSurah, TafsirEntry, TafsirWork
from knowledge.validators import arabic_text_issues, find_duplicates, length_issues, slug_issues, text_issues


class Command(BaseCommand):
    help = 'Import a tafsir work (JSON) as a dataset version'

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True)
        parser.add_argument('--quran-dataset', required=True, help='identifier[:version] used to check verse ranges')
        add_provenance_arguments(parser)

    def handle(self, *args, **options):
        path = Path(options['file'])
        quran = resolve_dataset(options['quran_dataset'])
        verse_counts = dict(QuranSurah.objects.filter(dataset=quran).values_list('number', 'verse_count'))
        run_import(
            self, options, [path],
            validate=lambda report: _validate(path, verse_counts, report),
            write=lambda dataset, data: _write(dataset, options, data),
        )


def _validate(path, verse_counts, report):
    raw = load_json(path, report)
    if raw is None:
        return None
    if not isinstance(raw, dict) or not isinstance(raw.get('work'), dict) or not isinstance(raw.get('entries'), list):
        report.error('schema', 'expected an object with "work" and "entries"')
        return None
    work = raw['work']
    for field in ('slug', 'title', 'author', 'language'):
        if not str(work.get(field) or '').strip():
            report.error('schema', f'work.{field} is required')
    if work.get('slug'):
        for problem in slug_issues(TafsirWork, 'slug', work['slug']):
            report.error('schema', f'work: {problem}')
    for problem in length_issues(TafsirWork, 'language', work.get('language')):
        report.error('schema', f'work: {problem}')

    ranges = []
    for index, entry in enumerate(raw['entries']):
        where = f'entry {index}'
        try:
            surah, start, end = (int(entry[f]) for f in ('surah', 'verse_start', 'verse_end'))
        except (KeyError, TypeError, ValueError):
            report.error('schema', 'surah, verse_start and verse_end must be integers', where)
            continue
        ref = f'{quran_key(surah)}:{start}-{end}'
        if surah not in verse_counts:
            report.error('invalid_reference', 'surah not in the Quran dataset', ref)
        elif not 1 <= start <= end <= verse_counts[surah]:
            report.error('invalid_reference', 'verse range outside the surah', ref)
        ranges.append((surah, start, end))
        check = arabic_text_issues if work.get('language') == 'ar' else text_issues
        for problem in check(entry.get('text_original')):
            report.error('invalid_text', f'text_original: {problem}', ref)
        if entry.get('text_translation') is not None:
            for problem in text_issues(entry['text_translation']):
                report.error('invalid_text', f'text_translation: {problem}', ref)
    for surah, start, end in find_duplicates(ranges):
        report.error('duplicate_entry', 'verse range appears more than once', f'{quran_key(surah)}:{start}-{end}')
    report.stats.update({'entries': len(ranges)})
    return raw


def _write(dataset, options, data) -> int:
    w = data['work']
    work = TafsirWork.objects.create(
        dataset=dataset, slug=w['slug'], title=w['title'], author=w['author'], edition=w.get('edition') or '',
        language=w['language'], license=options['license'], attribution=options['attribution'],
    )
    entries, edges = [], []
    for e in data['entries']:
        surah, start, end = int(e['surah']), int(e['verse_start']), int(e['verse_end'])
        entries.append(TafsirEntry(
            dataset=dataset, work=work, surah=surah, verse_start=start, verse_end=end,
            volume=str(e.get('volume') or ''), page=str(e.get('page') or ''),
            text_original=e['text_original'], text_translation=e.get('text_translation'),
        ))
        key = tafsir_key(work.slug, surah, start, end)
        edges.extend(
            (key, KnowledgeRelationship.Predicate.TAFSIR_EXPLAINS_VERSE, quran_key(surah, verse))
            for verse in range(start, end + 1)
        )
    TafsirEntry.objects.bulk_create(entries, batch_size=500)
    create_source_relationships(dataset, edges)
    return len(entries)
