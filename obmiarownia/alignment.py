"""LandXML lines, circular arcs and supported clothoids; no profile evaluation.

Independent of the surface reader, GUI and calculation engines. Coordinates
are stored as E/N; a third source ordinate is metadata, not a profile height.
"""
from collections import Counter
from dataclasses import dataclass, replace
from math import atan2, cos, fsum, hypot, inf, isfinite, sin, sqrt, tau
from pathlib import Path
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import iterparse


# Absolute agreement tolerances in metres; never snap or repair source values.
# Accept abs(computed float64 difference) <= tolerance, without a relative margin.
# These import checks are independent of station merging and frame matching.
XY_TOLERANCE_M = 1e-4
LENGTH_TOLERANCE_M = 1e-4
STATION_TOLERANCE_M = 1e-4
# Local numerical domain of the bounded power series, NOT a data tolerance.
MAX_CLOTHOID_PHASE = 1.0
MAX_CLOTHOID_PIECES = 4096  # explicit work bound; never truncate an integral
_NAMESPACES = ('', *(f'http://www.landxml.org/schema/LandXML-1.{i}' for i in (0, 1, 2)))
_METRES = ('meter', 'metre', 'm')


class AlignmentError(ValueError):
    """The input cannot provide an unambiguous supported alignment."""


class UnsupportedAlignmentError(AlignmentError):
    """Metadata can be listed, but the selected geometry/units are unsupported."""


@dataclass(frozen=True)
class MetadataElement:
    tag: str
    attributes: tuple[tuple[str, str], ...]
    text: str
    children: tuple['MetadataElement', ...] = ()


@dataclass(frozen=True)
class UnitsInfo:
    category: str | None
    attributes: tuple[tuple[str, str], ...] = ()

    @property
    def linear_unit(self):
        return dict(self.attributes).get('linearUnit')

    @property
    def elevation_unit(self):
        return dict(self.attributes).get('elevationUnit')


@dataclass(frozen=True)
class ProfileInfo:
    index: int  # within this alignment, not a semantic profile identifier
    name: str
    kind: str  # ProfAlign or ProfSurf
    attributes: tuple[tuple[str, str], ...]
    container_attributes: tuple[tuple[str, str], ...]
    elements: tuple[MetadataElement, ...]

    @property
    def element_counts(self):
        return dict(Counter(element.tag for element in self.elements))


@dataclass(frozen=True)
class AlignmentInfo:
    index: int  # file order; names need not be unique
    name: str
    source: str
    namespace: str
    landxml_version: str | None
    station_start: float
    declared_length: float | None
    attributes: tuple[tuple[str, str], ...]
    units: UnitsInfo
    geometry_types: tuple[str, ...]  # ordered, one entry per CoordGeom child
    profiles: tuple[ProfileInfo, ...]
    station_equations: tuple[MetadataElement, ...]


@dataclass(frozen=True)
class PointEN:
    e: float
    n: float
    source_height: float | None = None


@dataclass(frozen=True)
class LineSegment:
    index: int
    start: PointEN
    end: PointEN
    station_start: float
    length: float
    attributes: tuple[tuple[str, str], ...]
    station_source: str  # file or sequence
    length_source: str  # file or coordinates

    @property
    def station_end(self):
        return self.station_start + self.length

    @property
    def geometric_length(self):
        return hypot(self.end.e - self.start.e, self.end.n - self.start.n)

    @property
    def tangent_en(self):
        length = self.geometric_length
        return ((self.end.e - self.start.e) / length,
                (self.end.n - self.start.n) / length)

    @property
    def tangent_start_en(self):
        return self.tangent_en

    @property
    def tangent_end_en(self):
        return self.tangent_en

    def position_en_at(self, distance: float):
        """Plan point at distance in metres from the segment's station start."""
        _distance_in_segment(self, distance)
        if distance == self.length:
            return self.end.e, self.end.n
        u = self.tangent_en
        return self.start.e + distance*u[0], self.start.n + distance*u[1]

    def tangent_en_at(self, distance: float):
        _distance_in_segment(self, distance)
        return self.tangent_en


