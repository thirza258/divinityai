from django.contrib import admin

from .models import (
    LearningPath, LearningProgress, Lesson, MemorizationPlan, MemorizationProgress,
    Quiz, QuizAttempt, QuizQuestion, VocabularyDeck, VocabularyItem, VocabularyReview,
)


class LessonInline(admin.TabularInline):
    model = Lesson
    extra = 0


class QuizQuestionInline(admin.TabularInline):
    model = QuizQuestion
    extra = 0
    fields = ('order', 'prompt', 'choices', 'correct_index', 'review_status', 'references')


@admin.register(VocabularyDeck)
class VocabularyDeckAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'language', 'is_starter', 'created_at')
    list_filter = ('language', 'is_starter')
    search_fields = ('name', 'description')


@admin.register(VocabularyItem)
class VocabularyItemAdmin(admin.ModelAdmin):
    list_display = ('arabic', 'deck', 'translation_en', 'translation_id', 'root')
    search_fields = ('arabic', 'translation_en', 'translation_id', 'root')
    list_filter = ('deck__language',)


@admin.register(VocabularyReview)
class VocabularyReviewAdmin(admin.ModelAdmin):
    list_display = ('user', 'item', 'interval_days', 'repetitions', 'lapses', 'due_at')
    list_filter = ('repetitions',)
    search_fields = ('user__email', 'item__arabic')


@admin.register(LearningPath)
class LearningPathAdmin(admin.ModelAdmin):
    list_display = ('title', 'slug', 'level', 'category', 'order', 'published')
    list_filter = ('level', 'category', 'published')
    search_fields = ('title', 'description')
    prepopulated_fields = {'slug': ('title',)}
    inlines = [LessonInline]


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ('title', 'path', 'order', 'estimated_minutes')
    list_filter = ('path',)
    search_fields = ('title', 'content_md')


@admin.register(LearningProgress)
class LearningProgressAdmin(admin.ModelAdmin):
    list_display = ('user', 'lesson', 'status', 'completed_at', 'updated_at')
    list_filter = ('status',)
    search_fields = ('user__email', 'lesson__title')


@admin.register(MemorizationPlan)
class MemorizationPlanAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'surah_number', 'verse_start', 'verse_end', 'status')
    list_filter = ('status',)
    search_fields = ('title', 'user__email')


@admin.register(MemorizationProgress)
class MemorizationProgressAdmin(admin.ModelAdmin):
    list_display = ('plan', 'verse_number', 'status', 'review_count', 'lapses', 'due_at')
    list_filter = ('status',)


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ('title', 'slug', 'path', 'passing_score')
    search_fields = ('title', 'description')
    prepopulated_fields = {'slug': ('title',)}
    inlines = [QuizQuestionInline]


@admin.register(QuizQuestion)
class QuizQuestionAdmin(admin.ModelAdmin):
    list_display = ('prompt', 'quiz', 'order', 'review_status')
    list_filter = ('review_status', 'quiz')
    search_fields = ('prompt', 'explanation')


@admin.register(QuizAttempt)
class QuizAttemptAdmin(admin.ModelAdmin):
    list_display = ('user', 'quiz', 'score', 'passed', 'created_at')
    list_filter = ('passed', 'quiz')
    search_fields = ('user__email', 'quiz__title')
    readonly_fields = ('answers', 'score', 'passed', 'created_at')

    def has_add_permission(self, request):
        return False