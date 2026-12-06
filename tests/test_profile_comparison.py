"""Analytic closed regions and independent stage-2 oracles, no local inputs."""
from dataclasses import replace
import hashlib
import json
import os
from math import nan
from pathlib import Path

import pytest
from shapely.geometry import Polygon
from shapely.ops import unary_union

from obmiarownia.alignment import load_alignment
from obmiarownia.earthworks_table import SectionAreas, build_earthworks_table
from obmiarownia.landxml import load
from obmiarownia.model import Mesh
from obmiarownia.profile_comparison import compare_profiles, ProfileComparisonError
from obmiarownia.stationing import locate_section
from obmiarownia.terrain_profile import intersect_tin, SectionLine


DATA = Path(__file__).parent / 'data/cross_sections'
LINE = SectionLine((0, 0), (0, 1))
RAW = (DATA/'reference-values.json').read_bytes()
assert hashlib.sha256(RAW).hexdigest() == '4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455'
GOLDEN = json.loads(RAW)
ANALYTIC = json.loads((DATA/'tin_profiles/analytic-meshes.json').read_bytes())['meshes']


def strip(points, *, line=LINE):
    """TIN extruded E=-1..1 with supplied analytic (t=N,H) vertices."""
    vertices = [(e, t, h) for t, h in points for e in (-1, 1)]
    faces = [face for i in range(len(points)-1)
             for face in ((2*i, 2*i+1, 2*i+3), (2*i, 2*i+3, 2*i+2))]
    return intersect_tin(Mesh('analytic strip', vertices, faces, unit='meter'), line)


def analytic(name):
    source = ANALYTIC[name]
    return intersect_tin(Mesh(name, source['points'], source['faces'], unit='meter'),
                         SectionLine((0, 0), (1, 0)))


def assert_geometry(result):
    for region in result.regions:
        assert region.vertices[0] == region.vertices[-1]
        polygon = Polygon(region.vertices)
        assert polygon.is_valid and not polygon.is_empty
        assert polygon.area == pytest.approx(region.area, abs=1e-8, rel=0)
        assert all(edge.start[0] < edge.end[0] for edge in region.measurement_spans+region.reference_spans)
    for kind, area in [('cut', result.cut_area), ('fill', result.fill_area)]:
        # Independent shoelace/GEOS geometry, also detects overlapping regions.
        polygons = [Polygon(r.vertices) for r in result.regions if r.kind == kind]
        assert unary_union(polygons).area == pytest.approx(area, abs=1e-8, rel=0)


@pytest.mark.parametrize('swap', [False, True])
def test_constant_difference_vertical_closures_and_role_swap(swap):
    m, r = strip([(0, 5), (10, 5)]), strip([(-3, 2), (13, 2)])
    if swap:
        # Same chosen measured range isolates role/sign reversal from extent.
        result = compare_profiles(r, m, t_range=(0, 10))
    else:
        result = compare_profiles(m, r)
    assert result.complete and not result.measurement_missing
    assert (result.cut_area, result.fill_area) == ((0, 30) if swap else (30, 0))
    region, = result.regions
    assert region.kind == ('fill' if swap else 'cut')
    assert set(region.vertices) == {(0, 5), (10, 5), (0, 2), (10, 2), (5, 5), (5, 2)}
    assert result.measurement_ranges == result.compared_ranges == ((0, 10),)
    assert_geometry(result)


def test_crossing_is_a_common_vertex_of_two_closed_triangles():
    result = compare_profiles(strip([(0, -2), (4, 2)]), strip([(0, 0), (4, 0)]))
    assert result.intersection_points == ((2, 0),)
    assert (result.cut_area, result.fill_area) == (2, 2)
    assert [r.kind for r in result.regions] == ['fill', 'cut']
    assert all((2, 0) in r.vertices for r in result.regions)
    assert_geometry(result)


