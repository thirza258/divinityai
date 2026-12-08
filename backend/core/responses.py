"""Consistent response envelope for new platform endpoints."""

from rest_framework.response import Response


def envelope(data=None, *, meta=None, status=200, request=None):
    request_id = getattr(request, 'request_id', None)
    body = {
        'success': True,
        'data': data,
        'error': None,
        'meta': {**(meta or {}), **({'request_id': request_id} if request_id else {})},
    }
    return Response(body, status=status)


def error_envelope(error, *, status=400, meta=None, request=None):
    request_id = getattr(request, 'request_id', None)
    body = {
        'success': False,
        'data': None,
        'error': error,
        'meta': {**(meta or {}), **({'request_id': request_id} if request_id else {})},
    }
    return Response(body, status=status)