@dataclass(frozen=True)
class ArcSegment:
    index: int
    start: PointEN
    end: PointEN
    center: PointEN
    radius: float
    rotation: str  # cw/ccw in the E,N plane
    station_start: float
    length: float
    attributes: tuple[tuple[str, str], ...]
    station_source: str
    length_source: str
    pi: PointEN | None = None  # tangent intersection; NOT a point on the axis
    elements: tuple[MetadataElement, ...] = ()  # all raw Curve children

    @property
    def station_end(self):
        return self.station_start + self.length

    @property
    def direction_sign(self):
        return 1 if self.rotation == 'ccw' else -1

    @property
    def start_angle(self):
        return atan2(self.start.n-self.center.n, self.start.e-self.center.e)

    @property
    def sweep_angle(self):
        end_angle = atan2(self.end.n-self.center.n, self.end.e-self.center.e)
        return ((end_angle-self.start_angle)*self.direction_sign) % tau

    @property
    def geometric_length(self):
        return self.radius*self.sweep_angle

    def _endpoint_tangent(self, point):
        e, n = point.e-self.center.e, point.n-self.center.n
        length = hypot(e, n)
        return -self.direction_sign*n/length, self.direction_sign*e/length

    @property
    def tangent_start_en(self):
        return self._endpoint_tangent(self.start)

    @property
    def tangent_end_en(self):
        return self._endpoint_tangent(self.end)

    def position_en_at(self, distance: float):
        """Raw endpoints; interior C + R*(cos(a),sin(a)), a=a0+sign*d/R."""
        _distance_in_segment(self, distance)
        if distance == 0:
            return self.start.e, self.start.n
        if distance == self.length:
            return self.end.e, self.end.n
        angle = self.start_angle+self.direction_sign*distance/self.radius
        return self.center.e+self.radius*cos(angle), self.center.n+self.radius*sin(angle)

    def tangent_en_at(self, distance: float):
        _distance_in_segment(self, distance)
        if distance == 0:
            return self.tangent_start_en
        if distance == self.length:
            return self.tangent_end_en
        angle = self.start_angle+self.direction_sign*distance/self.radius
        return -self.direction_sign*sin(angle), self.direction_sign*cos(angle)


def _clothoid_series(distance, a, b):
    """Integral on one interval with |a|+|b| <= 1 after t=distance*x."""
    previous, current = 0j, 1+0j
    terms = [current]
    for n in range(1, 81):
        following = (1j*a*current+2j*b*previous)/n
        terms.append(following/(n+1))
        previous, current = current, following
    return distance*complex(fsum(t.real for t in terms), fsum(t.imag for t in terms))


def _clothoid_integral(distance, curvature_start, curvature_rate):
    """Evaluate the original quadratic-phase integral, not a polyline.

    Preserve the old single-series path for its original domain. Otherwise
    split integration into equal power-of-two intervals: at x0=i/n the local
    phase is theta0 + A*u + B*u², A=(a+2*b*x0)/n and B=b/n². A bound on the
    derivative of the phase guarantees |A|+|B| <= 1 for every piece. Rotate
    each integral by exp(i*theta0), then use fsum in the original tangent frame.
    Source segments, stationing and endpoint agreement tolerances are unchanged.
    """
    a = curvature_start*distance
    b = curvature_rate*distance*distance/2
    if not isfinite(a) or not isfinite(b) or not isfinite(a+2*b):
        raise UnsupportedAlignmentError('Nieprawidłowy zakres numeryczny całki klotoidy.')
    if abs(a)+abs(b) <= MAX_CLOTHOID_PHASE:
        return _clothoid_series(distance,a,b)
    derivative_bound=max(abs(a),abs(a+2*b))
    count=1
    while derivative_bound/count+abs(b)/(count*count) > MAX_CLOTHOID_PHASE:
        count*=2
        if count>MAX_CLOTHOID_PIECES:
            raise UnsupportedAlignmentError(
                f'Zakres numeryczny klotoidy wymaga ponad {MAX_CLOTHOID_PIECES} '
                'podprzedziałów całkowania; nie obniżono dokładności.')
    pieces=[]
    for index in range(count):
        x0=index/count
        phase=a*x0+b*x0*x0
        local=_clothoid_series(distance/count,(a+2*b*x0)/count,b/(count*count))
        pieces.append(complex(cos(phase),sin(phase))*local)
    return complex(fsum(z.real for z in pieces),fsum(z.imag for z in pieces))


