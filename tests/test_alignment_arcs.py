"""Circular geometry: analytic cases and independent Decimal/legacy oracles."""
import hashlib
import json
from math import hypot, pi, sqrt
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from obmiarownia.alignment import (
    AlignmentError, ArcSegment, UnsupportedAlignmentError, load_alignment,
)
from obmiarownia.stationing import (
    JOINT_TOLERANCE_M, MERGE_TOLERANCE_M, StationingError,
    generate_sections, generate_stations, locate_section,
)


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).parent / 'data/cross_sections'
ARCS = DATA / 'arcs'
QUARTER = 5*pi


def curve(*, rot='ccw', start='0 10', end='10 0', center='0 0',
          radius='10', length=QUARTER, station=0, extra='', attrs=''):
    length_attr = '' if length is None else f' length="{length}"'
    return (f'<Curve rot="{rot}" crvType="arc" radius="{radius}" staStart="{station}"{length_attr} {attrs}>'
            f'<Start>{start}</Start><Center>{center}</Center><End>{end}</End>{extra}</Curve>')


def line(start, end, length, station):
    return f'<Line length="{length}" staStart="{station}"><Start>{start}</Start><End>{end}</End></Line>'


def axis_file(tmp_path, geometry, origin=0):
    path = tmp_path / 'circular.xml'
    path.write_text('<LandXML><Units><Metric linearUnit="meter"/></Units><Alignments>'
                    f'<Alignment staStart="{origin}"><CoordGeom>{geometry}'
                    '</CoordGeom></Alignment></Alignments></LandXML>', encoding='utf-8')
    return path


@pytest.mark.parametrize('rotation,sign', [('ccw', 1), ('cw', -1)])
def test_analytic_quarter_circle_endpoints_midpoint_and_directions(tmp_path, rotation, sign):
    path = axis_file(tmp_path, curve(rot=rotation, end=f'{sign*10} 0', station=-20), origin=-20)
    source = path.read_bytes()
    axis = load_alignment(path)
    arc, = axis.segments
    assert isinstance(arc, ArcSegment)
    assert arc.rotation == rotation and arc.radius == 10
    assert arc.geometric_length == pytest.approx(QUARTER, abs=1e-13)
    expected = [(0, (10, 0), (0, sign)),
                (QUARTER/2, (5*sqrt(2), sign*5*sqrt(2)), (-1/sqrt(2), sign/sqrt(2))),
                (QUARTER, (0, sign*10), (-1, 0))]
    for distance, position, tangent in expected:
        frame = locate_section(axis, -20+distance)
        assert frame.center_en == pytest.approx(position, abs=1e-12, rel=0)
        assert frame.tangent_en == pytest.approx(tangent, abs=1e-14, rel=0)
        assert frame.normal_en == pytest.approx((tangent[1], -tangent[0]), abs=1e-14, rel=0)
        assert hypot(*frame.normal_en) == pytest.approx(1, abs=1e-15)
    assert path.read_bytes() == source


def test_major_arc_is_not_silently_replaced_by_minor_arc(tmp_path):
    axis = load_alignment(axis_file(tmp_path, curve(end='-10 0', length=15*pi)))
    arc, = axis.segments
    assert arc.sweep_angle == pytest.approx(3*pi/2, abs=1e-14)
    frame = locate_section(axis, arc.length/2)
    assert frame.center_en == pytest.approx((-5*sqrt(2), 5*sqrt(2)), abs=1e-12)


def test_missing_arc_length_is_derived_from_radius_and_directed_angle(tmp_path):
    axis = load_alignment(axis_file(tmp_path, curve(length=None)))
    arc, = axis.segments
    assert arc.length == pytest.approx(QUARTER, abs=1e-13)
    assert arc.length_source == 'coordinates'
    assert 'length' not in dict(arc.attributes)
    assert 'length_derived' in {n.code for n in axis.notices}


def test_line_arc_line_continuous_tangents_and_coincident_reasons(tmp_path):
    geometry = line('-10 10', '0 10', 10, 0) + curve(station=10)
    geometry += line('10 0', '10 -10', 10, 10+QUARTER)
    axis = load_alignment(axis_file(tmp_path, geometry))
    start = locate_section(axis, 10)
    end = locate_section(axis, 10+QUARTER)
    assert start.center_en == (10, 0) and start.normal_en == (1, 0)
    assert end.center_en == (0, 10) and end.normal_en == (0, 1)
    assert start.segment_indices == (0, 1) and end.segment_indices == (1, 2)
    marks = generate_stations(axis, 0, axis.station_end, 10, include_vertices=True)
    joint = next(m for m in marks if m.value == 10)
    assert {(r.kind, r.segment_index) for r in joint.reasons} == {
        ('regular', None), ('segment_end', 0), ('segment_start', 1), ('curve_start', 1)}
    arc_end = next(m for m in marks if m.value == 10+QUARTER)
    assert {'curve_end', 'segment_end', 'segment_start'} <= {r.kind for r in arc_end.reasons}


