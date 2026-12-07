"""
Parsers for Tanzil text files (``sura|aya|text``) and the Tanzil
``quran-data.xml`` metadata file.  Structural problems are reported as
validation errors; nothing is guessed.

Expected metadata layout (Tanzil quran-data.xml 1.0)::

    <quran>
      <suras>  <sura index ayas start name tname ename type .../> </suras>
      <juzs>   <juz index sura aya/> </juzs>
      <hizbs>  <quarter index sura aya/> </hizbs>   (rub' al-hizb markers)
      <pages>  <page index sura aya/> </pages>      (optional)
      <sajdas> <sajda index sura aya type/> </sajdas> (optional)
    </quran>
"""

import xml.etree.ElementTree as ET
from pathlib import Path

from .keys import quran_key
from .validators import ValidationReport, arabic_text_issues, format_character_warnings

REVELATION_TYPES = {'Meccan', 'Medinan'}
SAJDAH_TYPES = {'recommended', 'obligatory'}
# Totals of the standard Hafs mushaf, used only by --expect-standard.
STANDARD_SURAH_COUNT = 114
STANDARD_VERSE_COUNT = 6236


def read_tanzil_lines(path: Path, report: ValidationReport) -> dict | None:
    """Return ``{(sura, aya): text}``; ``#`` comment and blank lines are skipped."""
    try:
        content = Path(path).read_text(encoding='utf-8-sig')
    except UnicodeDecodeError as exc:
        report.error('text_encoding', f"{path} is not valid UTF-8: {exc}")
        return None
    except OSError as exc:
        report.error('unreadable_input', f"{path}: {exc}")
        return None

    lines: dict[tuple[int, int], str] = {}
    for lineno, raw in enumerate(content.split('\n'), start=1):
        line = raw.rstrip('\r')
        if not line.strip() or line.startswith('#'):
            continue
        parts = line.split('|', 2)
        if len(parts) != 3:
            report.error('malformed_line', 'expected "sura|aya|text"', f'line {lineno}')
            continue
        try:
            ref = (int(parts[0]), int(parts[1]))
        except ValueError:
            report.error('malformed_line', 'sura and aya must be integers', f'line {lineno}')
            continue
        if ref in lines:
            report.error('duplicate_verse', f'line {lineno} repeats a verse', quran_key(*ref))
            continue
        lines[ref] = parts[2]
    return lines


def _int_attrs(element, names, report, where):
    values = {}
    for name in names:
        try:
            values[name] = int(element.get(name, ''))
        except ValueError:
            report.error('metadata_structure', f'{where}: attribute {name!r} must be an integer')
            return None
    return values


def _parse_markers(root, section, child, report, verse_counts, required):
    """Division markers as an ordered list of ``(index, global_position)``."""
    node = root.find(section)
    if node is None:
        if required:
            report.error('metadata_structure', f'missing <{section}> section')
        return [] if not required else None

    positions = _positions(verse_counts)
    markers = []
    for element in node:
        if element.tag != child:
            report.error('metadata_structure', f'<{section}> contains unexpected <{element.tag}>')
            return None
        attrs = _int_attrs(element, ('index', 'sura', 'aya'), report, f'<{child}>')
        if attrs is None:
            return None
        ref = (attrs['sura'], attrs['aya'])
        if ref not in positions:
            report.error('invalid_reference', f'<{child} index="{attrs["index"]}"> points outside the text', quran_key(*ref))
            return None
        markers.append((attrs['index'], positions[ref]))

    if [index for index, _ in markers] != list(range(1, len(markers) + 1)):
        report.error('metadata_structure', f'<{section}> indices are not contiguous from 1')
        return None
    if not markers or markers[0][1] != 1:
        report.error('metadata_structure', f'<{section}> must start at the first verse')
        return None
    if any(b[1] <= a[1] for a, b in zip(markers, markers[1:])):
        report.error('metadata_structure', f'<{section}> markers are not in increasing verse order')
        return None
    return markers


def _positions(verse_counts):
    positions, position = {}, 0
    for sura in sorted(verse_counts):
        for aya in range(1, verse_counts[sura] + 1):
            position += 1
            positions[(sura, aya)] = position
    return positions


def _division_for(markers, position):
    current = None
    for index, start in markers:
        if start > position:
            break
        current = index
    return current


