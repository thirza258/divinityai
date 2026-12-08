"""Research report exports: Markdown, DOCX and PDF.

Arabic text is preserved unchanged in the source. DOCX paragraphs and PDF
lines that are predominantly Arabic are laid out right-to-left.
"""

import io
import os
import re

ARABIC = re.compile(r'[؀-ۿ]')


class ExportError(RuntimeError):
    pass


def _safe_filename(title: str, suffix: str) -> str:
    slug = re.sub(r'[^A-Za-z0-9]+', '-', title or 'research-report').strip('-').lower() or 'research-report'
    return f'divinityai-{slug[:80]}.{suffix}'


def export_markdown(report):
    return report.content_md.encode('utf-8'), 'text/markdown; charset=utf-8', _safe_filename(report.title, 'md')


def _docx():
    try:
        from docx import Document  # noqa: F401
    except ImportError as exc:
        raise ExportError('DOCX export is unavailable because python-docx is not installed.') from exc
    from docx import Document

    return Document()


def _set_docx_rtl(paragraph):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_pr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement('w:bidi')
    p_pr.append(bidi)
    for run in paragraph.runs:
        r_pr = run._r.get_or_add_rPr()
        rtl = OxmlElement('w:rtl')
        r_pr.append(rtl)


def export_docx(report):
    document = _docx()
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    document.add_heading(report.title, level=1)
    for line in report.content_md.splitlines():
        if line.startswith('# '):
            continue
        if line.startswith('### '):
            paragraph = document.add_heading(line[4:], level=3)
        elif line.startswith('## '):
            paragraph = document.add_heading(line[3:], level=2)
        elif line.startswith('- '):
            paragraph = document.add_paragraph(line[2:], style='List Bullet')
        elif not line.strip():
            document.add_paragraph('')
            continue
        else:
            paragraph = document.add_paragraph(line)
        if ARABIC.search(paragraph.text):
            if not line.startswith('## '):
                _set_docx_rtl(paragraph)
            else:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue(), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', \
        _safe_filename(report.title, 'docx')


def _shape_arabic(text: str) -> str:
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display

        return get_display(arabic_reshaper.reshape(text))
    except ImportError:
        return text


def _pdf_fonts():
    normal_path = os.getenv('PDF_FONT_PATH', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    bold_path = os.getenv('PDF_BOLD_FONT_PATH', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')
    if not os.path.exists(normal_path):
        raise ExportError(
            'PDF export needs an Arabic-capable TrueType font. Install fonts-dejavu-core '
            'or set PDF_FONT_PATH to a font file.'
        )
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    pdfmetrics.registerFont(TTFont('DivinitySans', normal_path))
    if os.path.exists(bold_path):
        pdfmetrics.registerFont(TTFont('DivinitySans-Bold', bold_path))
        bold = 'DivinitySans-Bold'
    else:
        bold = 'DivinitySans'
    return 'DivinitySans', bold


def export_pdf(report):
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT, TA_RIGHT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    except ImportError as exc:
        raise ExportError('PDF export is unavailable because reportlab is not installed.') from exc

    normal, bold = _pdf_fonts()
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        'BodyArabic', parent=styles['BodyText'], fontName=normal, fontSize=10.5, leading=16,
        spaceAfter=5,
    )
    body_rtl = ParagraphStyle('BodyRTL', parent=body, alignment=TA_RIGHT)
    heading = ParagraphStyle(
        'Heading', parent=styles['Heading2'], fontName=bold, fontSize=14, leading=19,
        spaceBefore=10, spaceAfter=6, textColor=colors.HexColor('#1b5e20'),
    )
    title_style = ParagraphStyle(
        'TitleStyle', parent=styles['Title'], fontName=bold, fontSize=20, leading=26,
        textColor=colors.HexColor('#1b5e20'),
    )
    bullet = ParagraphStyle('Bullet', parent=body, leftIndent=12, bulletIndent=3)

    def escaped(text):
        return (text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))

    def add_line(story, line):
        if line.startswith('# '):
            story.append(Paragraph(escaped(line[2:]), title_style))
        elif line.startswith('## '):
            story.append(Paragraph(escaped(line[3:]), heading))
        elif line.startswith('### '):
            story.append(Paragraph(escaped(line[4:]), heading))
        elif line.startswith('- '):
            text = line[2:]
            rtl = bool(ARABIC.search(text))
            story.append(Paragraph(escaped(_shape_arabic(text) if rtl else text),
                                   ParagraphStyle('BulletRTL', parent=bullet,
                                                  fontName=normal, alignment=TA_RIGHT) if rtl else bullet,
                                   bulletText='•'))
        elif line.strip():
            rtl = bool(ARABIC.search(line))
            text = _shape_arabic(line) if rtl else line
            story.append(Paragraph(escaped(text), body_rtl if rtl else body))
        else:
            story.append(Spacer(1, 4))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(normal, 8)
        canvas.setFillColor(colors.HexColor('#5b6659'))
        canvas.drawString(18 * mm, 12 * mm, 'DivinityAI research report — AI-assisted draft; verify cited sources.')
        canvas.drawRightString(A4[0] - 18 * mm, 12 * mm, f'Page {doc.page}')
        canvas.restoreState()

    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=22 * mm,
        title=report.title, author='DivinityAI',
    )
    story = []
    for line in report.content_md.splitlines():
        add_line(story, line)
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue(), 'application/pdf', _safe_filename(report.title, 'pdf')


EXPORTERS = {'md': export_markdown, 'docx': export_docx, 'pdf': export_pdf}


def export_report(report, fmt: str):
    exporter = EXPORTERS.get((fmt or 'md').lower())
    if exporter is None:
        raise ExportError('format must be one of md, docx, pdf.')
    return exporter(report)