"""
Shared importer plumbing: provenance flags, input hashing, the
DatasetVersion lifecycle and source-backed relationship creation.

Lifecycle (one dataset version = one ``--identifier`` + ``--dataset-version``):

1. Hash the input files.  If this version is already ingested with the
   same hash, do nothing (idempotent).  If it was ingested from different
   files, refuse: corrections must be imported as a new version.
2. Validate.  Any error marks the version ``invalid`` and nothing is written.
3. Write all records in one transaction inside ``ingestion_context()``;
   the version becomes ``ingested`` (or ``failed`` and rolled back).
"""

import hashlib
import json
from datetime import datetime, time as dt_time, timezone as dt_timezone
from pathlib import Path

from django.core.management.base import CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from .models import DatasetVersion, KnowledgeRelationship, ingestion_context
from .validators import ValidationReport, length_issues, license_issues, slug_issues, source_url_issues

RELATIONSHIP_BATCH = 1000


def _parse_when(value: str | None):
    if not value:
        return None
    try:
        parsed = parse_datetime(value) or datetime.combine(parse_date(value), dt_time.min)
    except (TypeError, ValueError):
        raise CommandError(f"--downloaded-at must be an ISO 8601 date or datetime, got {value!r}")
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, dt_timezone.utc)
    return parsed


def add_provenance_arguments(parser) -> None:
    group = parser.add_argument_group('provenance')
    group.add_argument('--identifier', required=True, help='Dataset slug, e.g. tanzil-quran-uthmani')
    group.add_argument('--dataset-version', required=True, help='Version label of the source release')
    group.add_argument('--name', required=True, help='Human-readable dataset name')
    group.add_argument('--provider', required=True, help='Who publishes the source data')
    group.add_argument('--source-url', required=True, help='Where the input files were obtained')
    group.add_argument('--license', required=True, help='License of the source data')
    group.add_argument('--attribution', default='', help='Attribution the license requires')
    group.add_argument('--downloaded-at', default=None, help='ISO 8601 date the files were fetched')


def hash_files(paths) -> str:
    """SHA-256 over the SHA-256 of each input file, in argument order."""
    combined = hashlib.sha256()
    for path in paths:
        digest = hashlib.sha256()
        with open(path, 'rb') as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b''):
                digest.update(chunk)
        combined.update(digest.digest())
    return combined.hexdigest()


def load_json(path: Path, report: ValidationReport):
    try:
        with open(path, encoding='utf-8-sig') as handle:
            return json.load(handle)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        report.error('unreadable_input', f"{path}: {exc}")
        return None


def resolve_dataset(ref: str) -> DatasetVersion:
    """``identifier:version``, or ``identifier`` for its latest ingested version."""
    identifier, _, version = ref.partition(':')
    datasets = DatasetVersion.objects.filter(identifier=identifier, status=DatasetVersion.Status.INGESTED)
    if version:
        datasets = datasets.filter(version=version)
    dataset = datasets.order_by('-ingested_at', '-pk').first()
    if dataset is None:
        raise CommandError(f"No ingested dataset version matches {ref!r}")
    return dataset


def run_import(command, options, files, validate, write) -> DatasetVersion:
    """Run the dataset lifecycle.

    ``validate(report)`` parses and validates input, returning parsed data.
    ``write(dataset, data)`` creates records and returns the record count.
    """
    for path in files:
        if not Path(path).is_file():
            raise CommandError(f"Input file not found: {path}")

    problems = (
        slug_issues(DatasetVersion, 'identifier', options['identifier'])
        + length_issues(DatasetVersion, 'version', options['dataset_version'])
        + length_issues(DatasetVersion, 'source_url', options['source_url'])
    )
    if problems:
        raise CommandError('; '.join(problems))

    digest = hash_files(files)
    provenance = {
        'name': options['name'],
        'provider': options['provider'],
        'source_url': options['source_url'],
        'license': options['license'],
        'attribution_requirements': options['attribution'],
        'downloaded_at': _parse_when(options['downloaded_at']),
    }
    dataset, _ = DatasetVersion.objects.get_or_create(
        identifier=options['identifier'], version=options['dataset_version'], defaults=provenance,
    )
    if dataset.status == DatasetVersion.Status.INGESTED:
        if dataset.content_hash == digest:
            command.stdout.write(f"{dataset} already ingested from identical input; nothing to do.")
            return dataset
        raise CommandError(
            f"{dataset} was already ingested from different input files. "
            f"Canonical text is immutable: import corrections as a new --dataset-version."
        )

    for field, value in provenance.items():
        setattr(dataset, field, value)
    dataset.content_hash = digest

    report = ValidationReport()
    for problem in license_issues(options['license']):
        report.error('license', problem)
    for problem in source_url_issues(options['source_url']):
        report.error('provenance', problem)
    data = validate(report)
    if data is None and not report.errors:
        report.error('unreadable_input', 'input could not be parsed')

    dataset.validation_report = report.as_dict()
    if report.errors:
        dataset.status = DatasetVersion.Status.INVALID
        dataset.save()
        first = report.errors[0]
        detail = ' '.join(part for part in (f"[{first['code']}]", first['ref'], first['message']) if part)
        raise CommandError(
            f"Validation failed for {dataset} with {len(report.errors)} error(s); nothing ingested. First: {detail}"
        )
    dataset.status = DatasetVersion.Status.VALID
    dataset.save()

    try:
        with transaction.atomic(), ingestion_context():
            dataset.record_count = write(dataset, data)
            dataset.status = DatasetVersion.Status.INGESTED
            dataset.ingested_at = timezone.now()
            dataset.save()
    except Exception as exc:
        dataset.status = DatasetVersion.Status.FAILED
        dataset.record_count = 0
        dataset.ingested_at = None
        dataset.validation_report = {**dataset.validation_report, 'ingest_error': str(exc)}
        dataset.save()
        raise

    for warning in report.warnings[:20]:
        command.stdout.write(command.style.WARNING(f"warning [{warning['code']}] {warning['ref']} {warning['message']}"))
    command.stdout.write(command.style.SUCCESS(
        f"Ingested {dataset}: {dataset.record_count} records, "
        f"{len(report.warnings)} warning(s). Not published until approved in the admin."
    ))
    return dataset


def create_source_relationships(dataset: DatasetVersion, edges) -> int:
    """Create source-backed, established edges ``(subject, predicate, object)``."""
    unique_edges = list(dict.fromkeys(edges))
    KnowledgeRelationship.objects.bulk_create(
        [
            KnowledgeRelationship(
                subject_key=subject, predicate=predicate, object_key=obj,
                provenance=KnowledgeRelationship.Provenance.SOURCE,
                status=KnowledgeRelationship.Status.ESTABLISHED,
                provenance_detail=f"structure of {dataset}",
                dataset=dataset,
            )
            for subject, predicate, obj in unique_edges
        ],
        batch_size=RELATIONSHIP_BATCH,
    )
    return len(unique_edges)
