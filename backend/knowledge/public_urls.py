from django.urls import path

from .public_views import (
    CrossReferenceView, HadithBookListView, HadithChapterListView, HadithCollectionListView, HadithDetailView,
    HadithListView, JuzListView, JuzVersesView, QuranSearchView, ReciterListView, SurahAudioView, SurahListView,
    SurahVersesView, TafsirEntryListView, TafsirWorkListView, TopicListView, TranslationListView, VerseDetailView,
)

urlpatterns = [
    path('quran/surahs/', SurahListView.as_view()),
    path('quran/surahs/<int:number>/verses/', SurahVersesView.as_view()),
    path('quran/surahs/<int:number>/audio/', SurahAudioView.as_view()),
    path('quran/juz/', JuzListView.as_view()),
    path('quran/juz/<int:number>/verses/', JuzVersesView.as_view()),
    path('quran/translations/', TranslationListView.as_view()),
    path('quran/verses/<int:surah>/<int:verse>/', VerseDetailView.as_view()),
    path('quran/search/', QuranSearchView.as_view()),
    path('quran/reciters/', ReciterListView.as_view()),
    path('tafsir/works/', TafsirWorkListView.as_view()),
    path('tafsir/entries/', TafsirEntryListView.as_view()),
    path('hadith/', HadithListView.as_view()),
    # Collection routes come before hadith/<slug>/<number>/.
    path('hadith/collections/', HadithCollectionListView.as_view()),
    path('hadith/collections/<slug:slug>/books/', HadithBookListView.as_view()),
    path('hadith/collections/<slug:slug>/books/<str:book>/chapters/', HadithChapterListView.as_view()),
    path('hadith/<slug:slug>/<str:number>/', HadithDetailView.as_view()),
    path('topics/', TopicListView.as_view()),
    path('xref/', CrossReferenceView.as_view()),
]
