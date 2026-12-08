"""Structured JSON logging.

Request logs deliberately carry only routing and timing metadata.  Query
text, conversation content, tokens and other user material are never put in
log records by the middleware.
"""

import json
import logging
from datetime import datetime, timezone

_RESERVED = {
    'name', 'msg', 'args', 'levelname', 'levelno', 'pathname', 'filename',
    'module', 'exc_info', 'exc_text', 'stack_info', 'lineno', 'funcName',
    'created', 'msecs', 'relativeCreated', 'thread', 'threadName',
    'processName', 'process', 'message', 'taskName',
}


class JsonFormatter(logging.Formatter):
    """One JSON object per line, suitable for container log collection."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            'timestamp': datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key in _RESERVED or key.startswith('_'):
                continue
            if key in {'request_id', 'method', 'path', 'status_code', 'duration_ms',
                       'user_id', 'event', 'provider', 'model', 'purpose',
                       'prompt_tokens', 'completion_tokens', 'total_tokens',
                       'estimated_cost_usd', 'job', 'job_id', 'attempt'}:
                payload[key] = value
        if record.exc_info:
            payload['exception'] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)