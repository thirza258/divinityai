from django.urls import path

from .views import (
    CalculationDetailView, CalculationListView, ConfigView, InheritanceCalculateView,
    PreferenceView, ZakatCalculateView,
)

urlpatterns = [
    path('config', ConfigView.as_view()),
    path('preferences', PreferenceView.as_view()),
    path('zakat/calculate', ZakatCalculateView.as_view()),
    path('inheritance/calculate', InheritanceCalculateView.as_view()),
    path('calculations', CalculationListView.as_view()),
    path('calculations/<uuid:pk>', CalculationDetailView.as_view()),
]