def test_several_disjoint_regions_from_stage2_analytic_spec():
    case = GOLDEN['proposed_small_fixtures']['multiple_regions']
    result = compare_profiles(strip(list(zip(case['offsets'], case['measurement_H']))),
                              strip([(0, 0), (6, 0)]))
    assert [r.area for r in result.regions if r.kind == 'cut'] == [2, 2]
    assert [r.area for r in result.regions if r.kind == 'fill'] == [2]
    assert (result.cut_area, result.fill_area) == (4, 2)
    assert_geometry(result)


def test_touching_at_zero_splits_same_sign_regions_without_missing_alert():
    result = compare_profiles(strip([(0, 2), (2, 0), (4, 2)]), strip([(0, 0), (4, 0)]))
    assert [r.area for r in result.regions] == [2, 2]
    assert result.intersection_points == ((2, 0),)
    assert result.complete and not result.measurement_missing and not result.diagnostics
    assert_geometry(result)


def test_equal_profiles_have_zero_area_and_coincident_range():
    p = strip([(0, 100), (10, 100)])
    result = compare_profiles(p, p)
    assert result.regions == result.intersection_points == ()
    assert result.coincident_ranges == ((0, 10),)
    assert result.cut_area == result.fill_area == 0
    assert not result.measurement_missing and result.complete
    assert result.diagnostics == ()
    assert not result.to_section_areas(25).measurement_missing


def test_no_height_tolerance_erases_a_small_real_area():
    result = compare_profiles(strip([(0, 1e-9), (10, 1e-9)]), strip([(0, 0), (10, 0)]))
    assert result.cut_area == pytest.approx(1e-8, rel=1e-15)
    assert result.fill_area == 0 and result.complete


@pytest.mark.parametrize('role', ['measurement', 'reference'])
def test_hole_is_topologically_recognized_and_bridge_has_separate_origin(role):
    hole = analytic('hole')
    reference = intersect_tin(Mesh('zero', [[-3,-2,0],[3,-2,0],[3,2,0],[-3,2,0]],
                                 [[0,1,2],[0,2,3]], unit='meter'), hole.line)
    assert len(hole.gaps) == 1
    assert hole.gaps[0].kind == 'internal_hole'
    assert hole.gaps[0].component_indices == (0,) and hole.gaps[0].hole_index == 0
    result = compare_profiles(hole, reference) if role == 'measurement' else compare_profiles(reference, hole)
    assert result.complete
    assert (result.cut_area, result.fill_area) == ((600, 0) if role == 'measurement' else (0, 600))
    treatment, = result.gap_treatments
    assert treatment.role == role and treatment.action == 'bridged'
    spans = result.measurement_spans if role == 'measurement' else result.reference_spans
    bridge, = [s for s in spans if s.origin == 'gap_bridge']
    assert (bridge.start.t, bridge.end.t) == (-1, 1) and bridge.face_indices == ()
    assert all(s.origin == 'tin' for f in hole.fragments for s in f.spans)
    assert any(edge.origin == 'gap_bridge' for area in result.regions
               for edge in area.measurement_spans+area.reference_spans)
    assert_geometry(result)


def test_stage2_sloping_bridge_analytic_area_60():
    case = GOLDEN['proposed_small_fixtures']['internal_hole']
    source = Mesh('ring', case['measurement_outer_E_N_H']+case['measurement_inner_E_N_H'],
                  case['faces_0based'], unit='meter')
    m = intersect_tin(source, SectionLine((5, 0), (0, 1)))
    r = intersect_tin(Mesh('zero', [[0,0,0],[10,0,0],[10,10,0],[0,10,0]],
                           [[0,1,2],[0,2,3]], unit='meter'), m.line)
    result = compare_profiles(m, r)
    assert result.cut_area == case['cut_area_m2'] == 60 and result.fill_area == 0
    bridge, = [s for s in result.measurement_spans if s.origin == 'gap_bridge']
    assert (bridge.start.t, bridge.start.h, bridge.end.t, bridge.end.h) == (4,4,6,8)
    assert_geometry(result)


