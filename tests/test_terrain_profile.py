"""One TIN profile: analytic/source-triangulation oracles, no areas or volumes."""
from decimal import Decimal as D, localcontext
import hashlib
import json
from math import hypot, sqrt
import os
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import LineString

from obmiarownia.alignment import load_alignment
from obmiarownia.landxml import load
from obmiarownia.model import GeometryError, Mesh, parts
from obmiarownia.stationing import locate_section
from obmiarownia.terrain_profile import (
    ProfileGeometryError, SectionLine, intersect_tin,
)


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).parent/'data/cross_sections'
FIXTURES = DATA/'tin_profiles'
LOCAL_DATA = Path(os.environ.get('OBMIAROWNIA_PROFILE_DATA_DIR', ROOT/'_DATA'))
MANIFEST = json.loads((FIXTURES/'sources.json').read_bytes())
ANALYTIC = json.loads((FIXTURES/'analytic-meshes.json').read_bytes())['meshes']


def mesh(name):
    item = ANALYTIC[name]
    return Mesh(name, item['points'], item['faces'], unit='meter', source='analytic-meshes.json')


def rows(fragment):
    return [(point.t, point.h) for point in fragment.points]


@pytest.mark.parametrize('name', ['flat', 'tilted', 'kink'])
def test_analytic_planes_and_tin_breakpoint(name):
    result = intersect_tin(mesh(name), SectionLine((5, 5), (1, 0)))
    assert result.status == 'profile' and len(result.fragments) == 1
    assert rows(result.fragments[0]) == pytest.approx(np.array(ANALYTIC[name]['expected_east_at_N5']), abs=1e-12, rel=0)
    assert result.gaps == result.isolated_points == ()
    assert result.evaluated_range == (-5, 5) and result.requested_range is None
    assert result.fragments[0].spans[0].face_indices == (1,)
    assert result.fragments[0].spans[1].face_indices == (0,)
    assert result.fragments[0].points[1].face_indices == (0, 1)
    assert all(span.origin == 'tin' for span in result.fragments[0].spans)


def test_changing_source_diagonal_changes_profile_instead_of_retriangulating():
    source = mesh('kink')
    alternate = Mesh('other source connectivity', source.points, [[0, 1, 3], [1, 2, 3]], unit='meter')
    first = intersect_tin(source, SectionLine((5, 5), (1, 0)))
    second = intersect_tin(alternate, SectionLine((5, 5), (1, 0)))
    assert first.fragments[0].points[1].h == 5
    assert second.fragments[0].points[1].h == 0
    assert source.faces.tolist() == [[0, 1, 2], [0, 2, 3]]


def test_shared_edge_is_one_span_with_both_source_triangles():
    result = intersect_tin(mesh('kink'), SectionLine((5, 5), (1/sqrt(2), 1/sqrt(2))))
    fragment, = result.fragments
    span, = fragment.spans
    assert span.face_indices == (0, 1)
    assert rows(fragment) == pytest.approx(np.array([(-5*sqrt(2), 0), (5*sqrt(2), 10)]), abs=1e-12, rel=0)
    assert len(fragment.points) == len({p.t for p in fragment.points}) == 2
    assert not result.isolated_points


def test_vertex_crossing_belongs_to_span_not_an_extra_isolated_point():
    source = Mesh('right triangle', [[0, 0, 0], [2, 0, 2], [0, 2, 4]], [[0, 1, 2]], unit='meter')
    result = intersect_tin(source, SectionLine((0, 0), (1/sqrt(2), 1/sqrt(2))))
    assert rows(result.fragments[0]) == pytest.approx(np.array([(0, 0), (sqrt(2), 3)]), abs=1e-12, rel=0)
    assert result.isolated_points == ()


def test_boundary_edge_is_covered_and_point_tangency_is_not_a_zero_span():
    source = mesh('tangent_triangle')
    edge = intersect_tin(source, SectionLine((1, 0), (1, 0)))
    assert rows(edge.fragments[0]) == [(-1, 0), (1, 2)]
    touch = intersect_tin(source, SectionLine((1, 2), (1, 0)))
    assert touch.status == 'point_contact' and not touch.fragments
    assert [(p.t, p.h, p.face_indices) for p in touch.isolated_points] == [(0, 5, (0,))]
    assert [(g.t_start, g.t_end) for g in touch.gaps] == [(-1, 0), (0, 1)]
    assert any(n.code == 'point_contact' for n in touch.notices)


