from django.urls import path

from .views import UsageListView, UsageSummaryView

urlpatterns = [
    path('usage/', UsageSummaryView.as_view(), name='analytics-usage'),
    path('usage/calls/', UsageListView.as_view(), name='analytics-usage-calls'),
]