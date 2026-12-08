import logging

from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from core.pagination import StandardPagination

from . import arabic
from .models import (
    LearningPath, LearningProgress, Lesson, MemorizationPlan, MemorizationProgress,
    Quiz, QuizAttempt, QuizQuestion, VocabularyDeck, VocabularyItem,
)
from .serializers import (
    AttemptSerializer, DailyQuerySerializer, DeckCreateSerializer, DeckSerializer,
    LessonSerializer, MemorizationPlanCreateSerializer, MemorizationPlanSerializer,
    MemorizationReviewSerializer, PathSerializer, QuizQuestionPublicSerializer,
    QuizSubmitSerializer, QuizSummarySerializer, ReviewSubmitSerializer,
    VerseProgressSerializer, VocabularyItemSerializer,
)
from .srs import (
    due_vocabulary, memorization_summary, review_memorization, review_vocabulary,
    vocabulary_summary,
)

logger = logging.getLogger(__name__)

SURAH_VERSE_COUNTS = (
    7, 286, 200, 176, 120, 165, 206, 75, 129, 109, 123, 111, 43, 52, 99, 128, 111, 110, 98, 135,
    112, 78, 118, 64, 77, 227, 93, 88, 69, 60, 34, 30, 73, 54, 45, 83, 182, 88, 75, 85,
    54, 53, 89, 59, 37, 35, 38, 29, 18, 45, 60, 49, 62, 55, 78, 96, 29, 22, 24, 13,
    14, 11, 11, 18, 12, 12, 30, 52, 52, 44, 28, 28, 20, 56, 40, 31, 50, 40, 46, 42,
    29, 19, 36, 25, 22, 17, 19, 26, 30, 20, 15, 21, 11, 8, 8, 19, 5, 8, 8, 11,
    11, 8, 3, 9, 5, 4, 7, 3, 6, 3, 5, 4, 5, 6,
)


@method_decorator(never_cache, name='dispatch')
class LearningBaseView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]


@method_decorator(never_cache, name='dispatch')
class PublicLearningView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [AllowAny]


def _completed_lesson_ids(user):
    if not getattr(user, 'is_authenticated', False):
        return set()
    return set(
        LearningProgress.objects.filter(user=user, status=LearningProgress.Status.COMPLETED)
        .values_list('lesson_id', flat=True)
    )


def _visible_deck(request, deck_id):
    deck = get_object_or_404(VocabularyDeck, pk=deck_id)
    if deck.is_starter or deck.user_id == request.user.pk:
        return deck
    raise Http404


def _owned_deck(request, deck_id):
    deck = get_object_or_404(VocabularyDeck, pk=deck_id)
    if deck.user_id != request.user.pk:
        raise Http404
    return deck


def _verse_texts(surah, start, end):
    try:
        from knowledge.models import QuranVerse

        return {
            verse.number: verse.text_uthmani
            for verse in QuranVerse.objects.published().filter(
                surah__number=surah, number__gte=start, number__lte=end,
            )
        }
    except Exception:
        return {}


def _paginate(request, view, queryset, serializer_class, **context):
    paginator = StandardPagination()
    page = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response(serializer_class(page, many=True, context=context).data)


# ---------------------------------------------------------------------------
# Arabic intelligence
# ---------------------------------------------------------------------------

class ArabicThrottle(ScopedRateThrottle):
    scope = 'learning_arabic'


class ArabicAnalyzeView(PublicLearningView):
    throttle_classes = [ArabicThrottle]

    def get(self, request):
        word = (request.query_params.get('word') or '').strip()
        if not word:
            raise ValidationError({'word': 'Provide an Arabic word to analyze.'})
        if len(word) > 100:
            raise ValidationError({'word': 'Keep the word under 100 characters.'})
        return Response(arabic.analyze(word))


class ArabicRootView(PublicLearningView):
    throttle_classes = [ArabicThrottle]

    def get(self, request):
        root = (request.query_params.get('root') or '').strip()
        if not root:
            try:
                from knowledge.models import ArabicRoot

                roots = list(
                    ArabicRoot.objects.published().order_by('root')
                    .values_list('root', flat=True)[:100]
                )
            except Exception:
                roots = []
            return Response({'roots': roots, 'count': len(roots),
                             'disclaimer': arabic.DISCLAIMER})
        return Response(arabic.root_explorer(root))


