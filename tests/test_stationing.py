"""Plan stationing: analytic fixtures and the independent stage-2 oracle."""
import hashlib
import json
from math import hypot, sqrt
from pathlib import Path

import pytest

from obmiarownia.alignment import load_alignment
from obmiarownia.stationing import (
    MERGE_TOLERANCE_M, StationMode, StationingError,
    generate_sections, generate_stations, locate_section,
)


DATA = Path(__file__).parent / 'data' / 'cross_sections'
ROOT = Path(__file__).resolve().parents[1]
REFERENCE_SHA256 = '4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455'


def oracle():
    raw = (DATA / 'reference-values.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == REFERENCE_SHA256
    return json.loads(raw)


def source_axis(dataset, *, local=False):
    golden = oracle()
    name = 'droga_Synt1.xml' if dataset == 'synt1' else 'droga_synt2.xml'
    relative = f'_DATA/{dataset}/{name}'
    path = ROOT / relative if local else DATA / 'alignments' / name
    if local and not path.is_file():
        pytest.skip(f'Brak lokalnego źródła: {relative}')
    hashes = {key.replace('\\', '/'): value for key, value in golden['source_sha256'].items()}
    assert hashlib.sha256(path.read_bytes()).hexdigest() == hashes[relative]
    return load_alignment(path), golden


def make_axis(tmp_path, *, origin=0, points=((0, 0), (200, 0)),
              stations=None, lengths=None, axis_length=None, profiles=''):
    """Versioned analytic definition: E,N points; LandXML writes N,E."""
    geometry = []
    station = origin
    for i, (start, end) in enumerate(zip(points, points[1:])):
        length = lengths[i] if lengths is not None else hypot(end[0]-start[0], end[1]-start[1])
        station = stations[i] if stations is not None else station
        geometry.append(f'<Line staStart="{station}" length="{length}">'
                        f'<Start>{start[1]} {start[0]}</Start>'
                        f'<End>{end[1]} {end[0]}</End></Line>')
        station += length
    total = axis_length if axis_length is not None else station-origin
    path = tmp_path / 'stationing.xml'
    path.write_text('<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2">'
                    '<Units><Metric linearUnit="meter"/></Units><Alignments>'
                    f'<Alignment name="test" staStart="{origin}" length="{total}">'
                    '<CoordGeom>' + ''.join(geometry) + '</CoordGeom>' + profiles +
                    '</Alignment></Alignments></LandXML>', encoding='utf-8')
    return load_alignment(path)


def values(axis, start, end, step, **kwargs):
    return [mark.value for mark in generate_stations(axis, start, end, step, **kwargs)]


@pytest.mark.parametrize('mode,start,end,step,expected', [
    ('full_chainage', 13, 88, 25, [13, 25, 50, 75, 88]),
    ('from_start', 13, 88, 25, [13, 38, 63, 88]),
    ('full_chainage', 13, 90, 25, [13, 25, 50, 75, 90]),
    ('from_start', 13, 90, 25, [13, 38, 63, 88, 90]),
    ('full_chainage', 0, 100, 25, [0, 25, 50, 75, 100]),
    ('from_start', 0, 100, 25, [0, 25, 50, 75, 100]),
    ('full_chainage', 13, 18, 25, [13, 18]),
    ('from_start', 13, 18, 25, [13, 18]),
])
def test_regular_modes_and_both_endpoints(tmp_path, mode, start, end, step, expected):
    axis = make_axis(tmp_path)
    assert values(axis, start, end, step, mode=mode) == expected


@pytest.mark.parametrize('origin,start,end,mode,expected', [
    (100, 113, 188, 'full_chainage', [113, 125, 150, 175, 188]),
    (100, 113, 188, 'from_start', [113, 138, 163, 188]),
    (-100, -88, -13, 'full_chainage', [-88, -75, -50, -25, -13]),
    (-100, -88, -13, 'from_start', [-88, -63, -38, -13]),
    (-100, -13, 38, 'full_chainage', [-13, 0, 25, 38]),
])
def test_nonzero_and_negative_stationing(tmp_path, origin, start, end, mode, expected):
    assert values(make_axis(tmp_path, origin=origin), start, end, 25, mode=mode) == expected


def test_decimal_grid_and_no_presentation_rounding(tmp_path):
    axis = make_axis(tmp_path)
    assert values(axis, 0.1, 0.4, 0.1) == [0.1, 0.2, 0.3, 0.4]
    assert values(axis, 0.123456789, 0.423456789, 0.1, mode=StationMode.FROM_START) == [
        0.123456789, 0.223456789, 0.323456789, 0.423456789]


def test_small_steps_and_boundaries_are_not_collapsed(tmp_path):
    axis = make_axis(tmp_path)
    layout = generate_sections(axis, 0, 4e-7, 1e-7)
    assert [s.station for s in layout.sections] == [0, 1e-7, 2e-7, 3e-7, 4e-7]
    assert layout.merge_tolerance_m == 2.5e-8
    assert values(axis, 0, 1e-8, 25) == [0, 1e-8]


def test_vertex_on_grid_has_all_reasons_once(tmp_path):
    axis = make_axis(tmp_path, points=((0, 0), (50, 0), (50, 50)))
    marks = generate_stations(axis, 0, 100, 25, include_vertices=True)
    assert [m.value for m in marks] == [0, 25, 50, 75, 100]
    assert {(r.kind, r.segment_index) for r in marks[2].reasons} == {
        ('regular', None), ('segment_end', 0), ('segment_start', 1)}
    assert {r.kind for r in marks[0].reasons} == {
        'range_start', 'regular', 'alignment_start', 'segment_start'}
    assert {r.kind for r in marks[-1].reasons} == {
        'range_end', 'regular', 'alignment_end', 'segment_end'}


def test_near_grid_vertex_preserves_sources_and_boundary_priority(tmp_path):
    vertex = 50.0000005
    axis = make_axis(tmp_path, points=((0, 0), (vertex, 0), (vertex, 50)))
    layout = generate_sections(axis, 0, 100, 25, include_vertices=True)
    assert [s.station for s in layout.sections] == [0, 25, vertex, 75, 100]
    section = layout.sections[2]
    assert {r.source_station for r in section.reasons} == {50, vertex}
    assert 'stations_merged' in {n.code for n in section.notices}
    assert layout.merge_tolerance_m == MERGE_TOLERANCE_M
    # The explicitly requested bound wins over a nearby vertex or grid point.
    marks = generate_stations(axis, 0, vertex+2e-7, 25, include_vertices=True)
    assert marks[-1].value == vertex+2e-7
    assert {r.kind for r in marks[-1].reasons} == {'range_end', 'regular', 'segment_end', 'segment_start'}
    # Sources outside the exact interval do not leak through tolerance matching.
    marks = generate_stations(axis, 0, vertex-2e-7, 25, include_vertices=True)
    assert not any(r.kind == 'segment_end' for r in marks[-1].reasons)


def test_merge_has_bounded_diameter_not_transitive_chain(tmp_path):
    axis = make_axis(tmp_path, points=((0, 0), (50, 0), (50.00000075, 0), (100, 0)))
    marks = generate_stations(axis, 0, 100, 50.0000015, include_vertices=True)
    nearby = [mark for mark in marks if 49 < mark.value < 51]
    assert len(nearby) == 2
    assert nearby[0].value == 50
    assert nearby[1].value == 50.0000015
    for mark in marks:
        sources = [r.source_station for r in mark.reasons]
        assert max(sources)-min(sources) <= MERGE_TOLERANCE_M


@pytest.mark.parametrize('start,end,step', [
    (10, 10, 1), (20, 10, 1), (-1, 20, 1), (0, 201, 1),
    (-1e-12, 20, 1), (0, 200+1e-12, 1),
    (0, 20, 0), (0, 20, -1), (0, 20, float('nan')),
    (0, 20, float('inf')), (float('nan'), 20, 1), (0, float('inf'), 1),
    (False, 20, 1), (0, 20, True), (0, 20, 'abc'),
])
def test_invalid_range_and_step(tmp_path, start, end, step):
    with pytest.raises(StationingError):
        generate_stations(make_axis(tmp_path), start, end, step)


def test_invalid_mode_flag_axis_and_station(tmp_path):
    axis = make_axis(tmp_path)
    with pytest.raises(StationingError, match='tryb'):
        generate_stations(axis, 0, 100, 25, mode='other')
    with pytest.raises(StationingError, match='logiczną'):
        generate_stations(axis, 0, 100, 25, include_vertices='yes')
    with pytest.raises(StationingError, match='load_alignment'):
        locate_section(None, 0)
    for station in [-1, 201, float('inf'), float('nan'), True]:
        with pytest.raises(StationingError):
            locate_section(axis, station)


def test_explicit_resource_and_float_resolution_limits(tmp_path):
    axis = make_axis(tmp_path)
    with pytest.raises(StationingError, match='limit'):
        generate_stations(axis, 0, 100, 1e-6)
    axis = make_axis(tmp_path, origin=1e15, points=((0, 0), (10, 0)))
    with pytest.raises(StationingError, match='float64'):
        generate_stations(axis, 1e15, 1e15+10, 0.01)


@pytest.mark.parametrize('points,tangent,normal,center', [
    (((2, 3), (102, 3)), (1, 0), (0, -1), (27, 3)),
    (((2, 3), (2, 103)), (0, 1), (1, 0), (2, 28)),
    (((2, 3), (62, 83)), (0.6, 0.8), (0.8, -0.6), (17, 23)),
])
def test_position_and_right_normal_on_line(tmp_path, points, tangent, normal, center):
    axis = make_axis(tmp_path, origin=-10, points=points)
    frame = locate_section(axis, 15)
    assert frame.center_en == pytest.approx(center, abs=1e-12)
    assert frame.tangent_en == pytest.approx(tangent, abs=1e-12)
    assert frame.normal_en == pytest.approx(normal, abs=1e-12)
    assert hypot(*frame.normal_en) == pytest.approx(1, abs=1e-15)
    assert frame.geometry_station == frame.station == 15
    assert frame.segment_indices == (0,)


@pytest.mark.parametrize('dataset', ['synt1', 'synt2'])
@pytest.mark.parametrize('local', [False, True], ids=['portable', 'local_DATA'])
def test_independent_stage2_frames(dataset, local):
    axis, golden = source_axis(dataset, local=local)
    before = axis.segments
    if dataset == 'synt1':
        layout = generate_sections(axis, 0, 750, 250)
        names = [f'synt1_flat_{s}' for s in [0, 250, 500, 750]]
    else:
        layout = generate_sections(axis, 50, 150, 100, mode='from_start', include_vertices=True)
        names = [f'synt2_fixed_{s}' for s in [50, '100.318563', 150]]
    assert len(layout.sections) == len(names)
    for frame, name in zip(layout.sections, names):
        wanted = golden['sections'][name]
        assert frame.station == float(wanted['station'])
        assert frame.center_en == pytest.approx(tuple(map(float, wanted['center_E_N'])), abs=1e-8, rel=0)
        assert frame.tangent_en == pytest.approx(tuple(map(float, wanted['tangent_E_N'])), abs=1e-11, rel=0)
        assert frame.normal_en == pytest.approx(tuple(-float(v) for v in wanted['positive_offset_normal_E_N']), abs=1e-11, rel=0)
    assert axis.segments == before
    assert set(axis.notices) <= set(layout.notices)
    if dataset == 'synt2':
        frame = layout.sections[1]
        assert frame.center_en == (axis.segments[0].end.e, axis.segments[0].end.n)
        assert frame.center_en != (axis.segments[1].start.e, axis.segments[1].start.n)
        assert 'joint_endpoint_choice' in {n.code for n in frame.notices}
        assert frame.segment_indices == (0, 1)


def test_route_points_only_profiles_remain_metadata():
    axis, _ = source_axis('synt1')
    marks = generate_stations(axis, 0, axis.station_end, 1000, include_vertices=True)
    assert [m.value for m in marks] == [0, axis.station_end]
    assert len(axis.info.profiles) == 1
    assert not any(m.value == 942.395 for m in marks)  # raw profile endpoint, not a route vertex


def test_declared_length_does_not_rescale_line_or_hide_endpoint(tmp_path):
    axis = make_axis(tmp_path, points=((0, 0), (10, 0)), lengths=[10.0000005])
    assert locate_section(axis, 5).center_en == (5, 0)
    assert locate_section(axis, axis.station_end).center_en == (10, 0)
    assert axis.notices  # source length difference remains diagnostic


def test_outer_declared_station_difference_is_explicit(tmp_path):
    axis = make_axis(tmp_path, points=((0, 0), (10, 0)),
                     stations=[4e-7], axis_length=10)
    first = locate_section(axis, 0)
    last = locate_section(axis, 10)
    assert first.center_en == (0, 0) and first.geometry_station == 4e-7
    assert last.center_en == (10, 0) and last.geometry_station == 10.0000004
    assert 'station_matched_to_endpoint' in {n.code for n in first.notices}
    assert 'station_matched_to_endpoint' in {n.code for n in last.notices}


def test_xy_and_station_joint_discrepancies_remain_visible(tmp_path):
    # Independent records for a 0.5 micrometre XY gap and 0.3 micrometre station gap.
    path = tmp_path / 'gap.xml'
    path.write_text('''<LandXML><Units><Metric linearUnit="meter"/></Units><Alignments>
      <Alignment staStart="0" length="100.0000003"><CoordGeom>
      <Line staStart="0" length="50"><Start>0 0</Start><End>0 50</End></Line>
      <Line staStart="50.0000003" length="50"><Start>0.0000003 50.0000004</Start>
      <End>50.0000003 50.0000004</End></Line></CoordGeom></Alignment>
      </Alignments></LandXML>''', encoding='utf-8')
    axis = load_alignment(path)
    before = axis.segments
    frame = locate_section(axis, 50.0000003)
    assert frame.station == 50.0000003 and frame.geometry_station == 50
    assert frame.center_en == (50, 0)
    assert frame.normal_en == pytest.approx((1/sqrt(2), -1/sqrt(2)), abs=1e-14)
    assert set(axis.notices) <= set(frame.notices)
    assert {'joint_endpoint_choice', 'station_matched_to_joint'} <= {n.code for n in frame.notices}
    assert axis.segments == before
    layout = generate_sections(axis, 0, axis.station_end, 50, include_vertices=True)
    assert sum(abs(frame.station-50) < 1e-6 for frame in layout.sections) == 1
    middle = next(frame for frame in layout.sections if frame.station == 50)
    assert {r.source_station for r in middle.reasons} == {50, 50.0000003}


@pytest.mark.parametrize('end', [(0, 0), (0, 1e-12)])
def test_opposing_or_numerically_opposing_directions_are_ambiguous(tmp_path, end):
    axis = make_axis(tmp_path, points=((0, 0), (10, 0), end))
    with pytest.raises(StationingError, match='dwusieczna'):
        locate_section(axis, 10)
    with pytest.raises(StationingError, match='dwusieczna'):
        generate_sections(axis, 0, 20, 10)


def test_collinear_forward_joint_is_unambiguous(tmp_path):
    axis = make_axis(tmp_path, points=((0, 0), (10, 0), (20, 0)))
    frame = locate_section(axis, 10)
    assert frame.center_en == (10, 0)
    assert frame.tangent_en == (1, 0) and frame.normal_en == (0, -1)


def test_bisector_on_regular_grid_without_optional_vertices(tmp_path):
    axis = make_axis(tmp_path, points=((0, 0), (0, 10), (-10, 10)))
    layout = generate_sections(axis, 0, 20, 10)
    frame = layout.sections[1]
    assert frame.center_en == (0, 10)
    assert frame.tangent_en == pytest.approx((-1/sqrt(2), 1/sqrt(2)), abs=1e-14)
    assert frame.normal_en == pytest.approx((1/sqrt(2), 1/sqrt(2)), abs=1e-14)
    assert {r.kind for r in frame.reasons} == {'regular'}
    # A numerically equivalent requested station is reported, not silently moved.
    matched = locate_section(axis, 10+2e-7)
    assert matched.station == 10+2e-7 and matched.geometry_station == 10
    assert matched.center_en == frame.center_en
    assert 'station_matched_to_joint' in {n.code for n in matched.notices}


def test_multiple_nearby_joints_are_not_silently_chosen(tmp_path):
    axis = make_axis(tmp_path, points=((0, 0), (10, 0), (10.0000005, 0), (20, 0)))
    with pytest.raises(StationingError, match='wielu styków'):
        locate_section(axis, 10.0000002)
