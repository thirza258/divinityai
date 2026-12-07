"""
Synthetic fixtures for knowledge tests.

All text is obviously synthetic: Arabic strings are built from the phrase
"نص تجريبي" ("test text") plus numbers.  No scripture, references,
gradings or names are reproduced here.
"""

import json
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.utils import timezone

from knowledge.keys import content_hash
from knowledge.models import DatasetVersion, QuranSurah, QuranVerse

SYNTHETIC = 'نص تجريبي'

# Two synthetic surahs: 3 + 2 verses.
METADATA_XML = """<?xml version="1.0" encoding="utf-8"?>
<quran type="metadata" version="synthetic-test">
  <suras alias="chapters">
    <sura index="1" ayas="3" start="0" name="سورة تجريبية" tname="Test-One" ename="Synthetic One" type="Meccan" order="1" rukus="1"/>
    <sura index="2" ayas="2" start="3" name="سورة تجريبية ثانية" tname="Test-Two" ename="Synthetic Two" type="Medinan" order="2" rukus="1"/>
  </suras>
  <juzs alias="parts">
    <juz index="1" sura="1" aya="1"/>
    <juz index="2" sura="2" aya="1"/>
  </juzs>
  <hizbs alias="groups">
    <quarter index="1" sura="1" aya="1"/>
    <quarter index="2" sura="1" aya="2"/>
    <quarter index="3" sura="1" aya="3"/>
    <quarter index="4" sura="2" aya="1"/>
    <quarter index="5" sura="2" aya="2"/>
  </hizbs>
  <pages>
    <page index="1" sura="1" aya="1"/>
    <page index="2" sura="2" aya="1"/>
  </pages>
  <sajdas>
    <sajda index="1" sura="2" aya="2" type="recommended"/>
  </sajdas>
</quran>
"""

VERSE_REFS = [(1, 1), (1, 2), (1, 3), (2, 1), (2, 2)]


def verse_text(surah, aya, label=''):
    return f'{SYNTHETIC} {label}{surah}:{aya}'


def tanzil_text(refs=VERSE_REFS, label=''):
    lines = [f'{s}|{a}|{verse_text(s, a, label)}' for s, a in refs]
    return '\n'.join(lines + ['', '# synthetic fixture, not scripture', '']) + '\n'


PROVENANCE = {
    'name': 'Synthetic test dataset',
    'provider': 'Test provider',
    'source_url': 'https://example.org/synthetic',
    'license': 'CC-BY-4.0',
}


class TempFiles:
    """Mixin: ``self.path(name, content)`` writes into a per-test temp dir."""

    def setUp(self):
        super().setUp()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def path(self, name, content):
        target = Path(self._tmp.name) / name
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding='utf-8')
        return str(target)


def run_import(command, **options):
    """Run an import command with default provenance flags; return stdout."""
    out = StringIO()
    call_command(command, stdout=out, stderr=StringIO(), **{**PROVENANCE, **options})
    return out.getvalue()


class QuranImportMixin(TempFiles):
    def import_quran(self, text=None, metadata=METADATA_XML, identifier='test-quran', version='1', **options):
        return run_import(
            'import_quran_tanzil',
            text=self.path(f'{identifier}-{version}.txt', tanzil_text() if text is None else text),
            metadata=self.path(f'{identifier}-{version}.xml', metadata),
            identifier=identifier, dataset_version=version, **options,
        )


def approve(identifier, version='1'):
    DatasetVersion.objects.filter(identifier=identifier, version=version).update(publication_approved=True)


def make_dataset(identifier='synthetic', version='1', approved=False, ingested=True, **fields):
    return DatasetVersion.objects.create(
        identifier=identifier, version=version,
        status=DatasetVersion.Status.INGESTED if ingested else DatasetVersion.Status.PENDING,
        ingested_at=timezone.now() if ingested else None, publication_approved=approved,
        content_hash='0' * 64, **{**PROVENANCE, **fields},
    )


def make_verse(dataset, surah_number=1, number=1, text=None, verse_count=3):
    surah, _ = QuranSurah.objects.get_or_create(
        dataset=dataset, number=surah_number,
        defaults={'name_ar': 'سورة تجريبية', 'verse_count': verse_count},
    )
    text = text or verse_text(surah_number, number)
    return QuranVerse.objects.create(
        dataset=dataset, surah=surah, number=number, global_number=surah_number * 100 + number,
        text_uthmani=text, text_search=text, juz=1, hizb=1, rub=1, word_count=len(text.split()),
        char_count=len(text), content_hash=content_hash(text),
    )


def translation_text(identifier, refs=VERSE_REFS):
    return '\n'.join(f'{s}|{a}|synthetic translation {identifier} {s}:{a}' for s, a in refs) + '\n'


RECITER = {
    'slug': 'synthetic-reciter', 'name': 'Synthetic Reciter', 'style': 'synthetic style',
    'url_template': 'https://audio.example.org/synthetic/{surah3}{verse3}.mp3', 'offline_download_allowed': False,
}


class ExplorerImportMixin(QuranImportMixin):
    """Imports synthetic datasets through the real import commands (``text_search`` etc. as in production)."""

    def import_translation(self, identifier='test-trans-a', translator='Synthetic Translator A', language='en',
                           quran_dataset='test-quran', version='1'):
        return run_import(
            'import_quran_translation', text=self.path(f'{identifier}-{version}.txt', translation_text(identifier)),
            quran_dataset=quran_dataset, language=language, translator=translator, identifier=identifier,
            dataset_version=version,
        )

    def import_hadith(self, payload, identifier='test-hadith', collection='synthetic-collection', **options):
        return run_import(
            'import_hadith', file=self.path(f'{identifier}.json', json.dumps(payload, ensure_ascii=False)),
            collection=collection, identifier=identifier, dataset_version='1', **options,
        )

    def import_tafsir(self, entries, slug='synthetic-tafsir', identifier='test-tafsir', title='Synthetic Tafsir'):
        payload = {'work': {'slug': slug, 'title': title, 'author': 'Synthetic Author', 'language': 'ar'},
                   'entries': entries}
        return run_import(
            'import_tafsir', file=self.path(f'{identifier}.json', json.dumps(payload, ensure_ascii=False)),
            quran_dataset='test-quran', identifier=identifier, dataset_version='1', attribution='Synthetic notice',
        )

    def import_reciter(self, payload=None, identifier='test-reciter'):
        return run_import(
            'import_reciter', file=self.path(f'{identifier}.json', json.dumps(payload or RECITER)),
            identifier=identifier, dataset_version='1', attribution='Synthetic audio notice',
        )
