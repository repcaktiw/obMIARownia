"""DK29 export compatibility: portable format cases and hash-gated local tests.

Audit frame/maxima snapshots are API regression observations, not independent
surveyed ground truth. Small quarter-circle/joint expectations are analytical.
"""
from collections import Counter
import hashlib
import json
from math import atan2, cos, hypot, pi, radians, sin
import os
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

import pytest

from obmiarownia.alignment import (
    ArcSegment, ClothoidSegment, LineSegment,
    LENGTH_TOLERANCE_M, STATION_TOLERANCE_M, XY_TOLERANCE_M,
    list_alignments, load_alignment,
)
from obmiarownia.stationing import JOINT_TOLERANCE_M, MERGE_TOLERANCE_M, generate_stations, locate_section


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).parent/'data/cross_sections/dk29_exports'
LOCAL_DATA = Path(os.environ.get('OBMIAROWNIA_DK29_DATA_DIR', ROOT/'_DATA/osie'))
SUMMARY_SHA256 = 'd6e4156a830a8754017f09acba08128a6ea7fb7ed792c356910770c36656428d'
LABELS = ('inroads', 'civil', 'icon')


def reference():
    raw = (DATA/'audit-summary.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SUMMARY_SHA256, 'Zmienił się skrót zabezpieczonego audytu.'
    return json.loads(raw)


def fixture(name):
    path = DATA/name
    assert hashlib.sha256(path.read_bytes()).hexdigest() == reference()['fixtures'][name]['sha256']
    return path


def load_named(path, name):
    catalogue = list_alignments(path)
    matches = [info for info in catalogue if info.name == name]
    assert len(matches) == 1, f'Wymagana dokładnie jedna oś o nazwie {name!r}.'
    return catalogue, load_alignment(path, index=matches[0].index)


def mini(label):
    return load_named(fixture(label+'-mini.xml'), reference()['sources'][label]['alignment_name'])[1]


def local_axis(label):
    source = reference()['sources'][label]
    path = LOCAL_DATA/source['file']
    if not path.is_file():
        pytest.skip(f'Brak lokalnego źródła DK29: {path}')
    # This gate precedes XML parsing: same name with new content is NOT a pass.
    assert hashlib.sha256(path.read_bytes()).hexdigest() == source['sha256'], f'Niezgodny SHA-256 źródła {path}'
    return load_named(path, source['alignment_name'])


def angle(a, b):
    return abs(atan2(a[0]*b[1]-a[1]*b[0], a[0]*b[0]+a[1]*b[1]))


def compare_frame(frame, expected):
    tolerances = reference()['tolerances']
    assert frame.center_en == pytest.approx(expected['center_en'], abs=tolerances['test_coordinates_m'], rel=0)
    for field in ('tangent_en', 'normal_en'):
        assert getattr(frame, field) == pytest.approx([(-1 if field == 'normal_en' else 1)*v for v in expected[field]], abs=tolerances['test_unit_vectors'], rel=0)
    assert frame.segment_indices == tuple(expected['segment_indices'])
    assert frame.geometry_station == pytest.approx(expected['geometry_station'], abs=1e-9, rel=0)


@pytest.mark.parametrize('label', LABELS)
def test_portable_formats_keep_geometry_and_value_provenance(label):
    path = fixture(label+'-mini.xml')
    before = path.read_bytes()
    axis = mini(label)
    assert tuple(type(segment) for segment in axis.segments) == (LineSegment, ArcSegment, ClothoidSegment, LineSegment)
    assert axis.length == pytest.approx(17+5*pi, abs=1e-12, rel=0)
    arc = axis.segments[1]
    assert arc.length == pytest.approx(5*pi, abs=1e-12, rel=0)
    assert arc.geometric_length == pytest.approx(5*pi, abs=1e-12, rel=0)
    assert arc.length_source == ('coordinates' if label == 'icon' else 'file')
    assert ('length' in dict(arc.attributes)) == (label != 'icon')
    derived_lengths = [notice for notice in axis.notices if notice.code == 'length_derived']
    assert [notice.segment_index for notice in derived_lengths] == ([1] if label == 'icon' else [])
    if derived_lengths:
        assert 'radius' in derived_lengths[0].message and 'kąta' in derived_lengths[0].message
    assert [segment.station_start for segment in axis.segments] == pytest.approx([0, 10, 10+5*pi, 12+5*pi], abs=1e-12, rel=0)
    assert {segment.station_source for segment in axis.segments} == ({'sequence'} if label == 'civil' else {'file'})
    derived_stations = [notice for notice in axis.notices if notice.code == 'station_derived']
    assert len(derived_stations) == (4 if label == 'civil' else 0)
    assert all(('staStart' not in dict(segment.attributes)) == (label == 'civil') for segment in axis.segments)
    # Analytic point on the R=10 quarter-circle, local distance 5 m, heading .5 rad.
    frame = locate_section(axis, 15)
    assert frame.center_en == pytest.approx((10*sin(.5), 10-10*cos(.5)), abs=1e-12, rel=0)
    assert frame.tangent_en == pytest.approx((cos(.5), sin(.5)), abs=1e-14, rel=0)
    assert frame.normal_en == pytest.approx((sin(.5), -cos(.5)), abs=1e-14, rel=0)
    assert path.read_bytes() == before


def test_catalogue_keeps_decoys_and_requires_exact_name_for_target_selection():
    path = fixture('civil-mini.xml')
    catalogue, selected = load_named(path, '03_dr_krajowa_DK29(klasaGP)')
    assert [info.name for info in catalogue] == [
        '02_dr_krajowa_DK29(klasaGP)', '03_dr_krajowa_DK29(klasaGP)', '04_dr_powiatowa_DP1163F(klasaZ)']
    assert selected.info.index == 1
    assert load_alignment(path).info.name == catalogue[0].name  # documented default index=0, no guessing
    assert load_alignment(path).length == 1
    with pytest.raises(AssertionError, match='dokładnie jedna'):
        load_named(path, '03_dr_krajowa_DK29')  # a prefix is insufficient


def test_angular_units_do_not_determine_direction_convention_or_override_xy():
    ir, civil, geo = (mini(label) for label in LABELS)
    assert dict(ir.info.units.attributes).get('directionUnit') is None
    assert dict(civil.info.units.attributes)['directionUnit'] == 'decimal degrees'
    assert dict(geo.info.units.attributes)['directionUnit'] == 'radians'
    ir_direction = float(dict(ir.segments[0].attributes)['dir'])
    civil_direction = float(dict(civil.segments[0].attributes)['dir'])
    assert ir_direction == pi/2 and civil_direction == 0
    assert radians(civil_direction) != ir_direction  # unit conversion alone does not align references
    assert radians(civil_direction) == pytest.approx(pi/2-ir_direction, abs=1e-15, rel=0)
    assert float(dict(ir.segments[2].attributes)['theta']) == pytest.approx(
        radians(float(dict(civil.segments[2].attributes)['theta'])), abs=1e-15, rel=0)
    for axis in (ir, civil, geo):
        assert locate_section(axis, 5).tangent_en == (1, 0)
        assert locate_section(axis, 5).normal_en == (0, -1)
    # Civil's off-axis Curve.PI remains metadata and does not become an axis point.
    arc = civil.segments[1]
    assert (arc.pi.e, arc.pi.n) == (10, 0)
    assert hypot(arc.pi.e-arc.center.e, arc.pi.n-arc.center.n) > arc.radius
    marks = generate_stations(civil, 0, civil.station_end, 100, include_vertices=True)
    assert [mark.value for mark in marks] == pytest.approx([0, 10, 10+5*pi, 12+5*pi, 17+5*pi], abs=1e-12, rel=0)


@pytest.mark.parametrize('label,names', [
    ('inroads', ['L_row_DK29', 'niweleta_DK29', 'P_row_DK29']),
    ('civil', ['03_DK_29_Niweleta', '03_DK_29_RowL', '03_DK_29_RowP']),
    ('icon', ['03_DK29']),
])
def test_profile_names_order_and_raw_structure_are_preserved(label, names):
    axis = mini(label)
    assert [p.name for p in axis.info.profiles] == names
    assert [p.index for p in axis.info.profiles] == list(range(len(names)))
    assert all(p.kind == 'ProfAlign' for p in axis.info.profiles)
    assert sum(p.element_counts.get('ParaCurve', 0) for p in axis.info.profiles) == (0 if label == 'icon' else 1)
    # A profile with the axis name contains the illustrative row points, not the
    # 100-m design values. The importer merely returns its source metadata.
    if label == 'icon':
        profile, = axis.info.profiles
        assert profile.name == axis.info.name
        assert [e.text for e in profile.elements] == ['0 40', '32 41']
    else:
        profile = next(p for p in axis.info.profiles if p.element_counts.get('ParaCurve'))
        curve = next(e for e in profile.elements if e.tag == 'ParaCurve')
        assert curve.text == '15 102' and dict(curve.attributes)['length'] == '4'


def test_reordering_and_renaming_profiles_does_not_select_one_or_change_plan(tmp_path):
    root = ET.parse(fixture('civil-mini.xml')).getroot()
    target = next(a for a in root.findall('.//{*}Alignment') if a.get('name') == '03_dr_krajowa_DK29(klasaGP)')
    container = target.find('{*}Profile')
    nodes = list(container)
    container[:] = list(reversed(nodes))
    for node in container: node.set('name', 'niweleta')  # even repeated labels are metadata
    path = tmp_path/'profiles.xml'
    ET.ElementTree(root).write(path, encoding='utf-8')
    _, changed = load_named(path, target.get('name'))
    assert [p.name for p in changed.info.profiles] == ['niweleta']*3
    original = mini('civil')
    for station in (0, 15, 31):
        assert locate_section(changed, station).center_en == locate_section(original, station).center_en
        assert locate_section(changed, station).normal_en == locate_section(original, station).normal_en
    assert [p.element_counts for p in changed.info.profiles] == [p.element_counts for p in reversed(original.info.profiles)]


@pytest.mark.parametrize('label', LABELS)
def test_own_joint_has_incoming_bisector_and_outgoing_directions(label):
    axis = load_alignment(fixture('joint-'+label+'.xml'))
    expected = reference()['shifted_joint']['cases'][label]
    boundary = axis.segments[0].station_end
    assert boundary == pytest.approx(float(expected['joint_m']), abs=2e-12, rel=0)
    for offset, state, indices in [(-2e-5, 'incoming', (0,)), (0, 'joint', (0, 1)), (2e-5, 'outgoing', (1,))]:
        frame = locate_section(axis, boundary+offset)
        assert frame.segment_indices == indices
        assert frame.tangent_en == pytest.approx(tuple(map(float, expected['tangents'][state])), abs=2e-10, rel=0)
        assert frame.normal_en == pytest.approx(tuple(-float(v) for v in expected['normal_en'][state]), abs=2e-10, rel=0)
        if offset == 0:
            assert frame.center_en == pytest.approx(tuple(map(float, expected['center_en'])), abs=1e-8, rel=0)


@pytest.mark.parametrize('control_index', [0, 1, 2])
def test_same_numeric_station_can_choose_different_segment_or_joint(control_index):
    expected_states = []
    for label in LABELS:
        case = reference()['shifted_joint']['cases'][label]
        control = case['same_station_controls'][control_index]
        state = control['state']
        expected_states.append(state)
        frame = locate_section(load_alignment(fixture('joint-'+label+'.xml')), float(control['station_m']))
        assert frame.segment_indices == {'incoming': (0,), 'joint': (0, 1), 'outgoing': (1,)}[state]
        assert frame.center_en == pytest.approx(tuple(map(float, control['center_en'])), abs=1e-8, rel=0)
        assert frame.normal_en == pytest.approx(tuple(-float(v) for v in case['normal_en'][state]), abs=2e-10, rel=0)
    assert len(set(expected_states)) == 2  # a real change of classification, not just float noise


def test_corresponding_joints_agree_but_same_station_can_differ_by_half_the_turn():
    axes = [load_alignment(fixture('joint-'+label+'.xml')) for label in LABELS]
    joints = [locate_section(axis, axis.segments[0].station_end) for axis in axes]
    for frame in joints[1:]:
        assert angle(joints[0].normal_en, frame.normal_en) < 2e-8
        assert hypot(joints[0].center_en[0]-frame.center_en[0], joints[0].center_en[1]-frame.center_en[1]) < 1e-6
    incoming = locate_section(axes[0], 6093.3033379)
    bisector = locate_section(axes[2], 6093.3033379)
    assert radians(1.7) < angle(incoming.normal_en, bisector.normal_en) < radians(1.9)
    assert XY_TOLERANCE_M == LENGTH_TOLERANCE_M == STATION_TOLERANCE_M == 1e-4
    assert JOINT_TOLERANCE_M == MERGE_TOLERANCE_M == 1e-6


@pytest.mark.parametrize('label', LABELS)
def test_local_full_catalogue_geometry_profiles_and_saved_audit_controls(label):
    catalogue, axis = local_axis(label)
    ref = reference()
    source = ref['sources'][label]
    assert [info.name for info in catalogue] == source['catalogue_names']
    assert axis.info.index == source['selected_index']
    assert Counter(axis.info.geometry_types) == source['geometry_counts']
    assert list(axis.info.geometry_types) == source['geometry_sequence']
    assert axis.info.station_start == 0
    assert axis.length == source['length_m']
    assert dict(axis.info.units.attributes) == source['units']
    assert [{'name': p.name, 'kind': p.kind, 'element_counts': p.element_counts} for p in axis.info.profiles] == source['profiles']
    if label == 'civil':
        assert all(segment.station_source == 'sequence' for segment in axis.segments)
        assert sum(n.code == 'station_derived' for n in axis.notices) == 47
    if label == 'icon':
        arcs = [segment for segment in axis.segments if isinstance(segment, ArcSegment)]
        assert len(arcs) == 16 and all(arc.length_source == 'coordinates' for arc in arcs)
        assert sum(n.code == 'length_derived' for n in axis.notices) == 16
    # All element kinds, source boundaries, nearby positions and gap midpoints.
    stations = {axis.info.station_start, axis.station_end}
    for segment in axis.segments:
        stations.update(segment.station_start+fraction*segment.length for fraction in (.25, .5, .75))
        for boundary in (segment.station_start, segment.station_end):
            stations.update(boundary+offset for offset in (-.01, -1e-5, 0, 1e-5, .01))
    for left, right in zip(axis.segments, axis.segments[1:]): stations.add((left.station_end+right.station_start)/2)
    for station in stations:
        if axis.info.station_start <= station <= axis.station_end:
            frame = locate_section(axis, station)
            assert hypot(*frame.normal_en) == pytest.approx(1, abs=1e-14, rel=0)
    for control in ref['comparison']['controls']:
        compare_frame(locate_section(axis, control['station_m']), control['frames'][label])


@pytest.mark.parametrize('pair', [('inroads', 'civil'), ('inroads', 'icon'), ('civil', 'icon')])
def test_local_pair_metrics_at_recorded_audit_maxima(pair):
    left = local_axis(pair[0])[1]
    right = local_axis(pair[1])[1]
    ref = reference()
    stats = ref['comparison']['pairs']['/'.join(pair)]
    for group in stats.values():
        a = locate_section(left, group['xy_station_m'])
        b = locate_section(right, group['xy_station_m'])
        distance = hypot(a.center_en[0]-b.center_en[0], a.center_en[1]-b.center_en[1])
        assert distance == pytest.approx(group['max_xy_m'], abs=ref['tolerances']['test_pair_xy_m'], rel=0)
        a = locate_section(left, group['angle_station_m'])
        b = locate_section(right, group['angle_station_m'])
        assert angle(a.tangent_en, b.tangent_en) == pytest.approx(group['max_angle_rad'], abs=ref['tolerances']['test_pair_angle_rad'], rel=0)
        assert angle(a.normal_en, b.normal_en) == pytest.approx(group['max_angle_rad'], abs=ref['tolerances']['test_pair_angle_rad'], rel=0)


@pytest.mark.parametrize('label', LABELS)
def test_changed_local_content_is_rejected_before_parsing(tmp_path, monkeypatch, label):
    monkeypatch.setattr(sys.modules[__name__], 'LOCAL_DATA', tmp_path)
    path = tmp_path/reference()['sources'][label]['file']
    path.write_bytes(b'<LandXML>different content under the same filename</LandXML>')
    def forbidden_parse(*args, **kwargs):
        pytest.fail('XML parsing must not precede the hash gate')
    monkeypatch.setattr(sys.modules[__name__], 'list_alignments', forbidden_parse)
    with pytest.raises(AssertionError, match='SHA-256'):
        local_axis(label)


@pytest.mark.parametrize('label', LABELS)
def test_missing_local_file_is_explicit_skip(tmp_path, monkeypatch, label):
    monkeypatch.setattr(sys.modules[__name__], 'LOCAL_DATA', tmp_path)
    with pytest.raises(pytest.skip.Exception, match='Brak lokalnego źródła'):
        local_axis(label)