def test_curve_curve_joint_uses_endpoint_tangents(tmp_path):
    geometry = curve() + curve(rot='cw', start='10 0', center='20 0', end='20 -10', station=QUARTER)
    axis = load_alignment(axis_file(tmp_path, geometry))
    frame = locate_section(axis, QUARTER)
    assert frame.center_en == (0, 10)
    assert frame.tangent_en == (-1, 0) and frame.normal_en == (0, 1)
    assert frame.segment_indices == (0, 1)


def test_arc_line_break_uses_bisector_and_opposing_tangents_fail(tmp_path):
    axis = load_alignment(axis_file(tmp_path, curve()+line('10 0', '20 0', 10, QUARTER)))
    frame = locate_section(axis, QUARTER)
    assert frame.tangent_en == pytest.approx((-1/sqrt(2), 1/sqrt(2)), abs=1e-14)
    axis = load_alignment(axis_file(tmp_path, curve()+line('10 0', '10 10', 10, QUARTER)))
    with pytest.raises(StationingError, match='dwusieczna'):
        locate_section(axis, QUARTER)


def test_pi_is_preserved_as_off_axis_metadata_not_an_automatic_section(tmp_path):
    extra = '<PI name="W1">10 10 99</PI><Feature code="Curve"><Property label="style" value="test"/></Feature>'
    axis = load_alignment(axis_file(tmp_path, curve(extra=extra, attrs='dirStart="0" chord="14.142135623730951"')))
    arc, = axis.segments
    assert (arc.pi.e, arc.pi.n, arc.pi.source_height) == (10, 10, 99)
    assert hypot(arc.pi.e-arc.center.e, arc.pi.n-arc.center.n) > arc.radius
    assert dict(next(e for e in arc.elements if e.tag == 'PI').attributes)['name'] == 'W1'
    assert dict(arc.attributes)['dirStart'] == '0'  # retained, not used as a tangent
    marks = generate_stations(axis, 0, axis.station_end, 100, include_vertices=True)
    assert [m.value for m in marks] == [0, axis.station_end]
    assert {'curve_start', 'regular'} <= {r.kind for r in marks[0].reasons}


@pytest.mark.parametrize('change,match', [
    ({'radius': '0'}, 'dodatnia'), ({'radius': '-10'}, 'dodatnia'),
    ({'radius': 'NaN'}, 'NaN'), ({'radius': '11'}, 'promień'),
    ({'center': '0 10'}, 'promienia'), ({'center': '1 1'}, 'promień'),
    ({'rot': 'left'}, 'rot'), ({'length': 10}, 'długość'),
    ({'length': 20*pi}, 'pełny okrąg'), ({'rot': 'cw'}, 'długość'),
    ({'end': '0 10'}, 'zerowa'), ({'attrs': 'chord="1"'}, 'cięciwa'),
])
def test_invalid_or_inconsistent_arc_is_not_loaded(tmp_path, change, match):
    with pytest.raises(AlignmentError, match=match):
        load_alignment(axis_file(tmp_path, curve(**change)))


def test_missing_center_and_unsupported_curve_type(tmp_path):
    with pytest.raises(AlignmentError, match='Center'):
        load_alignment(axis_file(tmp_path, curve().replace('<Center>0 0</Center>', '')))
    with pytest.raises(UnsupportedAlignmentError, match='crvType'):
        load_alignment(axis_file(tmp_path, curve().replace('crvType="arc"', 'crvType="chord"')))


@pytest.mark.parametrize('gap', [5e-7, 5e-5, 1e-4])
@pytest.mark.parametrize('sign', [-1, 1])
def test_accepted_station_gaps_and_overlaps_have_explicit_limits(tmp_path, gap, sign):
    delta = gap*sign
    geometry = line('-10 10', '0 10', 10, -10) + curve(station=delta)
    path = axis_file(tmp_path, geometry, origin=-10)
    original = path.read_bytes()
    axis = load_alignment(path)
    assert JOINT_TOLERANCE_M == MERGE_TOLERANCE_M == 1e-6
    assert any(n.code == 'station_rounding' for n in axis.notices)
    if gap < 1e-6:
        assert locate_section(axis, delta/2).center_en == (10, 0)
    else:
        message = 'Luka pikietażu' if sign > 0 else 'nakładanie pikietażu'
        with pytest.raises(StationingError, match=message):
            locate_section(axis, delta/2)
    # Matching either stored boundary does not increase the matching radius.
    for value in (0, delta):
        frame = locate_section(axis, value)
        assert frame.center_en == (10, 0) and frame.geometry_station == 0
        assert frame.normal_en == (1, 0)
    if gap > 1e-6:
        marks = generate_stations(axis, -10, axis.station_end, 100, include_vertices=True)
        assert {0, delta} <= {m.value for m in marks}
    assert path.read_bytes() == original


