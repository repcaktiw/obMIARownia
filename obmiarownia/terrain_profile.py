"""Intersect one plan section with the supplied TIN faces, without filling gaps.

E,N coordinates; unit normal points towards positive transverse offset t.
For a stationing.SectionFrame this is right along increasing chainage.
All triangle/point indices refer to the supplied Mesh arrays, not XML IDs.
"""
from collections import defaultdict
from dataclasses import dataclass, replace
from math import hypot, isfinite

import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.errors import GEOSException

from .model import GeometryError, Mesh, parts
from .stationing import SectionFrame


SIDE_TOLERANCE_M = 1e-9
HEIGHT_TOLERANCE_M = 1e-7
UNIT_VECTOR_TOLERANCE = 1e-12


class ProfileGeometryError(GeometryError):
    """The section/TIN cannot supply an unambiguous terrain profile."""


class DegenerateProfileError(ProfileGeometryError):
    """A valid source triangle is unresolved in this particular section plane.

    Not a licence to ignore invalid TIN topology, overlaps or height conflicts.
    The process may sample another plane without changing the source triangle.
    """


@dataclass(frozen=True)
class SectionLine:
    """Explicit positive-offset direction; supply the RIGHT normal of a route.

    With no route tangent this primitive cannot infer physical sides. No
    automatic sign conversion is applied to an explicitly supplied vector.
    """
    center_en: tuple[float, float]
    normal_en: tuple[float, float]


@dataclass(frozen=True)
class ProfileNotice:
    code: str
    message: str
    face_indices: tuple[int, ...] = ()
    delta_m: float | None = None


@dataclass(frozen=True)
class ProfilePoint:
    """t is the offset in metres (domiar), negative left for a route frame."""
    t: float
    h: float
    face_indices: tuple[int, ...]
    height_face_index: int


@dataclass(frozen=True)
class ProfileSpan:
    start: ProfilePoint
    end: ProfilePoint
    face_indices: tuple[int, ...]
    origin: str = 'tin'


@dataclass(frozen=True)
class ProfileFragment:
    spans: tuple[ProfileSpan, ...]

    @property
    def points(self):
        """One source representative per t; spans retain each face's raw H."""
        points = {}
        for span in self.spans:
            for point in (span.start, span.end):
                if point.t not in points or point.height_face_index < points[point.t].height_face_index:
                    points[point.t] = point
        return tuple(points[t] for t in sorted(points))

    @property
    def t_start(self):
        return self.spans[0].start.t

    @property
    def t_end(self):
        return self.spans[-1].end.t


@dataclass(frozen=True)
class ProfileGap:
    t_start: float
    t_end: float
    kind: str = 'unclassified'
    component_indices: tuple[int, ...] = ()
    hole_index: int | None = None


@dataclass(frozen=True)
class TinProvenance:
    name: str
    source: str
    modified: bool
    notes: tuple[str, ...]
    face_count: int
    point_count: int
    unit: str
    crs: str | None
    user_crs: str | None
    input_axis_order: str


@dataclass(frozen=True)
class TerrainProfile:
    line: SectionLine
    frame: SectionFrame | None
    source: TinProvenance
    requested_range: tuple[float, float] | None
    evaluated_range: tuple[float, float]
    fragments: tuple[ProfileFragment, ...]
    isolated_points: tuple[ProfilePoint, ...]
    gaps: tuple[ProfileGap, ...]
    status: str  # also partial_conflict / height_conflict for display models
    notices: tuple[ProfileNotice, ...]
    candidate_faces: int


@dataclass(frozen=True)
class _Hit:
    lo: float
    hi: float
    zlo: float
    zhi: float
    face: int

    def height(self, t):
        if t == self.lo or self.lo == self.hi:
            return self.zlo
        if t == self.hi:
            return self.zhi
        return self.zlo+(t-self.lo)/(self.hi-self.lo)*(self.zhi-self.zlo)


