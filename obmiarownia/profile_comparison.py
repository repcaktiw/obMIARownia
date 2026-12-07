"""Closed cut/fill regions between two source profiles, in t,H metres.

Fill is measurement above reference; cut is measurement below reference.
Only topologically proven interior holes are bridged. Exterior reference ends
extend at the slope of their last available source span, clipped to measured
domains. Measurement components are never joined by this extrapolation.
"""
from dataclasses import dataclass
from math import fsum, isfinite

from .earthworks_table import MISSING_MEASUREMENT, SectionAreas, SectionDiagnostic
from .terrain_profile import (
    ProfileGap, ProfilePoint, ProfileSpan, TerrainProfile, ProfileGeometryError,
)


class ProfileComparisonError(ProfileGeometryError):
    """Incompatible profiles or an incomplete result requested for the table."""


@dataclass(frozen=True)
class GapTreatment:
    role: str
    gap: ProfileGap
    action: str  # bridged / excluded / unresolved


@dataclass(frozen=True)
class UncomparedRange:
    t_start: float
    t_end: float
    reason: str


@dataclass(frozen=True)
class ComparedSpan:
    """Clipped geometry plus the exact source span (including its provenance)."""
    start: tuple[float, float]
    end: tuple[float, float]
    source_span: ProfileSpan

    @property
    def origin(self):
        return self.source_span.origin


@dataclass(frozen=True)
class EarthworksRegion:
    kind: str  # cut / fill
    vertices: tuple[tuple[float, float], ...]  # explicitly closed ring, t,H
    area: float  # m²
    measurement_spans: tuple[ComparedSpan, ...]
    reference_spans: tuple[ComparedSpan, ...]


@dataclass(frozen=True)
class ReferenceExtension:
    side: str  # left=min(t), right=max(t); physical sides for a SectionFrame
    span: ProfileSpan  # origin=reference_extrapolation, no source TIN face
    anchor: ProfilePoint
    slope: float  # dH/dt, m/m
    source_span: ProfileSpan  # actual reference span supplying the slope


@dataclass(frozen=True)
class ProfileComparison:
    measurement: TerrainProfile
    reference: TerrainProfile
    measurement_spans: tuple[ProfileSpan, ...]
    reference_spans: tuple[ProfileSpan, ...]
    measurement_ranges: tuple[tuple[float, float], ...]
    compared_ranges: tuple[tuple[float, float], ...]
    gap_treatments: tuple[GapTreatment, ...]
    uncompared_ranges: tuple[UncomparedRange, ...]
    intersection_points: tuple[tuple[float, float], ...]
    coincident_ranges: tuple[tuple[float, float], ...]
    regions: tuple[EarthworksRegion, ...]
    cut_area: float
    fill_area: float
    measurement_missing: bool
    complete: bool
    diagnostics: tuple[SectionDiagnostic, ...]
    reference_extensions: tuple[ReferenceExtension, ...] = ()

    def to_section_areas(self, station: float | None = None) -> SectionAreas:
        """Transfer complete areas/diagnostics; never pass partial areas silently.

        A SectionFrame supplies the station when no explicit station is given.
        If both are supplied, they must agree exactly (no restationing).
        """
        if not self.complete:
            raise ProfileComparisonError('Niepełne pola przekroju: wymagana decyzja o brakach przed przekazaniem do tabeli.')
        frame = self.measurement.frame
        if station is None:
            if frame is None:
                raise ProfileComparisonError('Dla SectionLine trzeba jawnie podać pikietę [m].')
            station = frame.station
        station = _finite(station, 'Pikieta [m]')
        if frame is not None and station != frame.station:
            raise ProfileComparisonError('Pikieta nie zgadza się z SectionFrame pomiaru.')
        return SectionAreas(station, self.cut_area, self.fill_area,
                            self.diagnostics, self.measurement_missing)


def _finite(value, label):
    if isinstance(value, bool):
        raise ProfileComparisonError(f'{label}: wymagana skończona liczba.')
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ProfileComparisonError(f'{label}: wymagana skończona liczba.') from exc
    if not isfinite(number):
        raise ProfileComparisonError(f'{label}: wymagana skończona liczba.')
    return number


