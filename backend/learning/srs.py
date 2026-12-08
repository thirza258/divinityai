"""Spaced-repetition helpers (SM-2 style) for vocabulary and memorisation."""

from datetime import timedelta
from decimal import Decimal

from django.db.models import Q, Sum
from django.utils import timezone

from .models import MemorizationProgress, VocabularyItem, VocabularyReview

MIN_EASE = Decimal('1.30')
MAX_EASE = Decimal('3.00')


def _clamp_ease(value: Decimal) -> Decimal:
    return max(MIN_EASE, min(MAX_EASE, value))


def review_vocabulary(user, item, quality):
    """Apply an SM-2-style review. ``quality`` is 0–5."""
    quality = int(quality)
    if not 0 <= quality <= 5:
        raise ValueError('quality must be between 0 and 5.')
    now = timezone.now()
    review, _created = VocabularyReview.objects.get_or_create(
        user=user, item=item, defaults={'due_at': now},
    )
    ease = Decimal(review.ease)
    if quality < 3:
        review.repetitions = 0
        review.interval_days = 1
        review.lapses += 1
        review.due_at = now + timedelta(hours=4)
        ease = _clamp_ease(ease - Decimal('0.20'))
    else:
        if review.repetitions == 0:
            interval = 1
        elif review.repetitions == 1:
            interval = 6
        else:
            interval = max(1, int(round(review.interval_days * float(ease))))
        review.repetitions += 1
        review.interval_days = interval
        review.due_at = now + timedelta(days=interval)
        ease = _clamp_ease(ease + Decimal('0.10') - Decimal(5 - quality) * Decimal('0.08'))
    review.ease = ease.quantize(Decimal('0.01'))
    review.last_quality = quality
    review.last_reviewed_at = now
    review.save()
    return review


def due_vocabulary(user, language='ar-en', limit=10):
    """Due reviews first, then unseen items from the user's and starter decks."""
    now = timezone.now()
    visible = VocabularyItem.objects.filter(
        Q(deck__user=user) | Q(deck__is_starter=True), deck__language=language,
    ).select_related('deck')
    reviewed_ids = VocabularyReview.objects.filter(user=user).values_list('item_id', flat=True)
    due = (
        visible.filter(reviews__user=user, reviews__due_at__lte=now)
        .select_related('deck').order_by('reviews__due_at')[:limit]
    )
    remaining = max(0, limit - len(due))
    unseen = visible.exclude(pk__in=reviewed_ids).order_by('?')[:remaining] if remaining else []
    items = list(due) + list(unseen)
    review_map = {
        review.item_id: review
        for review in VocabularyReview.objects.filter(user=user, item__in=items)
    }
    return [
        {
            'item': item,
            'review': review_map.get(item.pk),
            'state': 'due' if item.pk in review_map else 'new',
        }
        for item in items
    ]


def vocabulary_summary(user):
    now = timezone.now()
    visible = VocabularyItem.objects.filter(Q(deck__user=user) | Q(deck__is_starter=True))
    reviews = VocabularyReview.objects.filter(user=user)
    return {
        'visible_items': visible.count(),
        'reviewed_items': reviews.count(),
        'due_now': reviews.filter(due_at__lte=now).count(),
        'new_items': visible.exclude(pk__in=reviews.values_list('item_id', flat=True)).count(),
        'lapses': reviews.aggregate(total=Sum('lapses'))['total'] or 0,
    }


def review_memorization(plan, verse_number, result):
    """Schedule one memorisation verse.

    ``result`` is ``again``, ``good`` or ``easy``. This is an assistive
    practice tracker, not a recitation certification.
    """
    progress = MemorizationProgress.objects.filter(plan=plan, verse_number=verse_number).first()
    if progress is None:
        raise ValueError('That verse is not part of this plan.')
    now = timezone.now()
    if result == 'again':
        progress.lapses += 1
        progress.status = MemorizationProgress.Status.LEARNING
        progress.due_at = now + timedelta(hours=4)
    elif result == 'good':
        progress.review_count += 1
        progress.status = (MemorizationProgress.Status.MASTERED if progress.review_count >= 3
                           else MemorizationProgress.Status.REVIEW)
        progress.due_at = now + timedelta(days=min(progress.review_count + 1, 7))
    elif result == 'easy':
        progress.review_count += 1
        progress.status = MemorizationProgress.Status.MASTERED
        progress.due_at = now + timedelta(days=14)
    else:
        raise ValueError('result must be again, good or easy.')
    progress.last_reviewed_at = now
    progress.save()
    return progress


def memorization_summary(plan):
    verses = plan.verses.all()
    total = verses.count()
    mastered = verses.filter(status=MemorizationProgress.Status.MASTERED).count()
    weak = verses.filter(Q(lapses__gte=2) | Q(status=MemorizationProgress.Status.LEARNING)).count()
    due = verses.filter(due_at__isnull=False, due_at__lte=timezone.now()).count()
    return {
        'total': total,
        'mastered': mastered,
        'weak': weak,
        'due_now': due,
        'percent': round(mastered * 100 / total, 2) if total else 0,
    }