def test_no_intersection_returns_explicit_missing_geometry_not_zero_height():
    result = intersect_tin(mesh('tangent_triangle'), SectionLine((1, 3), (1, 0)))
    assert result.status == 'no_intersection'
    assert result.fragments == result.isolated_points == ()
    assert [(g.t_start, g.t_end) for g in result.gaps] == [(-1, 1)]
    assert any(n.code == 'no_intersection' for n in result.notices)


@pytest.mark.parametrize('name', ['hole', 'disconnected'])
def test_hole_and_disconnected_parts_keep_gaps_without_classifying_them(name):
    result = intersect_tin(mesh(name), SectionLine((0, 0), (1, 0)))
    assert [(f.t_start, f.t_end) for f in result.fragments] == [(-3, -1), (1, 3)]
    assert [(g.t_start, g.t_end) for g in result.gaps] == [(-1, 1)]
    assert all(p.h == 100 for f in result.fragments for p in f.points)
    assert all(span.origin == 'tin' for f in result.fragments for span in f.spans)
    assert result.source.modified is False
    assert len(parts(mesh(name).footprint)) == (1 if name == 'hole' else 2)


def test_gap_smaller_than_side_tolerance_is_not_joined_along_t():
    points = [[0, 0, 2], [1, 0, 2], [1, 1, 2], [0, 1, 2],
              [1+1e-10, 0, 2], [2, 0, 2], [2, 1, 2], [1+1e-10, 1, 2]]
    source = Mesh('tiny real gap', points, [[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]], unit='meter')
    result = intersect_tin(source, SectionLine((0, .5), (1, 0)))
    assert len(result.fragments) == 2
    gap, = result.gaps
    assert gap.t_start == 1 and gap.t_end == 1+1e-10
    assert 0 < gap.t_end-gap.t_start < 1e-9


def test_reversing_normal_reverses_offset_sign_and_point_order():
    source = mesh('kink')
    a = intersect_tin(source, SectionLine((5, 5), (1, 0)))
    b = intersect_tin(source, SectionLine((5, 5), (-1, 0)))
    assert rows(b.fragments[0]) == [(-t, h) for t, h in reversed(rows(a.fragments[0]))]


def test_large_EN_translation_and_winding_do_not_change_heights_or_offsets():
    source = mesh('tilted')
    translated = Mesh('translated', source.points+np.array((5500000, 5770000, 0)), source.faces[:, ::-1], unit='meter')
    result = intersect_tin(translated, SectionLine((5500005, 5770005), (1, 0)))
    assert rows(result.fragments[0]) == [tuple(row) for row in ANALYTIC['tilted']['expected_east_at_N5']]


def test_explicit_range_clips_without_extrapolation_and_can_end_in_a_touch():
    source = mesh('flat')
    result = intersect_tin(source, SectionLine((5, 5), (1, 0)), t_range=(-3.3, 1.25))
    assert rows(result.fragments[0]) == [(-3.3, 5), (0, 5), (1.25, 5)]
    assert result.requested_range == result.evaluated_range == (-3.3, 1.25)
    assert not result.gaps
    wide = intersect_tin(source, SectionLine((5, 5), (1, 0)), t_range=(-10, 10))
    assert [(g.t_start, g.t_end) for g in wide.gaps] == [(-10, -5), (5, 10)]
    touch = intersect_tin(source, SectionLine((5, 5), (1, 0)), t_range=(5, 10))
    assert touch.status == 'point_contact' and not touch.fragments
    assert [(p.t, p.h) for p in touch.isolated_points] == [(5, 5)]


def test_source_provenance_and_immutability_include_already_modified_meshes():
    source = mesh('flat')
    source.modified = True
    source.notes.append('pre-existing modification')
    before = source.points.copy(), source.faces.copy()
    result = intersect_tin(source, SectionLine((5, 5), (1, 0)))
    assert result.source.modified and result.source.source == 'analytic-meshes.json'
    assert result.source.notes == ('pre-existing modification',)
    assert np.array_equal(source.points, before[0]) and np.array_equal(source.faces, before[1])
    assert not source.points.flags.writeable and not source.faces.flags.writeable


