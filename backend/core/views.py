"""Platform health, readiness and version endpoints."""

import os
import time

from django.conf import settings
from django.db import connection
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from .responses import envelope

VERSION = os.getenv('APP_VERSION', '2.0.0')


class LivenessView(APIView):
    """GET /api/v1/health/ — the process is up. No dependency checks."""

    permission_classes = [AllowAny]

    def get(self, request):
        return envelope({'status': 'ok', 'version': VERSION}, request=request)


class ReadinessView(APIView):
    """GET /api/v1/ready/ — dependencies needed for normal operation.

    Vector/embedding connectivity is reported by the detailed health view;
    readiness here covers the relational database, which every request needs.
    """

    permission_classes = [AllowAny]

    def get(self, request):
        started = time.monotonic()
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1')
                cursor.fetchone()
            db_status = 'ok'
        except Exception:
            db_status = 'error'
        checks = {'database': db_status}
        ready = all(status == 'ok' for status in checks.values())
        return envelope(
            {'status': 'ready' if ready else 'not_ready', 'checks': checks, 'version': VERSION},
            status=200 if ready else 503,
            meta={'duration_ms': round((time.monotonic() - started) * 1000, 2)},
            request=request,
        )


class VersionView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return envelope(
            {
                'version': VERSION,
                'api': 'v1',
                'debug': settings.DEBUG,
                'phase': getattr(settings, 'RAG_PHASE', None),
            },
            request=request,
        )