def test_identical_length_gap_in_disconnected_model_is_not_a_hole():
    m = analytic('disconnected')
    r = intersect_tin(Mesh('zero', [[-3,-2,0],[3,-2,0],[3,2,0],[-3,2,0]],
                           [[0,1,2],[0,2,3]], unit='meter'), m.line)
    assert [(g.t_start,g.t_end) for g in m.gaps] == [(-1,1)]
    assert m.gaps[0].kind == 'disconnected' and len(m.gaps[0].component_indices) == 2
    result = compare_profiles(m, r)
    assert result.complete and (result.cut_area, result.fill_area) == (400,0)
    assert result.measurement_ranges == result.compared_ranges == ((-3,-1),(1,3))
    assert all(s.origin == 'tin' for s in result.measurement_spans)
    assert any(n.code == 'measurement:disconnected_measurement' for n in result.diagnostics)
    assert result.gap_treatments[0].action == 'excluded'
    row = result.to_section_areas(10)
    assert row.cut_area == 400 and not row.measurement_missing and row.diagnostics
    assert_geometry(result)


def test_unknown_topology_is_retained_and_not_bridged():
    p = analytic('hole')
    p = replace(p, gaps=tuple(replace(g,kind='unclassified') for g in p.gaps))
    result = compare_profiles(p, p)
    assert result.cut_area == result.fill_area == 0 and not result.complete
    assert all(s.origin == 'tin' for s in result.measurement_spans)
    assert all(g.action == 'unresolved' for g in result.gap_treatments)
    with pytest.raises(ProfileComparisonError, match='Niepełne'):
        result.to_section_areas(0)


def test_concave_footprint_is_not_a_closed_hole_or_disconnected_parts():
    # U shape: two arms with a bottom connector below N=-1; N=0 crosses
    # the open notch [-1,1]. Same section geometry as the closed ring.
    points = [[-3,-3,100],[3,-3,100],[3,-1,100],[-3,-1,100],
              [-1,-1,100],[-1,1,100],[-3,1,100],
              [1,-1,100],[3,1,100],[1,1,100]]
    faces = [[0,1,2],[0,2,3],[3,4,5],[3,5,6],[7,2,8],[7,8,9]]
    profile = intersect_tin(Mesh('U shape',points,faces,unit='meter'),
                            SectionLine((0,0),(1,0)))
    gap, = profile.gaps
    assert (gap.t_start,gap.t_end) == (-1,1)
    assert gap.kind == 'unclassified' and gap.component_indices == (0,)
    result = compare_profiles(profile, profile)
    assert not result.complete and all(t.action == 'unresolved' for t in result.gap_treatments)


def test_topology_failure_is_explicit_and_never_fills_a_gap(monkeypatch):
    from shapely.errors import GEOSException
    def unavailable(self): raise GEOSException('test topology unavailable')
    monkeypatch.setattr(Mesh,'footprint',property(unavailable))
    profile = analytic('hole')
    assert all(g.kind == 'unclassified' for g in profile.gaps)
    assert any(n.code == 'gap_topology_unavailable' for n in profile.notices)
    assert not compare_profiles(profile,profile).complete


def test_uncertain_gap_outside_selected_range_does_not_block_known_areas():
    profile = analytic('hole')
    profile = replace(profile,gaps=tuple(replace(g,kind='unclassified') for g in profile.gaps))
    result = compare_profiles(profile,profile,t_range=(-3,-2))
    assert result.complete and result.gap_treatments == ()


def test_equal_subinterval_is_preserved_without_zero_area_polygons():
    m = strip([(0,1),(1,0),(2,0),(3,-1)])
    r = strip([(0,0),(3,0)])
    result = compare_profiles(m,r)
    assert (result.cut_area,result.fill_area) == (0.5,0.5)
    assert result.coincident_ranges == ((1,2),)
    assert result.intersection_points == ()
    assert len(result.regions) == 2
    assert_geometry(result)


def test_contact_only_measurement_is_not_fabricated_missing_or_a_table_area():
    line = SectionLine((0,0),(1,0))
    m = intersect_tin(Mesh('contact',[[0,0,5],[1,1,5],[-1,1,5]],[[0,1,2]],unit='meter'),line)
    r = intersect_tin(Mesh('zero',[[-2,-1,0],[2,-1,0],[0,1,0]],[[0,1,2]],unit='meter'),line)
    result = compare_profiles(m,r)
    assert m.status == 'point_contact'
    assert result.cut_area == result.fill_area == 0
    assert not result.complete and not result.measurement_missing
    assert any(n.code == 'empty_measurement_range' for n in result.diagnostics)
    with pytest.raises(ProfileComparisonError): result.to_section_areas(0)