def test_unused_points_do_not_determine_default_working_range():
    source = mesh('flat')
    extra = Mesh('unused', np.vstack((source.points, (1000000, 1000000, 1000))), source.faces, unit='meter')
    assert intersect_tin(extra, SectionLine((5, 5), (1, 0))).evaluated_range == (-5, 5)


@pytest.mark.parametrize('normal', [(0, 0), (1, 1), (float('nan'), 0), (float('inf'), 0), (1,)])
def test_invalid_direction(normal):
    with pytest.raises(ProfileGeometryError): intersect_tin(mesh('flat'), SectionLine((5, 5), normal))


@pytest.mark.parametrize('bounds', [(1, 1), (2, 1), (0, float('inf')), (0, float('nan')), (0,)])
def test_invalid_range(bounds):
    with pytest.raises(ProfileGeometryError): intersect_tin(mesh('flat'), SectionLine((5, 5), (1, 0)), t_range=bounds)


def test_unknown_units_invalid_input_and_unresolved_thin_triangle():
    source = mesh('flat')
    source.unit = None
    with pytest.raises(ProfileGeometryError, match='metrach'): intersect_tin(source, SectionLine((5, 5), (1, 0)))
    with pytest.raises(ProfileGeometryError): intersect_tin(None, SectionLine((5, 5), (1, 0)))
    with pytest.raises(ProfileGeometryError): intersect_tin(mesh('flat'), None)
    with pytest.raises(ProfileGeometryError): intersect_tin(mesh('flat'), SectionLine((float('inf'), 5), (1, 0)))
    thin = Mesh('below line resolution', [[0, -1e-10, 0], [100, 1e-10, 0], [200, 0, 0]], [[0, 1, 2]], unit='meter')
    with pytest.raises(ProfileGeometryError, match='nierozróżnialny'): intersect_tin(thin, SectionLine((0, 0), (1, 0)))


def test_inconsistent_seam_and_overlapping_faces_are_explicit_errors():
    source = mesh('flat')
    overlap = Mesh('duplicate faces', source.points, [[0, 1, 2], [0, 1, 2]], unit='meter')
    with pytest.raises(ProfileGeometryError, match='Nakładające'): intersect_tin(overlap, SectionLine((5, 5), (1, 0)))
    points = [[-1, -1, 0], [0, -1, 0], [0, 1, 0], [-1, 1, 0],
              [0, -1, 1], [1, -1, 1], [1, 1, 1], [0, 1, 1]]
    seam = Mesh('discontinuous', points, [[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]], unit='meter')
    with pytest.raises(ProfileGeometryError, match='Sprzeczne wysokości'): intersect_tin(seam, SectionLine((0, 0), (1, 0)))


def test_t_junction_and_point_contact_on_covered_edge_are_not_duplicated():
    points = [[-1, -1, 4], [0, -1, 4], [0, 1, 6], [-1, 1, 6],
              [0, 0, 5], [1, -1, 4], [1, 0, 5], [1, 1, 6]]
    source = Mesh('T seam', points, [[0, 1, 2], [0, 2, 3], [1, 5, 6], [1, 6, 4], [4, 6, 7], [4, 7, 2]], unit='meter')
    result = intersect_tin(source, SectionLine((0, 0), (1, 0)))
    assert len(result.fragments) == 1 and not result.gaps and not result.isolated_points
    assert rows(result.fragments[0]) == [(-1, 5), (-.5, 5), (0, 5), (1, 5)]
    assert result.fragments[0].spans[-1].face_indices == (3, 4)


def test_isolated_contact_can_coexist_with_a_covered_fragment():
    source = Mesh('fragment and contact', [[-3, -1, 100], [-1, -1, 100], [-1, 1, 100], [-3, 1, 100],
                  [0, 1, 100], [2, 1, 100], [1, 0, 100]], [[0, 1, 2], [0, 2, 3], [4, 5, 6]], unit='meter')
    result = intersect_tin(source, SectionLine((0, 0), (1, 0)))
    assert result.status == 'profile' and len(result.fragments) == 1
    assert [(p.t, p.h) for p in result.isolated_points] == [(1, 100)]
    assert [(g.t_start, g.t_end) for g in result.gaps] == [(-1, 1), (1, 2)]