def parse_quran(text_path: Path, metadata_path: Path, report: ValidationReport, expect_standard=False):
    """Validate text + metadata together; return ``{'surahs': [...], 'verses': [...]}``."""
    try:
        root = ET.parse(metadata_path).getroot()
    except (ET.ParseError, OSError) as exc:
        report.error('unreadable_input', f'{metadata_path}: {exc}')
        root = None
    lines = read_tanzil_lines(text_path, report)
    if root is None or lines is None:
        return None

    suras_node = root.find('suras')
    if suras_node is None or len(suras_node) == 0:
        report.error('metadata_structure', 'missing or empty <suras> section')
        return None

    surahs, expected_start = [], 0
    for element in suras_node:
        if element.tag != 'sura':
            report.error('metadata_structure', f'<suras> contains unexpected <{element.tag}>')
            return None
        attrs = _int_attrs(element, ('index', 'ayas', 'start'), report, '<sura>')
        if attrs is None:
            return None
        ref = quran_key(attrs['index'])
        if attrs['ayas'] < 1:
            report.error('metadata_structure', 'ayas must be positive', ref)
        if attrs['start'] != expected_start:
            report.error('global_numbering', f"start={attrs['start']} but previous surahs end at {expected_start}", ref)
        expected_start += attrs['ayas']
        revelation_type = element.get('type', '')
        if revelation_type not in REVELATION_TYPES:
            report.error('metadata_structure', f'unknown revelation type {revelation_type!r}', ref)
        for problem in arabic_text_issues(element.get('name', '')):
            report.error('invalid_arabic', f'surah name: {problem}', ref)
        surahs.append({
            **attrs,
            'name': element.get('name', ''),
            'tname': element.get('tname', ''),
            'ename': element.get('ename', ''),
            'type': revelation_type,
        })

    if [s['index'] for s in surahs] != list(range(1, len(surahs) + 1)):
        report.error('surah_numbering', 'surah indices are not contiguous from 1')
        return None

    verse_counts = {s['index']: s['ayas'] for s in surahs}
    total = sum(verse_counts.values())
    if expect_standard and (len(surahs), total) != (STANDARD_SURAH_COUNT, STANDARD_VERSE_COUNT):
        report.error(
            'not_standard',
            f'expected {STANDARD_SURAH_COUNT} surahs / {STANDARD_VERSE_COUNT} verses, '
            f'metadata has {len(surahs)} / {total}',
        )

    # Text vs metadata: every verse present exactly once, nothing extra.
    for sura, count in verse_counts.items():
        missing = [aya for aya in range(1, count + 1) if (sura, aya) not in lines]
        for aya in missing:
            report.error('missing_verse', 'verse in metadata but not in text', quran_key(sura, aya))
    for sura, aya in sorted(lines):
        if not 1 <= aya <= verse_counts.get(sura, 0):
            report.error('unknown_verse', 'verse in text but not in metadata', quran_key(sura, aya))
    for (sura, aya), text in sorted(lines.items()):
        for problem in arabic_text_issues(text):
            report.error('invalid_arabic', problem, quran_key(sura, aya))
        for problem in format_character_warnings(text):
            report.warning('format_characters', problem, quran_key(sura, aya))

    juzs = _parse_markers(root, 'juzs', 'juz', report, verse_counts, required=True)
    quarters = _parse_markers(root, 'hizbs', 'quarter', report, verse_counts, required=True)
    pages = _parse_markers(root, 'pages', 'page', report, verse_counts, required=False)
    sajdas = _parse_sajdas(root, report, verse_counts)
    if report.errors:
        return None

    report.stats.update({
        'surahs': len(surahs), 'verses': total, 'juzs': len(juzs),
        'quarters': len(quarters), 'pages': len(pages), 'sajdas': len(sajdas),
    })
    positions = _positions(verse_counts)
    verses = []
    for (sura, aya), position in positions.items():
        rub = _division_for(quarters, position)
        verses.append({
            'surah': sura, 'number': aya, 'global_number': position, 'text': lines[(sura, aya)],
            'juz': _division_for(juzs, position), 'rub': rub, 'hizb': (rub - 1) // 4 + 1,
            'page': _division_for(pages, position) if pages else None,
            'sajdah': sajdas.get((sura, aya)),
        })
    return {'surahs': surahs, 'verses': verses}


def _parse_sajdas(root, report, verse_counts):
    node = root.find('sajdas')
    sajdas = {}
    if node is None:
        return sajdas
    for element in node:
        if element.tag != 'sajda':
            report.error('metadata_structure', f'<sajdas> contains unexpected <{element.tag}>')
            continue
        attrs = _int_attrs(element, ('sura', 'aya'), report, '<sajda>')
        if attrs is None:
            continue
        ref = (attrs['sura'], attrs['aya'])
        if not 1 <= ref[1] <= verse_counts.get(ref[0], 0):
            report.error('invalid_reference', 'sajda points outside the text', quran_key(*ref))
        elif element.get('type') not in SAJDAH_TYPES:
            report.error('metadata_structure', f"unknown sajda type {element.get('type')!r}", quran_key(*ref))
        elif ref in sajdas:
            report.error('duplicate_reference', 'sajda listed twice', quran_key(*ref))
        else:
            sajdas[ref] = element.get('type')
    return sajdas