def test_disjoint_profile_domains_can_report_a_single_common_endpoint():
    result = compare_profiles(strip([(0,1),(1,0)]),strip([(1,0),(2,1)]))
    assert result.intersection_points == ((1,0),)
    assert result.regions == () and not result.complete


def test_selected_range_outside_existing_measurement_is_not_missing_measurement():
    p = strip([(0,1),(10,1)])
    result = compare_profiles(p,p,t_range=(20,30))
    assert not result.measurement_missing and not result.complete
    assert result.measurement_ranges == result.regions == ()


def test_source_height_seam_keeps_raw_heights_and_separate_closed_regions():
    p = strip([(0,2),(2,2),(4,2)])
    # Existing TIN API accepts tiny raw height disagreements with diagnostics.
    # Here retain a 5e-8 step at a source span boundary without inventing a ramp.
    spans = list(p.fragments[0].spans)
    for i, span in enumerate(spans):
        if span.start.t >= 2:
            spans[i] = replace(span,start=replace(span.start,h=2+5e-8),end=replace(span.end,h=2+5e-8))
    p = replace(p,fragments=(replace(p.fragments[0],spans=tuple(spans)),))
    result = compare_profiles(p,strip([(0,0),(4,0)]))
    assert result.complete and result.cut_area == pytest.approx(8.0000001,abs=1e-14,rel=0)
    assert len(result.regions) == 2
    assert_geometry(result)


def test_reference_edge_gaps_return_partial_regions_without_extension_or_table_export():
    result = compare_profiles(strip([(0,2),(10,2)]), strip([(2,0),(8,0)]))
    assert result.cut_area == 12 and result.fill_area == 0
    assert not result.complete and not result.measurement_missing
    assert [(g.t_start,g.t_end) for g in result.uncompared_ranges] == [(0,2),(8,10)]
    assert result.compared_ranges == ((2,8),)
    with pytest.raises(ProfileComparisonError, match='Niepełne'):
        result.to_section_areas(0)
    assert_geometry(result)
    covered = compare_profiles(strip([(0,2),(10,2)]), strip([(2,0),(8,0)]), t_range=(3,7))
    assert covered.complete and covered.cut_area == 8


def test_complete_missing_measurement_and_table_transfer_with_neighbouring_alerts():
    m = strip([(0,5),(10,5)], line=SectionLine((5,0),(0,1)))
    r = strip([(0,0),(10,0)], line=m.line)
    assert m.status == 'no_intersection'
    result = compare_profiles(m,r)
    assert result.complete and result.measurement_missing and result.regions == ()
    assert result.cut_area == result.fill_area == 0
    missing = result.to_section_areas(25)
    table = build_earthworks_table([SectionAreas(0,10,0), missing, SectionAreas(50,20,0)])
    assert table.total_cut_volume == 375 and table.balance == -375
    assert [row.interval.cut_volume for row in table.rows[1:]] == [125,250]
    assert all(any(ref.diagnostic.code == 'missing_measurement' and ref.section_index == 1
                   for ref in row.interval.diagnostics) for row in table.rows[1:])


def test_reference_completely_missing_is_not_valid_zero_measurement():
    m = strip([(0,2),(10,2)])
    r = intersect_tin(Mesh('remote',[[10,0,0],[11,0,0],[10,1,0]],[[0,1,2]],unit='meter'),m.line)
    result = compare_profiles(m,r)
    assert not result.complete and not result.measurement_missing
    assert [(g.t_start,g.t_end) for g in result.uncompared_ranges] == [(0,10)]
    with pytest.raises(ProfileComparisonError): result.to_section_areas(0)