@pytest.mark.parametrize('gap', [5e-7, 5e-5, 1e-4])
def test_xy_gap_does_not_create_station_gap_or_repair_sources(tmp_path, gap):
    geometry = line('-10 10', '0 10', 10, -10)
    geometry += curve(start=f'0 {10+gap}', center=f'0 {gap}', end=f'10 {gap}')
    axis = load_alignment(axis_file(tmp_path, geometry, origin=-10))
    frame = locate_section(axis, 0)
    assert frame.center_en == (10, 0) and frame.normal_en == (1, 0)
    assert axis.segments[1].start.e == 10+gap
    assert 'joint_endpoint_choice' in {n.code for n in frame.notices}
    assert locate_section(axis, 1).segment_indices == (1,)


def arc_reference():
    return json.loads((ARCS/'reference-values.json').read_text(encoding='utf-8'))


def assert_hash(path, digest):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, f'Zmienione źródło: {path}'


@pytest.mark.parametrize('local', [False, True], ids=['portable', 'local_DATA'])
def test_entire_jd3a_and_independent_reference(local):
    golden = arc_reference()
    path = ROOT/'_DATA/real2/JD3a.xml' if local else ARCS/'JD3a.xml'
    if local and not path.is_file():
        pytest.skip('Brak lokalnego _DATA/real2/JD3a.xml')
    assert_hash(path, golden['sources_sha256']['_DATA/real2/JD3a.xml'])
    axis = load_alignment(path)
    assert axis.info.name == 'JD3a' and len(axis.segments) == 8
    assert sum(isinstance(s, ArcSegment) for s in axis.segments) == 3
    assert axis.station_end == 112.0830532
    assert len(axis.info.profiles) == 1
    for row in golden['JD3a']:
        frame = locate_section(axis, float(row['station']))
        for field in ('center_en', 'tangent_en', 'normal_en'):
            tolerance = 1e-8 if field == 'center_en' else 2e-10
            assert getattr(frame, field) == pytest.approx(tuple((-1 if field == 'normal_en' else 1)*float(v) for v in row[field]), abs=tolerance, rel=0)
        assert frame.segment_indices == tuple(row['segment_indices'])
    layout = generate_sections(axis, 0, axis.station_end, 10, include_vertices=True)
    assert len(layout.sections) == 20
    # Actual source vertex W is a line-line break, not a PI projected onto the arc.
    frame = locate_section(axis, 100.5066969)
    assert frame.normal_en == pytest.approx((0.0470600985087759, 0.9988920597984271), abs=2e-10, rel=0)


@pytest.mark.parametrize('local', [False, True], ids=['portable', 'local_DATA'])
def test_real1_arc_against_preserved_stage2_midpoint(tmp_path, local):
    raw = (DATA/'reference-values.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == '4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455'
    old = json.loads(raw)['real1']['first_arc']
    golden = arc_reference()
    path = ARCS/'real1-first-arc.xml'
    assert_hash(path, golden['fixtures_sha256'][path.name])
    if local:
        full = ROOT/'_DATA/real1/DK29.xml'
        if not full.is_file():
            pytest.skip('Brak lokalnego _DATA/real1/DK29.xml')
        assert_hash(full, golden['sources_sha256']['_DATA/real1/DK29.xml'])
        curve_node = next(n for n in ET.parse(full).getroot().find('.//{*}CoordGeom') if n.tag.endswith('}Curve'))
        fixture_curve = ET.parse(path).getroot().find('.//{*}Curve')
        assert ET.tostring(curve_node) == ET.tostring(fixture_curve)
    axis = load_alignment(path)
    frame = locate_section(axis, float(old['mid_station']))
    assert frame.center_en == pytest.approx(tuple(map(float, reversed(old['mid_N_E']))), abs=1e-6, rel=0)
    arc, = axis.segments
    assert dict(arc.attributes) == old['attributes']
    assert arc.rotation == 'cw' and arc.radius == 1000


def test_local_dp1163f_is_loaded_as_a_complete_axis():
    path = ROOT/'_DATA/real2/DP1163F.xml'
    if not path.is_file():
        pytest.skip('Brak lokalnego _DATA/real2/DP1163F.xml')
    assert_hash(path, arc_reference()['sources_sha256']['_DATA/real2/DP1163F.xml'])
    from obmiarownia.alignment import ClothoidSegment
    axis = load_alignment(path)
    assert len(axis.segments) == 14
    assert sum(isinstance(segment, ClothoidSegment) for segment in axis.segments) == 6
