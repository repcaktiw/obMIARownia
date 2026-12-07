"""Local PDF/XLSX writers for the same report. No GUI or source XML reads."""
from io import BytesIO
import os
from pathlib import Path
import tempfile
from xml.sax.saxutils import escape

from .earthworks_report import HEADERS, MISSING, TITLE, EarthworksReport
from .cross_section_ui import format_chainage
from .report import number


INK = '172832'
TEAL = '007F75'
GREY = 'E5ECEF'
CUT = 'F7EAE6'
FILL = 'E4F4F1'
NUMBER_FORMAT = '#,##0.00'
# Station remains a numeric value in metres, including fractional centimetres.
CHAINAGE_FORMAT = '0"+"000.00;"−"0"+"000.00;0"+"000.00'


def _save(path, content, overwrite):
    """Render first, then publish atomically; failed exports preserve targets."""
    path = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix='.earthworks-', suffix='.tmp',
                                         dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary, path)
        elif os.name == 'nt':
            os.rename(temporary, path)  # Windows rename is exclusive, also on FAT/exFAT
        else:
            os.link(temporary, path)  # exclusive publish, including a concurrent writer
        return path
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _check(report):
    if not isinstance(report, EarthworksReport) or not report.rows:
        raise ValueError('Brak danych raportu.')


def export_xlsx(report, path, *, overwrite=False):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.page import PageMargins
    from openpyxl.utils import get_column_letter

    _check(report)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Roboty ziemne'
    ws.sheet_view.showGridLines = False
    for i, width in enumerate((16, 16, 20, 20, 18, 18, 21, 21), 1):
        ws.column_dimensions[get_column_letter(i)].width = width

    def text(cell, value):
        ws[cell] = value
        ws[cell].data_type = 's'  # source names beginning with '=' are text

    def merged(area, value, *, size=11, bold=False, background=None, color=INK):
        ws.merge_cells(area)
        first = area.split(':')[0]
        text(first, value)
        ws[first].font = Font(name='Arial', size=size, bold=bold, color=color)
        ws[first].alignment = Alignment(vertical='center', wrap_text=True)
        if background:
            for row in ws[area]:
                for cell in row:
                    cell.fill = PatternFill('solid', fgColor=background)

    merged('A1:D2', 'obMIARownia', size=18, bold=True, color=TEAL)
    merged('G1:H2', '', size=10)
    ws['G1'] = report.generated_on
    ws['G1'].number_format = '"Data: "dd.mm.yyyy'
    ws['G1'].alignment = Alignment(horizontal='right', vertical='center')
    merged('A4:H4', TITLE, size=15, bold=True)
    ws.row_dimensions[4].height = 25
    merged('A5:H5', 'Metoda przekrojów poprzecznych', size=10, color='526A76')
    # Full-width source lines accommodate real file AND element names.
    for row, label, value in ((6, 'Odcinek', report.section_range), (7, 'Oś', report.axis),
                               (8, 'Teren odniesienia', report.reference), (9, 'Pomiar', report.measurement)):
        merged(f'A{row}:H{row}', f'{label}: {value}', size=10)
        lines = (len(label) + len(value) + 2 + 129) // 130
        ws.row_dimensions[row].height = max(20, 15 * lines)
    for area, value, bg in (('A10:B10', 'WYKOP [m³]', CUT), ('E10:F10', 'NASYP [m³]', FILL)):
        merged(area, value, bold=True, background=bg)
    for area, value, bg in (('C10:D10', report.total_cut_volume, CUT),
                             ('G10:H10', report.total_fill_volume, FILL)):
        merged(area, MISSING if value is None else '', bold=True, background=bg)
        cell = ws[area.split(':')[0]]
        if value is not None:
            cell.value = value
        cell.number_format = NUMBER_FORMAT
        cell.alignment = Alignment(horizontal='right', vertical='center')
    ws.row_dimensions[10].height = 28
    for column, header in enumerate(HEADERS, 1):
        cell = ws.cell(12, column, header)
        cell.font = Font(name='Arial', size=10, bold=True, color=INK)
        cell.fill = PatternFill('solid', fgColor=CUT if column in (3, 7) else FILL if column in (4, 8) else GREY)
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    ws.row_dimensions[12].height = 36
    for index, row in enumerate(report.rows, 13):
        ws.row_dimensions[index].height = 21
        for column, value in enumerate(row.values, 1):
            cell = ws.cell(index, column, value)
            cell.font = Font(name='Arial', size=10, color=INK)
            cell.number_format = CHAINAGE_FORMAT if column == 1 else NUMBER_FORMAT
            if column == 1 and value < 0 and not format_chainage(value).startswith('−'):
                # GUI suppresses the minus for a station rounded to zero.
                cell.number_format = CHAINAGE_FORMAT.replace('"−"', '')
            cell.alignment = Alignment(horizontal='right', vertical='center')
            cell.border = Border(bottom=Side(style='hair', color=GREY))
            if index % 2 == 0:
                cell.fill = PatternFill('solid', fgColor='F6F9FA')
    last = 13 + len(report.rows)
    text(f'A{last}', 'SUMA')
    for column, value in ((7, report.total_cut_volume), (8, report.total_fill_volume)):
        ws.cell(last, column, MISSING if value is None else value).number_format = NUMBER_FORMAT
    for cell in ws[last]:
        cell.fill = PatternFill('solid', fgColor=GREY)
        cell.font = Font(name='Arial', size=10, bold=True, color=INK)
    ws.row_dimensions[last].height = 24
    merged(f'A{last+2}:H{last+2}', 'Puste pola / —: brak wyniku lub nie dotyczy.', size=9, color='526A76')
    ws.freeze_panes = 'C13'
    ws.print_title_rows = '12:12'
    ws.print_area = f'A1:H{last+2}'
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_margins = PageMargins(left=.3, right=.3, top=.4, bottom=.4, header=.2, footer=.2)
    ws.oddFooter.left.text = 'obMIARownia'
    ws.oddFooter.right.text = 'Strona &P / &N'
    buffer = BytesIO()
    wb.save(buffer)
    wb.close()
    return _save(path, buffer.getvalue(), overwrite)


