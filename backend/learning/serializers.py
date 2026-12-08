from django.utils import timezone
from rest_framework import serializers

from .models import (
    LearningPath, Lesson, MemorizationPlan, MemorizationProgress, Quiz,
    QuizAttempt, QuizQuestion, VocabularyDeck, VocabularyItem, VocabularyReview,
)


class DeckSerializer(serializers.ModelSerializer):
    item_count = serializers.SerializerMethodField()

    class Meta:
        model = VocabularyDeck
        fields = ['id', 'name', 'description', 'language', 'is_starter', 'item_count', 'created_at']
        read_only_fields = ['id', 'is_starter', 'item_count', 'created_at']

    def get_item_count(self, obj):
        return obj.items.count()


class DeckCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    description = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    language = serializers.ChoiceField(['ar-en', 'ar-id'], default='ar-en')


class VocabularyItemSerializer(serializers.ModelSerializer):
    review = serializers.SerializerMethodField()

    class Meta:
        model = VocabularyItem
        fields = [
            'id', 'arabic', 'transliteration', 'translation_en', 'translation_id', 'root',
            'example_ar', 'example_translation', 'attribution', 'review', 'created_at',
        ]
        read_only_fields = ['id', 'review', 'created_at']

    def get_review(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return None
        review = VocabularyReview.objects.filter(user=request.user, item=obj).first()
        if review is None:
            return {'state': 'new'}
        return {
            'state': 'due' if review.due_at <= timezone.now() else 'scheduled',
            'due_at': review.due_at,
            'interval_days': review.interval_days,
            'repetitions': review.repetitions,
            'lapses': review.lapses,
            'ease': str(review.ease),
        }


class ReviewSubmitSerializer(serializers.Serializer):
    item = serializers.UUIDField()
    quality = serializers.IntegerField(min_value=0, max_value=5)


class DailyQuerySerializer(serializers.Serializer):
    language = serializers.ChoiceField(['ar-en', 'ar-id'], default='ar-en')
    limit = serializers.IntegerField(min_value=1, max_value=50, default=10)


class MemorizationPlanSerializer(serializers.ModelSerializer):
    summary = serializers.SerializerMethodField()

    class Meta:
        model = MemorizationPlan
        fields = [
            'id', 'title', 'surah_number', 'verse_start', 'verse_end', 'daily_target',
            'target_date', 'status', 'summary', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'summary', 'created_at', 'updated_at']

    def get_summary(self, obj):
        from .srs import memorization_summary

        return memorization_summary(obj)


class MemorizationPlanCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=160)
    surah_number = serializers.IntegerField(min_value=1, max_value=114)
    verse_start = serializers.IntegerField(min_value=1, default=1)
    verse_end = serializers.IntegerField(min_value=1)
    daily_target = serializers.IntegerField(min_value=1, max_value=50, default=3)
    target_date = serializers.DateField(required=False, allow_null=True)

    def validate(self, attrs):
        if attrs['verse_end'] < attrs['verse_start']:
            raise serializers.ValidationError({'verse_end': 'verse_end must be at least verse_start.'})
        if attrs['verse_end'] - attrs['verse_start'] + 1 > 100:
            raise serializers.ValidationError({'verse_end': 'A plan can cover at most 100 verses.'})
        return attrs


class MemorizationReviewSerializer(serializers.Serializer):
    verse_number = serializers.IntegerField(min_value=1, max_value=286)
    result = serializers.ChoiceField(['again', 'good', 'easy'])


class VerseProgressSerializer(serializers.ModelSerializer):
    text_uthmani = serializers.SerializerMethodField()

    class Meta:
        model = MemorizationProgress
        fields = [
            'verse_number', 'status', 'review_count', 'lapses', 'due_at',
            'last_reviewed_at', 'text_uthmani',
        ]
        read_only_fields = fields

    def get_text_uthmani(self, obj):
        texts = self.context.get('verse_texts') or {}
        return texts.get(obj.verse_number)


class LessonSerializer(serializers.ModelSerializer):
    completed = serializers.SerializerMethodField()

    class Meta:
        model = Lesson
        fields = ['id', 'order', 'title', 'content_md', 'references', 'estimated_minutes', 'completed']
        read_only_fields = fields

    def get_completed(self, obj):
        completed = self.context.get('completed_lesson_ids') or set()
        return obj.pk in completed


class PathSerializer(serializers.ModelSerializer):
    lessons_count = serializers.SerializerMethodField()
    completed_lessons = serializers.SerializerMethodField()
    percent = serializers.SerializerMethodField()

    class Meta:
        model = LearningPath
        fields = [
            'slug', 'title', 'description', 'level', 'category', 'order', 'source_note',
            'lessons_count', 'completed_lessons', 'percent',
        ]
        read_only_fields = fields

    def get_lessons_count(self, obj):
        return obj.lessons.count()

    def get_completed_lessons(self, obj):
        completed = self.context.get('completed_lesson_ids') or set()
        return sum(1 for lesson in obj.lessons.all() if lesson.pk in completed)

    def get_percent(self, obj):
        total = obj.lessons.count()
        if not total:
            return 0
        completed = self.get_completed_lessons(obj)
        return round(completed * 100 / total, 2)


class QuizSummarySerializer(serializers.ModelSerializer):
    question_count = serializers.SerializerMethodField()

    class Meta:
        model = Quiz
        fields = ['slug', 'title', 'description', 'passing_score', 'question_count', 'path']
        read_only_fields = fields

    def get_question_count(self, obj):
        return obj.questions.filter(review_status=QuizQuestion.ReviewStatus.REVIEWED).count()


class QuizQuestionPublicSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuizQuestion
        fields = ['id', 'order', 'prompt', 'choices']
        read_only_fields = fields


class QuizSubmitSerializer(serializers.Serializer):
    answers = serializers.DictField(child=serializers.IntegerField(min_value=0, max_value=20),
                                    allow_empty=False)


class AttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuizAttempt
        fields = ['id', 'quiz', 'score', 'passed', 'created_at']
        read_only_fields = fields