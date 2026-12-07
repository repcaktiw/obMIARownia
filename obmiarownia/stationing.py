"""Plan frames for lines, circular arcs and clothoids, independent of TIN/GUI.

Coordinates and unit vectors use E,N. Positive offset is to the right along
increasing chainage: point(t) = center_en + t * normal_en. No profile heights,
TIN intersections, areas or volumes are evaluated here.
"""
from dataclasses import dataclass, replace
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, localcontext
from enum import Enum
from math import hypot, isfinite

from .alignment import Alignment, ArcSegment, ClothoidSegment, ReadNotice


MERGE_TOLERANCE_M = 1e-6
# Locating a frame at a joint is stricter than accepting imported station gaps.
JOINT_TOLERANCE_M = 1e-6
BISECTOR_MIN_NORM = 1e-12  # dimensionless; do not normalize an almost-zero sum
MAX_CANDIDATES = 100_000  # explicit resource bound; never truncate a result


class StationingError(ValueError):
    """Invalid sampling settings or an ambiguous/unavailable plan frame."""


class StationMode(str, Enum):
    FULL_CHAINAGE = 'full_chainage'
    FROM_START = 'from_start'


@dataclass(frozen=True)
class StationReason:
    kind: str
    source_station: float
    segment_index: int | None = None


@dataclass(frozen=True)
class Station:
    value: float
    reasons: tuple[StationReason, ...]


@dataclass(frozen=True)
class SectionFrame:
    """E/N frame: normal_en points RIGHT along increasing station.

    P = center_en + offset * normal_en; negative offset is physical left.
    This supersedes the historical left-positive reference data convention.
    """
    station: float
    geometry_station: float
    center_en: tuple[float, float]
    tangent_en: tuple[float, float]
    normal_en: tuple[float, float]
    segment_indices: tuple[int, ...]
    reasons: tuple[StationReason, ...]
    notices: tuple[ReadNotice, ...]


@dataclass(frozen=True)
class SectionLayout:
    sections: tuple[SectionFrame, ...]
    merge_tolerance_m: float
    notices: tuple[ReadNotice, ...]  # includes the original importer diagnostics


def _finite(value, label):
    if isinstance(value, bool):
        raise StationingError(f'{label}: wymagana liczba, nie wartość logiczna.')
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise StationingError(f'{label}: wymagana liczba.') from exc
    if not isfinite(number):
        raise StationingError(f'{label}: wymagana skończona liczba.')
    return number


def _axis(axis):
    if not isinstance(axis, Alignment) or not axis.segments:
        raise StationingError('Wymagana niepusta oś odczytana przez load_alignment.')
    if not isfinite(axis.station_end) or axis.station_end <= axis.info.station_start:
        raise StationingError('Nieprawidłowy zakres pikietażu osi.')


def _station(axis, value):
    station = _finite(value, 'Pikieta')
    if not axis.info.station_start <= station <= axis.station_end:
        raise StationingError(
            f'Pikieta {station:.17g} poza zakresem osi '
            f'[{axis.info.station_start:.17g}, {axis.station_end:.17g}].')
    return station


def _settings(axis, start, end, step, mode):
    _axis(axis)
    start, end = _station(axis, start), _station(axis, end)
    if end <= start:
        raise StationingError('Koniec zakresu musi być większy od początku.')
    step = _finite(step, 'Krok')
    if step <= 0:
        raise StationingError('Krok musi być dodatni.')
    try:
        mode = StationMode(mode)
    except (ValueError, TypeError) as exc:
        raise StationingError('Nieznany tryb pikietowania: wybierz full_chainage albo from_start.') from exc
    return start, end, step, mode


def _merge_tolerance(start, end, step):
    # Keep intentionally small regular steps and distinct range boundaries.
    return min(MERGE_TOLERANCE_M, step / 4, (end - start) / 4)


