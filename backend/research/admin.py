from django.contrib import admin

from .models import (
    ResearchNote, ResearchReport, ResearchSource, ResearchStep, ResearchTask,
    ResearchWorkspace,
)


class ResearchStepInline(admin.TabularInline):
    model = ResearchStep
    extra = 0
    readonly_fields = ('detail', 'started_at', 'finished_at')


@admin.register(ResearchWorkspace)
class ResearchWorkspaceAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'visibility', 'status', 'updated_at')
    list_filter = ('visibility', 'status')
    search_fields = ('title', 'question', 'user__email')
    readonly_fields = ('id', 'published_at', 'created_at', 'updated_at')
    filter_horizontal = ('shared_with',)


@admin.register(ResearchTask)
class ResearchTaskAdmin(admin.ModelAdmin):
    list_display = ('question', 'workspace', 'status', 'created_by', 'created_at', 'finished_at')
    list_filter = ('status',)
    search_fields = ('question', 'workspace__title')
    readonly_fields = ('id', 'plan', 'budget', 'usage', 'result', 'error', 'created_at',
                       'started_at', 'finished_at')
    inlines = [ResearchStepInline]

    def has_add_permission(self, request):
        return False


@admin.register(ResearchSource)
class ResearchSourceAdmin(admin.ModelAdmin):
    list_display = ('label', 'workspace', 'kind', 'reference', 'provenance', 'created_at')
    list_filter = ('kind', 'provenance')
    search_fields = ('label', 'reference', 'snippet')
    readonly_fields = ('id', 'created_at')


@admin.register(ResearchNote)
class ResearchNoteAdmin(admin.ModelAdmin):
    list_display = ('workspace', 'user', 'source_key', 'resolved', 'created_at')
    list_filter = ('resolved',)
    search_fields = ('note', 'quote', 'source_key')
    readonly_fields = ('id', 'created_at', 'updated_at')


@admin.register(ResearchReport)
class ResearchReportAdmin(admin.ModelAdmin):
    list_display = ('title', 'workspace', 'status', 'edited', 'generated_at')
    list_filter = ('status', 'edited')
    search_fields = ('title', 'content_md')
    readonly_fields = ('id', 'citations', 'audit', 'generated_at', 'updated_at')


admin.site.register(ResearchStep)