def _pair(value, label):
    try:
        result = tuple(float(x) for x in value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ProfileGeometryError(f'{label}: wymagane dwie skończone liczby.') from exc
    if len(result) != 2 or not all(isfinite(x) for x in result):
        raise ProfileGeometryError(f'{label}: wymagane dwie skończone liczby.')
    return result


def _classify_gaps(mesh, line, fragments, gaps):
    """Conservative XY topology; never infer a hole from interval length.

    Global source-triangle union is cached by Mesh. Only a gap bounded by
    source spans and entirely covered by one closed interior ring is a hole.
    Failure to prove this retains an explicit unclassified gap.
    """
    left = {f.t_end: f.spans[-1] for f in fragments}
    right = {f.t_start: f.spans[0] for f in fragments}
    def unbounded(gap):
        kind = ('outside_coverage' if gap.t_start < fragments[0].t_start
                or gap.t_end > fragments[-1].t_end else 'unclassified')
        return replace(gap, kind=kind)
    # Exterior gaps need no global union, important for large models.
    if not any(g.t_start in left and g.t_end in right for g in gaps):
        return tuple(unbounded(g) for g in gaps)
    components = sorted(parts(mesh.footprint), key=lambda p: p.bounds)
    holes = [(i, Polygon(ring)) for i, p in enumerate(components) for ring in p.interiors]
    face_component = {}

    def component(span):
        face = span.face_indices[0]
        if face not in face_component:
            inside = mesh.polygons[face].representative_point()
            owners = [i for i, p in enumerate(components) if p.covers(inside)]
            face_component[face] = owners[0] if len(owners) == 1 else None
        return face_component[face]

    result = []
    for gap in gaps:
        if gap.t_start not in left or gap.t_end not in right:
            result.append(unbounded(gap))
            continue
        a, b = component(left[gap.t_start]), component(right[gap.t_end])
        ids = tuple(sorted({i for i in (a, b) if i is not None}))
        segment = LineString([
            (line.center_en[0]+t*line.normal_en[0], line.center_en[1]+t*line.normal_en[1])
            for t in (gap.t_start, gap.t_end)])
        # A hole containing another disconnected island is not one empty hole.
        if a is not None and b is not None and a != b:
            kind, hole_index = 'disconnected', None
        else:
            matches = [j for j, (owner, polygon) in enumerate(holes)
                       if owner == a == b and polygon.covers(segment)]
            hole_index = matches[0] if len(matches) == 1 else None
            kind = 'internal_hole' if hole_index is not None else 'unclassified'
        result.append(replace(gap, kind=kind, component_indices=ids, hole_index=hole_index))
    return tuple(result)


def intersect_tin(mesh: Mesh, section: SectionLine | SectionFrame, *,
                  t_range: tuple[float, float] | None = None,
                  classify_gaps: bool = True) -> TerrainProfile:
    """Strict profile for earthworks; ambiguity still rejects the section."""
    return _intersect_tin(mesh,section,t_range=t_range,classify_gaps=classify_gaps)


def intersect_optional_tin(mesh: Mesh, section: SectionLine | SectionFrame, *,
                           t_range: tuple[float, float] | None = None) -> TerrainProfile:
    """Display-only variant A: retain unambiguous spans, record height conflicts."""
    return _intersect_tin(mesh,section,t_range=t_range,classify_gaps=False,additional=True)


def _intersect_tin(mesh, section, *, t_range=None, classify_gaps=True, additional=False):
    """Return source-TIN spans, isolated contacts and uncovered open intervals.

    With t_range=None the finite working range is the projection of all used
    TIN vertices; it is not a default cross-section width. Explicit t_range
    only clips, never extrapolates. Gaps of any positive representable length
    remain gaps. No area, volume, second model or vertical alignment is used.
    classify_gaps=False is for display-only models: preserve raw gaps without
    constructing a global triangle union or inferring their topology.
    """
    if not isinstance(mesh, Mesh):
        raise ProfileGeometryError('Wymagany model Mesh z trójkątami TIN.')
    if mesh.unit not in ('meter', 'metre', 'm'):
        raise ProfileGeometryError('Profil wymaga jawnych jednostek TIN w metrach; bez zgadywania i przeliczania.')
    if not isinstance(section, (SectionLine, SectionFrame)):
        raise ProfileGeometryError('Wymagany SectionLine lub SectionFrame.')
    center = _pair(section.center_en, 'Środek E,N')
    normal = _pair(section.normal_en, 'Kierunek przekroju E,N')
    norm = hypot(*normal)
    if abs(norm-1) > UNIT_VECTOR_TOLERANCE:
        raise ProfileGeometryError('Kierunek przekroju musi być wektorem jednostkowym (domiar w metrach).')
    normal = normal[0]/norm, normal[1]/norm
    line = SectionLine(center, normal)
    notices = []
    if norm != 1:
        notices.append(ProfileNotice('unit_vector_normalized',
            'Usunięto wyłącznie resztę normy wektora jednostkowego w granicy 1e-12.'))
    requested = _pair(t_range, 'Zakres domiarów') if t_range is not None else None
    if requested is not None and requested[1] <= requested[0]:
        raise ProfileGeometryError('Zakres domiarów musi mieć początek mniejszy od końca.')
    delta = mesh.points[:, :2]-center
    t = delta[:, 0]*normal[0]+delta[:, 1]*normal[1]
    side_terms = delta*np.array((-normal[1], normal[0]))
    side = side_terms.sum(axis=1)
    if not np.isfinite(t).all() or not np.isfinite(side).all():
        raise ProfileGeometryError('Położenie przekroju przekracza zakres obliczeń float64.')
    eps = np.maximum(SIDE_TOLERANCE_M, 32*np.finfo(float).eps*np.maximum(1, np.abs(side_terms).sum(axis=1)))
    near = (np.abs(side) <= eps) & (side != 0)
    classified = np.where(np.abs(side) <= eps, 0., side)
    tri_t, tri_side = t[mesh.faces], classified[mesh.faces]
    window = requested or (float(tri_t.min()), float(tri_t.max()))
    if not isfinite(window[1]-window[0]) or window[1] <= window[0]:
        raise ProfileGeometryError('Nie można rozróżnić granic zakresu przekroju w float64.')
    candidates = np.flatnonzero((tri_side.min(axis=1) <= 0) & (tri_side.max(axis=1) >= 0) &
                               (tri_t.max(axis=1) >= window[0]) & (tri_t.min(axis=1) <= window[1]))
    near_used = np.unique(mesh.faces[candidates]) if len(candidates) else np.array([], dtype=int)
    near_used = near_used[near[near_used]]
    if len(near_used):
        notices.append(ProfileNotice('near_line_vertices',
            f'{len(near_used)} wierzchołków sklasyfikowano jako leżące na linii w granicy błędu numerycznego; źródła pozostają bez zmian.',
            delta_m=float(np.abs(side[near_used]).max())))

    # Cache shared edge crossings. Spatial ordering also handles duplicated
    # vertex records with the same coordinates, irrespective of face winding.
    edge_cache = {}
    hits = []
    for face in candidates:
        indices = mesh.faces[face]
        if np.all(classified[indices] == 0):
            raise DegenerateProfileError(f'Trójkąt {face} jest nierozróżnialny od krawędzi w tolerancji linii; brak wiarygodnego profilu.')
        crossings = []
        for a, b in zip(indices, np.roll(indices, -1)):
            if classified[a] == 0:
                crossings.append((float(t[a]), float(mesh.points[a, 2])))
            if (classified[a] < 0 < classified[b]) or (classified[b] < 0 < classified[a]):
                if tuple(mesh.points[a]) > tuple(mesh.points[b]):
                    a, b = b, a
                key = (tuple(mesh.points[a]), tuple(mesh.points[b]))
                if key not in edge_cache:
                    fraction = classified[a]/(classified[a]-classified[b])
                    edge_cache[key] = (float(t[a]+fraction*(t[b]-t[a])),
                                       float(mesh.points[a, 2]+fraction*(mesh.points[b, 2]-mesh.points[a, 2])))
                crossings.append(edge_cache[key])
        if not crossings:
            continue
        crossings = sorted(set(crossings))
        low, high = crossings[0], crossings[-1]
        if np.any(near[indices]):
            # A numerically on-line vertex need not be exactly on the line.
            # Keep H on the ORIGINAL triangle plane, not on a displaced edge.
            local = np.column_stack((t[indices], side[indices]))
            base = local[0]
            heights = mesh.points[indices, 2]
            try:
                gradient = np.linalg.solve(local[1:]-base, heights[1:]-heights[0])
            except np.linalg.LinAlgError as exc:
                raise ProfileGeometryError(f'Niestabilna płaszczyzna trójkąta {face} w układzie przekroju.') from exc
            def projected_height(value):
                return float(heights[0]+gradient[0]*(value-base[0])-gradient[1]*base[1])
            low, high = (low[0], projected_height(low[0])), (high[0], projected_height(high[0]))
        original = _Hit(low[0], high[0], low[1], high[1], int(face))
        lo, hi = max(low[0], window[0]), min(high[0], window[1])
        if lo <= hi:
            hits.append(_Hit(lo, hi, original.height(lo), original.height(hi), int(face)))

    if additional:
        from .optional_profile import resolve_optional_hits
        return resolve_optional_hits(mesh,section,line,requested,window,hits,notices,len(candidates))

    starts, ends, contacts = defaultdict(list), defaultdict(list), defaultdict(list)
    for hit in hits:
        if hit.lo == hit.hi:
            contacts[hit.lo].append(hit)
        else:
            starts[hit.lo].append(hit)
            ends[hit.hi].append(hit)
    events = sorted(set(starts) | set(ends) | set(contacts))
    nodes, cells, active = {}, [], {}
    polygons, checked = {}, set()

    def check_overlap(face_ids):
        for pos, i in enumerate(face_ids):
            for j in face_ids[pos+1:]:
                key = i, j
                if key in checked:
                    continue
                checked.add(key)
                for index in key:
                    if index not in polygons:
                        polygons[index] = Polygon(mesh.points[mesh.faces[index], :2])
                if polygons[i].intersection(polygons[j]).area > 0:
                    raise ProfileGeometryError(f'Nakładające się trójkąty TIN na przekroju: {i}, {j}; bez wyboru jednej powierzchni.')

    for pos, value in enumerate(events):
        incident = {**active, **{h.face: h for h in starts[value]}, **{h.face: h for h in contacts[value]}}
        heights = [(index, hit.height(value)) for index, hit in sorted(incident.items())]
        if not all(isfinite(z) for _, z in heights):
            raise ProfileGeometryError('Interpolacja wysokości przekracza zakres float64.')
        spread = max(z for _, z in heights)-min(z for _, z in heights)
        if spread > HEIGHT_TOLERANCE_M:
            raise ProfileGeometryError(f'Sprzeczne wysokości TIN przy domiarze {value:.17g} m; trójkąty {[i for i, _ in heights]}, różnica {spread:.12g} m.')
        if spread:
            notices.append(ProfileNotice('height_agreement',
                'Zaakceptowana numeryczna różnica wysokości węzła; przyjęto wartość trójkąta o najmniejszym indeksie.',
                tuple(index for index, _ in heights), spread))
        nodes[value] = ProfilePoint(value, heights[0][1], tuple(index for index, _ in heights), heights[0][0])
        for hit in ends[value]:
            active.pop(hit.face)
        for hit in starts[value]:
            active[hit.face] = hit
        if pos+1 < len(events) and active:
            face_ids = tuple(sorted(active))
            check_overlap(face_ids)
            selected = active[face_ids[0]]
            cells.append((value, events[pos+1], face_ids, selected.height(value), selected.height(events[pos+1])))

    fragments = []
    used = set()
    for lo, hi, face_ids, h0, h1 in cells:
        # Never perturb the interior plane by borrowing an incident face's H.
        # Tiny node disagreements remain visible in notices and raw span ends.
        span = ProfileSpan(ProfilePoint(lo, h0, nodes[lo].face_indices, face_ids[0]),
                           ProfilePoint(hi, h1, nodes[hi].face_indices, face_ids[0]), face_ids)
        if fragments and fragments[-1][-1].end.t == lo:
            fragments[-1].append(span)
        else:
            fragments.append([span])
        used.update((lo, hi))
    fragments = tuple(ProfileFragment(tuple(spans)) for spans in fragments)
    isolated = tuple(nodes[value] for value in events if value not in used)
    coverage = [(f.t_start, f.t_end) for f in fragments]+[(p.t, p.t) for p in isolated]
    cursor, gaps = window[0], []
    for lo, hi in sorted(coverage):
        if lo > cursor:
            gaps.append(ProfileGap(cursor, lo))
        cursor = max(cursor, hi)
    if cursor < window[1]:
        gaps.append(ProfileGap(cursor, window[1]))
    if gaps and fragments and classify_gaps:
        try:
            gaps = _classify_gaps(mesh, line, fragments, gaps)
        except GEOSException:
            notices.append(ProfileNotice('gap_topology_unavailable',
                'Nie można jednoznacznie ustalić topologii przerw z unii TIN; pozostają unclassified, bez uzupełniania.'))
    status = 'profile' if fragments else 'point_contact' if isolated else 'no_intersection'
    if status != 'profile':
        notices.append(ProfileNotice(status, 'Wyłącznie punktowy kontakt z TIN.' if isolated else 'Brak przecięcia przekroju z TIN.'))
    if gaps:
        notices.append(ProfileNotice('uncovered_ranges',
            f'Przedziały bez danych: {len(gaps)}; bez łączenia i ekstrapolacji. '
            + ('Klasyfikacja z topologii unii źródłowych trójkątów, nie z długości przerwy.'
               if classify_gaps else 'Podgląd dodatkowego modelu: bez globalnej klasyfikacji topologii przerw.')))
    return TerrainProfile(line, section if isinstance(section, SectionFrame) else None,
        TinProvenance(mesh.name, mesh.source, mesh.modified, tuple(mesh.notes), len(mesh.faces),
                      len(mesh.points), mesh.unit, mesh.crs, mesh.user_crs, mesh.axis_order),
        requested, window, fragments, isolated, tuple(gaps), status, tuple(notices), len(candidates))