@pytest.mark.parametrize('bounds', [(0,0),(2,1),(nan,5),(0,1,2)])
def test_bad_range(bounds):
    p = strip([(0,2),(10,2)])
    with pytest.raises(ProfileComparisonError): compare_profiles(p,p,t_range=bounds)


def test_distinct_frames_and_absent_station_are_rejected():
    p = strip([(0,2),(10,2)])
    with pytest.raises(ProfileComparisonError, match='środek i kierunek'):
        compare_profiles(p,replace(p,line=SectionLine((1,0),(0,1))))
    result = compare_profiles(p,p)
    with pytest.raises(ProfileComparisonError, match='jawnie podać'):
        result.to_section_areas()
    with pytest.raises(ProfileComparisonError): result.to_section_areas(nan)


@pytest.mark.parametrize('name', list(GOLDEN['sections']))
def test_stage2_tin_to_closed_regions_and_areas(name):
    case = GOLDEN['sections'][name]
    hashes = {k.replace('\\','/'):v for k,v in GOLDEN['source_sha256'].items()}
    folder = 'synt1' if name.startswith('synt1') else 'synt2'
    axis_name = 'droga_Synt1.xml' if folder == 'synt1' else 'droga_synt2.xml'
    path = DATA/'alignments'/axis_name
    assert hashlib.sha256(path.read_bytes()).hexdigest() == hashes[f'_DATA/{folder}/{axis_name}']
    frame = locate_section(load_alignment(path),float(case['station']))
    profiles = []
    for role in ('measurement','reference'):
        source = case[role].replace('\\','/')
        path = DATA/'tin_profiles'/Path(source).name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == hashes[source]
        profiles.append(intersect_tin(load(path),frame,t_range=tuple(map(float,case['range']))))
    result = compare_profiles(*profiles)
    assert result.complete and not result.measurement_missing and not result.uncompared_ranges
    assert result.cut_area == pytest.approx(float(case['areas']['cut']),abs=1e-4,rel=0)
    assert result.fill_area == pytest.approx(float(case['areas']['fill']),abs=1e-4,rel=0)
    # Independent saved polygons, not values generated from current comparison.
    for kind in ('cut','fill'):
        actual = unary_union([Polygon(r.vertices) for r in result.regions if r.kind == kind])
        expected = unary_union([Polygon([(float(t),float(h)) for t,h in p['vertices']])
                                for p in case['polygons'][kind]])
        assert actual.symmetric_difference(expected).area < 1e-4
    assert_geometry(result)
    row = result.to_section_areas()
    assert row.station == float(case['station'])
    with pytest.raises(ProfileComparisonError): result.to_section_areas(frame.station+1)


def test_local_real2_A_keeps_disconnected_measurement_gap():
    manifest = json.loads((DATA/'tin_profiles/sources.json').read_bytes())
    root = Path(os.environ.get('OBMIAROWNIA_PROFILE_DATA_DIR',DATA.parents[2]/'_DATA'))
    models = []
    for case in (manifest['local_cases'][0],manifest['local_cases'][2]):
        path = root/Path(case['path']).relative_to('_DATA')
        if not path.is_file(): pytest.skip(f'Brak lokalnego źródła {path}')
        assert hashlib.sha256(path.read_bytes()).hexdigest() == case['sha256'], f'Niezgodny hash {path}'
        models.append(load(path))
    case = manifest['local_cases'][0]
    line = SectionLine(tuple(case['center_en']),tuple(case['normal_en']))
    m,r = [intersect_tin(model,line) for model in models]
    gap, = [g for g in m.gaps if g.kind == 'disconnected']
    assert gap.t_end-gap.t_start == pytest.approx(60.061438259,abs=1e-6,rel=0)
    result = compare_profiles(m,r)
    assert any(g.action == 'excluded' and g.role == 'measurement' for g in result.gap_treatments)
    assert all(s.origin == 'tin' for s in result.measurement_spans)
    assert all(region.vertices[-1] == region.vertices[0] for region in result.regions)
    assert all(region.measurement_spans[-1].end[0] <= gap.t_start
               or region.measurement_spans[0].start[0] >= gap.t_end for region in result.regions)
    # This checks gap semantics only, not independent correctness of real areas.
