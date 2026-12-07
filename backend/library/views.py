import csv
import json

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from knowledge.explorer import ExplorerPagination, describe_key, quran_percent

from .models import Bookmark, BookmarkCollection, ReadingProgress
from .serializers import BookmarkCreateSerializer, BookmarkSerializer, CollectionSerializer, ProgressSerializer

EXPORT_FIELDS = ['target_key', 'kind', 'label', 'note', 'collection', 'created_at', 'updated_at']
# Spreadsheet apps evaluate cells starting with these as formulas (CSV injection).
FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')
# Reading-progress kind -> bookmark kind its position key must resolve to.
PROGRESS_KEY_KINDS = {'quran': 'quran_verse', 'hadith': 'hadith'}


@method_decorator(never_cache, name='dispatch')
class LibraryAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]


class CollectionListView(LibraryAPIView):
    def get(self, request):
        collections = BookmarkCollection.objects.filter(user=request.user)
        return Response({'results': CollectionSerializer(collections, many=True).data})

    def post(self, request):
        serializer = CollectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(user=request.user)
        return Response(serializer.data, status=201)


class CollectionDetailView(LibraryAPIView):
    def patch(self, request, pk):
        collection = get_object_or_404(BookmarkCollection, pk=pk, user=request.user)
        serializer = CollectionSerializer(collection, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        get_object_or_404(BookmarkCollection, pk=pk, user=request.user).delete()
        return Response(status=204)


class BookmarkListView(LibraryAPIView):
    def get(self, request):
        bookmarks = Bookmark.objects.filter(user=request.user)
        params = request.query_params
        q = params.get('q', '').strip()[:200]
        if q:
            bookmarks = bookmarks.filter(Q(note__icontains=q) | Q(label__icontains=q))
        kind = params.get('kind', '').strip()
        if kind:
            bookmarks = bookmarks.filter(kind=kind)
        collection = params.get('collection', '').strip()
        if collection:
            if not collection.isdigit():
                raise ValidationError({'collection': 'Must be a collection id.'})
            # A pk lookup (unlike a foreign-key lookup) treats out-of-range ids as no match.
            bookmarks = bookmarks.filter(
                collection__in=BookmarkCollection.objects.filter(pk=int(collection), user=request.user),
            )
        paginator = ExplorerPagination()
        page = paginator.paginate_queryset(bookmarks, request, view=self)
        return paginator.get_paginated_response(BookmarkSerializer(page, many=True).data)

    def post(self, request):
        serializer = BookmarkCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        key = serializer.validated_data['target_key']
        existing = Bookmark.objects.filter(user=request.user, target_key=key).first()
        if existing is None:
            try:
                with transaction.atomic():
                    return Response(BookmarkSerializer(serializer.save(user=request.user)).data, status=201)
            except IntegrityError:  # created by a concurrent request
                existing = Bookmark.objects.get(user=request.user, target_key=key)
        return Response(BookmarkSerializer(existing).data)


class BookmarkDetailView(LibraryAPIView):
    def patch(self, request, pk):
        bookmark = get_object_or_404(Bookmark, pk=pk, user=request.user)
        serializer = BookmarkSerializer(bookmark, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        get_object_or_404(Bookmark, pk=pk, user=request.user).delete()
        return Response(status=204)


class FormatParamNegotiation(DefaultContentNegotiation):
    """Here ``?format=`` picks the export file type, not a DRF renderer; errors render as JSON."""

    def select_renderer(self, request, renderers, format_suffix=None):
        return renderers[0], renderers[0].media_type


def csv_cell(value) -> str:
    text = '' if value is None else str(value)
    return f"'{text}" if text.startswith(FORMULA_PREFIXES) else text


class BookmarkExportView(LibraryAPIView):
    content_negotiation_class = FormatParamNegotiation

    def get(self, request):
        export_format = request.query_params.get('format', 'json')
        if export_format not in ('json', 'csv'):
            raise ValidationError({'format': 'Use json or csv.'})
        rows = [
            {'target_key': b.target_key, 'kind': b.kind, 'label': b.label, 'note': b.note,
             'collection': b.collection.name if b.collection else None,
             'created_at': b.created_at.isoformat(), 'updated_at': b.updated_at.isoformat()}
            for b in Bookmark.objects.filter(user=request.user).select_related('collection').order_by('created_at', 'id')
        ]
        if export_format == 'json':
            response = HttpResponse(
                json.dumps({'bookmarks': rows}, ensure_ascii=False, indent=2),
                content_type='application/json; charset=utf-8',
            )
        else:
            response = HttpResponse(content_type='text/csv; charset=utf-8')
            writer = csv.writer(response)
            writer.writerow(EXPORT_FIELDS)
            for row in rows:
                writer.writerow([csv_cell(row[field]) for field in EXPORT_FIELDS])
        response['Content-Disposition'] = f'attachment; filename="divinityai-bookmarks.{export_format}"'
        return response


def _progress(progress):
    return {
        'kind': progress.kind, 'position_key': progress.position_key, 'updated_at': progress.updated_at,
        'percent': quran_percent(progress.position_key) if progress.kind == ReadingProgress.Kind.QURAN else None,
    }


class ProgressListView(LibraryAPIView):
    def get(self, request):
        progress = ReadingProgress.objects.filter(user=request.user).order_by('kind')
        return Response({'results': [_progress(p) for p in progress]})


class ProgressDetailView(LibraryAPIView):
    def put(self, request, kind):
        serializer = ProgressSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        key = serializer.validated_data['position_key']
        described = describe_key(key)
        if described is None or described[0] != PROGRESS_KEY_KINDS[kind]:
            raise ValidationError({'position_key': f'Not a {kind} position in published data.'})
        progress, _ = ReadingProgress.objects.update_or_create(
            user=request.user, kind=kind, defaults={'position_key': key},
        )
        return Response(_progress(progress))
