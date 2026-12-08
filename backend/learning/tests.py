"""Arabic analysis, SRS, learning paths and quiz tests."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from . import arabic
from .models import (
    LearningPath, LearningProgress, Lesson, MemorizationPlan, Quiz, QuizQuestion,
    VocabularyDeck, VocabularyItem, VocabularyReview,
)
from .srs import (
    due_vocabulary, memorization_summary, review_memorization, review_vocabulary,
    vocabulary_summary,
)


def make_user(email='learner@example.com'):
    return get_user_model().objects.create_user(username=email, email=email, password='pass-12345')


class ArabicAnalysisTests(TestCase):
    def test_analyze_reports_multiple_candidates_and_preserves_input(self):
        result = arabic.analyze('يكتبون')
        self.assertEqual(result['word'], 'يكتبون')
        self.assertEqual(result['script'], 'arabic')
        self.assertTrue(result['candidates'])
        roots = [candidate['root'] for candidate in result['candidates']]
        self.assertIn('كتب', roots)
        self.assertIn('disclaimer', result)
        self.assertTrue(result['part_of_speech_hints'])

    def test_analyze_definite_noun_finds_root(self):
        result = arabic.analyze('الكتاب')
        roots = [candidate['root'] for candidate in result['candidates']]
        self.assertIn('كتب', roots)

    def test_latin_input_is_explained_not_guessed(self):
        result = arabic.analyze('kitab')
        self.assertEqual(result['script'], 'latin')
        self.assertEqual(result['candidates'], [])
        self.assertTrue(result['notes'])

    def test_root_explorer_without_corpus_does_not_invent_occurrences(self):
        result = arabic.root_explorer('كتب')
        self.assertTrue(result['valid'])
        self.assertEqual(result['quran_occurrences'], [])
        self.assertTrue(result['occurrence_note'])
        self.assertIn('disclaimer', result)

    def test_arabic_endpoints_are_public(self):
        response = self.client.get('/api/v1/learning/arabic/analyze', {'word': 'كتاب'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('candidates', response.json())
        response = self.client.get('/api/v1/learning/arabic/roots', {'root': 'كتب'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['valid'])


class SRSTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.deck = VocabularyDeck.objects.create(user=self.user, name='Mine')
        self.item = VocabularyItem.objects.create(
            deck=self.deck, arabic='صبر', translation_en='patience', root='صبر',
        )

    def test_successful_reviews_schedule_further_out(self):
        first = review_vocabulary(self.user, self.item, 5)
        self.assertEqual(first.repetitions, 1)
        self.assertEqual(first.interval_days, 1)
        self.assertGreater(first.due_at, timezone.now())
        second = review_vocabulary(self.user, self.item, 5)
        self.assertEqual(second.repetitions, 2)
        self.assertEqual(second.interval_days, 6)

    def test_failed_review_counts_lapse_and_returns_soon(self):
        review_vocabulary(self.user, self.item, 5)
        failed = review_vocabulary(self.user, self.item, 1)
        self.assertEqual(failed.lapses, 1)
        self.assertEqual(failed.repetitions, 0)
        self.assertLess(failed.due_at, timezone.now() + timedelta(hours=5))

    def test_daily_queue_includes_new_and_reviewed_items(self):
        entries = due_vocabulary(self.user, 'ar-en', 50)
        self.assertTrue(any(entry['item'].pk == self.item.pk for entry in entries))
        review_vocabulary(self.user, self.item, 5)
        summary = vocabulary_summary(self.user)
        self.assertGreaterEqual(summary['reviewed_items'], 1)
        self.assertGreaterEqual(summary['visible_items'], 1)

    def test_memorization_scheduling_tracks_weak_verses(self):
        plan = MemorizationPlan.objects.create(
            user=self.user, title='Al-Ikhlas', surah_number=112, verse_start=1, verse_end=4,
        )
        from .models import MemorizationProgress

        MemorizationProgress.objects.bulk_create([
            MemorizationProgress(plan=plan, verse_number=number) for number in range(1, 5)
        ])
        progress = review_memorization(plan, 1, 'again')
        self.assertEqual(progress.lapses, 1)
        self.assertEqual(progress.status, 'learning')
        review_memorization(plan, 1, 'easy')
        summary = memorization_summary(plan)
        self.assertEqual(summary['total'], 4)
        self.assertEqual(summary['mastered'], 1)
        self.assertGreaterEqual(summary['weak'], 0)


class LearningAPITests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_seeded_paths_are_public_and_completable(self):
        response = self.client.get('/api/v1/learning/paths?page_size=100')
        self.assertEqual(response.status_code, 200)
        results = response.json()['results']
        self.assertGreaterEqual(len(results), 7)
        slug = results[0]['slug']
        detail = self.client.get(f'/api/v1/learning/paths/{slug}')
        self.assertEqual(detail.status_code, 200)
        lesson = detail.json()['lessons'][0]
        self.assertIn('content_md', lesson)
        complete = self.client.post(f'/api/v1/learning/lessons/{lesson["id"]}/complete')
        self.assertEqual(complete.status_code, 200)
        self.assertTrue(complete.json()['lesson']['completed'])
        self.assertTrue(LearningProgress.objects.filter(user=self.user, lesson_id=lesson['id']).exists())

    def test_quiz_detail_hides_answers_and_submission_scores(self):
        quiz = Quiz.objects.get(slug='quran-vocabulary-check')
        detail = self.client.get('/api/v1/learning/quizzes/quran-vocabulary-check')
        self.assertEqual(detail.status_code, 200)
        questions = detail.json()['questions']
        self.assertTrue(questions)
        self.assertNotIn('correct_index', questions[0])
        answers = {
            str(question.pk): question.correct_index
            for question in QuizQuestion.objects.filter(quiz=quiz)
        }
        response = self.client.post(
            '/api/v1/learning/quizzes/quran-vocabulary-check/submit',
            {'answers': answers}, format='json',
        )
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body['score'], 100)
        self.assertTrue(body['passed'])
        self.assertTrue(all(item['correct'] for item in body['results']))
        self.assertIn('references', body['results'][0])
        self.assertEqual(quiz.attempts.filter(user=self.user).count(), 1)

    def test_unreviewed_quiz_cannot_be_taken(self):
        quiz = Quiz.objects.create(slug='draft-quiz', title='Draft')
        QuizQuestion.objects.create(
            quiz=quiz, prompt='Draft?', choices=['A', 'B'], correct_index=0, review_status='draft',
        )
        detail = self.client.get('/api/v1/learning/quizzes/draft-quiz')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()['questions'], [])
        response = self.client.post('/api/v1/learning/quizzes/draft-quiz/submit',
                                    {'answers': {'1': 0}}, format='json')
        self.assertEqual(response.status_code, 409)

    def test_vocabulary_deck_item_and_review_flow(self):
        deck = self.client.post('/api/v1/learning/vocabulary/decks', {
            'name': 'My words', 'language': 'ar-en',
        }, format='json')
        self.assertEqual(deck.status_code, 201)
        deck_id = deck.json()['id']
        item = self.client.post(f'/api/v1/learning/vocabulary/decks/{deck_id}/items', {
            'arabic': 'صبر', 'translation_en': 'patience', 'root': 'صبر',
        }, format='json')
        self.assertEqual(item.status_code, 201)
        item_id = item.json()['id']
        daily = self.client.get('/api/v1/learning/vocabulary/daily?language=ar-en&limit=20')
        self.assertEqual(daily.status_code, 200)
        self.assertTrue(any(entry['id'] == item_id for entry in daily.json()['items']))
        review = self.client.post('/api/v1/learning/vocabulary/review', {
            'item': item_id, 'quality': 5,
        }, format='json')
        self.assertEqual(review.status_code, 200)
        self.assertEqual(review.json()['review']['repetitions'], 1)
        self.assertTrue(VocabularyReview.objects.filter(user=self.user, item_id=item_id).exists())

    def test_memorization_plan_validates_surah_bounds_and_tracks_review(self):
        response = self.client.post('/api/v1/learning/memorization/plans', {
            'title': 'Al-Ikhlas', 'surah_number': 112, 'verse_start': 1, 'verse_end': 5,
        }, format='json')
        self.assertEqual(response.status_code, 400)
        response = self.client.post('/api/v1/learning/memorization/plans', {
            'title': 'Al-Ikhlas', 'surah_number': 112, 'verse_start': 1, 'verse_end': 4,
        }, format='json')
        self.assertEqual(response.status_code, 201)
        plan_id = response.json()['id']
        review = self.client.post(f'/api/v1/learning/memorization/plans/{plan_id}/review', {
            'verse_number': 1, 'result': 'good',
        }, format='json')
        self.assertEqual(review.status_code, 200)
        self.assertEqual(review.json()['verse']['status'], 'review')
        self.assertEqual(review.json()['summary']['total'], 4)

    def test_personal_endpoints_require_authentication(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.get('/api/v1/learning/vocabulary/daily').status_code, 403)
        self.assertEqual(anonymous.get('/api/v1/learning/vocabulary/summary').status_code, 403)


class SeedContentTests(TestCase):
    def test_every_reviewed_quiz_question_has_an_explanation_and_reference(self):
        questions = QuizQuestion.objects.filter(review_status='reviewed')
        self.assertGreater(questions.count(), 0)
        for question in questions:
            self.assertTrue(question.explanation)
            self.assertTrue(question.references)

    def test_all_paths_have_lessons_and_quizzes(self):
        for path in LearningPath.objects.filter(published=True):
            self.assertGreater(path.lessons.count(), 0)
            self.assertTrue(path.quizzes.exists())