@dataclass(frozen=True)
class ClothoidSegment:
    index: int
    start: PointEN
    end: PointEN
    pi: PointEN  # defines the entry tangent; not a station or section center
    radius_start: float  # positive radius or +inf (source spelling in attributes)
    radius_end: float
    rotation: str
    station_start: float
    length: float
    attributes: tuple[tuple[str, str], ...]
    station_source: str
    length_source: str
    elements: tuple[MetadataElement, ...] = ()

    @property
    def station_end(self):
        return self.station_start+self.length

    @property
    def geometric_length(self):
        # Clothoid parameter is arc length. Endpoint closure is checked separately.
        return self.length

    @property
    def curvature_start(self):
        return (1 if self.rotation == 'ccw' else -1)/self.radius_start

    @property
    def curvature_end(self):
        return (1 if self.rotation == 'ccw' else -1)/self.radius_end

    @property
    def curvature_rate(self):
        return (self.curvature_end-self.curvature_start)/self.length

    @property
    def tangent_start_en(self):
        e, n = self.pi.e-self.start.e, self.pi.n-self.start.n
        size = hypot(e, n)
        return e/size, n/size

    @property
    def tangent_end_en(self):
        return self.tangent_en_at(self.length)

    def _computed_position_en_at(self, distance):
        offset = _clothoid_integral(distance, self.curvature_start, self.curvature_rate)
        e, n = self.tangent_start_en
        return (self.start.e+e*offset.real-n*offset.imag,
                self.start.n+n*offset.real+e*offset.imag)

    def position_en_at(self, distance: float):
        _distance_in_segment(self, distance)
        if distance == 0:
            return self.start.e, self.start.n
        if distance == self.length:
            return self.end.e, self.end.n
        return self._computed_position_en_at(distance)

    def tangent_en_at(self, distance: float):
        _distance_in_segment(self, distance)
        angle = self.curvature_start*distance+self.curvature_rate*distance*distance/2
        e, n = self.tangent_start_en
        return e*cos(angle)-n*sin(angle), n*cos(angle)+e*sin(angle)


def _distance_in_segment(segment, distance):
    if not isfinite(distance) or not 0 <= distance <= segment.length:
        raise AlignmentError('Odległość musi mieścić się w zakresie długości segmentu.')


@dataclass(frozen=True)
class ReadNotice:
    code: str
    message: str
    segment_index: int | None = None
    delta_m: float | None = None


@dataclass(frozen=True)
class Alignment:
    info: AlignmentInfo
    segments: tuple[LineSegment | ArcSegment | ClothoidSegment, ...]
    notices: tuple[ReadNotice, ...]

    @property
    def length(self):
        if self.info.declared_length is not None:
            return self.info.declared_length
        return self.segments[-1].station_end - self.info.station_start

    @property
    def station_end(self):
        return self.info.station_start + self.length

    @property
    def geometric_length(self):
        return sum(segment.geometric_length for segment in self.segments)


def _local(tag):
    return tag.rsplit('}', 1)[-1]


def _q(namespace, tag):
    return f'{{{namespace}}}{tag}' if namespace else tag


def _metadata(element):
    return MetadataElement(element.tag, tuple(element.attrib.items()),
                           (element.text or '').strip(),
                           tuple(_metadata(child) for child in element))


def _local_metadata(element, namespace):
    """Strip only the document namespace; foreign extension tags stay qualified."""
    node = _metadata(element)
    prefix = f'{{{namespace}}}' if namespace else ''
    def convert(item):
        tag = item.tag.removeprefix(prefix) if prefix else item.tag
        return MetadataElement(tag, item.attributes, item.text,
                               tuple(convert(child) for child in item.children))
    return convert(node)


