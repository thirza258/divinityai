import json

from django.core.management.base import CommandError
from django.test import TestCase

from corpus.arabic_utils import normalize_arabic
from knowledge.keys import content_hash
from knowledge.models import (
    ArabicDictionaryEntry, ArabicRoot, DatasetVersion, HadithBook, HadithChapter, HadithGrading, HadithRecord,
    HadithTranslation, KnowledgeRelationship, Narrator, QuranSurah, QuranTranslation, QuranVerse, TafsirEntry,
    TafsirWork,
)
from knowledge.tests.helpers import (
    METADATA_XML, SYNTHETIC, VERSE_REFS, QuranImportMixin, TempFiles, run_import, tanzil_text, verse_text,
)

Predicate = KnowledgeRelationship.Predicate


class RejectionMixin(QuranImportMixin):
    def assert_rejected(self, code, text=None, metadata=METADATA_XML, **options):
        with self.assertRaises(CommandError):
            self.import_quran(text=text, metadata=metadata, **options)
        dataset = DatasetVersion.objects.get(identifier='test-quran')
        self.assertEqual(dataset.status, DatasetVersion.Status.INVALID)
        self.assertIn(code, [e['code'] for e in dataset.validation_report['errors']])
        self.assertFalse(QuranVerse.objects.exists())
        return dataset


