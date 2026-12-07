"""
Import an Arabic dictionary / morphology dataset (JSON, see
``docs/knowledge-datasets.md``).  Stored apart from scripture tables.

Usage::

    python manage.py import_arabic_dictionary --file lexicon.json \\
        --identifier <slug> --dataset-version 1.0 --name "..." --provider "..." \\
        --source-url https://... --license "<license>" [--attribution "..."]
"""

from pathlib import Path

from django.core.management.base import BaseCommand

from knowledge.importing import add_provenance_arguments, load_json, run_import
from knowledge.models import ArabicDictionaryEntry, ArabicRoot
from knowledge.validators import arabic_text_issues, find_duplicates, length_issues, text_issues


class Command(BaseCommand):
    help = 'Import an Arabic dictionary (JSON) as a dataset version'

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True)
        add_provenance_arguments(parser)

    def handle(self, *args, **options):
        path = Path(options['file'])
        run_import(
            self, options, [path],
            validate=lambda report: _validate(path, report),
            write=lambda dataset, entries: _write(dataset, options, entries),
        )


def _validate(path, report):
    raw = load_json(path, report)
    if raw is None:
        return None
    if not isinstance(raw, dict) or not isinstance(raw.get('entries'), list):
        report.error('schema', 'expected an object with an "entries" list')
        return None
    identities = []
    for index, entry in enumerate(raw['entries']):
        where = f'entry {index}'
        if not isinstance(entry, dict):
            report.error('schema', 'entry must be an object', where)
            continue
        for field in ('word', 'root', 'lemma'):
            if field == 'word' or entry.get(field):
                for problem in arabic_text_issues(entry.get(field)):
                    report.error('invalid_arabic', f'{field}: {problem}', where)
        for problem in length_issues(ArabicRoot, 'root', entry.get('root')):
            report.error('schema', problem, where)
        if not isinstance(entry.get('morphology', {}), dict):
            report.error('schema', 'morphology must be an object', where)
        for field in ('definitions', 'examples'):
            values = entry.get(field, [])
            if not isinstance(values, list):
                report.error('schema', f'{field} must be a list of strings', where)
                continue
            for value in values:
                for problem in text_issues(value):
                    report.error('invalid_text', f'{field}: {problem}', where)
        identities.append((entry.get('word'), entry.get('lemma') or '', entry.get('part_of_speech') or ''))
    for word, lemma, pos in find_duplicates(identities):
        report.error('duplicate_entry', f'word {word!r} (lemma {lemma!r}, {pos!r}) appears more than once')
    report.stats.update({
        'entries': len(identities),
        'roots': len({e.get('root') for e in raw['entries'] if isinstance(e, dict) and e.get('root')}),
    })
    return raw['entries']


def _write(dataset, options, entries) -> int:
    roots = {}
    for root in sorted({e['root'] for e in entries if e.get('root')}):
        roots[root] = ArabicRoot.objects.create(dataset=dataset, root=root)
    ArabicDictionaryEntry.objects.bulk_create(
        [
            ArabicDictionaryEntry(
                dataset=dataset, word=e['word'], root=roots.get(e.get('root')), lemma=e.get('lemma') or '',
                part_of_speech=e.get('part_of_speech') or '', morphology=e.get('morphology') or {},
                definitions=e.get('definitions') or [], examples=e.get('examples') or [],
                attribution=options['attribution'],
            )
            for e in entries
        ],
        batch_size=500,
    )
    return len(entries)
