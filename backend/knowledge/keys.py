"""
Canonical key scheme and content hashing shared by the knowledge importers,
the vector ingest commands and the vector sync.

Keys identify a scholarly unit independent of dataset version:

    quran:<surah>                                 quran:2
    quran:<surah>:<verse>                         quran:2:255
    hadith:<collection_slug>                      hadith:bukhari
    hadith:<collection_slug>:<number>             hadith:bukhari:52
    hadith-chapter:<collection>:<book>:<chapter>  hadith-chapter:bukhari:2:39
    tafsir:<work_slug>:<surah>:<start>-<end>      tafsir:some-work:2:255-257
    narrator:<identifier>                         narrator:src-1234
    topic:<slug>                                  topic:prayer

Segments may not be empty or contain ':' or whitespace.  The dataset
version a key resolves to is recorded next to it (``dataset_version``),
never inside it.
"""

import hashlib
import re

_SEGMENT = re.compile(r'^[^\s:]+$')


def _segment(value) -> str:
    text = str(value).strip()
    if not _SEGMENT.match(text):
        raise ValueError(f"Invalid canonical key segment: {value!r}")
    return text


def quran_key(surah, verse=None) -> str:
    if verse is None:
        return f"quran:{int(surah)}"
    return f"quran:{int(surah)}:{int(verse)}"


def hadith_key(collection, number=None) -> str:
    if number is None:
        return f"hadith:{_segment(collection)}"
    return f"hadith:{_segment(collection)}:{_segment(number)}"


def hadith_chapter_key(collection, book, chapter) -> str:
    return f"hadith-chapter:{_segment(collection)}:{_segment(book)}:{_segment(chapter)}"


def tafsir_key(work, surah, verse_start, verse_end) -> str:
    return f"tafsir:{_segment(work)}:{int(surah)}:{int(verse_start)}-{int(verse_end)}"


def narrator_key(identifier) -> str:
    return f"narrator:{_segment(identifier)}"


def topic_key(slug) -> str:
    return f"topic:{_segment(slug)}"


def content_hash(text: str) -> str:
    """SHA-256 of the exact canonical text (UTF-8, no normalization).

    For verses and hadith this is the Arabic text that is also embedded in
    the vector index, so index entries and canonical records compare equal.
    """
    return hashlib.sha256((text or '').encode('utf-8')).hexdigest()