class TanzilQuranImportTests(RejectionMixin, TestCase):
    def test_imports_valid_dataset(self):
        self.import_quran(downloaded_at='2026-01-02')
        dataset = DatasetVersion.objects.get(identifier='test-quran', version='1')
        self.assertEqual(dataset.status, DatasetVersion.Status.INGESTED)
        self.assertFalse(dataset.publication_approved)
        self.assertEqual(dataset.record_count, 5)
        self.assertEqual(len(dataset.content_hash), 64)
        self.assertTrue(dataset.validation_report['valid'])
        self.assertEqual(dataset.validation_report['stats']['verses'], 5)
        self.assertEqual(dataset.downloaded_at.date().isoformat(), '2026-01-02')

        surahs = QuranSurah.objects.filter(dataset=dataset).order_by('number')
        self.assertEqual(
            [(s.number, s.verse_count, s.revelation_type, s.transliteration) for s in surahs],
            [(1, 3, 'Meccan', 'Test-One'), (2, 2, 'Medinan', 'Test-Two')],
        )
        verses = list(QuranVerse.objects.filter(dataset=dataset).order_by('global_number'))
        self.assertEqual([(v.surah.number, v.number, v.global_number) for v in verses],
                         [(s, a, i) for i, (s, a) in enumerate(VERSE_REFS, start=1)])
        self.assertEqual([v.juz for v in verses], [1, 1, 1, 2, 2])
        self.assertEqual([v.rub for v in verses], [1, 2, 3, 4, 5])
        self.assertEqual([v.hizb for v in verses], [1, 1, 1, 1, 2])
        self.assertEqual([v.page for v in verses], [1, 1, 1, 2, 2])
        self.assertEqual([v.sajdah for v in verses], [None, None, None, None, 'recommended'])
        first = verses[0]
        self.assertEqual(first.text_uthmani, verse_text(1, 1))
        self.assertEqual(first.text_search, normalize_arabic(first.text_uthmani))
        self.assertEqual(first.content_hash, content_hash(first.text_uthmani))
        self.assertEqual(first.word_count, len(first.text_uthmani.split()))
        self.assertEqual(first.char_count, len(first.text_uthmani))
        edges = KnowledgeRelationship.objects.filter(dataset=dataset, predicate=Predicate.VERSE_IN_CHAPTER)
        self.assertEqual(edges.count(), 5)
        self.assertTrue(edges.filter(subject_key='quran:2:2', object_key='quran:2',
                                     provenance='source', status='established').exists())

    def test_reimport_is_idempotent(self):
        self.import_quran()
        output = self.import_quran()
        self.assertIn('nothing to do', output)
        self.assertEqual(DatasetVersion.objects.count(), 1)
        self.assertEqual(QuranVerse.objects.count(), 5)
        self.assertEqual(KnowledgeRelationship.objects.count(), 5)

    def test_changed_input_for_same_version_is_refused(self):
        self.import_quran()
        with self.assertRaisesMessage(CommandError, 'new --dataset-version'):
            self.import_quran(text=tanzil_text(label='changed '))
        self.assertEqual(QuranVerse.objects.get(surah__number=1, number=1).text_uthmani, verse_text(1, 1))

    def test_new_version_keeps_previous_version(self):
        self.import_quran()
        self.import_quran(text=tanzil_text(label='corrected '), version='2')
        v1 = QuranVerse.objects.get(dataset__version='1', surah__number=1, number=1)
        v2 = QuranVerse.objects.get(dataset__version='2', surah__number=1, number=1)
        self.assertEqual(v1.text_uthmani, verse_text(1, 1))
        self.assertEqual(v2.text_uthmani, verse_text(1, 1, 'corrected '))

    def test_bom_comments_and_blank_lines_are_accepted(self):
        self.import_quran(text='﻿# header comment\n\n' + tanzil_text().replace('\n', '\r\n'))
        self.assertEqual(QuranVerse.objects.count(), 5)
        self.assertEqual(QuranVerse.objects.get(surah__number=1, number=1).text_uthmani, verse_text(1, 1))

    def test_missing_verse(self):
        self.assert_rejected('missing_verse', text=tanzil_text(VERSE_REFS[:-1]))

    def test_duplicate_verse(self):
        self.assert_rejected('duplicate_verse', text=tanzil_text(VERSE_REFS + [(1, 2)]))

    def test_verse_outside_metadata(self):
        self.assert_rejected('unknown_verse', text=tanzil_text(VERSE_REFS + [(2, 3)]))

    def test_verse_count_mismatch_with_metadata(self):
        self.assert_rejected('missing_verse', metadata=METADATA_XML.replace('ayas="3" start="0"', 'ayas="4" start="0"')
                             .replace('ayas="2" start="3"', 'ayas="2" start="4"'))

    def test_global_numbering_inconsistent(self):
        self.assert_rejected('global_numbering', metadata=METADATA_XML.replace('start="3"', 'start="5"'))

    def test_surah_numbering_not_contiguous(self):
        self.assert_rejected('surah_numbering', metadata=METADATA_XML.replace('<sura index="2"', '<sura index="3"'))

    def test_replacement_character(self):
        self.assert_rejected('invalid_arabic', text=tanzil_text().replace(verse_text(1, 2), verse_text(1, 2) + '�'))

    def test_control_character(self):
        self.assert_rejected('invalid_arabic', text=tanzil_text().replace(verse_text(1, 2), verse_text(1, 2) + '\x07'))

    def test_text_without_arabic_letters(self):
        self.assert_rejected('invalid_arabic', text=tanzil_text().replace(verse_text(2, 1), 'synthetic latin only'))

    def test_invalid_utf8(self):
        with self.assertRaises(CommandError):
            run_import(
                'import_quran_tanzil', text=self.path('bad.txt', b'1|1|\xff\xfe\n'),
                metadata=self.path('meta.xml', METADATA_XML), identifier='test-quran', dataset_version='1',
            )
        report = DatasetVersion.objects.get(identifier='test-quran').validation_report
        self.assertIn('text_encoding', [e['code'] for e in report['errors']])

    def test_expect_standard(self):
        self.assert_rejected('not_standard', expect_standard=True)

    def test_missing_required_division_section(self):
        start, end = METADATA_XML.index('<juzs'), METADATA_XML.index('</juzs>') + len('</juzs>')
        self.assert_rejected('metadata_structure', metadata=METADATA_XML[:start] + METADATA_XML[end:])

    def test_unexpected_metadata_structure_is_not_guessed(self):
        self.assert_rejected('metadata_structure', metadata=METADATA_XML.replace('<quarter index="5"', '<hizb index="5"'))

    def test_marker_outside_text(self):
        self.assert_rejected('invalid_reference', metadata=METADATA_XML.replace('<page index="2" sura="2" aya="1"/>',
                                                                                '<page index="2" sura="2" aya="9"/>'))

    def test_placeholder_license_rejected(self):
        self.assert_rejected('license', license='unknown')

    def test_format_characters_are_warnings(self):
        self.import_quran(text=tanzil_text().replace(verse_text(1, 3), verse_text(1, 3) + '‌'))
        report = DatasetVersion.objects.get().validation_report
        self.assertTrue(report['valid'])
        self.assertEqual([w['code'] for w in report['warnings']], ['format_characters'])