def _number(value, label):
    try:
        number = float(value)
    except (ValueError, TypeError) as exc:
        raise AlignmentError(f'{label}: wymagana liczba.') from exc
    if not isfinite(number):
        raise AlignmentError(f'{label}: NaN i nieskończoność są niedopuszczalne.')
    return number


def _positive_length(value, label):
    number = _number(value, label)
    if number <= 0:
        raise AlignmentError(f'{label}: długość musi być dodatnia.')
    return number


def _scan(path):
    """Retain only alignment subtrees; release surfaces and other large data."""
    axes, units, stack = [], [], []
    namespace, version, depth = '', None, None
    try:
        with open(path, 'rb') as stream:
            for event, element in iterparse(stream, events=('start', 'end'),
                                             forbid_dtd=True, forbid_entities=True,
                                             forbid_external=True):
                if event == 'start':
                    stack.append(element)
                    if len(stack) == 1:
                        if _local(element.tag) != 'LandXML':
                            raise AlignmentError('Nieprawidłowy plik: element główny musi być LandXML.')
                        namespace = element.tag[1:].split('}', 1)[0] if element.tag.startswith('{') else ''
                        if namespace not in _NAMESPACES:
                            raise UnsupportedAlignmentError(f'Nieobsługiwana przestrzeń nazw LandXML: {namespace}.')
                        version = element.get('version')
                    if (len(stack) == 3 and element.tag == _q(namespace, 'Alignment')
                            and stack[-2].tag == _q(namespace, 'Alignments')):
                        depth = len(stack)
                    if (len(stack) == 3 and element.tag in (_q(namespace, 'Metric'), _q(namespace, 'Imperial'))
                            and stack[-2].tag == _q(namespace, 'Units')):
                        units.append(UnitsInfo(_local(element.tag), tuple(element.attrib.items())))
                else:
                    if depth == len(stack):
                        axes.append(element)
                        depth = None
                        stack[-2].remove(element)
                    elif depth is None:
                        if len(stack) > 1:
                            stack[-2].remove(element)
                        element.clear()
                    stack.pop()
    except (OSError, ParseError, DefusedXmlException) as exc:
        raise AlignmentError(f'Nie można odczytać LandXML „{path}”: {exc}') from exc
    if not axes:
        raise AlignmentError('Plik nie zawiera osi LandXML (Alignments/Alignment).')
    if len(units) > 1:
        raise AlignmentError('Niejednoznaczne jednostki: więcej niż jedna deklaracja Metric/Imperial.')
    return axes, units[0] if units else UnitsInfo(None), namespace, version


def _info(element, index, path, units, namespace, version):
    q = lambda tag: _q(namespace, tag)
    profiles = []
    for container in element.findall(q('Profile')):
        for profile in container:
            if profile.tag not in (q('ProfAlign'), q('ProfSurf')):
                continue
            profiles.append(ProfileInfo(
                len(profiles), profile.get('name') or 'Bez nazwy', _local(profile.tag),
                tuple(profile.attrib.items()), tuple(container.attrib.items()),
                tuple(_local_metadata(child, namespace) for child in profile)))
    length = element.get('length')
    return AlignmentInfo(
        index, element.get('name') or 'Bez nazwy', str(Path(path)), namespace, version,
        _number(element.get('staStart'), f'Oś {index + 1}, staStart'),
        _positive_length(length, f'Oś {index + 1}, length') if length is not None else None,
        tuple(element.attrib.items()), units,
        tuple(_local(child.tag) if child.tag == q(_local(child.tag)) else child.tag
              for geometry in element.findall(q('CoordGeom')) for child in geometry),
        tuple(profiles), tuple(_local_metadata(node, namespace) for node in element.iter(q('StaEquation'))))


def list_alignments(path: str | Path) -> tuple[AlignmentInfo, ...]:
    """List axes and raw profile metadata, also for unsupported geometry/units.

    Catalogue entries are not a declaration that geometry can be loaded.
    No axis/profile is selected by its name; indexes refer to file order.
    """
    axes, units, namespace, version = _scan(path)
    return tuple(_info(axis, i, path, units, namespace, version) for i, axis in enumerate(axes))


