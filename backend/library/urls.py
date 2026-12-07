from django.urls import path, re_path

from .views import (
    BookmarkDetailView, BookmarkExportView, BookmarkListView, CollectionDetailView, CollectionListView,
    ProgressDetailView, ProgressListView,
)

urlpatterns = [
    path('collections/', CollectionListView.as_view()),
    path('collections/<int:pk>/', CollectionDetailView.as_view()),
    path('bookmarks/', BookmarkListView.as_view()),
    path('bookmarks/export/', BookmarkExportView.as_view()),
    path('bookmarks/<int:pk>/', BookmarkDetailView.as_view()),
    path('progress/', ProgressListView.as_view()),
    re_path(r'^progress/(?P<kind>quran|hadith)/$', ProgressDetailView.as_view()),
]
