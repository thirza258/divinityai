from django.urls import path

from .views import DatasetDetailView, DatasetListView

urlpatterns = [
    path('datasets/', DatasetListView.as_view()),
    path('datasets/<int:pk>/', DatasetDetailView.as_view()),
]
