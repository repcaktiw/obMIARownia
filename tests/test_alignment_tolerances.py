"""Import agreement limits, independent of station matching and TIN checks."""
from decimal import Decimal, localcontext
from math import inf, nextafter
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from obmiarownia.alignment import (
    AlignmentError, LENGTH_TOLERANCE_M, STATION_TOLERANCE_M, XY_TOLERANCE_M,
    load_alignment,
)
from obmiarownia.stationing import (
    JOINT_TOLERANCE_M, MERGE_TOLERANCE_M, StationingError,
    generate_stations, locate_section,
)


def write_axis(tmp_path, geometry, *, start=0, length=None):
    length_attr = '' if length is None else f' length="{length}"'
    path = tmp_path / 'agreement.xml'
    path.write_text(
        '<LandXML><Units><Metric linearUnit="meter"/></Units><Alignments>'
        f'<Alignment staStart="{start}"{length_attr}><CoordGeom>{geometry}'
        '</CoordGeom></Alignment></Alignments></LandXML>', encoding='utf-8')
    return path


def line(start, end, length, station):
    return (f'<Line length="{length}" staStart="{station}">'
            f'<Start>{start}</Start><End>{end}</End></Line>')


@pytest.mark.parametrize('control,code,message', [
    ('length', 'line_length_rounding', 'długość deklarowana'),
    ('xy', 'endpoint_rounding', 'końce sąsiednich'),
    ('station_origin', 'station_rounding', 'początek pikietażu'),
    ('station_join', 'station_rounding', 'początek pikietażu'),
    ('total_length', 'alignment_length_rounding', 'Długość osi'),
])
@pytest.mark.parametrize('delta,accepted', [
    pytest.param(0.00005, True, id='below'),
    pytest.param(0.0001, True, id='equal'),
    pytest.param(nextafter(0.0001, inf), False, id='next-float-above'),
    pytest.param(0.01, False, id='clearly-invalid'),
])
@pytest.mark.parametrize('sign', [-1, 1])
def test_import_agreement_boundary(tmp_path, control, code, message, delta, accepted, sign):
    # Construct the difference without subtracting large float64 coordinates.
    # Doubling preserves the exact float delta, also one ULP above the limit.
    short, long = delta, 2 * delta
    origin, total = 0, None
    if control == 'length':
        distance, declared = (long, short) if sign > 0 else (short, long)
        geometry = line('0 0', f'0 {distance}', declared, 0)
    elif control == 'total_length':
        distance, total = (long, short) if sign > 0 else (short, long)
        geometry = line('0 0', f'0 {distance}', distance, 0)
    elif control == 'station_origin':
        geometry = line('0 0', '0 1', 1, sign * delta)
    else:
        origin = -1
        geometry = line('0 -1', '0 0', 1, -1)
        geometry += (line(f'{sign * delta} 0', f'{sign * delta} 1', 1, 0)
                     if control == 'xy' else line('0 0', '0 1', 1, sign * delta))
    path = write_axis(tmp_path, geometry, start=origin, length=total)
    original = path.read_bytes()
    if not accepted:
        with pytest.raises(AlignmentError, match=message):
            load_alignment(path)
    else:
        axis = load_alignment(path)
        notice, = [n for n in axis.notices if n.code == code]
        assert notice.delta_m == (delta if control == 'xy' else sign * delta)
        assert notice.segment_index == (None if control == 'total_length' else
                                        1 if control in ('xy', 'station_join') else 0)
        assert 'zachowano wartości źródłowe' in notice.message
        elements = ET.fromstring(original).findall('.//Line')
        for segment, element in zip(axis.segments, elements):
            assert dict(segment.attributes) == element.attrib
            assert segment.length == float(element.get('length'))
            assert segment.station_start == float(element.get('staStart'))
            assert (segment.start.n, segment.start.e) == tuple(map(float, element.findtext('Start').split()))
            assert (segment.end.n, segment.end.e) == tuple(map(float, element.findtext('End').split()))
        assert axis.info.declared_length == total
    assert path.read_bytes() == original