def _source_spans(profile):
    if not isinstance(profile, TerrainProfile):
        raise ProfileComparisonError('Wymagany wynik TerrainProfile z intersect_tin.')
    if profile.source.unit not in ('meter', 'metre', 'm'):
        raise ProfileComparisonError('Wymagane profile w metrach.')
    spans = tuple(s for f in profile.fragments for s in f.spans)
    previous = None
    for span in spans:
        if not all(isfinite(x) for x in (span.start.t, span.end.t, span.start.h, span.end.h)):
            raise ProfileComparisonError('Nieskończone lub NaN współrzędne profilu.')
        if span.end.t <= span.start.t or (previous is not None and span.start.t < previous):
            raise ProfileComparisonError('Odcinki profilu muszą być uporządkowane, dodatnie i nienakładające się.')
        previous = span.end.t
    return spans


def _ranges(intervals):
    result = []
    for lo, hi in intervals:
        if result and lo == result[-1][1]:
            result[-1] = (result[-1][0], hi)
        else:
            result.append((lo, hi))
    return tuple(result)


def _prepare(profile, spans, role, interest, diagnostics):
    by_end = {s.end.t: s for s in spans}
    by_start = {s.start.t: s for s in spans}
    added, treatments = [], []
    for gap in profile.gaps:
        if not any(max(lo, gap.t_start) < min(hi, gap.t_end) for lo, hi in interest):
            continue
        if role == 'reference' and (not spans or gap.t_end <= spans[0].start.t
                                   or gap.t_start >= spans[-1].end.t):
            # Exterior ends have a separate slope-based rule, not hole filling.
            continue
        if gap.kind == 'internal_hole' and gap.t_start in by_end and gap.t_end in by_start:
            added.append(ProfileSpan(by_end[gap.t_start].end, by_start[gap.t_end].start,
                                     (), origin='gap_bridge'))
            action, code = 'bridged', 'hole_bridged'
            message = 'Zamkniętą dziurę połączono prostą; odcinek ma origin=gap_bridge.'
        elif gap.kind == 'disconnected' and role == 'measurement':
            action, code = 'excluded', 'disconnected_measurement'
            message = 'Przerwa między rozłącznymi częściami pomiaru: bez łączenia i bez pola na przerwie.'
        else:
            action, code = 'unresolved', 'unresolved_gap'
            message = 'Nie uzupełniono przerwy; brak potwierdzonej reguły lub jednoznacznej topologii.'
        treatments.append(GapTreatment(role, gap, action))
        diagnostics.append(SectionDiagnostic(f'{role}:{code}',
            f'{role}, domiar=[{gap.t_start:.17g}, {gap.t_end:.17g}] m: {message}'))
    return tuple(sorted((*spans, *added), key=lambda s: s.start.t)), tuple(treatments)


def _height(span, t):
    if t == span.start.t:
        return span.start.h
    if t == span.end.t:
        return span.end.h
    return _finite(span.start.h + (t-span.start.t)/(span.end.t-span.start.t)
                   * (span.end.h-span.start.h), 'Interpolacja H [m]')


def _extend_reference(prepared, source, domain, diagnostics):
    """Extrapolate only exterior ends, retaining the exact slope support.

    Each new span lies within one measured domain: never draw a synthetic
    reference line through a gap between disconnected measurement components.
    Unknown interior reference gaps are not extrapolated across.
    """
    if not domain:
        return prepared, ()
    if not source:
        diagnostics.append(SectionDiagnostic('reference:extrapolation_unavailable',
            'Brak odcinka odniesienia o dodatniej długości: nie można wyznaczyć spadku '
            'do ekstrapolacji. Sam punkt lub brak danych nie wystarcza.'))
        return prepared, ()
    extensions = []
    for side, support, anchor, bounds in (
        ('left', source[0], source[0].start, (domain[0][0], source[0].start.t)),
        ('right', source[-1], source[-1].end, (source[-1].end.t, domain[-1][1])),
    ):
        ranges = [(max(lo, bounds[0]), min(hi, bounds[1])) for lo, hi in domain
                  if max(lo, bounds[0]) < min(hi, bounds[1])]
        if not ranges:
            continue
        try:
            length = _finite(support.end.t-support.start.t, 'Długość podpory ekstrapolacji')
            slope = _finite((support.end.h-support.start.h)/length, 'Spadek odniesienia dH/dt')

            def point(t):
                if t == anchor.t:
                    return anchor
                h = _finite(anchor.h+slope*(t-anchor.t), 'Ekstrapolowana rzędna odniesienia')
                return ProfilePoint(t, h, (), -1)

            side_extensions = tuple(ReferenceExtension(side,
                ProfileSpan(point(lo), point(hi), (), origin='reference_extrapolation'),
                anchor, slope, support) for lo, hi in ranges)
        except ProfileComparisonError as exc:
            diagnostics.append(SectionDiagnostic('reference:extrapolation_unavailable',
                f'Strona {side}: nie można wiarygodnie wyznaczyć ekstrapolacji: {exc}'))
            continue
        extensions.extend(side_extensions)
        for extension in side_extensions:
            span = extension.span
            diagnostics.append(SectionDiagnostic(f'reference:extrapolated_{side}',
                f'Ekstrapolacja odniesienia do {"mniejszych" if side == "left" else "większych"} domiarów, '
                f'domiar=[{span.start.t:.17g}, {span.end.t:.17g}] m, '
                f'spadek [m/m]={slope:.17g}; osobna geometria reference_extrapolation.'))
    return tuple(sorted((*prepared, *(e.span for e in extensions)), key=lambda s: s.start.t)), tuple(extensions)