class ArabicWordView(PublicLearningView):
    throttle_classes = [ArabicThrottle]

    def get(self, request):
        word = (request.query_params.get('word') or '').strip()
        if not word:
            raise ValidationError({'word': 'Provide a word to search.'})
        occurrences, note = arabic.quran_word_occurrences(word[:100])
        return Response({'word': word, 'quran_occurrences': occurrences, 'note': note,
                         'disclaimer': arabic.DISCLAIMER})


# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------

class VocabularyDeckListView(LearningBaseView):
    def get(self, request):
        from django.db.models import Q

        decks = VocabularyDeck.objects.filter(Q(user=request.user) | Q(is_starter=True)).distinct()
        return _paginate(request, self, decks, DeckSerializer)

    def post(self, request):
        serializer = DeckCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if VocabularyDeck.objects.filter(user=request.user, name=serializer.validated_data['name']).exists():
            raise ValidationError({'name': 'You already have a deck with that name.'})
        deck = VocabularyDeck.objects.create(user=request.user, **serializer.validated_data)
        return Response(DeckSerializer(deck).data, status=status.HTTP_201_CREATED)


class VocabularyDeckDetailView(LearningBaseView):
    def get(self, request, deck_id):
        return Response(DeckSerializer(_visible_deck(request, deck_id)).data)

    def patch(self, request, deck_id):
        deck = _owned_deck(request, deck_id)
        serializer = DeckCreateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for key, value in serializer.validated_data.items():
            setattr(deck, key, value)
        deck.save()
        return Response(DeckSerializer(deck).data)

    def delete(self, request, deck_id):
        _owned_deck(request, deck_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class VocabularyItemsView(LearningBaseView):
    def get(self, request, deck_id):
        deck = _visible_deck(request, deck_id)
        return _paginate(request, self, deck.items.all(), VocabularyItemSerializer,
                         request=request)

    def post(self, request, deck_id):
        deck = _owned_deck(request, deck_id)
        serializer = VocabularyItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if deck.items.filter(arabic=serializer.validated_data['arabic']).exists():
            raise ValidationError({'arabic': 'This word is already in the deck.'})
        item = serializer.save(deck=deck)
        return Response(VocabularyItemSerializer(item, context={'request': request}).data,
                        status=status.HTTP_201_CREATED)


class VocabularyItemDetailView(LearningBaseView):
    def delete(self, request, deck_id, item_id):
        deck = _owned_deck(request, deck_id)
        get_object_or_404(VocabularyItem, pk=item_id, deck=deck).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class VocabularyDailyView(LearningBaseView):
    def get(self, request):
        serializer = DailyQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        entries = due_vocabulary(
            request.user, serializer.validated_data['language'], serializer.validated_data['limit'],
        )
        return Response({
            'language': serializer.validated_data['language'],
            'items': [
                {
                    **VocabularyItemSerializer(entry['item'], context={'request': request}).data,
                    'queue_state': entry['state'],
                }
                for entry in entries
            ],
            'summary': vocabulary_summary(request.user),
        })


class VocabularyReviewView(LearningBaseView):
    def post(self, request):
        serializer = ReviewSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = get_object_or_404(VocabularyItem, pk=serializer.validated_data['item'])
        if not (item.deck.is_starter or item.deck.user_id == request.user.pk):
            raise Http404
        review = review_vocabulary(request.user, item, serializer.validated_data['quality'])
        return Response({
            'item': VocabularyItemSerializer(item, context={'request': request}).data,
            'review': {
                'due_at': review.due_at,
                'interval_days': review.interval_days,
                'repetitions': review.repetitions,
                'ease': str(review.ease),
            },
            'summary': vocabulary_summary(request.user),
        })


class VocabularySummaryView(LearningBaseView):
    def get(self, request):
        return Response(vocabulary_summary(request.user))


# ---------------------------------------------------------------------------
# Memorization
# ---------------------------------------------------------------------------

class MemorizationPlanListView(LearningBaseView):
    def get(self, request):
        return _paginate(request, self, request.user.memorization_plans.all(),
                         MemorizationPlanSerializer)

    def post(self, request):
        serializer = MemorizationPlanCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        count = SURAH_VERSE_COUNTS[data['surah_number'] - 1]
        if data['verse_end'] > count:
            raise ValidationError({
                'verse_end': f"Surah {data['surah_number']} has {count} verses.",
            })
        plan = MemorizationPlan.objects.create(user=request.user, **data)
        MemorizationProgress.objects.bulk_create([
            MemorizationProgress(plan=plan, verse_number=verse)
            for verse in range(data['verse_start'], data['verse_end'] + 1)
        ])
        return Response(MemorizationPlanSerializer(plan).data, status=status.HTTP_201_CREATED)


class MemorizationPlanDetailView(LearningBaseView):
    def _plan(self, request, plan_id):
        return get_object_or_404(MemorizationPlan, pk=plan_id, user=request.user)

    def get(self, request, plan_id):
        return Response(MemorizationPlanSerializer(self._plan(request, plan_id)).data)

    def patch(self, request, plan_id):
        plan = self._plan(request, plan_id)
        allowed = {key: request.data[key] for key in ('title', 'status', 'daily_target', 'target_date')
                   if key in request.data}
        if 'status' in allowed and allowed['status'] not in MemorizationPlan.Status.values:
            raise ValidationError({'status': 'Invalid status.'})
        if 'daily_target' in allowed:
            try:
                allowed['daily_target'] = max(1, min(50, int(allowed['daily_target'])))
            except (TypeError, ValueError):
                raise ValidationError({'daily_target': 'Must be an integer.'})
        for key, value in allowed.items():
            setattr(plan, key, value)
        plan.save()
        return Response(MemorizationPlanSerializer(plan).data)

    def delete(self, request, plan_id):
        self._plan(request, plan_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MemorizationVersesView(LearningBaseView):
    def get(self, request, plan_id):
        plan = get_object_or_404(MemorizationPlan, pk=plan_id, user=request.user)
        progress = plan.verses.all()
        if request.query_params.get('status'):
            progress = progress.filter(status=request.query_params['status'])
        texts = _verse_texts(plan.surah_number, plan.verse_start, plan.verse_end)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(progress, request, view=self)
        return paginator.get_paginated_response(
            VerseProgressSerializer(page, many=True, context={'verse_texts': texts}).data,
        )


class MemorizationReviewView(LearningBaseView):
    def post(self, request, plan_id):
        plan = get_object_or_404(MemorizationPlan, pk=plan_id, user=request.user)
        serializer = MemorizationReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            progress = review_memorization(
                plan, serializer.validated_data['verse_number'], serializer.validated_data['result'],
            )
        except ValueError as exc:
            raise ValidationError({'verse_number': str(exc)})
        texts = _verse_texts(plan.surah_number, progress.verse_number, progress.verse_number)
        return Response({
            'verse': VerseProgressSerializer(progress, context={'verse_texts': texts}).data,
            'summary': memorization_summary(plan),
            'note': ('Practice tracking is assistive. It does not certify recitation accuracy; '
                     'have your recitation reviewed by a qualified teacher.'),
        })


# ---------------------------------------------------------------------------
# Learning paths
# ---------------------------------------------------------------------------

class PathListView(PublicLearningView):
    def get(self, request):
        completed = _completed_lesson_ids(request.user)
        paths = LearningPath.objects.filter(published=True).prefetch_related('lessons')
        return _paginate(request, self, paths, PathSerializer, completed_lesson_ids=completed)


class PathDetailView(PublicLearningView):
    def get(self, request, slug):
        path = get_object_or_404(LearningPath, slug=slug, published=True)
        completed = _completed_lesson_ids(request.user)
        lessons = path.lessons.all()
        return Response({
            'path': PathSerializer(path, context={'completed_lesson_ids': completed}).data,
            'lessons': LessonSerializer(
                lessons, many=True, context={'completed_lesson_ids': completed},
            ).data,
        })


class LessonCompleteView(LearningBaseView):
    def post(self, request, lesson_id):
        lesson = get_object_or_404(Lesson, pk=lesson_id, path__published=True)
        progress, _created = LearningProgress.objects.update_or_create(
            user=request.user, lesson=lesson,
            defaults={'status': LearningProgress.Status.COMPLETED, 'completed_at': timezone.now()},
        )
        completed = _completed_lesson_ids(request.user)
        return Response({
            'lesson': LessonSerializer(lesson, context={'completed_lesson_ids': completed}).data,
            'path': PathSerializer(lesson.path, context={'completed_lesson_ids': completed}).data,
        })


class LearningProgressView(LearningBaseView):
    def get(self, request):
        completed = _completed_lesson_ids(request.user)
        result = []
        for path in LearningPath.objects.filter(published=True).prefetch_related('lessons'):
            lessons = list(path.lessons.all())
            done = [lesson for lesson in lessons if lesson.pk in completed]
            next_lesson = next((lesson for lesson in lessons if lesson.pk not in completed), None)
            result.append({
                'slug': path.slug,
                'title': path.title,
                'total_lessons': len(lessons),
                'completed_lessons': len(done),
                'percent': round(len(done) * 100 / len(lessons), 2) if lessons else 0,
                'next_lesson': (
                    {'id': next_lesson.pk, 'title': next_lesson.title} if next_lesson else None
                ),
            })
        return Response({'paths': result})


# ---------------------------------------------------------------------------
# Quizzes
# ---------------------------------------------------------------------------

def _reviewed_questions(quiz):
    return quiz.questions.filter(review_status=QuizQuestion.ReviewStatus.REVIEWED)


class QuizListView(PublicLearningView):
    def get(self, request):
        quizzes = Quiz.objects.all().prefetch_related('questions')
        data = []
        for quiz in quizzes:
            if _reviewed_questions(quiz).exists():
                data.append(QuizSummarySerializer(quiz).data)
        return Response({'results': data, 'count': len(data)})


class QuizDetailView(PublicLearningView):
    def get(self, request, slug):
        quiz = get_object_or_404(Quiz, slug=slug)
        questions = _reviewed_questions(quiz)
        if not questions.exists():
            return Response({
                'quiz': QuizSummarySerializer(quiz).data,
                'questions': [],
                'detail': 'This quiz has no reviewed questions yet and cannot be taken.',
            })
        return Response({
            'quiz': QuizSummarySerializer(quiz).data,
            'questions': QuizQuestionPublicSerializer(questions, many=True).data,
        })


class QuizSubmitView(LearningBaseView):
    def post(self, request, slug):
        quiz = get_object_or_404(Quiz, slug=slug)
        questions = list(_reviewed_questions(quiz))
        if not questions:
            return Response({'detail': 'This quiz has no reviewed questions yet.'},
                            status=status.HTTP_409_CONFLICT)
        serializer = QuizSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        answers = {str(key): value for key, value in serializer.validated_data['answers'].items()}
        results = []
        correct = 0
        for question in questions:
            raw = answers.get(str(question.pk))
            choice = raw if isinstance(raw, int) else None
            is_correct = choice is not None and 0 <= choice < len(question.choices) and choice == question.correct_index
            correct += int(is_correct)
            results.append({
                'question': question.pk,
                'prompt': question.prompt,
                'choices': question.choices,
                'selected_index': choice,
                'correct_index': question.correct_index,
                'correct': is_correct,
                'explanation': question.explanation,
                'references': question.references,
                'review_status': question.review_status,
            })
        score = round(correct * 100 / len(questions)) if questions else 0
        passed = score >= quiz.passing_score
        attempt = QuizAttempt.objects.create(
            user=request.user, quiz=quiz, answers=answers, score=score, passed=passed,
        )
        return Response({
            'attempt': AttemptSerializer(attempt).data,
            'score': score,
            'passed': passed,
            'passing_score': quiz.passing_score,
            'correct': correct,
            'total': len(questions),
            'results': results,
        }, status=status.HTTP_201_CREATED)


class QuizAttemptListView(LearningBaseView):
    def get(self, request, slug):
        quiz = get_object_or_404(Quiz, slug=slug)
        attempts = quiz.attempts.filter(user=request.user)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(attempts, request, view=self)
        return paginator.get_paginated_response(AttemptSerializer(page, many=True).data)