def _point(element, tag, namespace, label):
    points = element.findall(_q(namespace, tag))
    if len(points) != 1:
        raise AlignmentError(f'{label}: wymagany dokładnie jeden punkt {tag}.')
    values = (points[0].text or '').split()
    if len(values) not in (2, 3):
        raise AlignmentError(f'{label}/{tag}: wymagane współrzędne N E lub N E H; pntRef nie jest obsługiwany.')
    numbers = tuple(_number(value, f'{label}/{tag}') for value in values)
    return PointEN(numbers[1], numbers[0], numbers[2] if len(numbers) == 3 else None)


def _load_clothoid(element, namespace, common, label, difference):
    if element.get('spiType') != 'clothoid':
        raise UnsupportedAlignmentError(f'{label}: obsługiwany wyłącznie Spiral spiType=clothoid.')
    if element.get('length') is None:
        raise AlignmentError(f'{label}: wymagana jawna długość length klotoidy.')
    rotation = element.get('rot')
    if rotation not in ('cw', 'ccw'):
        raise AlignmentError(f'{label}: rot musi mieć wartość cw albo ccw.')

    def radius(name):
        raw = element.get(name)
        if raw == 'INF':
            return inf
        return _positive_length(raw, label+'/'+name)

    start_radius, end_radius = radius('radiusStart'), radius('radiusEnd')
    if (start_radius == inf) == (end_radius == inf):
        raise UnsupportedAlignmentError(f'{label}: obsługiwane przejścia INF→R lub R→INF, z jednym skończonym promieniem.')
    pi = _point(element, 'PI', namespace, label)
    start, end = common['start'], common['end']
    for a, b in ((start, pi), (pi, end)):
        size = hypot(b.e-a.e, b.n-a.n)
        if not isfinite(size) or size <= 0:
            raise AlignmentError(f'{label}: PI musi wyznaczać obie niezerowe styczne Start→PI i PI→End.')
    segment = ClothoidSegment(**common, pi=pi, radius_start=start_radius, radius_end=end_radius,
                              rotation=rotation,
                              elements=tuple(_local_metadata(child, namespace) for child in element))
    length = segment.length
    if not isfinite(segment.curvature_rate) or segment.curvature_rate == 0:
        raise UnsupportedAlignmentError(f'{label}: zmiana krzywizny poza zakresem reprezentacji float64.')
    index = segment.index
    try:
        expected_end = segment._computed_position_en_at(length)
    except UnsupportedAlignmentError as exc:
        raise UnsupportedAlignmentError(f'{label}: {exc}') from exc
    difference('spiral_closure_rounding', label+': koniec obliczony klotoidy różni się od End',
               hypot(expected_end[0]-end.e, expected_end[1]-end.n), XY_TOLERANCE_M, index)
    outgoing = (end.e-pi.e, end.n-pi.n)
    size = hypot(*outgoing)
    expected_tangent = segment.tangent_end_en
    difference('spiral_tangent_rounding', label+': kierunek końcowy różni się od PI→End (błąd kierunku razy length)',
               length*hypot(expected_tangent[0]-outgoing[0]/size, expected_tangent[1]-outgoing[1]/size),
               XY_TOLERANCE_M, index)
    if element.get('constant') is not None:
        constant = _positive_length(element.get('constant'), label+'/constant')
        expected = sqrt(length)*sqrt(min(start_radius, end_radius))
        difference('spiral_constant_rounding', label+': constant różni się od sqrt(L/|k1-k0|)',
                   constant-expected, LENGTH_TOLERANCE_M, index)
    # totalX/Y describe the canonical INF→R clothoid even for an R→INF export.
    canonical = _clothoid_integral(length, 0, abs(segment.curvature_rate))
    for attribute, expected in [('totalX', canonical.real), ('totalY', canonical.imag)]:
        if element.get(attribute) is not None:
            value = _number(element.get(attribute), label+'/'+attribute)
            difference('spiral_'+attribute.lower()+'_rounding', label+f': {attribute} różni się od klotoidy kanonicznej',
                       value-expected, LENGTH_TOLERANCE_M, index)
    # Their units can be absent in real exports. Never infer orientation from them.
    for attribute in ('dirStart', 'dirEnd', 'theta', 'tanLong', 'tanShort'):
        if element.get(attribute) is not None:
            _number(element.get(attribute), label+'/'+attribute)
    return segment