def export_pdf(report, path, *, overwrite=False):
    import matplotlib
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    _check(report)
    font_dir = Path(matplotlib.get_data_path()) / 'fonts' / 'ttf'
    for name, file in (('Earthworks', 'DejaVuSans.ttf'), ('EarthworksBold', 'DejaVuSans-Bold.ttf')):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(font_dir / file)))
    def color(value):
        return colors.HexColor('#' + value)
    ink, teal = color(INK), color(TEAL)
    body = ParagraphStyle('ReportBody', fontName='Earthworks', fontSize=9, leading=13, textColor=ink)
    heading = ParagraphStyle('ReportHeading', parent=body, fontName='EarthworksBold', fontSize=15, leading=20)
    header = ParagraphStyle('TableHeading', parent=body, fontName='EarthworksBold', fontSize=8, leading=11, alignment=1)
    def p(value, style=body):
        return Paragraph(escape(value).replace('\n', '<br/>'), style)
    def numeric(value):
        return MISSING if value is None else number(value)
    buffer = BytesIO()
    page = landscape(A4)
    doc = SimpleDocTemplate(buffer, pagesize=page, leftMargin=14*mm, rightMargin=14*mm,
                            topMargin=13*mm, bottomMargin=19*mm, title=TITLE, author='obMIARownia')
    width = doc.width
    story = [p('obMIARownia', ParagraphStyle('Brand', parent=heading, textColor=teal)),
             p('Data: ' + report.generated_on.strftime('%d.%m.%Y')), Spacer(1, 4*mm),
             p(TITLE, heading), p('Metoda przekrojów poprzecznych'), Spacer(1, 3*mm)]
    for label, value in (('Odcinek', report.section_range), ('Oś', report.axis),
                         ('Teren odniesienia', report.reference), ('Pomiar', report.measurement)):
        story.append(p(f'{label}: {value}'))
    story.append(Spacer(1, 4*mm))
    cards = Table([[p('WYKOP    ' + numeric(report.total_cut_volume) + ' m³'),
                    p('NASYP    ' + numeric(report.total_fill_volume) + ' m³')]], colWidths=[width/2]*2)
    cards.setStyle(TableStyle([('BACKGROUND', (0,0), (0,0), color(CUT)),
                               ('BACKGROUND', (1,0), (1,0), color(FILL)),
                               ('TOPPADDING', (0,0), (-1,-1), 8), ('BOTTOMPADDING', (0,0), (-1,-1), 8)]))
    story.extend([cards, Spacer(1, 4*mm)])
    data = [[p(h, header) for h in HEADERS]]
    data.extend([[format_chainage(row.station), *(numeric(v) if v is not None else '' for v in row.values[1:])]
                 for row in report.rows])
    data.append(['SUMA', '', '', '', '', '', numeric(report.total_cut_volume), numeric(report.total_fill_volume)])
    table = Table(data, colWidths=[width*x/269 for x in (29, 29, 40, 40, 30, 30, 35.5, 35.5)], repeatRows=1)
    style = [('FONTNAME', (0,0), (-1,-1), 'Earthworks'), ('FONTSIZE', (0,1), (-1,-1), 9),
             ('TEXTCOLOR', (0,0), (-1,-1), ink), ('ALIGN', (0,1), (-1,-1), 'RIGHT'),
             ('VALIGN', (0,0), (-1,-1), 'MIDDLE'), ('BACKGROUND', (0,0), (-1,0), color(GREY)),
             ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, color('F6F9FA')]),
             ('LINEBELOW', (0,0), (-1,0), .6, teal),
             ('LINEBELOW', (0,1), (-1,-1), .25, color(GREY)),
             ('BACKGROUND', (0,-1), (-1,-1), color(GREY)),
             ('FONTNAME', (0,-1), (-1,-1), 'EarthworksBold'),
             ('NOSPLIT', (0,-2), (-1,-1)),
             ('TOPPADDING', (0,0), (-1,-1), 5), ('BOTTOMPADDING', (0,0), (-1,-1), 5)]
    for col, background in ((2, CUT), (3, FILL), (6, CUT), (7, FILL)):
        style.append(('BACKGROUND', (col,0), (col,0), color(background)))
    table.setStyle(TableStyle(style))
    # Keep the final station with the sum; repeat the header on each fragment.
    story.extend([table, Spacer(1, 2*mm), p('Puste pola / —: brak wyniku lub nie dotyczy.')])
    def footer(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(teal)
        canvas.line(doc.leftMargin, 14*mm, page[0]-doc.rightMargin, 14*mm)
        canvas.setFont('Earthworks', 8)
        canvas.setFillColor(ink)
        canvas.drawString(doc.leftMargin, 9*mm, 'obMIARownia')
        canvas.drawRightString(page[0]-doc.rightMargin, 9*mm, f'Strona {document.page}')
        canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return _save(path, buffer.getvalue(), overwrite)
