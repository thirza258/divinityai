"""
Reusable data-quality validators shared by the importers and
``check_knowledge_quality``.  Each returns a list of problem strings
(empty = valid) so callers decide how to report them.
"""

import unicodedata
from collections import Counter
from string import Formatter
from urllib.parse import urlparse

from django.core.validators import slug_re
from django.utils import timezone

_ARABIC_BLOCKS = (
    (0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF),
    (0xFB50, 0xFDFF), (0xFE70, 0xFEFF),
)
_ALLOWED_CONTROL = {'\t', '\n', '\r'}

LICENSE_PLACEHOLDERS = {'unknown', 'none', 'n/a', 'na', 'tbd', 'todo', '?', '-'}


def _is_arabic_letter(ch: str) -> bool:
    cp = ord(ch)
    return unicodedata.category(ch).startswith('L') and any(lo <= cp <= hi for lo, hi in _ARABIC_BLOCKS)


def text_issues(text) -> list[str]:
    """Problems that make any stored text corrupt (any language)."""
    if not isinstance(text, str) or not text.strip():
        return ['empty text']
    issues = []
    if '�' in text:
        issues.append('contains U+FFFD replacement character')
    bad = sorted({
        f'U+{ord(ch):04X}' for ch in text
        if (unicodedata.category(ch) == 'Cc' and ch not in _ALLOWED_CONTROL)
        or unicodedata.category(ch) in ('Cs', 'Cn', 'Co')
    })
    if bad:
        issues.append(f"contains control, surrogate, private-use or unassigned code points: {', '.join(bad)}")
    return issues


def arabic_text_issues(text) -> list[str]:
    """Problems for text that must be Arabic script (verses, hadith, words)."""
    issues = text_issues(text)
    if issues == ['empty text']:
        return issues
    if not any(_is_arabic_letter(ch) for ch in text):
        issues.append('contains no Arabic letters')
    return issues


def format_character_warnings(text: str) -> list[str]:
    """Invisible format characters (ZWJ, ZWNJ, BOM...) are legal but worth review."""
    found = sorted({f'U+{ord(ch):04X}' for ch in text or '' if unicodedata.category(ch) == 'Cf'})
    return [f"contains format characters: {', '.join(found)}"] if found else []


def license_issues(value) -> list[str]:
    value = (value or '').strip()
    if not value:
        return ['missing license']
    if value.lower() in LICENSE_PLACEHOLDERS:
        return [f'placeholder license {value!r}']
    return []


def source_url_issues(value) -> list[str]:
    if not (value or '').strip():
        return ['missing source_url']
    parsed = urlparse(value)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        return [f'invalid source_url {value!r}']
    return []


AUDIO_URL_PLACEHOLDERS = ('surah', 'verse', 'surah3', 'verse3')


def url_template_issues(value) -> list[str]:
    """An audio URL template must be https:// and use only the known placeholders."""
    if not isinstance(value, str) or not value.strip():
        return ['missing url_template']
    parsed = urlparse(value)
    if parsed.scheme != 'https' or not parsed.netloc:
        return [f'url_template must be an absolute https:// URL, got {value!r}']
    if '{' in parsed.netloc or '}' in parsed.netloc:
        return ['url_template host may not contain placeholders']
    try:
        fields = [(name, spec, conversion) for _, name, spec, conversion in Formatter().parse(value) if name is not None]
    except ValueError as exc:
        return [f'url_template is not a valid template: {exc}']
    issues = []
    unsupported = sorted({
        '{' + name + '}' for name, spec, conversion in fields
        if name not in AUDIO_URL_PLACEHOLDERS or spec or conversion
    })
    if unsupported:
        issues.append(
            f"unsupported placeholder(s) {', '.join(unsupported)}; use only "
            + ', '.join('{' + p + '}' for p in AUDIO_URL_PLACEHOLDERS)
        )
    names = {name for name, _, _ in fields}
    if not names & {'surah', 'surah3'}:
        issues.append('url_template needs {surah} or {surah3}')
    if not names & {'verse', 'verse3'}:
        issues.append('url_template needs {verse} or {verse3}')
    return issues


def length_issues(model, field: str, value) -> list[str]:
    """Identity fields keep a max_length; PostgreSQL enforces it, SQLite does not."""
    limit = model._meta.get_field(field).max_length
    return [f'{field} is longer than {limit} characters'] if len(str(value or '')) > limit else []


def slug_issues(model, field: str, value) -> list[str]:
    issues = length_issues(model, field, value)
    if not slug_re.match(str(value or '')):
        issues.append(f'{field} {value!r} is not a slug (letters, digits, - and _)')
    return issues


def find_duplicates(values) -> list:
    """Values that occur more than once, in first-seen order."""
    return [value for value, count in Counter(values).items() if count > 1]


class ValidationReport:
    """Structured report stored on ``DatasetVersion.validation_report``."""

    def __init__(self):
        self.errors: list[dict] = []
        self.warnings: list[dict] = []
        self.stats: dict = {}

    def error(self, code: str, message: str, ref: str = '') -> None:
        self.errors.append({'code': code, 'message': message, 'ref': ref})

    def warning(self, code: str, message: str, ref: str = '') -> None:
        self.warnings.append({'code': code, 'message': message, 'ref': ref})

    def as_dict(self) -> dict:
        return {
            'valid': not self.errors,
            'error_count': len(self.errors),
            'warning_count': len(self.warnings),
            'errors': self.errors,
            'warnings': self.warnings,
            'stats': self.stats,
            'checked_at': timezone.now().isoformat(),
        }
