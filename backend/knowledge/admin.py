import json

from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html

from .models import (
    ArabicDictionaryEntry, ArabicRoot, DatasetVersion, HadithBook, HadithChapter, HadithCollection,
    HadithGrading, HadithRecord, HadithTranslation, KnowledgeRelationship, Narrator, QuranSurah,
    QuranTranslation, QuranVerse, Reciter, TafsirEntry, TafsirWork, Topic,
)


@admin.register(DatasetVersion)
class DatasetVersionAdmin(admin.ModelAdmin):
    list_display = (
        'identifier', 'version', 'name', 'status', 'record_count', 'license',
        'publication_approved', 'approved_by', 'approved_at', 'ingested_at',
    )
    list_filter = ('status', 'publication_approved')
    search_fields = ('identifier', 'name', 'provider')
    exclude = ('validation_report',)
    readonly_fields = (
        'identifier', 'version', 'status', 'content_hash', 'record_count', 'ingested_at',
        'publication_approved', 'approved_by', 'approved_at', 'created_at',
        'validation_summary', 'validation_report_display',
    )
    actions = ['approve_for_publication', 'revoke_publication']

    def has_add_permission(self, request):
        return False  # dataset versions are created by the import commands

    @admin.display(description='Validation')
    def validation_summary(self, obj):
        report = obj.validation_report or {}
        return f"{report.get('error_count', 0)} error(s), {report.get('warning_count', 0)} warning(s)"

    @admin.display(description='Validation report')
    def validation_report_display(self, obj):
        return format_html(
            '<pre style="white-space: pre-wrap; max-height: 40em; overflow: auto">{}</pre>',
            json.dumps(obj.validation_report, indent=2, ensure_ascii=False),
        )

    @admin.action(description='Approve selected datasets for publication', permissions=['change'])
    def approve_for_publication(self, request, queryset):
        eligible = queryset.filter(status=DatasetVersion.Status.INGESTED, publication_approved=False)
        skipped = queryset.exclude(status=DatasetVersion.Status.INGESTED).count()
        approved = eligible.update(publication_approved=True, approved_by=request.user, approved_at=timezone.now())
        self.message_user(request, f'{approved} dataset version(s) approved for publication.')
        if skipped:
            self.message_user(request, f'{skipped} not ingested; cannot be approved.', level=messages.WARNING)

    @admin.action(description='Revoke publication approval', permissions=['change'])
    def revoke_publication(self, request, queryset):
        revoked = queryset.filter(publication_approved=True).update(
            publication_approved=False, approved_by=None, approved_at=None,
        )
        self.message_user(request, f'{revoked} dataset version(s) withdrawn from publication.')


class SourceRecordAdmin(admin.ModelAdmin):
    """Imported source records are view-only; corrections arrive as a new dataset version."""

    list_filter = ('dataset',)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(QuranSurah)
class QuranSurahAdmin(SourceRecordAdmin):
    list_display = ('number', 'name_ar', 'transliteration', 'revelation_type', 'verse_count', 'dataset')


@admin.register(QuranVerse)
class QuranVerseAdmin(SourceRecordAdmin):
    list_display = ('__str__', 'juz', 'hizb', 'page', 'sajdah', 'dataset')
    list_select_related = ('surah', 'dataset')
    search_fields = ('text_search',)


@admin.register(QuranTranslation)
class QuranTranslationAdmin(SourceRecordAdmin):
    list_display = ('verse', 'language', 'translator', 'dataset')
    list_filter = ('language', 'dataset')
    list_select_related = ('verse__surah', 'dataset')


@admin.register(Reciter)
class ReciterAdmin(SourceRecordAdmin):
    list_display = ('slug', 'name', 'style', 'license', 'offline_download_allowed', 'dataset')


@admin.register(HadithCollection)
class HadithCollectionAdmin(admin.ModelAdmin):
    list_display = ('slug', 'name_en', 'name_ar')


@admin.register(HadithBook)
class HadithBookAdmin(SourceRecordAdmin):
    list_display = ('collection', 'number', 'name_en', 'dataset')


@admin.register(HadithChapter)
class HadithChapterAdmin(SourceRecordAdmin):
    list_display = ('book', 'number', 'title_en', 'dataset')


@admin.register(HadithRecord)
class HadithRecordAdmin(SourceRecordAdmin):
    list_display = ('collection', 'hadith_number', 'book', 'dataset')
    list_filter = ('collection', 'dataset')
    list_select_related = ('collection', 'book', 'dataset')
    search_fields = ('hadith_number', 'text_search')


@admin.register(HadithTranslation)
class HadithTranslationAdmin(SourceRecordAdmin):
    list_display = ('record', 'language', 'translator', 'dataset')


@admin.register(HadithGrading)
class HadithGradingAdmin(SourceRecordAdmin):
    list_display = ('record', 'grade', 'grading_authority', 'dataset')


@admin.register(Narrator)
class NarratorAdmin(SourceRecordAdmin):
    list_display = ('identifier', 'name', 'dataset')
    search_fields = ('identifier', 'name')


@admin.register(TafsirWork)
class TafsirWorkAdmin(SourceRecordAdmin):
    list_display = ('slug', 'title', 'author', 'language', 'license', 'dataset')


@admin.register(TafsirEntry)
class TafsirEntryAdmin(SourceRecordAdmin):
    list_display = ('work', 'surah', 'verse_start', 'verse_end', 'dataset')
    list_filter = ('work', 'dataset')


@admin.register(ArabicRoot)
class ArabicRootAdmin(SourceRecordAdmin):
    list_display = ('root', 'dataset')


@admin.register(ArabicDictionaryEntry)
class ArabicDictionaryEntryAdmin(SourceRecordAdmin):
    list_display = ('word', 'root', 'lemma', 'part_of_speech', 'dataset')
    search_fields = ('word', 'lemma')


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ('slug', 'name')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(KnowledgeRelationship)
class KnowledgeRelationshipAdmin(admin.ModelAdmin):
    list_display = ('subject_key', 'predicate', 'object_key', 'provenance', 'status', 'dataset')
    list_filter = ('provenance', 'status', 'predicate')
    search_fields = ('subject_key', 'object_key')
