"""
Import one Quran reciter (JSON, see ``docs/phase4-backend.md``) as a
dataset version.  Only the provider's audio URL template is stored;
DivinityAI hosts no audio.

Input::

    {"slug": "<slug>", "name": "<reciter name>", "style": "<optional>",
     "url_template": "https://<host>/<path>/{surah3}{verse3}.mp3",
     "offline_download_allowed": false}

Usage::

    python manage.py import_reciter --file reciter.json \\
        --identifier <slug> --dataset-version 1.0 --name "..." --provider "..." \\
        --source-url https://... --license "<license>" [--attribution "..."]
"""

from pathlib import Path

from django.core.management.base import BaseCommand

from knowledge.importing import add_provenance_arguments, load_json, run_import
from knowledge.models import Reciter
from knowledge.validators import length_issues, slug_issues, url_template_issues


class Command(BaseCommand):
    help = 'Import a Quran reciter audio URL template (JSON) as a dataset version'

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True)
        add_provenance_arguments(parser)

    def handle(self, *args, **options):
        path = Path(options['file'])
        run_import(
            self, options, [path],
            validate=lambda report: _validate(path, report),
            write=lambda dataset, data: _write(dataset, options, data),
        )


def _validate(path, report):
    raw = load_json(path, report)
    if raw is None:
        return None
    if not isinstance(raw, dict):
        report.error('schema', 'expected an object')
        return None
    for field in ('slug', 'name', 'url_template'):
        if not isinstance(raw.get(field), str) or not raw[field].strip():
            report.error('schema', f'{field} is required')
    if not isinstance(raw.get('style', ''), str):
        report.error('schema', 'style must be a string')
    if not isinstance(raw.get('offline_download_allowed', False), bool):
        report.error('schema', 'offline_download_allowed must be true or false')
    if report.errors:
        return None
    for problem in slug_issues(Reciter, 'slug', raw['slug']):
        report.error('schema', problem)
    for problem in length_issues(Reciter, 'url_template', raw['url_template']) + url_template_issues(raw['url_template']):
        report.error('url_template', problem)
    report.stats.update({'reciters': 1})
    return raw


def _write(dataset, options, data) -> int:
    Reciter.objects.create(
        dataset=dataset, slug=data['slug'], name=data['name'].strip(), style=data.get('style') or '',
        license=options['license'], attribution=options['attribution'], source_url=options['source_url'],
        url_template=data['url_template'], offline_download_allowed=data.get('offline_download_allowed', False),
    )
    return 1