def test_numeric_line_matching_is_reported_without_mutating_vertices():
    source = mesh('flat')
    before = source.points.copy()
    result = intersect_tin(source, SectionLine((5, 1e-10), (1, 0)))
    notice, = [n for n in result.notices if n.code == 'near_line_vertices']
    assert notice.delta_m == 1e-10
    assert np.array_equal(source.points, before)


def test_near_line_vertex_still_uses_original_tilted_triangle_plane():
    result = intersect_tin(mesh('tilted'), SectionLine((5, 1e-10), (1, 0)))
    for fragment in result.fragments:
        for span in fragment.spans:
            for point in (span.start, span.end):
                assert point.h == pytest.approx(2*(5+point.t)+3e-10+7, abs=1e-12, rel=0)
    assert any(n.code == 'near_line_vertices' for n in result.notices)


def test_tiny_height_agreement_keeps_raw_source_span_heights():
    step = 5e-8
    points = [[-1, -1, 0], [0, -1, 0], [0, 1, 0], [-1, 1, 0],
              [0, -1, step], [1, -1, step], [1, 1, step], [0, 1, step]]
    source = Mesh('numeric seam', points, [[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]], unit='meter')
    result = intersect_tin(source, SectionLine((0, 0), (1, 0)))
    assert len(result.fragments) == 1
    assert any(n.code == 'height_agreement' and n.delta_m == step for n in result.notices)
    for span in result.fragments[0].spans:
        expected = 0 if span.face_indices[0] < 2 else step
        assert span.start.h == span.end.h == expected
        assert span.start.height_face_index == span.face_indices[0]
    assert len(result.fragments[0].points) == len({p.t for p in result.fragments[0].points})


