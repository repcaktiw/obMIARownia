"""Measured single-page client report; numeric inputs come from Result."""
from datetime import date
from io import BytesIO
from pathlib import Path, PureWindowsPath
from xml.sax.saxutils import escape
import matplotlib
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle

NAVY = colors.HexColor('#14283F')
TEAL = colors.HexColor('#00877D')
PAGE = (210*mm, 297*mm)


class ReportLayoutError(ValueError):
    """Content cannot fit legibly on one A4 page."""


def number(value):
    return f'{value:,.2f}'.replace(',', ' ').replace('.', ',')


def source_name(source):
    """Prefer surface name; strip both Windows and POSIX directories."""
    filename, separator, name = str(source).partition(' | ')
    return PureWindowsPath(name.strip() if separator and name.strip() else filename.strip()).name


def reference_description(result, reference_name=None, reference_level=None):
    if result.mode == 'C':
        return 'Powierzchnia interpolowana z obwiedni hałdy (model szacunkowy).'
    if result.mode == 'B':
        if reference_level is None:
            # Compatibility for callers holding only the existing Result object.
            prefix = 'Odniesienie poziome: '
            values = [m[len(prefix):].removesuffix(' m.') for m in result.messages if m.startswith(prefix)]
            if not values:
                raise ValueError('Brak rzędnej odniesienia do raportu.')
            reference_level = float(values[-1])
        return f'Rzędna odniesienia: {number(reference_level)} m.'
    return 'Model odniesienia: ' + source_name(reference_name or result.sources['dół'])


def scope_notes(result, filled_bottom=False):
    notes = []
    tolerance = max(1e-8, result.stats['area2d'] * 1e-10)
    if result.omitted > tolerance:
        notes.append(f'Wynik częściowy: pominięto {number(result.omitted)} m² modelu góry.')
    if result.top_holes_omitted > 0:
        notes.append(f'Dziury góry poza modelem: {number(result.top_holes_omitted)} m². Wynik nie opisuje pełnego obszaru obwiedni.')
    if result.extrapolated > 0:
        notes.append(f'Ekstrapolacja odniesienia: {number(result.extrapolated)} m² ({number(result.extrapolated_percent)}% powierzchni góry). '
                     'Wysokości z najbliższego odcinka obwiedni; powierzchnia szacunkowa.')
    elif result.omitted > tolerance or result.top_holes_omitted > 0:
        notes.append('Nie zastosowano ekstrapolacji.')
    else:
        notes.append('Nie pominięto obszarów i nie zastosowano ekstrapolacji.')
    if result.modified_top:
        notes.append('Wypełniono dziury modelu góry. Wyniki, pola i skrajne rzędne dotyczą zmienionego modelu; wypełnienie jest szacunkowe.')
    if result.mode == 'A' and (filled_bottom or (not result.modified_top and any('Wypełniono dziury:' in m for m in result.messages))):
        notes.append('Wypełniono dziury modelu odniesienia; wypełnienie jest szacunkowe.')
    # Unit assumptions affect interpretation; coordinate-system checks stay in the app.
    for message in result.messages:
        if 'CRS:' in message:
            continue
        if any(word in message.lower() for word in ('jednost', 'metry', 'metrów')):
            notes.append(message.replace('⚠', 'Uwaga:').replace('ℹ', 'Informacja:'))
    return notes


