"""
Run the knowledge data-quality checks and print a structured JSON report.

Usage::

    python manage.py check_knowledge_quality [--skip-index] [--translation-dataset <identifier>[:version]]

The index check is reported as ``not_checked`` when Chroma is unreachable.
"""

import json

from django.core.management.base import BaseCommand

from knowledge.importing import resolve_dataset
from knowledge.quality import run_quality_checks


class Command(BaseCommand):
    help = 'Check canonical knowledge data quality and vector index sync (JSON report)'

    def add_arguments(self, parser):
        parser.add_argument('--skip-index', action='store_true', help='Do not compare against the vector index')
        parser.add_argument(
            '--translation-dataset', default='',
            help='English Quran translation the index was synced with (as for sync_vector_index)',
        )

    def handle(self, *args, **options):
        translation = resolve_dataset(options['translation_dataset']) if options['translation_dataset'] else None
        report = run_quality_checks(check_index=not options['skip_index'], translation=translation)
        self.stdout.write(json.dumps(report, indent=2, ensure_ascii=False))
