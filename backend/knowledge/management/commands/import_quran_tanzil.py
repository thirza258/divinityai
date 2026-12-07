"""
Import a Tanzil Quran text file plus quran-data.xml metadata as a
canonical, versioned dataset.

Usage::

    python manage.py import_quran_tanzil --text quran-uthmani.txt --metadata quran-data.xml \\
        --identifier tanzil-quran-uthmani --dataset-version 1.1 --name "Tanzil Uthmani" \\
        --provider Tanzil.net --source-url https://tanzil.net/download/ --license "<license>" \\
        [--attribution "<required notice>"] [--downloaded-at 2026-01-01] [--expect-standard]
"""

from pathlib import Path

from django.core.management.base import BaseCommand

from corpus.arabic_utils import normalize_arabic
from knowledge.importing import add_provenance_arguments, create_source_relationships, run_import
from knowledge.keys import content_hash, quran_key
from knowledge.models import KnowledgeRelationship, QuranSurah, QuranVerse
from knowledge.tanzil import parse_quran


class Command(BaseCommand):
    help = 'Import a Tanzil Quran text + metadata as a canonical dataset version'

    def add_arguments(self, parser):
        parser.add_argument('--text', required=True, help='Tanzil text file (sura|aya|text per line)')
        parser.add_argument('--metadata', required=True, help='Tanzil quran-data.xml')
        parser.add_argument(
            '--expect-standard', action='store_true',
            help='Also require the standard totals (114 surahs, 6236 verses)',
        )
        add_provenance_arguments(parser)

    def handle(self, *args, **options):
        text_path, metadata_path = Path(options['text']), Path(options['metadata'])
        run_import(
            self, options, [text_path, metadata_path],
            validate=lambda report: parse_quran(text_path, metadata_path, report, options['expect_standard']),
            write=_write,
        )


def _write(dataset, data) -> int:
    surahs = {
        s['index']: QuranSurah.objects.create(
            dataset=dataset, number=s['index'], name_ar=s['name'], transliteration=s['tname'],
            translation=s['ename'], revelation_type=s['type'], verse_count=s['ayas'],
        )
        for s in data['surahs']
    }
    QuranVerse.objects.bulk_create(
        [
            QuranVerse(
                dataset=dataset, surah=surahs[v['surah']], number=v['number'],
                global_number=v['global_number'], text_uthmani=v['text'],
                text_search=normalize_arabic(v['text']), juz=v['juz'], hizb=v['hizb'], rub=v['rub'],
                sajdah=v['sajdah'], page=v['page'], word_count=len(v['text'].split()),
                char_count=len(v['text']), content_hash=content_hash(v['text']),
            )
            for v in data['verses']
        ],
        batch_size=500,
    )
    create_source_relationships(dataset, [
        (quran_key(v['surah'], v['number']), KnowledgeRelationship.Predicate.VERSE_IN_CHAPTER, quran_key(v['surah']))
        for v in data['verses']
    ])
    return len(data['verses'])