def load_alignment(path: str | Path, index: int = 0) -> Alignment:
    """Read complete Line/Curve(arc)/Spiral(clothoid) axes, retaining sources.

    Missing staStart follows the declared preceding station; missing length
    uses coordinate length (Line) or radius*directed sweep (Curve).
    Each derivation is explicitly reported.
    Clothoids require length and a PI defining the initial tangent.
    Alignment.staStart is required, including for nonzero/negative origins.
    Profiles remain raw metadata: even PVI heights are not evaluated here.
    """
    axes, units, namespace, version = _scan(path)
    if type(index) is not int or not 0 <= index < len(axes):
        raise AlignmentError('Nie istnieje wybrana oś (indeks poza zakresem).')
    info = _info(axes[index], index, path, units, namespace, version)
    if (units.category != 'Metric' or units.linear_unit not in _METRES
            or units.elevation_unit not in (None, *_METRES)):
        raise UnsupportedAlignmentError(
            f'Nieobsługiwane jednostki osi: XY={units.linear_unit or "brak"}, '
            f'H={units.elevation_unit or "jak XY"}. Wymagane metry; bez przeliczania.')
    if info.station_equations:
        raise UnsupportedAlignmentError('Równania pikietażu StaEquation nie są jeszcze obsługiwane.')
    geometries = axes[index].findall(_q(namespace, 'CoordGeom'))
    if len(geometries) != 1 or not info.geometry_types:
        raise AlignmentError('Oś wymaga dokładnie jednego niepustego CoordGeom.')
    unsupported = tuple(dict.fromkeys(kind for kind in info.geometry_types if kind not in ('Line', 'Curve', 'Spiral')))
    if unsupported:
        raise UnsupportedAlignmentError('Nieobsługiwana geometria osi: ' + ', '.join(unsupported)
                                        + '. Obsługiwane Line, kołowe Curve i klotoidy Spiral; nie odczytano częściowej osi.')
    segments, notices = [], []
    expected_station = info.station_start

    def difference(code, message, delta, tolerance, segment_index=None):
        if not isfinite(delta):
            raise AlignmentError(f'{message}: nieprawidłowy numerycznie wynik kontroli.')
        if abs(delta) > tolerance:
            raise AlignmentError(f'{message}: różnica {delta:.12g} m przekracza {tolerance:g} m.')
        if delta != 0:
            notices.append(ReadNotice(code, message + '; zachowano wartości źródłowe.', segment_index, delta))

    for i, element in enumerate(geometries[0]):
        kind = _local(element.tag)
        label = f'Oś {info.name}, {kind} {i + 1}'
        start, end = (_point(element, tag, namespace, label) for tag in ('Start', 'End'))
        distance = hypot(end.e - start.e, end.n - start.n)
        if not isfinite(distance) or distance <= 0:
            raise AlignmentError(f'{label}: zerowa lub nieprawidłowa długość geometrii XY.')
        length_value, station_value = element.get('length'), element.get('staStart')
        length = _positive_length(length_value, label + '/length') if length_value is not None else distance
        station = _number(station_value, label + '/staStart') if station_value is not None else expected_station
        if length_value is None:
            method = 'ze współrzędnych' if kind == 'Line' else 'z radius i kąta między końcami'
            notices.append(ReadNotice('length_derived', label + f': length wyznaczono {method}.', i))
        if station_value is None:
            notices.append(ReadNotice('station_derived', label + ': staStart wynika z kolejności i długości.', i))
        common = dict(index=i, start=start, end=end, station_start=station, length=length,
                      attributes=tuple(element.attrib.items()),
                      station_source='file' if station_value is not None else 'sequence',
                      length_source='file' if length_value is not None else 'coordinates')
        if kind == 'Curve':
            if element.get('crvType', 'arc') != 'arc':
                raise UnsupportedAlignmentError(f'{label}: obsługiwane wyłącznie kołowe Curve crvType=arc.')
            rotation = element.get('rot')
            if rotation not in ('cw', 'ccw'):
                raise AlignmentError(f'{label}: rot musi mieć wartość cw albo ccw.')
            center = _point(element, 'Center', namespace, label)
            radius = _positive_length(element.get('radius'), label+'/radius')
            pi = _point(element, 'PI', namespace, label) if element.findall(_q(namespace, 'PI')) else None
            segment = ArcSegment(**common, center=center, radius=radius, rotation=rotation, pi=pi,
                              elements=tuple(_local_metadata(child, namespace) for child in element))
            for name, point in [('Start', start), ('End', end)]:
                radial = hypot(point.e-center.e, point.n-center.n)
                if radial == 0 or not isfinite(radial):
                    raise AlignmentError(f'{label}/{name}: punkt nie wyznacza promienia.')
                difference('arc_radius_rounding', label+f'/{name}: promień różni się od radius',
                           radial-radius, XY_TOLERANCE_M, i)
            if segment.sweep_angle == 0:
                raise AlignmentError(f'{label}: niejednoznaczny zerowy lub pełny łuk.')
            if length_value is None:
                length = segment.geometric_length
                segment = replace(segment, length=length)
            if not 0 < length/radius < tau:
                raise AlignmentError(f'{label}: długość musi opisywać łuk krótszy niż pełny okrąg.')
            difference('arc_length_rounding', label+': długość łuku różni się od radius*sweep',
                       segment.geometric_length-length, LENGTH_TOLERANCE_M, i)
            angle = segment.start_angle+segment.direction_sign*length/radius
            difference('arc_closure_rounding', label+': koniec obliczony łuku różni się od End',
                       hypot(center.e+radius*cos(angle)-end.e, center.n+radius*sin(angle)-end.n), XY_TOLERANCE_M, i)
            if element.get('chord') is not None:
                chord = _positive_length(element.get('chord'), label+'/chord')
                difference('arc_chord_rounding', label+': cięciwa różni się od chord',
                           distance-chord, LENGTH_TOLERANCE_M, i)
        elif kind == 'Spiral':
            segment = _load_clothoid(element, namespace, common, label, difference)
            notices.append(ReadNotice('spiral_tangent_source',
                label+': kierunek początkowy z Start→PI; dirStart/dirEnd/theta zachowano jako metadane, bez zgadywania jednostki kątowej.', i))
        else:
            segment = LineSegment(**common)
            difference('line_length_rounding', label + ': długość deklarowana różni się od XY',
                       distance - length, LENGTH_TOLERANCE_M, i)
        if not isfinite(segment.station_end) or segment.station_end <= station:
            raise AlignmentError(f'{label}: nieprawidłowy zakres pikietażu.')
        difference('station_rounding', label + ': niespójny początek pikietażu',
                   station - expected_station, STATION_TOLERANCE_M, i)
        if segments:
            previous = segments[-1].end
            difference('endpoint_rounding', label + ': końce sąsiednich segmentów różnią się',
                       hypot(start.e - previous.e, start.n - previous.n), XY_TOLERANCE_M, i)
        segments.append(segment)
        expected_station = segment.station_end
    if info.declared_length is None:
        notices.append(ReadNotice('alignment_length_derived', 'Długość osi wynika z zakresu pikietażu segmentów.'))
    else:
        if not isfinite(info.station_start + info.declared_length):
            raise AlignmentError('Nieprawidłowy zakres pikietażu osi.')
        difference('alignment_length_rounding', 'Długość osi nie zgadza się z zakresem segmentów',
                   expected_station - info.station_start - info.declared_length, LENGTH_TOLERANCE_M)
    return Alignment(info, tuple(segments), tuple(notices))
