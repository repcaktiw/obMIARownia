"""Clothoids: immutable independent references, analytic joins, bad parameters."""
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
from math import cos, hypot, inf, sin
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from obmiarownia.alignment import (
    AlignmentError, ClothoidSegment, UnsupportedAlignmentError, load_alignment,
)
from obmiarownia.stationing import (
    JOINT_TOLERANCE_M, MERGE_TOLERANCE_M, StationingError,
    generate_sections, generate_stations, locate_section,
)

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).parent/'data/cross_sections'
FIXTURES = DATA/'clothoids'
REFERENCE_HASH = '43db1ce09b18e4d2e4610fd6be27a33e518794d33de854d571294de29268968c'


def reference():
    raw = (FIXTURES/'reference-values.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == REFERENCE_HASH
    return json.loads(raw)


def check_hash(path, digest):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, f'Zmienione źródło: {path}'


def fixture(name):
    path = FIXTURES/name
    check_hash(path, reference()['fixtures_sha256'][name])
    return path


def compare(frame, row, *, xy=1e-8, direction=2e-10):
    for field in ('center_en', 'tangent_en', 'normal_en'):
        assert getattr(frame, field) == pytest.approx(tuple((-1 if field == 'normal_en' else 1)*float(v) for v in row[field]),
            abs=xy if field == 'center_en' else direction, rel=0)
    assert hypot(*frame.tangent_en) == pytest.approx(1, abs=1e-15, rel=0)


@pytest.mark.parametrize('name', ['enter-cw', 'enter-ccw', 'exit-cw', 'exit-ccw'])
def test_synthetic_known_clothoids_at_start_interior_end(name):
    axis = load_alignment(fixture(name+'.xml'))
    segment, = axis.segments
    assert isinstance(segment, ClothoidSegment)
    assert segment.radius_start == (inf if name.startswith('enter') else 1000)
    assert segment.radius_end == (1000 if name.startswith('enter') else inf)
    for row in reference()['synthetic'][name]:
        frame = locate_section(axis, 1000+float(row['local_s']))
        compare(frame, row, xy=1e-11, direction=1e-14)
        assert segment.position_en_at(float(row['local_s'])) == frame.center_en
    assert segment.tangent_start_en == (1, 0)
    assert segment.geometric_length == segment.length == 200
    assert segment.station_start == 1000 and segment.station_end == 1200
    assert segment.pi.source_height is None
    assert segment.tangent_end_en == segment.tangent_en_at(200)
    assert abs(segment.curvature_rate) == 1/200000


def write_geometry(tmp_path, geometry, origin=990):
    root = ET.Element('LandXML')
    ET.SubElement(ET.SubElement(root, 'Units'), 'Metric', linearUnit='meter')
    axis = ET.SubElement(ET.SubElement(root, 'Alignments'), 'Alignment', staStart=str(origin))
    container = ET.SubElement(axis, 'CoordGeom')
    for node in geometry:
        container.append(node)
    path = tmp_path/'spiral.xml'
    ET.ElementTree(root).write(path, encoding='utf-8', xml_declaration=True)
    return path


def line(start, end, station, length):
    result = ET.Element('Line', staStart=str(station), length=str(length))
    for tag, (e, n) in [('Start', start), ('End', end)]:
        ET.SubElement(result, tag).text = f'{n} {e}'
    return result


def transformed_spiral(name, station, start, angle):
    node = deepcopy(ET.parse(fixture(name+'.xml')).getroot().find('.//Spiral'))
    node.set('staStart', str(station))
    for tag in ('Start', 'PI', 'End'):
        point = node.find(tag)
        n, e = map(float, point.text.split())
        point.text = f'{start[1]+e*sin(angle)+n*cos(angle)} {start[0]+e*cos(angle)-n*sin(angle)}'
    return node


@pytest.mark.parametrize('rotation,sign', [('ccw', 1), ('cw', -1)])
def test_line_spiral_arc_spiral_line_and_characteristic_reasons(tmp_path, rotation, sign):
    entry = transformed_spiral('enter-'+rotation, 1000, (0, 0), 0)
    n, e = map(float, entry.findtext('End').split())
    center = (e-sign*1000*sin(sign*.1), n+sign*1000*cos(sign*.1))
    radial = e-center[0], n-center[1]
    arc_end = (center[0]+radial[0]*cos(.2)-sign*radial[1]*sin(.2),
               center[1]+sign*radial[0]*sin(.2)+radial[1]*cos(.2))
    arc = ET.Element('Curve', crvType='arc', rot=rotation, radius='1000', length='200', staStart='1200')
    for tag, point in [('Start', (e, n)), ('Center', center), ('End', arc_end)]:
        ET.SubElement(arc, tag).text = f'{point[1]} {point[0]}'
    exit_node = transformed_spiral('exit-'+rotation, 1400, arc_end, sign*.3)
    n, e = map(float, exit_node.findtext('End').split())
    outgoing = line((e, n), (e+10*cos(.4), n+sign*10*sin(.4)), 1600, 10)
    axis = load_alignment(write_geometry(tmp_path, [line((-10, 0), (0, 0), 990, 10), entry, arc, exit_node, outgoing]))
    for station, heading in [(1000, 0), (1200, sign*.1), (1400, sign*.3), (1600, sign*.4)]:
        frame = locate_section(axis, station)
        assert frame.tangent_en == pytest.approx((cos(heading), sin(heading)), abs=1e-14, rel=0)
        assert frame.normal_en == pytest.approx((sin(heading), -cos(heading)), abs=1e-14, rel=0)
        assert len(frame.segment_indices) == 2
    marks = generate_stations(axis, 990, 1610, 200, include_vertices=True)
    assert [mark.value for mark in marks] == [990, 1000, 1200, 1400, 1600, 1610]
    assert {r.kind for r in marks[1].reasons} == {'regular', 'segment_end', 'segment_start', 'spiral_start'}
    assert {r.kind for r in marks[2].reasons} == {'regular', 'segment_end', 'segment_start', 'spiral_end', 'curve_start'}
    assert {r.kind for r in marks[3].reasons} == {'regular', 'segment_end', 'segment_start', 'spiral_start', 'curve_end'}


@pytest.mark.parametrize('attribute,value,error,match', [
    ('spiType', 'cubic', UnsupportedAlignmentError, 'spiType'),
    ('spiType', None, UnsupportedAlignmentError, 'spiType'),
    ('rot', 'other', AlignmentError, 'rot'),
    ('radiusStart', '1000', UnsupportedAlignmentError, 'INF'),
    ('radiusEnd', 'INF', UnsupportedAlignmentError, 'INF'),
    ('radiusEnd', '0', AlignmentError, 'dodatnia'),
    ('radiusEnd', '-1000', AlignmentError, 'dodatnia'),
    ('radiusEnd', '-INF', AlignmentError, 'NaN'),
    ('radiusEnd', 'NaN', AlignmentError, 'NaN'),
    ('radiusEnd', None, AlignmentError, 'liczba'),
    ('radiusEnd', '1e-320', UnsupportedAlignmentError, 'krzywizny'),
    # This is within the extended integral domain, but the unchanged source
    # endpoint is inconsistent with the new radius; still reject the geometry.
    ('radiusEnd', '1', AlignmentError, 'koniec obliczony'),
    ('length', None, AlignmentError, 'jawna'),
    ('length', '0', AlignmentError, 'dodatnia'),
    ('length', 'NaN', AlignmentError, 'NaN'),
    ('constant', '400', AlignmentError, 'constant'),
    ('totalX', '199', AlignmentError, 'totalX'),
    ('totalY', '0', AlignmentError, 'totalY'),
    ('dirStart', 'NaN', AlignmentError, 'NaN'),
])
def test_bad_or_unsupported_spiral_parameters(tmp_path, attribute, value, error, match):
    node = ET.parse(fixture('enter-ccw.xml')).getroot().find('.//Spiral')
    if value is None: node.attrib.pop(attribute, None)
    else: node.set(attribute, value)
    with pytest.raises(error, match=match):
        load_alignment(write_geometry(tmp_path, [node], origin=1000))


@pytest.mark.parametrize('tag,text', [('PI', None), ('PI', '0 0'), ('PI', '1 133'), ('End', '7 200')])
def test_bad_pi_and_endpoint_geometry_are_not_repaired(tmp_path, tag, text):
    node = ET.parse(fixture('enter-ccw.xml')).getroot().find('.//Spiral')
    if text is None: node.remove(node.find(tag))
    else: node.find(tag).text = text
    path = write_geometry(tmp_path, [node], origin=1000)
    before = path.read_bytes()
    with pytest.raises(AlignmentError):
        load_alignment(path)
    assert path.read_bytes() == before


def test_optional_direction_metadata_does_not_override_geometric_tangent(tmp_path):
    node = ET.parse(fixture('enter-ccw.xml')).getroot().find('.//Spiral')
    node.set('dirStart', '90')
    path = write_geometry(tmp_path, [node], origin=1000)
    axis = load_alignment(path)
    assert dict(axis.segments[0].attributes)['dirStart'] == '90'
    assert axis.segments[0].tangent_start_en == (1, 0)


def test_nearly_straight_clothoid_has_no_fresnel_cancellation(tmp_path):
    node = ET.fromstring('<Spiral spiType="clothoid" rot="ccw" radiusStart="INF" '
                        'radiusEnd="1e16" length="200" staStart="0">'
                        '<Start>0 0</Start><PI>0 133.3333333333333</PI>'
                        '<End>6.666666666666667e-13 200</End></Spiral>')
    segment, = load_alignment(write_geometry(tmp_path, [node], origin=0)).segments
    point = segment.position_en_at(100)
    assert point[0] == pytest.approx(100, abs=1e-12)
    # First term of the independent canonical series; next term is <1e-40 m.
    assert point[1] == pytest.approx(100**3/(6*200*1e16), abs=1e-25, rel=0)
    for distance in [-1, 201, float('nan'), float('inf')]:
        with pytest.raises(AlignmentError): segment.position_en_at(distance)


@pytest.mark.parametrize('gap', [-5e-5, -5e-7, 5e-7, 5e-5])
def test_import_tolerance_does_not_fill_station_gaps_on_clothoids(tmp_path, gap):
    node = ET.parse(fixture('enter-ccw.xml')).getroot().find('.//Spiral')
    node.set('staStart', str(Decimal('1000')+Decimal(str(gap))))
    axis = load_alignment(write_geometry(tmp_path, [line((-10, 0), (0, 0), 990, 10), node]))
    assert JOINT_TOLERANCE_M == MERGE_TOLERANCE_M == 1e-6
    if abs(gap) <= 1e-6:
        assert locate_section(axis, 1000+gap/2).center_en == (0, 0)
    else:
        with pytest.raises(StationingError, match='Luka' if gap > 0 else 'nakładanie'):
            locate_section(axis, 1000+gap/2)


def test_preserved_dk29_local_100m_reference_and_raw_metadata():
    raw = (DATA/'reference-values.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == '4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455'
    expected = json.loads(raw)['real1']['first_clothoid']
    axis = load_alignment(fixture('DK29-first-clothoid.xml'))
    segment, = axis.segments
    assert dict(segment.attributes) == expected['attributes']
    for row in expected['values']:
        actual = locate_section(axis, float(row['absolute_station']))
        assert actual.center_en == pytest.approx(tuple(map(float, reversed(row['N_E']))), abs=1e-6, rel=0)
    assert segment.pi.source_height == 0
    assert dict(next(e for e in segment.elements if e.tag == 'PI').attributes)['name'] == 'PG45'
    assert any(n.code == 'spiral_closure_rounding' for n in axis.notices)


@pytest.mark.parametrize('name,local', [('04_DP1163F', False), ('04_DP1163F', True), ('03_DK29', True)])
def test_full_axes_references_joints_station_gaps_and_generation(name, local):
    golden = reference()
    relative = '_DATA/real2/DP1163F.xml' if name == '04_DP1163F' else '_DATA/real1/DK29.xml'
    path = ROOT/relative if local else fixture('DP1163F.xml')
    if local and not path.is_file(): pytest.skip(f'Brak lokalnego źródła {relative}')
    check_hash(path, golden['sources_sha256'][relative])
    axis = load_alignment(path)
    assert len(axis.segments) == (14 if name == '04_DP1163F' else 47)
    assert sum(isinstance(s, ClothoidSegment) for s in axis.segments) == (6 if name == '04_DP1163F' else 13)
    assert axis.station_end == (474.4250459 if name == '04_DP1163F' else 11383.211163)
    rows = golden['axes'][name]
    for case in rows['spirals']:
        segment = axis.segments[case['segment_index']]
        assert dict(segment.attributes) == case['attributes']
        for sample in case['samples']:
            d = float(sample['local_s'])
            assert segment.position_en_at(d) == pytest.approx(tuple(map(float, sample['center_en'])), abs=1e-8, rel=0)
            assert segment.tangent_en_at(d) == pytest.approx(tuple(map(float, sample['tangent_en'])), abs=2e-10, rel=0)
            if 0 < d < segment.length:
                compare(locate_section(axis, segment.station_start+d), sample)
    for joint in rows['joints']:
        frame = locate_section(axis, float(joint['station']))
        compare(frame, joint)
        assert frame.segment_indices == tuple(joint['indices'])
    for left, right in zip(axis.segments, axis.segments[1:]):
        gap = right.station_start-left.station_end
        assert abs(gap) < 1.01e-7 < JOINT_TOLERANCE_M
        # Both stored bounds and the midpoint of EVERY gap/overlap are locatable.
        for station in (left.station_end, right.station_start, (left.station_end+right.station_start)/2):
            assert locate_section(axis, station).segment_indices == (left.index, right.index)
    layout = generate_sections(axis, axis.info.station_start, axis.station_end, 25, include_vertices=True)
    assert len(layout.sections) == (33 if name == '04_DP1163F' else 503)
    assert set(axis.notices) <= set(layout.notices)
