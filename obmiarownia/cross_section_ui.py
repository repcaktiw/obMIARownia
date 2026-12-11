"""GUI state and presentation adapters. Calculations stay in the engine."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, localcontext
from math import isfinite
import re

from .alignment import load_alignment
from .earthworks_process import run_earthworks
from .landxml import load
from .stationing import generate_sections


MODE_LABELS = {'full_chainage':'Przekroje w pełnych km',
               'from_start':'Przekroje co wskazany krok'}


def mode_value(label):
    for value,text in MODE_LABELS.items():
        if label == text: return value
    raise ValueError('Wybierz prawidłowy sposób wyznaczania przekrojów.')


def _centimetres(value):
    if not isfinite(value): raise ValueError('Kilometraż musi być skończony.')
    value = Decimal(str(value))
    with localcontext() as context:
        context.prec = max(28,len(value.as_tuple().digits)+abs(value.adjusted())+6)
        return int((value*100).to_integral_value(rounding=ROUND_HALF_UP))


def format_chainage(value):
    """Display ONLY: signed absolute km+metres, nearest cm, half up.

    The leading minus applies to the whole value: -1+025.00 = -1025 m.
    Rounded zero has no minus. Never use this text as an identifier or input.
    """
    if value is None: return '—'
    cm = _centimetres(value)
    km,rest = divmod(abs(cm),100000)
    metres,cents = divmod(rest,100)
    return f'{"−" if cm < 0 else ""}{km}+{metres:03d}.{cents:02d}'


def format_boundary(value):
    cm = _centimetres(value)
    metres,cents = divmod(abs(cm),100)
    return f'{"-" if cm < 0 else ""}{metres},{cents:02d}'


@dataclass
class BoundaryInput:
    """Separate displayed metres, source default and an accepted user value.

    Equal-text writes/focus events are not edits. Once edited, restoring the
    displayed default is still USER input, never a return to the exact source.
    """
    source_value: float | None = None
    text: str = ''
    from_axis: bool = True
    user_value: float | None = None

    def set_axis(self,value):
        self.source_value = value
        self.from_axis = True
        self.user_value = None
        self.text = '' if value is None else format_boundary(value)

    def edit(self,text):
        if text == self.text: return False
        self.text,self.from_axis,self.user_value = text,False,None
        return True

    def request_text(self,label):
        # Empty means the FULL reader supplies its own exact source endpoint,
        # even when the catalogue has no length or only a declared length.
        if self.from_axis: return ''
        return repr(self.user_value if self.user_value is not None else number(self.text,label))

    def accept(self,source_value,used_value):
        self.source_value = source_value
        if self.from_axis:
            self.text = format_boundary(source_value)
        else:
            self.user_value = used_value
            self.text = format_boundary(used_value)

    def description(self):
        source = 'nieustalone' if self.source_value is None else f'{self.source_value!r} m'
        try:
            used = self.source_value if self.from_axis else (
                self.user_value if self.user_value is not None else number(self.text,'Kilometraż'))
        except ValueError:
            return f'Źródło osi: {source}.\nWpis użytkownika — do sprawdzenia.'
        if used is None: return 'Dokładna granica zostanie odczytana przy sprawdzeniu danych.'
        origin = 'z osi' if self.from_axis else 'wpis użytkownika'
        return f'Źródło osi: {source}.\nDo obliczeń: {used!r} m ({origin}).\nWidok do 2 miejsc — może być zaokrąglony.'


def user_message(message):
    """Terminology adapter; retain original engine records and technical codes."""
    forms = {'pikietażu':'kilometrażu','pikietaż':'kilometraż','pikietaże':'kilometraże',
             'pikietowania':'kilometrażu','pikietowanie':'kilometraż',
             'pikieta':'kilometraż','pikietę':'kilometraż','pikiety':'kilometrażu',
             'pikiecie':'kilometrażu','pikietą':'kilometrażem',
             'pikiet':'przekrojów','pikietami':'przekrojami'}
    def word(match):
        old = match[0];new = forms[old.lower()]
        return new.capitalize() if old[0].isupper() else new
    return re.sub(r'\b('+ '|'.join(forms)+r')\b',word,str(message),flags=re.IGNORECASE)


@dataclass(frozen=True)
class SectionRequest:
    axis_path: str
    axis_index: int
    measurement_path: str
    measurement_index: int
    reference_path: str
    reference_index: int
    start: str = ''
    end: str = ''
    step: str = '25'
    mode: str = 'full_chainage'
    include_vertices: bool = False
    t_min: str = ''
    t_max: str = ''


def number(text, label):
    try:
        text = text.strip()
        if not re.fullmatch(r'[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?',text):
            raise ValueError
        value = float(text.replace(',', '.'))
    except (ValueError, AttributeError) as exc:
        raise ValueError(f'{label}: wpisz liczbę w metrach, np. 112,08; bez zapisu km+metry i separatorów tysięcy.') from exc
    if not isfinite(value):
        raise ValueError(f'{label}: wymagana skończona liczba.')
    return value


def axis_side_limits(left, right):
    """Convert GUI distances from the axis to the signed engine request."""
    if not left.strip() and not right.strip():
        return '', ''
    if not left.strip() or not right.strip():
        raise ValueError('Podaj obie granice od osi: lewą i prawą, albo pozostaw oba pola puste.')
    lo = number(left, 'Lewa granica od osi')
    hi = number(right, 'Prawa granica od osi')
    if lo < 0 or hi < 0:
        raise ValueError('Granice od osi podaj jako nieujemne odległości w metrach, bez minusa.')
    if lo + hi == 0:
        raise ValueError('Co najmniej jedna granica od osi musi być większa od zera.')
    return repr(-lo), repr(hi)


@dataclass(frozen=True)
class PreparedSections:
    axis: object
    measurement: object
    reference: object
    settings: dict

    def calculate(self):
        return run_earthworks(self.axis, self.measurement, self.reference, **self.settings)


def prepare_sections(request):
    if not all((request.axis_path, request.measurement_path, request.reference_path)):
        raise ValueError('Wybierz plik osi, pomiar oraz teren odniesienia.')
    step = number(request.step, 'Krok przekrojów')
    if step <= 0:
        raise ValueError('Krok przekrojów musi być dodatni.')
    window = None
    if request.t_min.strip() or request.t_max.strip():
        window = number(request.t_min, 'Minimalny domiar'), number(request.t_max, 'Maksymalny domiar')
        if window[1] <= window[0]:
            raise ValueError('Maksymalny domiar musi być większy od minimalnego domiaru.')
    axis = load_alignment(request.axis_path, index=request.axis_index)
    start = number(request.start, 'Początek kilometrażu') if request.start.strip() else axis.info.station_start
    end = number(request.end, 'Koniec kilometrażu') if request.end.strip() else axis.station_end
    # Validate range and supported characteristic frames using existing API.
    generate_sections(axis, start, end, step, mode=request.mode, include_vertices=request.include_vertices)
    measurement = load(request.measurement_path, index=request.measurement_index)
    reference = load(request.reference_path, index=request.reference_index)
    if measurement.unit not in ('meter','metre','m') or reference.unit not in ('meter','metre','m'):
        raise ValueError('Oba modele muszą mieć jawne jednostki w metrach.')
    return PreparedSections(axis, measurement, reference, dict(start=start, end=end, step=step,
        mode=request.mode, include_vertices=request.include_vertices, t_range=window))


class SectionUIState:
    def __init__(self):
        self.revision = 0
        self.prepared = None
        self.run = None
        self.selected = None

    def invalidate(self):
        self.revision += 1
        self.prepared = self.run = self.selected = None

    def set_prepared(self, value, revision):
        if revision != self.revision:
            return False
        self.prepared = value
        self.run = self.selected = None
        return True

    def set_result(self, value, revision):
        if revision != self.revision or self.prepared is None:
            return False
        self.run = value
        self.selected = 0 if value.sections else None
        return True

    def select(self, index):
        if self.run is None or not 0 <= index < len(self.run.sections):
            raise ValueError('Brak aktualnego przekroju o tym indeksie.')
        self.selected = index

    @property
    def section(self):
        return None if self.run is None or self.selected is None else self.run.sections[self.selected]


SOURCE_NOTICE_SUFFIXES = frozenset((
    'uncovered_ranges','no_intersection','point_contact','height_agreement',
    'unit_vector_normalized','near_line_vertices',
    'profile_sampling_checked',
))


def diagnostic_level(notice):
    """Presentation only. Engine diagnostics and classifications are unchanged.

    Raw profile coverage is technical context; interpretation is expressed by
    explicit missing/bridge/extrapolation/incomplete diagnostics of comparison.
    """
    code = getattr(notice,'diagnostic',notice).code
    return 'source' if code.startswith('stationing:') or code.rsplit(':',1)[-1] in SOURCE_NOTICE_SUFFIXES else 'alert'


def diagnostic_groups(notices, level=None):
    """Unique technical records with multiplicity; never mutate source tuples."""
    counts = {}
    for item in notices:
        if level is not None and diagnostic_level(item) != level: continue
        notice = getattr(item,'diagnostic',item)
        key = (getattr(item,'station',None),notice.code,getattr(notice,'message',''))
        counts[key] = counts.get(key,0)+1
    return tuple((*key,count) for key,count in counts.items())


def diagnostic_summary(notices, *, include_stations=False):
    labels = []
    groups = diagnostic_groups(notices,'alert')
    for station,code,message,count in groups:
        if code == 'comparison_incomplete' and any(s == station and c != code for s,c,_,_ in groups): continue
        label = None
        for token,title in [('missing_measurement','Brak pomiaru'),('extrapolated_','Ekstrapolacja odniesienia'),
            ('hole_bridged','Luka połączona'),('disconnected_measurement','Rozłączne części'),
            ('reference_missing','Brak odniesienia'),('extrapolation_unavailable','Brak podpory spadku'),
            ('unresolved_gap','Nierozpoznana przerwa'),('gap_topology_unavailable','Nierozpoznana przerwa'),
            ('empty_measurement_range','Brak odcinka pomiaru'),('comparison_incomplete','Niepełne porównanie'),
            ('profile_replaced','Profil zastępczy'),('replacement_not_found','Brak profilu zastępczego'),
            ('degenerate_profile','Zdegenerowany profil'),
            ('profile_failed','Błąd profilu'),('comparison_failed','Błąd porównania')]:
            if token in code:
                label = title
                break
        label = label or user_message(message)
        if include_stations and station is not None:
            same = {s for s,_,_,_ in groups if s is not None and format_chainage(s)==format_chainage(station)}
            exact = f'; dokładnie {station!r} m' if len(same)>1 else ''
            label += f' (przekrój {format_chainage(station)}{exact})'
        if label not in labels: labels.append(label)
    return '; '.join(labels) or '—'


def source_summary(notices):
    count = len(diagnostic_groups(notices,'source'))
    return f'Informacje źródłowe: {count} rodzajów' if count else '—'


def format_volume(value, *, signed=False):
    if value is None: return '—'
    text = f'{value:,.3f}'.replace(',',' ').replace('.',',').replace('-','−')
    return '+'+text if signed and value > 0 else text


def section_status(section):
    base = {'valid':'Poprawny', 'measurement_missing':'Brak pomiaru — pola 0',
            'measurement_disconnected':'Rozłączne części', 'incomplete':'Niepełny', 'error':'Błąd'}[section.status]
    if section.status == 'valid' and section.areas.cut_area == section.areas.fill_area == 0:
        base = 'Poprawny — pola 0'
    extra = diagnostic_summary(section.diagnostics)
    labels = [label for label in extra.split('; ') if label != '—' and label not in base]
    return '; '.join((base,*labels))


def display_number(value):
    return '—' if value is None else f'{value:.3f}'


def table_values(run, index):
    section = run.sections[index]
    comparison = section.comparison
    interval = run.table.rows[index].interval if run.table else None
    areas_source = section.areas if getattr(section,'areas',None) is not None else comparison
    areas = (areas_source.cut_area,areas_source.fill_area) if areas_source else (None,None)
    return (format_chainage(section.station), *(display_number(x) for x in areas),
            *(display_number(getattr(interval, key)) if interval else '—' for key in
              ('distance','mean_cut_area','mean_fill_area','cut_volume','fill_volume')),
            section_status(section), diagnostic_summary(interval.diagnostics,include_stations=True) if interval else '—')
