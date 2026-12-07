"""
Import a Quran translation in Tanzil ``sura|aya|text`` format, attached to
the verses of an ingested Quran dataset.  Each translation edition is its
own dataset version, so translations never overwrite each other.

Usage::

    python manage.py import_quran_translation --text en.translation.txt \\
        --quran-dataset tanzil-quran-uthmani[:1.1] --language en --translator "<translator>" \\
        [--publisher ...] [--edition ...] [--publication-year 1997] \\
        --identifier tanzil-en-<translator> --dataset-version 1.0 --name "..." --provider Tanzil.net \\
        --source-url https://tanzil.net/trans/ --license "<license>"
"""

from pathlib import Path

from django.core.management.base import BaseCommand

from knowledge.importing import add_provenance_arguments, resolve_dataset, run_import
from knowledge.keys import quran_key
from knowledge.models import QuranTranslation, QuranVerse
from knowledge.tanzil import read_tanzil_lines
from knowledge.validators import length_issues, text_issues


class Command(BaseCommand):
    help = 'Import a Quran translation (Tanzil sura|aya|text format) as a dataset version'

    def add_arguments(self, parser):
        parser.add_argument('--text', required=True, help='Translation file (sura|aya|text per line)')
        parser.add_argument('--quran-dataset', required=True, help='identifier[:version] of the Quran text dataset')
        parser.add_argument('--language', required=True, help='Language code, e.g. en, id')
        parser.add_argument('--translator', required=True)
        parser.add_argument('--publisher', default='')
        parser.add_argument('--edition', default='')
        parser.add_argument('--publication-year', type=int, default=None)
        add_provenance_arguments(parser)

    def handle(self, *args, **options):
        text_path = Path(options['text'])
        quran = resolve_dataset(options['quran_dataset'])
        verses = {
            (surah, number): pk
            for pk, surah, number in QuranVerse.objects.filter(dataset=quran).values_list('pk', 'surah__number', 'number')
        }

        def validate(report):
            lines = read_tanzil_lines(text_path, report)
            if lines is None:
                return None
            if not options['translator'].strip():
                report.error('attribution', 'translator is required')
            for problem in length_issues(QuranTranslation, 'language', options['language']):
                report.error('schema', problem)
            for ref, text in sorted(lines.items()):
                if ref not in verses:
                    report.error('unknown_verse', f'not a verse of {quran}', quran_key(*ref))
                for problem in text_issues(text):
                    report.error('invalid_text', problem, quran_key(*ref))
            for ref in sorted(set(verses) - set(lines)):
                report.error('missing_verse', 'verse has no translation line', quran_key(*ref))
            report.stats.update({'translations': len(lines), 'quran_dataset': str(quran)})
            return lines

        def write(dataset, lines):
            QuranTranslation.objects.bulk_create(
                [
                    QuranTranslation(
                        dataset=dataset, verse_id=verses[ref], language=options['language'],
                        translator=options['translator'], publisher=options['publisher'],
                        edition=options['edition'], publication_year=options['publication_year'],
                        license=options['license'], source_url=options['source_url'], text=text,
                    )
                    for ref, text in sorted(lines.items())
                ],
                batch_size=500,
            )
            return len(lines)

        run_import(self, options, [text_path], validate, write)
