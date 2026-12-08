from django.urls import path

from .views import LivenessView, ReadinessView, VersionView

urlpatterns = [
    path('health/', LivenessView.as_view(), name='core-health'),
    path('ready/', ReadinessView.as_view(), name='core-ready'),
    path('version/', VersionView.as_view(), name='core-version'),
]