@dataclass(frozen=True)
class _Cell:
    kind: str
    measurement: ComparedSpan
    reference: ComparedSpan
    area: float


def _cell(lo, hi, m0, m1, r0, r1, m, r):
    d0, d1 = _finite(m0-r0, 'Różnica H'), _finite(m1-r1, 'Różnica H')
    kind = 'fill' if d0 > 0 or d1 > 0 else 'cut'
    area = _finite(((abs(d0)/2)+(abs(d1)/2))*(hi-lo), 'Pole [m²]')
    if area == 0:
        raise ProfileComparisonError('Niezerowy obszar nie jest rozróżnialny w precyzji float64.')
    return _Cell(kind, ComparedSpan((lo, m0), (hi, m1), m),
                 ComparedSpan((lo, r0), (hi, r1), r), area)


def _regions(cells):
    groups = []
    for cell in cells:
        if (groups and groups[-1][-1].kind == cell.kind
                and groups[-1][-1].measurement.end == cell.measurement.start
                and groups[-1][-1].reference.end == cell.reference.start
                and cell.measurement.start != cell.reference.start):
            groups[-1].append(cell)
        else:
            groups.append([cell])
    regions = []
    for group in groups:
        m = tuple(cell.measurement for cell in group)
        r = tuple(cell.reference for cell in group)
        points = []
        for point in (m[0].start, *(s.end for s in m), r[-1].end, *(s.start for s in reversed(r))):
            if not points or point != points[-1]:
                points.append(point)
        if points[-1] != points[0]:
            points.append(points[0])
        regions.append(EarthworksRegion(group[0].kind, tuple(points),
                                        _sum(c.area for c in group), m, r))
    return tuple(regions)


def _sum(values):
    try:
        return _finite(fsum(values), 'Suma pól [m²]')
    except OverflowError as exc:
        raise ProfileComparisonError('Suma pól przekracza zakres float64.') from exc