def golden():
    raw = (DATA/'reference-values.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == MANIFEST['golden_sha256']
    return json.loads(raw)


GOLDEN_CASES = [(name, role) for name in golden()['sections'] for role in ('measurement', 'reference')]


def sample_profile(profile, value):
    # Only test-side boundary comparison tolerance; never bridges a production gap.
    candidates = []
    for fragment in profile.fragments:
        for span in fragment.spans:
            if span.start.t-1e-6 <= value <= span.end.t+1e-6:
                t = min(span.end.t, max(span.start.t, value))
                h = span.start.h+(t-span.start.t)/(span.end.t-span.start.t)*(span.end.h-span.start.h)
                candidates.append((abs(t-value), h))
    assert candidates, f'No source profile at expected offset {value}'
    return min(candidates)[1]


@pytest.mark.parametrize('name,role', GOLDEN_CASES)
def test_independent_stage2_synthetic_heights(name, role):
    ref = golden()
    case = ref['sections'][name]
    basename = case[role].replace('\\', '/').rsplit('/', 1)[-1]
    info = MANIFEST['portable_sources'][basename]
    path = FIXTURES/basename
    assert hashlib.sha256(path.read_bytes()).hexdigest() == info['sha256']
    assert info['sha256'] == {k.replace('\\', '/'): v for k, v in ref['source_sha256'].items()}[info['source']]
    dataset = 'synt1' if name.startswith('synt1') else 'synt2'
    axis_name = 'droga_Synt1.xml' if dataset == 'synt1' else 'droga_synt2.xml'
    axis_path = DATA/'alignments'/axis_name
    assert hashlib.sha256(axis_path.read_bytes()).hexdigest() == {k.replace('\\', '/'): v for k, v in ref['source_sha256'].items()}[f'_DATA/{dataset}/{axis_name}']
    frame = locate_section(load_alignment(axis_path), float(case['station']))
    profile = intersect_tin(load(path), frame, t_range=tuple(-float(v) for v in reversed(case['range'])))
    assert profile.frame is frame and profile.status == 'profile'
    column = 1 if role == 'measurement' else 2
    for row in case['profile_offset_measurement_reference']:
        assert sample_profile(profile, -float(row[0])) == pytest.approx(float(row[column]), abs=1e-7, rel=0)


def local_path(case):
    path = LOCAL_DATA/Path(case['path']).relative_to('_DATA')
    if not path.is_file(): pytest.skip(f'Brak lokalnego źródła {path}')
    assert hashlib.sha256(path.read_bytes()).hexdigest() == case['sha256'], f'Niezgodny hash {path}'
    return path


def line_parts(geometry):
    if geometry.is_empty: return []
    if geometry.geom_type == 'LineString': return [geometry]
    return [p for child in getattr(geometry, 'geoms', ()) for p in line_parts(child)]


def independent_coverage_bounds(source, profile):
    center, normal = np.array(profile.line.center_en), np.array(profile.line.normal_en)
    segment = LineString([center+t*normal for t in profile.evaluated_range])
    return sorted(tuple(sorted((float((np.array(p.coords[0])-center)@normal),
                                float((np.array(p.coords[-1])-center)@normal))))
                  for p in line_parts(source.footprint.intersection(segment)))


@pytest.mark.parametrize('case', MANIFEST['local_cases'], ids=lambda c: Path(c['path']).stem)
def test_local_source_profiles_against_independent_coverage_and_barycentrics(case):
    source = load(local_path(case))
    profile = intersect_tin(source, SectionLine(tuple(case['center_en']), tuple(case['normal_en'])))
    assert profile.status == 'profile'
    center, normal = np.array(profile.line.center_en), np.array(profile.line.normal_en)
    expected = independent_coverage_bounds(source, profile)
    assert [(f.t_start, f.t_end) for f in profile.fragments] == pytest.approx(np.array(expected), abs=1e-6, rel=0)
    if Path(case['path']).name == 'real2_pomiarA.xml':
        assert len(parts(source.footprint)) == len(profile.fragments) == 2
        assert profile.fragments[1].t_start-profile.fragments[0].t_end > 60
    # Independent source-plane determinant/barycentric height at each span midpoint.
    with localcontext() as context:
        context.prec = 50
        for fragment in profile.fragments:
            for span in fragment.spans:
                t = (span.start.t+span.end.t)/2
                xy = center+t*normal
                triangle = [[D(str(v)) for v in p] for p in source.points[source.faces[span.face_indices[0]]]]
                a, b, c = triangle
                x, y = map(lambda v: D(str(v)), xy)
                determinant = (b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])
                u = ((x-a[0])*(c[1]-a[1])-(c[0]-a[0])*(y-a[1]))/determinant
                v = ((b[0]-a[0])*(y-a[1])-(x-a[0])*(b[1]-a[1]))/determinant
                expected_h = a[2]+u*(b[2]-a[2])+v*(c[2]-a[2])
                assert (span.start.h+span.end.h)/2 == pytest.approx(float(expected_h), abs=1e-7, rel=0)


@pytest.mark.parametrize('case_index,axis_folder,axis_file,stations', [
    (0, 'clothoids', 'DP1163F.xml', [0, 50, 100, 150, 200, 250, 300, 350, 400, 450]),
    (1, 'arcs', 'JD3a.xml', [0, 10, 25, 50, 75, 100, 112.0830532]),
])
def test_local_real2_road_frames_keep_missing_sections_explicit(case_index, axis_folder, axis_file, stations):
    source = load(local_path(MANIFEST['local_cases'][case_index]))
    axis_path = DATA/axis_folder/axis_file
    axis_hash = json.loads((DATA/axis_folder/'reference-values.json').read_bytes())['fixtures_sha256'][axis_file]
    assert hashlib.sha256(axis_path.read_bytes()).hexdigest() == axis_hash
    axis = load_alignment(axis_path)
    for station in stations:
        frame = locate_section(axis, station)
        profile = intersect_tin(source, frame)
        assert profile.frame is frame
        assert profile.line.normal_en == pytest.approx(frame.normal_en, abs=1e-15, rel=0)
        expected = independent_coverage_bounds(source, profile)
        assert len(profile.fragments) == len(expected)
        if expected:
            assert [(f.t_start, f.t_end) for f in profile.fragments] == pytest.approx(np.array(expected), abs=1e-6, rel=0)
        else:
            assert not profile.fragments  # no zero-height profile across missing measurements


def test_local_defective_real1_is_not_repaired_for_profile_generation():
    case = MANIFEST['rejected_local_mesh']
    with pytest.raises(GeometryError, match=case['expected_load_error']):
        load(local_path(case))