def generate_stations(axis: Alignment, start: float, end: float, step: float, *,
                      mode: StationMode | str = StationMode.FULL_CHAINAGE,
                      include_vertices: bool = False) -> tuple[Station, ...]:
    """Sorted stations, inclusive range endpoints and traceable addition reasons.

    FULL_CHAINAGE uses multiples of step relative to station zero, FROM_START
    uses start + k*step. Only candidates inside the exact requested interval
    participate. Route vertices are optional; profiles are never selected.
    """
    start, end, step, mode = _settings(axis, start, end, step, mode)
    if type(include_vertices) is not bool:
        raise StationingError('include_vertices musi być wartością logiczną.')
    candidates = [(start, 0, StationReason('range_start', start)),
                  (end, 0, StationReason('range_end', end))]
    a, b, h = (Decimal(str(value)) for value in (start, end, step))
    # Enough precision even for a very large origin and a tiny positive step.
    # Do not repeatedly add a float step and do not round to display precision.
    with localcontext() as context:
        context.prec = 80 + 2 * max(abs(value.adjusted()) for value in (a, b, h))
        origin = Decimal(0) if mode == StationMode.FULL_CHAINAGE else a
        first = int(((a-origin)/h).to_integral_value(rounding=ROUND_CEILING))
        last = int(((b-origin)/h).to_integral_value(rounding=ROUND_FLOOR))
        if last-first+1+2 > MAX_CANDIDATES:
            raise StationingError(f'Liczba kandydatów pikiet przekracza limit {MAX_CANDIDATES}; zwiększ krok lub podziel zakres.')
        previous = None
        for k in range(first, last+1):
            value = float(origin + k*h)
            if previous is not None and value <= previous:
                raise StationingError('Krok nie rozróżnia kolejnych pikiet w precyzji float64.')
            previous = value
            candidates.append((value, 3, StationReason('regular', value)))
    if include_vertices:
        for value, kind in [(axis.info.station_start, 'alignment_start'),
                            (axis.station_end, 'alignment_end')]:
            if start <= value <= end:
                candidates.append((value, 1, StationReason(kind, value)))
        for segment in axis.segments:
            for value, kind, priority in [(segment.station_start, 'segment_start', 2),
                                           (segment.station_end, 'segment_end', 1)]:
                if start <= value <= end:
                    candidates.append((value, priority, StationReason(kind, value, segment.index)))
                    if isinstance(segment, ArcSegment):
                        curve_kind = 'curve_start' if kind == 'segment_start' else 'curve_end'
                        candidates.append((value, priority, StationReason(curve_kind, value, segment.index)))
                    if isinstance(segment, ClothoidSegment):
                        spiral_kind = 'spiral_start' if kind == 'segment_start' else 'spiral_end'
                        candidates.append((value, priority, StationReason(spiral_kind, value, segment.index)))
        if len(candidates) > MAX_CANDIDATES:
            raise StationingError(f'Liczba kandydatów pikiet przekracza limit {MAX_CANDIDATES}.')
    candidates.sort(key=lambda item: (item[0], item[1]))
    tolerance = _merge_tolerance(start, end, step)
    groups = []
    for candidate in candidates:
        # Bound group diameter, not just adjacent gaps: no transitive drift.
        if not groups or candidate[0]-groups[-1][0][0] > tolerance:
            groups.append([candidate])
        else:
            groups[-1].append(candidate)
    stations = []
    for group in groups:
        selected = min(group, key=lambda item: (item[1], item[0]))
        reasons = tuple(dict.fromkeys(item[2] for item in group))
        stations.append(Station(selected[0], reasons))
    return tuple(stations)