def compare_profiles(measurement: TerrainProfile, reference: TerrainProfile, *,
                     t_range: tuple[float, float] | None = None) -> ProfileComparison:
    """Compare a common section; positive differences are fill, negative cut.

    Range defaults to the measured spans, never an arbitrary section width.
    An explicit range clips that domain. Close vertically at each boundary.
    Equality uses exact float values; no tolerance discards small real areas.
    Preserve contacts/coincidence, source spans and every bridge's provenance.
    Reference exterior ends extend to measured boundaries at their source end
    slopes, with separate provenance and diagnostics. Missing slope support or
    unresolved interior coverage gives complete=False and blocks the table.
    Completely absent measurement still gives explicit missing zero areas.
    """
    m, r = _source_spans(measurement), _source_spans(reference)
    if measurement.line != reference.line:
        raise ProfileComparisonError('Profile muszą mieć identyczny środek i kierunek E/N; bez transformacji lub odwracania domiarów.')
    if (measurement.frame is not None and reference.frame is not None
            and measurement.frame.station != reference.frame.station):
        raise ProfileComparisonError('Profile pochodzą z różnych pikiet.')
    window = None
    if t_range is not None:
        try:
            lo, hi = t_range
        except (ValueError, TypeError) as exc:
            raise ProfileComparisonError('Zakres domiarów wymaga dwóch liczb.') from exc
        window = _finite(lo, 'Minimalny domiar'), _finite(hi, 'Maksymalny domiar')
        if window[1] <= window[0]:
            raise ProfileComparisonError('Zakres domiarów musi być rosnący.')
    diagnostics = [SectionDiagnostic(f'{role}:{n.code}', n.message)
                   for role, p in (('measurement', measurement), ('reference', reference)) for n in p.notices]
    hull = ((m[0].start.t, m[-1].end.t),) if m else ()
    if window and hull:
        lo, hi = max(hull[0][0], window[0]), min(hull[0][1], window[1])
        hull = ((lo, hi),) if lo < hi else ()
    m, mt = _prepare(measurement, m, 'measurement', hull, diagnostics)
    domain = _ranges((max(s.start.t, window[0]) if window else s.start.t,
                      min(s.end.t, window[1]) if window else s.end.t)
                     for s in m if window is None or max(s.start.t, window[0]) < min(s.end.t, window[1]))
    reference_source = r
    r, rt = _prepare(reference, r, 'reference', domain, diagnostics)
    r, extensions = _extend_reference(r, reference_source, domain, diagnostics)
    cells, coverage, coincident, contacts = [], [], [], set()
    i = j = 0
    while i < len(m) and j < len(r):
        a, b = m[i], r[j]
        lo, hi = max(a.start.t, b.start.t), min(a.end.t, b.end.t)
        if window:
            lo, hi = max(lo, window[0]), min(hi, window[1])
        if lo == hi and _height(a, lo) == _height(b, lo):
            contacts.add((lo, _height(a, lo)))
        if lo < hi:
            coverage.append((lo, hi))
            m0, m1, r0, r1 = _height(a, lo), _height(a, hi), _height(b, lo), _height(b, hi)
            d0, d1 = _finite(m0-r0, 'Różnica H'), _finite(m1-r1, 'Różnica H')
            if d0 == d1 == 0:
                coincident.append((lo, hi))
            else:
                if d0 == 0: contacts.add((lo, m0))
                if d1 == 0: contacts.add((hi, m1))
                if d0 < 0 < d1 or d1 < 0 < d0:
                    # Scaling avoids overflow in |d0|+|d1|.
                    scale = max(abs(d0), abs(d1))
                    fraction = (abs(d0)/scale)/(abs(d0)/scale+abs(d1)/scale)
                    root = lo+(hi-lo)*fraction
                    if not lo < root < hi:
                        raise ProfileComparisonError('Nie można rozróżnić punktu przecięcia w float64.')
                    h = _height(a, root)
                    contacts.add((root, h))
                    cells.extend((_cell(lo, root, m0, h, r0, h, a, b),
                                  _cell(root, hi, h, m1, h, r1, a, b)))
                else:
                    cells.append(_cell(lo, hi, m0, m1, r0, r1, a, b))
        if a.end.t <= b.end.t: i += 1
        else: j += 1
    covered, equal = _ranges(coverage), _ranges(coincident)
    missing_ranges = []
    for lo, hi in domain:
        cursor = lo
        for start, end in covered:
            if end <= cursor or start >= hi: continue
            if start > cursor:
                missing_ranges.append(UncomparedRange(cursor, start, 'reference_missing'))
            cursor = max(cursor, min(end, hi))
        if cursor < hi:
            missing_ranges.append(UncomparedRange(cursor, hi, 'reference_missing'))
    if missing_ranges:
        diagnostics.append(SectionDiagnostic('reference_missing',
            'Brak wymaganego pokrycia odniesienia w części pomiaru mimo obsługi jego skrajów: '
            'pola są częściowe; sprawdź podporę spadku lub wewnętrzne przerwy.'))
    missing = not domain and not measurement.isolated_points
    # An explicit range outside an existing measured profile is an empty
    # selection, not proof of completely missing measurement.
    if not domain:
        diagnostics.append(SectionDiagnostic(MISSING_MEASUREMENT if missing and not m else 'empty_measurement_range',
            'Całkowity brak pomiaru: pola 0 m².' if missing and not m
            else 'Brak odcinków pomiaru w zakresie; kontakt punktowy lub pusty wybór nie wyznacza pola.'))
        missing = missing and not m
    regions = _regions(cells)
    complete = (bool(domain) and not missing_ranges
                and not any(g.action == 'unresolved' for g in mt)) or missing
    return ProfileComparison(measurement, reference, m, r, domain, covered, mt+rt,
        tuple(missing_ranges), tuple(sorted(p for p in contacts if not any(lo <= p[0] <= hi for lo, hi in equal))),
        equal, regions, _sum(p.area for p in regions if p.kind == 'cut'),
        _sum(p.area for p in regions if p.kind == 'fill'), missing, complete, tuple(diagnostics), extensions)
