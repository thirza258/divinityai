"""CSV importer tests using small synthetic fixtures."""

import csv
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from .models import (
    DatasetVersion, HadithBook, HadithRecord, HadithTranslation, QuranSurah,
    QuranTranslation, QuranVerse,
)


def _write_quran_csv(path: Path):
    columns = [
        'surah_no', 'surah_name_en', 'surah_name_ar', 'surah_name_roman',
        'ayah_no_surah', 'ayah_no_quran', 'ayah_ar', 'ayah_en', 'juz_no',
        'hizb_quarter', 'total_ayah_surah', 'place_of_revelation', 'sajdah_no',
        'no_of_word_ayah',
    ]
    with open(path, 'w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for number in range(1, 115):
            writer.writerow({
                'surah_no': number,
                'surah_name_en': f'The Synthetic Surah {number}',
                'surah_name_ar': f'سورة {number}',
                'surah_name_roman': f'Surah {number}',
                'ayah_no_surah': 1,
                'ayah_no_quran': number,
                'ayah_ar': f'نص تجريبي {number}',
                'ayah_en': f'Synthetic verse {number}',
                'juz_no': 1,
                'hizb_quarter': 1,
                'total_ayah_surah': 1,
                'place_of_revelation': 'Meccan',
                'sajdah_no': 'NA',
                'no_of_word_ayah': 3,
            })


def _write_hadith_csv(path: Path):
    columns = ['id', 'hadith_id', 'source', 'chapter_no', 'hadith_no', 'chapter', 'chain_indx', 'text_ar', 'text_en']
    with open(path, 'w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerow({
            'id': 0, 'hadith_id': 1, 'source': 'Sahih Bukhari', 'chapter_no': 1,
            'hadith_no': '1', 'chapter': 'Revelation - كتاب بدء الوحى', 'chain_indx': '1,2',
            'text_ar': 'نص حديث تجريبي', 'text_en': "Narrated 'Umar: synthetic narration.",
        })
        # Duplicate number: skipped, matching the Chroma ingest.
        writer.writerow({
            'id': 1, 'hadith_id': 2, 'source': 'Sahih Bukhari', 'chapter_no': 1,
            'hadith_no': '1', 'chapter': 'Revelation - كتاب بدء الوحى', 'chain_indx': '',
            'text_ar': 'نص مكرر', 'text_en': 'Narrated duplicate.',
        })
        writer.writerow({
            'id': 2, 'hadith_id': 3, 'source': 'Sahih Bukhari', 'chapter_no': 1,
            'hadith_no': '2', 'chapter': 'Revelation - كتاب بدء الوحى', 'chain_indx': '',
            'text_ar': 'نص ثان', 'text_en': '',
        })
        writer.writerow({
            'id': 3, 'hadith_id': 4, 'source': 'Sahih Bukhari', 'chapter_no': 1,
            'hadith_no': '3', 'chapter': 'Revelation - كتاب بدء الوحى', 'chain_indx': '',
            'text_ar': '', 'text_en': 'Empty Arabic is skipped.',
        })


class CsvImportTests(TestCase):
    def test_import_writes_quran_and_hadith_with_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            quran = Path(tmp) / 'quran.csv'
            hadith = Path(tmp) / 'hadith.csv'
            _write_quran_csv(quran)
            _write_hadith_csv(hadith)
            call_command(
                'import_divinityai_csv',
                quran_csv=str(quran), hadith_csv=str(hadith),
                dataset_version='test-1',
                provider='Synthetic provider',
                source_url='https://example.org/source',
                license='Synthetic test licence',
                approve=True,
                verbosity=0,
            )

        self.assertEqual(QuranSurah.objects.count(), 114)
        self.assertEqual(QuranVerse.objects.count(), 114)
        self.assertEqual(QuranTranslation.objects.count(), 114)
        self.assertEqual(HadithRecord.objects.count(), 2)
        self.assertEqual(HadithTranslation.objects.count(), 1)
        self.assertEqual(HadithBook.objects.count(), 1)
        self.assertEqual(
            HadithRecord.objects.get(hadith_number='1').narrator,
            "'Umar",
        )
        quran_dataset = DatasetVersion.objects.get(identifier='divinityai-quran-csv')
        hadith_dataset = DatasetVersion.objects.get(identifier='divinityai-hadith-csv')
        self.assertTrue(quran_dataset.publication_approved)
        self.assertTrue(hadith_dataset.publication_approved)
        self.assertEqual(quran_dataset.record_count, 114)
        self.assertEqual(hadith_dataset.record_count, 2)
        # Duplicate hadith number and empty-Arabic row were skipped.
        self.assertFalse(HadithRecord.objects.filter(hadith_number='3').exists())

    def test_import_is_idempotent_for_identical_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            quran = Path(tmp) / 'quran.csv'
            hadith = Path(tmp) / 'hadith.csv'
            _write_quran_csv(quran)
            _write_hadith_csv(hadith)
            for _ in range(2):
                call_command(
                    'import_divinityai_csv',
                    quran_csv=str(quran), hadith_csv=str(hadith),
                    dataset_version='test-1',
                    provider='Synthetic provider',
                    source_url='https://example.org/source',
                    license='Synthetic test licence',
                    approve=True,
                    verbosity=0,
                )
        self.assertEqual(QuranVerse.objects.count(), 114)
        self.assertEqual(HadithRecord.objects.count(), 2)


class BuildIndexTextTests(TestCase):
    def test_search_text_includes_english_and_surah_metadata(self):
        from corpus.management.commands.build_indexes import search_text

        text = search_text(
            {
                'text_ar': 'بِسْمِ ٱللَّهِ', 'ayah_en': 'In the name of Allah',
                'surah_name_roman': 'Al-Fatihah', 'surah_no': '1', 'ayah_no_surah': '1',
            },
            'quran_collection',
        )
        self.assertIn('In the name of Allah', text)
        self.assertIn('Al-Fatihah', text)
        self.assertIn('بِسْمِ', text)