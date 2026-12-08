"""Request identity and request logging middleware."""

import logging
import re
import time
import uuid

logger = logging.getLogger('divinityai.request')

_REQUEST_ID = re.compile(r'^[A-Za-z0-9._-]{8,64}$')


def _request_id(request) -> str:
    supplied = request.headers.get('X-Request-ID', '')
    if _REQUEST_ID.match(supplied):
        return supplied
    return uuid.uuid4().hex


class RequestIDMiddleware:
    """Attach a request id to every request and echo it in the response.

    The id is also available to the DRF exception handler, so an error
    response and the server log line can be correlated.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = _request_id(request)
        response = self.get_response(request)
        response['X-Request-ID'] = request.request_id
        return response


class RequestLoggingMiddleware:
    """Emit one structured log line per request.

    Content is never logged: only method, route, status, duration and the
    authenticated user id (when present).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.monotonic()
        response = self.get_response(request)
        duration_ms = round((time.monotonic() - start) * 1000, 2)
        user = getattr(request, 'user', None)
        user_id = getattr(user, 'pk', None) if getattr(user, 'is_authenticated', False) else None
        level = logging.ERROR if response.status_code >= 500 else logging.INFO
        logger.log(
            level,
            'request_completed',
            extra={
                'event': 'request_completed',
                'request_id': getattr(request, 'request_id', ''),
                'method': request.method,
                'path': request.path,
                'status_code': response.status_code,
                'duration_ms': duration_ms,
                'user_id': user_id,
            },
        )
        return response