def export_pdf(path, title, report_date, result, preview_png, angle, *,
               location='', contractor='', reference_name=None, reference_level=None,
               filled_bottom=False):
    """Measure before writing, reserving 35 mm of blank space at the foot.

    Failed fits leave existing destination files intact. Calculation inputs and
    precision are never modified. The angle is applied by the preview renderer.
    """
    when = date.fromisoformat(report_date)
    font_dir = Path(matplotlib.get_data_path()) / 'fonts' / 'ttf'
    if 'Pile' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('Pile', str(font_dir / 'DejaVuSans.ttf')))
        pdfmetrics.registerFont(TTFont('PileBold', str(font_dir / 'DejaVuSans-Bold.ttf')))
    body = ParagraphStyle('body', fontName='Pile', fontSize=9.5, leading=13, textColor=NAVY)
    bold = ParagraphStyle('bold', parent=body, fontName='PileBold')
    small = ParagraphStyle('small', parent=body, fontSize=9, leading=12)
    def p(text, style=body):
        return Paragraph(escape(str(text)), style)
    left, width = 15*mm, 180*mm
    top, bottom, gap = 282*mm, 50*mm, 3*mm
    metadata = [p(title.strip() or 'Hałda', bold), p('Data opracowania: ' + when.strftime('%d.%m.%Y'))]
    if location.strip():
        metadata.append(p('Lokalizacja: ' + location.strip()))
    if contractor.strip():
        metadata.append(p('Wykonawca: ' + contractor.strip()))
    metadata.append(p(reference_description(result, reference_name, reference_level)))
    meta_width = 103*mm
    meta_height = sum(item.wrap(meta_width, PAGE[1])[1] + 4 for item in metadata)
    volume_width = 65*mm
    volume_text = number(result.above) + ' m³'
    volume_size = min(24, volume_width / pdfmetrics.stringWidth(volume_text, 'PileBold', 1))
    if volume_size < 18:
        raise ReportLayoutError('Wartość objętości jest zbyt długa, aby czytelnie zmieścić ją na jednej stronie A4.')
    volume = p(volume_text, ParagraphStyle('volume', parent=bold, fontSize=volume_size, leading=29))
    header_height = max(meta_height, 28*mm)
    rows = [('Wykop', result.below, 'm³'), ('Bilans objętości', result.balance, 'm³'),
            ('Powierzchnia 2D', result.stats['area2d'], 'm²'),
            ('Powierzchnia 3D', result.stats['area3d'], 'm²'),
            ('Najniższa rzędna', result.stats['zmin'], 'm'),
            ('Najwyższa rzędna', result.stats['zmax'], 'm'),
            ('Powierzchnia objęta obliczeniami', result.area, 'm²')]
    table = Table([[p('Parametr', bold), p('Wartość', bold)]] +
                  [[p(label), p(number(value) + ' ' + unit, bold)] for label, value, unit in rows],
                  colWidths=[110*mm, 70*mm])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#DAEFEC')),
        ('LINEBELOW', (0,0), (-1,0), .7, TEAL),
        ('LINEBELOW', (0,1), (-1,-1), .35, colors.HexColor('#BBC5CE')),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('LEFTPADDING', (0,0), (-1,-1), 8), ('RIGHTPADDING', (0,0), (-1,-1), 8),
        ('TOPPADDING', (0,0), (-1,-1), 4), ('BOTTOMPADDING', (0,0), (-1,-1), 4)]))
    table_height = table.wrap(width, PAGE[1])[1]
    notes = [p('Bilans objętości = Objętość − Wykop. Powierzchnia 2D: rzut poziomy; powierzchnia 3D: suma pól trójkątów modelu góry.', small)]
    notes += [p(note, small) for note in scope_notes(result, filled_bottom)]
    notes_height = sum(item.wrap(width, PAGE[1])[1] + 3 for item in notes)
    caption = p('Model powierzchni hałdy — widok izometryczny', small)
    caption_height = caption.wrap(width, PAGE[1])[1]
    y = top - 26*mm - header_height - gap
    image_height = min(94*mm, y - bottom - table_height - notes_height - caption_height - 4*gap)
    if image_height < 48*mm:
        raise ReportLayoutError('Dane raportu są zbyt długie, aby zachować czytelność na jednej stronie A4. '
                                'Skróć nazwę obiektu, lokalizację lub wykonawcę. Nie zapisano raportu.')
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=PAGE)
    canvas.setTitle('Raport pomiarowy — analiza objętości hałdy')
    canvas.setAuthor(contractor.strip())
    def draw(item, x, at_y, available=width):
        height = item.wrap(available, PAGE[1])[1]
        item.drawOn(canvas, x, at_y-height)
        return at_y-height
    canvas.setFillColor(TEAL)
    canvas.rect(left, top-15*mm, 2*mm, 15*mm, fill=1, stroke=0)
    draw(p('Raport pomiarowy', ParagraphStyle('heading', parent=bold, fontSize=20, leading=25)), left+6*mm, top)
    draw(p('— analiza objętości hałdy', ParagraphStyle('subtitle', parent=body, fontSize=13, leading=17)), left+6*mm, top-10*mm)
    canvas.setStrokeColor(TEAL)
    canvas.line(left, top-20*mm, left+width, top-20*mm)
    meta_y = top-26*mm
    for item in metadata:
        meta_y = draw(item, left, meta_y, meta_width)-4
    card_x, card_top = left+109*mm, top-26*mm
    canvas.setFillColor(colors.HexColor('#DAEFEC'))
    canvas.roundRect(card_x, card_top-28*mm, 71*mm, 28*mm, 3*mm, fill=1, stroke=0)
    draw(p('Objętość', bold), card_x+3*mm, card_top-3*mm, volume_width)
    draw(volume, card_x+3*mm, card_top-12*mm, volume_width)
    # A factory lets the renderer match the available height without shrinking
    # legend text. Byte previews remain supported for existing callers.
    if callable(preview_png):
        preview_png = preview_png(width, image_height)
    image = ImageReader(BytesIO(preview_png))
    iw, ih = image.getSize()
    scale = min(width/iw, image_height/ih)
    canvas.drawImage(image, left+(width-iw*scale)/2, y-image_height+(image_height-ih*scale)/2,
                     width=iw*scale, height=ih*scale)
    y -= image_height+gap
    y = draw(caption, left, y)-gap
    table.drawOn(canvas, left, y-table_height)
    y -= table_height+gap
    for item in notes:
        y = draw(item, left, y)-3
    canvas.setStrokeColor(TEAL)
    canvas.line(left, 15*mm, left+width, 15*mm)
    canvas.setFillColor(NAVY)
    canvas.setFont('Pile', 8)
    canvas.drawRightString(left+width, 10*mm, 'Strona 1 z 1')
    canvas.showPage()
    canvas.save()
    Path(path).write_bytes(buffer.getvalue())
