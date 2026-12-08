"""Arabic learning, vocabulary, memorization and reviewed quizzes."""

import uuid

from django.conf import settings
from django.db import models


class VocabularyDeck(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE,
        related_name='vocabulary_decks',
    )
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    language = models.CharField(max_length=8, default='ar-en',
                                choices=[('ar-en', 'Arabic → English'), ('ar-id', 'Arabic → Indonesian')])
    is_starter = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-is_starter', 'name', 'id']
        constraints = [
            models.UniqueConstraint(fields=['user', 'name'], name='learning_deck_user_name',
                                    condition=models.Q(user__isnull=False)),
        ]

    def __str__(self):
        return self.name


class VocabularyItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    deck = models.ForeignKey(VocabularyDeck, on_delete=models.CASCADE, related_name='items')
    arabic = models.CharField(max_length=100)
    transliteration = models.CharField(max_length=120, blank=True)
    translation_en = models.CharField(max_length=300, blank=True)
    translation_id = models.CharField(max_length=300, blank=True)
    root = models.CharField(max_length=16, blank=True)
    example_ar = models.TextField(blank=True)
    example_translation = models.TextField(blank=True)
    attribution = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']
        constraints = [
            models.UniqueConstraint(fields=['deck', 'arabic'], name='learning_item_deck_arabic'),
        ]

    def __str__(self):
        return self.arabic


class VocabularyReview(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='vocabulary_reviews')
    item = models.ForeignKey(VocabularyItem, on_delete=models.CASCADE, related_name='reviews')
    ease = models.DecimalField(max_digits=4, decimal_places=2, default='2.50')
    interval_days = models.PositiveIntegerField(default=0)
    repetitions = models.PositiveIntegerField(default=0)
    lapses = models.PositiveIntegerField(default=0)
    last_quality = models.PositiveSmallIntegerField(null=True, blank=True)
    due_at = models.DateTimeField()
    last_reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'item'], name='learning_review_user_item'),
        ]
        indexes = [models.Index(fields=['user', 'due_at'])]


class MemorizationPlan(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active'
        PAUSED = 'paused'
        COMPLETED = 'completed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name='memorization_plans')
    title = models.CharField(max_length=160)
    surah_number = models.PositiveSmallIntegerField()
    verse_start = models.PositiveSmallIntegerField(default=1)
    verse_end = models.PositiveSmallIntegerField()
    daily_target = models.PositiveSmallIntegerField(default=3)
    target_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.CheckConstraint(condition=models.Q(verse_start__gte=1), name='learning_plan_start'),
            models.CheckConstraint(condition=models.Q(verse_end__gte=models.F('verse_start')),
                                   name='learning_plan_range'),
            models.CheckConstraint(condition=models.Q(surah_number__gte=1, surah_number__lte=114),
                                   name='learning_plan_surah'),
        ]


class MemorizationProgress(models.Model):
    class Status(models.TextChoices):
        NEW = 'new'
        LEARNING = 'learning'
        REVIEW = 'review'
        MASTERED = 'mastered'

    plan = models.ForeignKey(MemorizationPlan, on_delete=models.CASCADE, related_name='verses')
    verse_number = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW)
    review_count = models.PositiveIntegerField(default=0)
    lapses = models.PositiveIntegerField(default=0)
    due_at = models.DateTimeField(null=True, blank=True)
    last_reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['verse_number']
        constraints = [
            models.UniqueConstraint(fields=['plan', 'verse_number'], name='learning_plan_verse'),
        ]


class LearningPath(models.Model):
    slug = models.SlugField(max_length=100, unique=True)
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    level = models.CharField(max_length=12, default='beginner',
                             choices=[('beginner', 'Beginner'), ('intermediate', 'Intermediate'),
                                      ('advanced', 'Advanced')])
    category = models.CharField(max_length=40, default='arabic')
    order = models.PositiveSmallIntegerField(default=0)
    published = models.BooleanField(default=False)
    source_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'title']
        verbose_name_plural = 'learning paths'

    def __str__(self):
        return self.title


class Lesson(models.Model):
    path = models.ForeignKey(LearningPath, on_delete=models.CASCADE, related_name='lessons')
    order = models.PositiveSmallIntegerField(default=0)
    title = models.CharField(max_length=200)
    content_md = models.TextField()
    references = models.JSONField(default=list, blank=True)
    estimated_minutes = models.PositiveSmallIntegerField(default=10)

    class Meta:
        ordering = ['order', 'id']
        constraints = [
            models.UniqueConstraint(fields=['path', 'order'], name='learning_lesson_order'),
        ]

    def __str__(self):
        return f'{self.path.title}: {self.title}'


class LearningProgress(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = 'in_progress'
        COMPLETED = 'completed'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name='learning_progress')
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name='progress')
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.IN_PROGRESS)
    completed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'lesson'], name='learning_progress_user_lesson'),
        ]


class Quiz(models.Model):
    slug = models.SlugField(max_length=100, unique=True)
    path = models.ForeignKey(LearningPath, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name='quizzes')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    passing_score = models.PositiveSmallIntegerField(default=70,
                                                     help_text='Percentage needed to pass.')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['title']
        verbose_name_plural = 'quizzes'

    def __str__(self):
        return self.title


class QuizQuestion(models.Model):
    class ReviewStatus(models.TextChoices):
        REVIEWED = 'reviewed'
        DRAFT = 'draft'

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='questions')
    order = models.PositiveSmallIntegerField(default=0)
    prompt = models.TextField()
    choices = models.JSONField(default=list)
    correct_index = models.PositiveSmallIntegerField()
    explanation = models.TextField(blank=True)
    references = models.JSONField(default=list, blank=True)
    review_status = models.CharField(max_length=10, choices=ReviewStatus.choices, default=ReviewStatus.DRAFT)

    class Meta:
        ordering = ['order', 'id']
        constraints = [
            models.UniqueConstraint(fields=['quiz', 'order'], name='learning_question_order'),
        ]

    def __str__(self):
        return self.prompt[:80]


class QuizAttempt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='quiz_attempts')
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='attempts')
    answers = models.JSONField(default=dict)
    score = models.PositiveSmallIntegerField(default=0)
    passed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['user', 'quiz', '-created_at'])]