def locate_section(axis: Alignment, station: float) -> SectionFrame:
    """Plan center and right normal; use the incoming endpoint at a joint.

    Numeric matching within JOINT_TOLERANCE_M is reported via geometry_station
    and notices, without changing station or either source segment. At a joint
    the tangent is the normalized sum of incoming/outgoing unit tangents.
    """
    _axis(axis)
    station = _station(axis, station)
    notices = list(axis.notices)
    reason = (StationReason('requested', station),)

    def frame(center, tangent, indices, geometry_station=station):
        return SectionFrame(station, geometry_station, center, tangent,
                            (tangent[1], -tangent[0]), indices, reason, tuple(notices))

    first, last = axis.segments[0], axis.segments[-1]
    for boundary, value, point, segment in [
            (axis.info.station_start, first.station_start, first.start, first),
            (axis.station_end, last.station_end, last.end, last)]:
        if station == boundary:
            if station != value:
                notices.append(ReadNotice('station_matched_to_endpoint',
                    'Koniec zakresu osi przyjęto ze źródłowego końca prostej; zachowano oba pikietaże.',
                    segment.index, station-value))
            tangent = segment.tangent_start_en if point is segment.start else segment.tangent_end_en
            return frame((point.e, point.n), tangent, (segment.index,), value)
    joints = [(left, right) for left, right in zip(axis.segments, axis.segments[1:])
              if min(abs(station-left.station_end), abs(station-right.station_start)) <= JOINT_TOLERANCE_M]
    if len(joints) > 1:
        raise StationingError('Pikieta pasuje w tolerancji do wielu styków; położenie przekroju jest niejednoznaczne.')
    if joints:
        left, right = joints[0]
        u, v = left.tangent_end_en, right.tangent_start_en
        summed = (u[0]+v[0], u[1]+v[1])
        norm = hypot(*summed)
        if norm <= BISECTOR_MIN_NORM:
            raise StationingError('Niejednoznaczna dwusieczna: styczne mają przeciwne lub numerycznie przeciwne kierunki.')
        tangent = (summed[0]/norm, summed[1]/norm)
        gap = hypot(left.end.e-right.start.e, left.end.n-right.start.n)
        if gap:
            notices.append(ReadNotice('joint_endpoint_choice',
                'Punkt przekroju na styku przyjęto z końca segmentu dochodzącego; nie scalono geometrii źródłowej.', left.index, gap))
        if station != left.station_end:
            notices.append(ReadNotice('station_matched_to_joint',
                f'Pikietę {station:.17g} dopasowano numerycznie do styku {left.station_end:.17g}; zachowano obie wartości.',
                left.index, station-left.station_end))
        return frame((left.end.e, left.end.n), tangent, (left.index, right.index), left.station_end)
    segments = [segment for segment in axis.segments
                if segment.station_start <= station <= segment.station_end]
    if len(segments) > 1:
        raise StationingError('Pikieta należy do wielu segmentów poza jednoznacznym stykiem '
                             f'(nakładanie pikietażu, segmenty {[s.index for s in segments]}).')
    if segments:
        segment = segments[0]
        distance = segment.length if station == segment.station_end else station-segment.station_start
        return frame(segment.position_en_at(distance), segment.tangent_en_at(distance), (segment.index,))
    # An importer-accepted tiny offset at an outer axis endpoint, not extrapolation.
    for value, point, segment in [(first.station_start, first.start, first),
                                   (last.station_end, last.end, last)]:
        if abs(station-value) <= JOINT_TOLERANCE_M:
            notices.append(ReadNotice('station_matched_to_endpoint',
                'Punkt przyjęto ze źródłowego końca osi w granicy tolerancji; bez ekstrapolacji.',
                segment.index, station-value))
            tangent = segment.tangent_start_en if point is segment.start else segment.tangent_end_en
            return frame((point.e, point.n), tangent, (segment.index,), value)
    gaps = [(left.station_end, right.station_start) for left, right in zip(axis.segments, axis.segments[1:])
            if left.station_end < station < right.station_start]
    detail = f' Luka pikietażu {gaps}; bez interpolacji lub ekstrapolacji.' if gaps else ''
    raise StationingError('Pikieta nie ma położenia w geometrii osi.'+detail)


def generate_sections(axis: Alignment, start: float, end: float, step: float, *,
                      mode: StationMode | str = StationMode.FULL_CHAINAGE,
                      include_vertices: bool = False) -> SectionLayout:
    """Generate immutable plan frames and retain all source/matching diagnostics."""
    stations = generate_stations(axis, start, end, step, mode=mode, include_vertices=include_vertices)
    frames = []
    for mark in stations:
        frame = locate_section(axis, mark.value)
        notices = list(frame.notices)
        delta = max(abs(reason.source_station-mark.value) for reason in mark.reasons)
        if delta:
            notices.append(ReadNotice('stations_merged',
                f'Pikieta {mark.value:.17g} łączy numerycznie równoważne źródła; wartości są w reasons.', delta_m=delta))
        frames.append(replace(frame, reasons=mark.reasons, notices=tuple(notices)))
    notices = tuple(dict.fromkeys(notice for frame in frames for notice in frame.notices))
    return SectionLayout(tuple(frames), _merge_tolerance(float(start), float(end), float(step)), notices)