def test_jd3a_line_uses_original_coordinates_and_decimal_length_check(tmp_path):
    # Exact source text from real2/JD3a.xml, isolated from unsupported curves.
    start = '5771279.197330 5506021.069851 0.000000'
    end = '5771279.192851 5506015.206243 0.000000'
    declared = '5.8636087'
    station = '94.6430882'
    path = write_axis(tmp_path, line(start, end, declared, station),
                      start=station, length=declared)
    with localcontext() as context:
        context.prec = 50
        a, b = [tuple(map(Decimal, text.split())) for text in (start, end)]
        distance = sum((x-y)**2 for x, y in zip(a[:2], b[:2])).sqrt()
        independent_delta = distance - Decimal(declared)
    assert Decimal('0.00000101067') < independent_delta < Decimal('0.00000101068')
    axis = load_alignment(path)
    notice, = [n for n in axis.notices if n.code == 'line_length_rounding']
    assert 1e-6 < notice.delta_m < 1e-4
    assert notice.delta_m == pytest.approx(float(independent_delta), rel=0, abs=1e-9)
    segment, = axis.segments
    assert segment.length == float(declared)
    assert segment.station_start == float(station)
    assert (segment.start.n, segment.start.e, segment.start.source_height) == tuple(map(float, start.split()))
    assert (segment.end.n, segment.end.e, segment.end.source_height) == tuple(map(float, end.split()))


def test_wider_import_tolerance_does_not_widen_station_matching_or_merging(tmp_path):
    assert XY_TOLERANCE_M == LENGTH_TOLERANCE_M == STATION_TOLERANCE_M == 0.0001
    assert JOINT_TOLERANCE_M == MERGE_TOLERANCE_M == 0.000001
    path = write_axis(tmp_path, line('0 -1', '0 0', 1, -1) +
                      line('0 0', '0 1', 1, 0.00005), start=-1)
    axis = load_alignment(path)
    assert any(n.code == 'station_rounding' for n in axis.notices)
    # Accepted station gap stays a gap: localization must not bridge it.
    with pytest.raises(StationingError, match='nie ma położenia'):
        locate_section(axis, 0.000025)
    frame = locate_section(axis, 0.000075)
    assert frame.geometry_station == frame.station == 0.000075
    assert frame.segment_indices == (1,)
    assert not any(n.code == 'station_matched_to_joint' for n in frame.notices)
    # Exactly at either stored joint station the existing incoming-end rule stays.
    frame = locate_section(axis, 0.00005)
    assert frame.station == 0.00005 and frame.geometry_station == 0
    assert any(n.code == 'station_matched_to_joint' and n.delta_m == 0.00005
               for n in frame.notices)
    marks = generate_stations(axis, -1, 1, 1, include_vertices=True)
    assert [mark.value for mark in marks if 0 <= mark.value <= 0.00005] == [0, 0.00005]


def test_optional_real_jd3a_line_is_still_accepted_in_isolation(tmp_path):
    path = Path(__file__).resolve().parents[1] / '_DATA/real2/JD3a.xml'
    if not path.is_file():
        pytest.skip('Brak lokalnego źródła _DATA/real2/JD3a.xml')
    root = ET.parse(path).getroot()
    namespace = {'x': 'http://www.landxml.org/schema/LandXML-1.1'}
    element, = [e for e in root.findall('.//x:CoordGeom/x:Line', namespace)
                 if e.get('staStart') == '94.6430882']
    # Write a separate test input, retaining every source Line attribute and H.
    for node in element.iter():
        node.tag = node.tag.rsplit('}', 1)[-1]
    isolated = write_axis(tmp_path, ET.tostring(element, encoding='unicode'),
                          start=element.get('staStart'), length=element.get('length'))
    axis = load_alignment(isolated)
    assert dict(axis.segments[0].attributes) == element.attrib
    assert any(n.code == 'line_length_rounding' and 1e-6 < n.delta_m < 1e-4
               for n in axis.notices)
