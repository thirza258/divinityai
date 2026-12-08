from django.urls import path

from .views import (
    CalculationDetailView, CalculationListView, ConfigView, HijriConvertView,
    HijriMonthView, HijriTodayView, InheritanceCalculateView, PreferenceView,
    PrayerMonthView, PrayerTimesView, QiblaView, ZakatCalculateView,
)

urlpatterns = [
    path('config', ConfigView.as_view()),
    path('preferences', PreferenceView.as_view()),
    path('prayer-times', PrayerTimesView.as_view()),
    path('prayer-times/month', PrayerMonthView.as_view()),
    path('qibla', QiblaView.as_view()),
    path('hijri', HijriTodayView.as_view()),
    path('hijri/convert', HijriConvertView.as_view()),
    path('hijri/month', HijriMonthView.as_view()),
    path('zakat/calculate', ZakatCalculateView.as_view()),
    path('inheritance/calculate', InheritanceCalculateView.as_view()),
    path('calculations', CalculationListView.as_view()),
    path('calculations/<uuid:pk>', CalculationDetailView.as_view()),
]
