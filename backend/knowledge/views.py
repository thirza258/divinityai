from django.shortcuts import get_object_or_404
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import DatasetVersion
from .serializers import DatasetVersionDetailSerializer, DatasetVersionSerializer


class StaffAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAdminUser]


class DatasetListView(StaffAPIView):
    def get(self, request):
        return Response(DatasetVersionSerializer(DatasetVersion.objects.all(), many=True).data)


class DatasetDetailView(StaffAPIView):
    def get(self, request, pk):
        return Response(DatasetVersionDetailSerializer(get_object_or_404(DatasetVersion, pk=pk)).data)
