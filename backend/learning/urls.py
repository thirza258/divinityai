from django.urls import path

from .views import (
    ArabicAnalyzeView, ArabicRootView, ArabicWordView, LearningProgressView,
    LessonCompleteView, MemorizationPlanDetailView, MemorizationPlanListView,
    MemorizationReviewView, MemorizationVersesView, PathDetailView, PathListView,
    QuizAttemptListView, QuizDetailView, QuizListView, QuizSubmitView,
    VocabularyDailyView, VocabularyDeckDetailView, VocabularyDeckListView,
    VocabularyItemDetailView, VocabularyItemsView, VocabularyReviewView,
    VocabularySummaryView,
)

urlpatterns = [
    path('arabic/analyze', ArabicAnalyzeView.as_view()),
    path('arabic/roots', ArabicRootView.as_view()),
    path('arabic/word', ArabicWordView.as_view()),

    path('vocabulary/decks', VocabularyDeckListView.as_view()),
    path('vocabulary/decks/<uuid:deck_id>', VocabularyDeckDetailView.as_view()),
    path('vocabulary/decks/<uuid:deck_id>/items', VocabularyItemsView.as_view()),
    path('vocabulary/decks/<uuid:deck_id>/items/<uuid:item_id>', VocabularyItemDetailView.as_view()),
    path('vocabulary/daily', VocabularyDailyView.as_view()),
    path('vocabulary/review', VocabularyReviewView.as_view()),
    path('vocabulary/summary', VocabularySummaryView.as_view()),

    path('memorization/plans', MemorizationPlanListView.as_view()),
    path('memorization/plans/<uuid:plan_id>', MemorizationPlanDetailView.as_view()),
    path('memorization/plans/<uuid:plan_id>/verses', MemorizationVersesView.as_view()),
    path('memorization/plans/<uuid:plan_id>/review', MemorizationReviewView.as_view()),

    path('paths', PathListView.as_view()),
    path('paths/<slug:slug>', PathDetailView.as_view()),
    path('lessons/<int:lesson_id>/complete', LessonCompleteView.as_view()),
    path('progress', LearningProgressView.as_view()),

    path('quizzes', QuizListView.as_view()),
    path('quizzes/<slug:slug>', QuizDetailView.as_view()),
    path('quizzes/<slug:slug>/submit', QuizSubmitView.as_view()),
    path('quizzes/<slug:slug>/attempts', QuizAttemptListView.as_view()),
]