class QuranTranslationImportTests(QuranImportMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.import_quran()

    def import_translation(self, lines, identifier='test-trans-a', translator='Synthetic Translator A'):
        content = '\n'.join(f'{s}|{a}|synthetic translation {identifier} {s}:{a}' for s, a in lines) + '\n'
        return run_import(
            'import_quran_translation', text=self.path(f'{identifier}.txt', content), quran_dataset='test-quran',
            language='en', translator=translator, publication_year=2001, identifier=identifier, dataset_version='1',
        )

    def test_imports_translation_with_attribution(self):
        self.import_translation(VERSE_REFS)
        translation = QuranTranslation.objects.get(verse__surah__number=2, verse__number=2)
        self.assertEqual(translation.translator, 'Synthetic Translator A')
        self.assertEqual(translation.license, 'CC-BY-4.0')
        self.assertEqual(translation.source_url, 'https://example.org/synthetic')
        self.assertEqual(translation.publication_year, 2001)
        self.assertEqual(QuranTranslation.objects.count(), 5)

    def test_two_translations_coexist(self):
        self.import_translation(VERSE_REFS)
        self.import_translation(VERSE_REFS, identifier='test-trans-b', translator='Synthetic Translator B')
        verse = QuranVerse.objects.get(surah__number=1, number=1)
        self.assertEqual(sorted(verse.translations.values_list('translator', flat=True)),
                         ['Synthetic Translator A', 'Synthetic Translator B'])

    def test_missing_and_unknown_verses_rejected(self):
        with self.assertRaises(CommandError):
            self.import_translation(VERSE_REFS[:-1] + [(3, 1)])
        codes = [e['code'] for e in DatasetVersion.objects.get(identifier='test-trans-a').validation_report['errors']]
        self.assertIn('missing_verse', codes)
        self.assertIn('unknown_verse', codes)
        self.assertFalse(QuranTranslation.objects.exists())

    def test_unknown_quran_dataset(self):
        with self.assertRaises(CommandError):
            run_import('import_quran_translation', text=self.path('t.txt', '1|1|x\n'), quran_dataset='nope',
                       language='en', translator='T', identifier='t', dataset_version='1')


def hadith(number, **extra):
    return {'hadith_number': number, 'text_ar': f'{SYNTHETIC} حديث {number}', **extra}


class HadithImportTests(TempFiles, TestCase):
    def import_hadith(self, payload, identifier='test-hadith', **options):
        return run_import(
            'import_hadith', file=self.path(f'{identifier}.json', json.dumps(payload, ensure_ascii=False)),
            collection='synthetic-collection', identifier=identifier, dataset_version='1', **options,
        )

    def errors(self, identifier='test-hadith'):
        return [e['code'] for e in DatasetVersion.objects.get(identifier=identifier).validation_report['errors']]

    def test_native_schema(self):
        self.import_hadith({
            'collection': {'slug': 'synthetic-collection'},
            'source_edition': 'Synthetic edition',
            'hadiths': [
                hadith('1', book={'number': '1', 'name_en': 'Book A'}, chapter={'number': '2', 'title_en': 'Ch'},
                       narrator='synthetic narrator text', isnad=f'{SYNTHETIC} إسناد',
                       alternate_numbers={'scheme-b': '10'},
                       chain=[{'id': 'syn-n1', 'name': 'Narrator One'}, {'id': 'syn-n2', 'name': 'Narrator Two'}],
                       translations=[{'language': 'en', 'translator': 'Synthetic T', 'text': 'synthetic text 1'}],
                       gradings=[{'grade': 'synthetic-grade', 'grading_authority': 'Synthetic Authority',
                                  'source': 'Synthetic book'}]),
                hadith('2a', book={'number': '1', 'name_en': 'Book A'}),
            ],
        })
        record = HadithRecord.objects.get(hadith_number='1')
        self.assertEqual(record.source_edition, 'Synthetic edition')
        self.assertEqual(record.alternate_numbers, {'scheme-b': '10'})
        self.assertEqual(record.text_search, normalize_arabic(record.text_ar))
        self.assertEqual(record.content_hash, content_hash(record.text_ar))
        self.assertEqual(record.chapter.book, record.book)
        self.assertEqual(HadithBook.objects.count(), 1)
        self.assertEqual(HadithChapter.objects.count(), 1)
        self.assertEqual(HadithTranslation.objects.get().translator, 'Synthetic T')
        grading = HadithGrading.objects.get()
        self.assertEqual((grading.grade, grading.grading_authority), ('synthetic-grade', 'Synthetic Authority'))
        self.assertFalse(HadithGrading.objects.filter(record__hadith_number='2a').exists())
        self.assertEqual(Narrator.objects.count(), 2)
        edges = set(KnowledgeRelationship.objects.values_list('subject_key', 'predicate', 'object_key'))
        self.assertIn(('hadith:synthetic-collection:1', Predicate.HADITH_IN_COLLECTION, 'hadith:synthetic-collection'), edges)
        self.assertIn(('hadith:synthetic-collection:1', Predicate.HADITH_IN_CHAPTER,
                       'hadith-chapter:synthetic-collection:1:2'), edges)
        self.assertIn(('narrator:syn-n1', Predicate.NARRATOR_IN_CHAIN, 'hadith:synthetic-collection:1'), edges)
        self.assertIn(('hadith:synthetic-collection:2a', Predicate.HADITH_IN_COLLECTION,
                       'hadith:synthetic-collection'), edges)

    def test_grading_without_authority_rejected(self):
        with self.assertRaises(CommandError):
            self.import_hadith({'hadiths': [hadith('1', gradings=[{'grade': 'synthetic-grade'}])]})
        self.assertIn('grading_without_authority', self.errors())
        self.assertFalse(HadithRecord.objects.exists())

    def test_duplicate_numbers_and_bad_arabic_rejected(self):
        with self.assertRaises(CommandError):
            self.import_hadith({'hadiths': [hadith('1'), hadith('1'), {'hadith_number': '3', 'text_ar': 'latin'}]})
        self.assertIn('duplicate_hadith', self.errors())
        self.assertIn('invalid_arabic', self.errors())

    def test_identity_fields_respect_database_limits(self):
        with self.assertRaises(CommandError):
            self.import_hadith({'hadiths': [hadith('9' * 40), hadith('1', translations=[
                {'language': 'x' * 20, 'text': 'synthetic'}])]})
        self.assertEqual(self.errors(), ['schema', 'schema'])

    def test_collection_and_identifier_must_be_slugs(self):
        with self.assertRaises(CommandError):
            run_import('import_hadith', file=self.path('h.json', '[]'), collection='not a slug',
                       identifier='test-hadith', dataset_version='1')
        self.assertIn('schema', self.errors())
        with self.assertRaisesMessage(CommandError, 'not a slug'):
            run_import('import_hadith', file=self.path('h.json', '[]'), collection='c',
                       identifier='bad identifier', dataset_version='1')

    def test_conflicting_narrator_names_rejected(self):
        with self.assertRaises(CommandError):
            self.import_hadith({'hadiths': [hadith('1', chain=[{'id': 'n1', 'name': 'A'}]),
                                            hadith('2', chain=[{'id': 'n1', 'name': 'B'}])]})
        self.assertIn('narrator_conflict', self.errors())

    def legacy(self):
        return [
            {'id': 'h_synthetic-collection_1', 'collection': 'synthetic-collection', 'hadith_number': 1,
             'book': 'Synthetic book', 'chapter': 'Synthetic chapter', 'narrator': 'synthetic narrator',
             'grade': 'synthetic-grade', 'text_ar': f'{SYNTHETIC} 1', 'text_en': 'synthetic english 1'},
            {'collection': 'synthetic-collection', 'hadith_number': '2', 'text_ar': f'{SYNTHETIC} 2'},
        ]

    def test_legacy_shape_skips_unattributed_grades(self):
        self.import_hadith(self.legacy())
        self.assertEqual(HadithRecord.objects.count(), 2)
        self.assertFalse(HadithGrading.objects.exists())
        report = DatasetVersion.objects.get().validation_report
        self.assertEqual([w['code'] for w in report['warnings']], ['grade_skipped'])
        record = HadithRecord.objects.get(hadith_number='1')
        self.assertEqual(record.book.name_en, 'Synthetic book')
        self.assertEqual(record.chapter.title_en, 'Synthetic chapter')
        self.assertEqual(record.translations.get().text, 'synthetic english 1')

    def test_legacy_grades_kept_with_stated_authority(self):
        self.import_hadith(self.legacy(), grading_authority='Synthetic Authority')
        grading = HadithGrading.objects.get()
        self.assertEqual((grading.grade, grading.grading_authority), ('synthetic-grade', 'Synthetic Authority'))

    def test_legacy_collection_mismatch(self):
        records = self.legacy()
        records[1]['collection'] = 'other'
        with self.assertRaises(CommandError):
            self.import_hadith(records)
        self.assertIn('collection_mismatch', self.errors())


class TafsirImportTests(QuranImportMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.import_quran()

    def import_tafsir(self, entries, slug='synthetic-tafsir', identifier='test-tafsir', language='ar'):
        payload = {'work': {'slug': slug, 'title': 'Synthetic Tafsir', 'author': 'Synthetic Author',
                            'language': language}, 'entries': entries}
        return run_import(
            'import_tafsir', file=self.path(f'{identifier}.json', json.dumps(payload, ensure_ascii=False)),
            quran_dataset='test-quran:1', identifier=identifier, dataset_version='1', attribution='Synthetic notice',
        )

    def test_imports_entries_and_relationships(self):
        self.import_tafsir([
            {'surah': 1, 'verse_start': 1, 'verse_end': 3, 'volume': 1, 'page': 5,
             'text_original': f'{SYNTHETIC} تفسير', 'text_translation': 'synthetic translation'},
        ])
        entry = TafsirEntry.objects.get()
        self.assertEqual((entry.volume, entry.page, entry.text_translation), ('1', '5', 'synthetic translation'))
        self.assertEqual(entry.work.attribution, 'Synthetic notice')
        self.assertEqual(
            sorted(KnowledgeRelationship.objects.filter(predicate=Predicate.TAFSIR_EXPLAINS_VERSE)
                   .values_list('object_key', flat=True)),
            ['quran:1:1', 'quran:1:2', 'quran:1:3'],
        )
        self.assertEqual(
            set(KnowledgeRelationship.objects.filter(predicate=Predicate.TAFSIR_EXPLAINS_VERSE)
                .values_list('subject_key', flat=True)),
            {'tafsir:synthetic-tafsir:1:1-3'},
        )

    def test_works_are_not_merged(self):
        entry = {'surah': 2, 'verse_start': 1, 'verse_end': 1, 'text_original': f'{SYNTHETIC} تفسير'}
        self.import_tafsir([entry])
        self.import_tafsir([entry], slug='other-tafsir', identifier='test-tafsir-2')
        self.assertEqual(TafsirWork.objects.count(), 2)
        self.assertEqual(TafsirEntry.objects.filter(surah=2, verse_start=1).count(), 2)

    def test_invalid_range_rejected(self):
        with self.assertRaises(CommandError):
            self.import_tafsir([{'surah': 2, 'verse_start': 1, 'verse_end': 3, 'text_original': f'{SYNTHETIC}'},
                                {'surah': 5, 'verse_start': 1, 'verse_end': 1, 'text_original': f'{SYNTHETIC}'}])
        codes = [e['code'] for e in DatasetVersion.objects.get(identifier='test-tafsir').validation_report['errors']]
        self.assertEqual(codes, ['invalid_reference', 'invalid_reference'])


class ArabicDictionaryImportTests(TempFiles, TestCase):
    def import_dictionary(self, entries):
        return run_import(
            'import_arabic_dictionary', file=self.path('dict.json', json.dumps({'entries': entries}, ensure_ascii=False)),
            identifier='test-dict', dataset_version='1', attribution='Synthetic dictionary notice',
        )

    def test_imports_entries_with_roots(self):
        self.import_dictionary([
            {'word': 'تجريب', 'root': 'جرب', 'lemma': 'تجريب', 'part_of_speech': 'noun',
             'morphology': {'pattern': 'synthetic'}, 'definitions': ['synthetic definition'], 'examples': []},
            {'word': 'تجريبي', 'root': 'جرب', 'part_of_speech': 'adjective'},
        ])
        self.assertEqual(ArabicRoot.objects.get().root, 'جرب')
        entry = ArabicDictionaryEntry.objects.get(word='تجريب')
        self.assertEqual(entry.root.root, 'جرب')
        self.assertEqual(entry.definitions, ['synthetic definition'])
        self.assertEqual(entry.attribution, 'Synthetic dictionary notice')

    def test_invalid_and_duplicate_entries_rejected(self):
        with self.assertRaises(CommandError):
            self.import_dictionary([{'word': 'latin'}, {'word': 'تجريب'}, {'word': 'تجريب'}])
        codes = [e['code'] for e in DatasetVersion.objects.get().validation_report['errors']]
        self.assertIn('invalid_arabic', codes)
        self.assertIn('duplicate_entry', codes)
        self.assertFalse(ArabicDictionaryEntry.objects.exists())
