from datetime import timedelta

from django.db.models import Avg, Count, Sum
from django.utils import timezone
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import IsStaff

from .models import LLMUsage
from .serializers import LLMUsageSerializer


class UsageSummaryView(APIView):
    """GET /api/v1/analytics/usage/ — staff-only model usage summary."""

    permission_classes = [IsStaff]

    def get(self, request):
        days = min(max(int(request.query_params.get('days', 7)), 1), 90)
        since = timezone.now() - timedelta(days=days)
        rows = LLMUsage.objects.filter(created_at__gte=since)
        totals = rows.aggregate(
            calls=Count('id'), tokens=Sum('total_tokens'), cost=Sum('estimated_cost_usd'),
            avg_latency=Avg('latency_ms'),
        )
        by_model = list(
            rows.values('provider', 'model', 'status')
            .annotate(calls=Count('id'), tokens=Sum('total_tokens'), cost=Sum('estimated_cost_usd'),
                      avg_latency=Avg('latency_ms'))
            .order_by('-calls')[:50]
        )
        return Response({'days': days, 'totals': totals, 'by_model': by_model})


class UsageListView(ListAPIView):
    """GET /api/v1/analytics/usage/calls/ — staff-only recent model calls."""

    permission_classes = [IsStaff]
    serializer_class = LLMUsageSerializer
    queryset = LLMUsage.objects.all()[:500]