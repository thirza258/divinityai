"""Shared DRF exception handling.

Keeps the existing error shapes consumed by the frontend (``detail`` or
field errors) and adds the request id so any failing request can be traced
to its server log line.
"""

from rest_framework.views import exception_handler as drf_exception_handler


def api_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    request = context.get('request')
    request_id = getattr(request, 'request_id', None)
    if request_id and response is not None:
        if isinstance(response.data, dict):
            response.data.setdefault('request_id', request_id)
        else:
            response.data = {'detail': response.data, 'request_id': request_id}
    return response