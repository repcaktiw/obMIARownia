"""Straight LandXML axes and profile metadata; no local datasets required."""
from dataclasses import FrozenInstanceError
import hashlib
import json
from math import hypot
from pathlib import Path

import pytest

from obmiarownia.alignment import (
    AlignmentError, UnsupportedAlignmentError, XY_TOLERANCE_M,
    list_alignments, load_alignment,
)


DATA = Path(__file__).parent / 'data' / 'cross_sections'
ROOT = Path(__file__).resolve().parents[1]
REFERENCE_SHA256 = '4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455'


def reference():
    raw = (DATA / 'reference-values.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == REFERENCE_SHA256, 'Zmienił się zabezpieczony wzorzec etapu 2.'
    return json.loads(raw)


def check_source(path, relative, golden):
    hashes = {p.replace('\\', '/'): digest for p, digest in golden['source_sha256'].items()}
    assert hashlib.sha256(path.read_bytes()).hexdigest() == hashes[relative], f'Zmienione źródło: {relative}'


@pytest.mark.parametrize('dataset,name', [('synt1', 'droga_Synt1.xml'), ('synt2', 'droga_synt2.xml')])
def test_versioned_axes_match_correct_source_and_independent_reference(dataset, name):
    golden = reference()
    path = DATA / 'alignments' / name
    check_source(path, f'_DATA/{dataset}/{name}', golden)
    info, = list_alignments(path)
    axis = load_alignment(path, index=info.index)
    expected = golden['routes'][dataset]
    assert len(axis.segments) == len(expected)
    assert info.geometry_types == ('Line',) * len(expected)
    assert info.units.linear_unit == info.units.elevation_unit == 'meter'
    assert info.namespace.endswith('LandXML-1.2')
    assert info.landxml_version == '1.2'
    for actual, wanted in zip(axis.segments, expected):
        assert (actual.start.e, actual.start.n) == pytest.approx(tuple(map(float, wanted['start'])), abs=1e-8, rel=0)
        assert (actual.end.e, actual.end.n) == pytest.approx(tuple(map(float, wanted['end'])), abs=1e-8, rel=0)
        assert actual.station_start == float(wanted['station'])
        assert actual.length == float(wanted['length'])
        assert actual.geometric_length == pytest.approx(float(wanted['coordinate_length']), abs=1e-8, rel=0)
        assert actual.tangent_en == pytest.approx(tuple(map(float, wanted['tangent'])), abs=1e-11, rel=0)
        assert actual.length_source == actual.station_source == 'file'
        assert actual.start.source_height is None
    assert axis.station_end == pytest.approx(sum(float(e['length']) for e in expected), abs=1e-10, rel=0)
    profile, = info.profiles
    assert profile.index == 0 and profile.name == info.name
    assert profile.kind == 'ProfAlign' and profile.element_counts == {'PVI': 2}
    assert [element.text for element in profile.elements] == (
        ['0 100', '942.395 100'] if dataset == 'synt1' else ['0 100', '200.963 100'])
    # Profile/axis range rounding is metadata, not a station-domain restriction.
    assert not hasattr(profile, 'elevation_at')
    with pytest.raises(FrozenInstanceError):
        axis.info.name = 'zmiana'


def test_synt2_rounding_does_not_snap_endpoints():
    axis = load_alignment(DATA / 'alignments' / 'droga_synt2.xml')
    first, second = axis.segments
    assert first.end != second.start
    assert second.start.e == 5504788.57745294
    assert first.end.e == 5504788.577453018
    notice, = [n for n in axis.notices if n.code == 'endpoint_rounding']
    assert 0 < notice.delta_m < XY_TOLERANCE_M
    assert notice.delta_m == hypot(second.start.e-first.end.e, second.start.n-first.end.n)
    assert notice.segment_index == 1


def write_xml(tmp_path, geometry=None, *, namespace='http://www.landxml.org/schema/LandXML-1.2',
              axis_attrs='name="Oś" length="10" staStart="1234.5"',
              unit='<Units><Metric linearUnit="meter" elevationUnit="meter"/></Units>',
              extra='', axes=None):
    if geometry is None:
        geometry = '<Line length="10" staStart="1234.5"><Start>100 200</Start><End>100 210</End></Line>'
    content = axes if axes is not None else f'<Alignment {axis_attrs}><CoordGeom>{geometry}</CoordGeom>{extra}</Alignment>'
    ns = f' xmlns="{namespace}"' if namespace else ''
    path = tmp_path / 'axis.xml'
    path.write_text(f'<LandXML{ns}>{unit}<Alignments>{content}</Alignments></LandXML>', encoding='utf-8')
    return path


@pytest.mark.parametrize('namespace', ['', 'http://www.landxml.org/schema/LandXML-1.0',
                                     'http://www.landxml.org/schema/LandXML-1.1',
                                     'http://www.landxml.org/schema/LandXML-1.2'])
def test_namespace_nonzero_station_and_NE_to_EN(tmp_path, namespace):
    axis = load_alignment(write_xml(tmp_path, namespace=namespace))
    assert axis.info.station_start == axis.segments[0].station_start == 1234.5
    assert axis.station_end == 1244.5
    assert (axis.segments[0].start.e, axis.segments[0].start.n) == (200, 100)
    assert axis.segments[0].tangent_en == (1, 0)


def test_prefixed_namespace_negative_origin_and_source_height(tmp_path):
    path = tmp_path / 'prefix.xml'
    path.write_text('''<l:LandXML xmlns:l="http://www.landxml.org/schema/LandXML-1.2">
      <l:Units><l:Metric linearUnit="meter"/></l:Units><l:Alignments>
      <l:Alignment name="A" staStart="-20" length="5"><l:CoordGeom>
      <l:Line staStart="-20" length="5"><l:Start>3 4 100</l:Start>
      <l:End>6 8 200</l:End></l:Line></l:CoordGeom></l:Alignment>
      </l:Alignments></l:LandXML>''', encoding='utf-8')
    axis = load_alignment(path)
    assert axis.info.station_start == -20 and axis.station_end == -15
    line, = axis.segments
    assert line.geometric_length == 5  # source H does not change plan length
    assert line.start.source_height == 100 and line.end.source_height == 200


def test_multiple_axes_profiles_and_raw_paracurve_metadata(tmp_path):
    profiles = '''<Profile name="Źródło"><ProfAlign name="niweleta" desc="opis">
      <PVI>1234.5 100</PVI><ParaCurve length="5">1239.5 102</ParaCurve>
      <Feature code="ProfAlign"><Property label="style" value="Default"/></Feature>
      </ProfAlign><ProfAlign name="niweleta"><PVI>1244.5 100</PVI></ProfAlign>
      <ProfSurf name="Profil terenu"><PntList2D>1234.5 100 1244.5 101</PntList2D></ProfSurf></Profile>'''
    good = '<Alignment name="A" staStart="1234.5" length="10"><CoordGeom><Line><Start>100 200</Start><End>100 210</End></Line></CoordGeom>' + profiles + '</Alignment>'
    bad = '<Alignment name="A" staStart="0" length="10"><CoordGeom><Curve radius="5"/></CoordGeom></Alignment>'
    path = write_xml(tmp_path, axes=good+bad)
    first, second = list_alignments(path)
    assert (first.index, second.index) == (0, 1) and first.name == second.name
    assert second.geometry_types == ('Curve',)
    axis = load_alignment(path, first.index)
    assert len(axis.info.profiles) == 3
    p1, p2, surface = axis.info.profiles
    assert (p1.index, p2.index, surface.index) == (0, 1, 2)
    assert p1.name == p2.name == 'niweleta'  # no name-based selection or deduplication
    assert dict(p1.attributes)['desc'] == 'opis'
    assert dict(p1.container_attributes)['name'] == 'Źródło'
    assert p1.element_counts == {'PVI': 1, 'ParaCurve': 1, 'Feature': 1}
    curve = p1.elements[1]
    assert curve.text == '1239.5 102' and dict(curve.attributes)['length'] == '5'
    assert dict(p1.elements[2].children[0].attributes)['value'] == 'Default'
    assert surface.kind == 'ProfSurf'
    # Curve is now recognized; this deliberately incomplete one is invalid.
    with pytest.raises(AlignmentError, match='Curve'):
        load_alignment(path, second.index)


def test_omitted_line_metadata_is_derived_and_reported(tmp_path):
    path = write_xml(tmp_path, '<Line><Start>100 200</Start><End>100 210</End></Line>',
                     axis_attrs='staStart="1234.5"')
    axis = load_alignment(path)
    line, = axis.segments
    assert line.station_start == 1234.5 and axis.length == 10 and axis.station_end == 1244.5
    assert line.length_source == 'coordinates' and line.station_source == 'sequence'
    assert dict(line.attributes) == {}
    assert {n.code for n in axis.notices} == {'length_derived', 'station_derived', 'alignment_length_derived'}


@pytest.mark.parametrize('kind', ['Curve', 'Spiral', 'IrregularLine'])
def test_no_partial_geometry_or_silent_chord_conversion(tmp_path, kind):
    path = write_xml(tmp_path, '<Line length="10"><Start>100 200</Start><End>100 210</End></Line>' + f'<{kind} length="10"/>')
    assert list_alignments(path)[0].geometry_types == ('Line', kind)
    error = AlignmentError if kind in ('Curve', 'Spiral') else UnsupportedAlignmentError
    with pytest.raises(error, match=kind):
        load_alignment(path)


@pytest.mark.parametrize('unit', ['', '<Units><Imperial linearUnit="foot"/></Units>',
    '<Units><Metric linearUnit="millimeter"/></Units>',
    '<Units><Metric linearUnit="meter" elevationUnit="foot"/></Units>'])
def test_unsupported_or_missing_units_are_not_assumed_or_converted(tmp_path, unit):
    path = write_xml(tmp_path, unit=unit)
    assert len(list_alignments(path)) == 1
    with pytest.raises(UnsupportedAlignmentError, match='jednostki'):
        load_alignment(path)


@pytest.mark.parametrize('change,message', [
    ('staStart="1234.5"', 'pikietażu'),
    ('length="10"', 'długość'),
])
def test_numeric_inconsistencies_are_rejected(tmp_path, change, message):
    path = write_xml(tmp_path)
    # Only change the line declaration, leaving Alignment metadata intact.
    text = path.read_text(encoding='utf-8')
    pos = text.index('<Line ')
    text = text[:pos] + text[pos:].replace(change, 'staStart="1235"' if 'staStart' in change else 'length="11"', 1)
    path.write_text(text, encoding='utf-8')
    with pytest.raises(AlignmentError, match=message):
        load_alignment(path)


@pytest.mark.parametrize('offset', ['0.0000005', '0.000002', '0.00005', '0.0002'])
def test_station_rounding_acceptance_does_not_modify_source(tmp_path, offset):
    from decimal import Decimal
    station = str(Decimal('1234.5') + Decimal(offset))
    path = write_xml(tmp_path, f'<Line length="10" staStart="{station}"><Start>100 200</Start><End>100 210</End></Line>')
    if float(offset) > 1e-4:
        with pytest.raises(AlignmentError, match='pikietażu'):
            load_alignment(path)
    else:
        axis = load_alignment(path)
        assert axis.segments[0].station_start == float(station)
        assert any(n.code == 'station_rounding' for n in axis.notices)


@pytest.mark.parametrize('geometry,message', [
    ('<Line><Start>1 2</Start><End>1 2</End></Line>', 'zerowa'),
    ('<Line><Start>1 2</Start></Line>', 'End'),
    ('<Line><Start>1</Start><End>1 2</End></Line>', 'N E'),
    ('<Line><Start>NaN 2</Start><End>1 2</End></Line>', 'NaN'),
    ('<Line length="-1"><Start>100 200</Start><End>100 210</End></Line>', 'dodatnia'),
    ('<Line><Start pntRef="a"/><End pntRef="b"/></Line>', 'pntRef'),
    ('', 'niepustego'),
])
def test_bad_line_data(tmp_path, geometry, message):
    with pytest.raises(AlignmentError, match=message):
        load_alignment(write_xml(tmp_path, geometry))


def test_disconnected_straights_are_not_joined(tmp_path):
    geometry = '<Line length="5"><Start>100 200</Start><End>100 205</End></Line><Line length="5"><Start>100.01 205</Start><End>100.01 210</End></Line>'
    with pytest.raises(AlignmentError, match='końce sąsiednich'):
        load_alignment(write_xml(tmp_path, geometry))


def test_axis_length_and_origin_are_validated(tmp_path):
    path = write_xml(tmp_path, axis_attrs='staStart="1234.5" length="11"')
    with pytest.raises(AlignmentError, match='Długość osi'):
        load_alignment(path)
    path = write_xml(tmp_path, axis_attrs='length="10"')
    with pytest.raises(AlignmentError, match='staStart'):
        list_alignments(path)


def test_coordinate_length_rounding_preserves_both_lengths(tmp_path):
    path = write_xml(tmp_path, '<Line length="10"><Start>100 200</Start><End>100 210.0000005</End></Line>')
    axis = load_alignment(path)
    line, = axis.segments
    assert line.length == axis.length == 10
    assert line.end.e == 210.0000005 and line.geometric_length > line.length
    notice, = [n for n in axis.notices if n.code == 'line_length_rounding']
    assert notice.delta_m == pytest.approx(0.0000005, abs=1e-12, rel=0)
    assert axis.info.profiles == ()


def test_implicit_stations_accumulate_from_nonzero_origin(tmp_path):
    geometry = '<Line><Start>100 200</Start><End>100 205</End></Line><Line><Start>100 205</Start><End>100 210</End></Line>'
    axis = load_alignment(write_xml(tmp_path, geometry))
    assert [(s.station_start, s.station_end) for s in axis.segments] == [(1234.5, 1239.5), (1239.5, 1244.5)]
    assert all(s.station_source == 'sequence' for s in axis.segments)


def test_profile_text_is_metadata_not_claimed_valid_geometry(tmp_path):
    path = write_xml(tmp_path, extra='<Profile><ProfAlign name="niweleta"><PVI>unknown text</PVI><ParaCurve length="unknown"/></ProfAlign></Profile>')
    profile, = load_alignment(path).info.profiles
    assert profile.elements[0].text == 'unknown text'
    assert dict(profile.elements[1].attributes)['length'] == 'unknown'


def test_duplicate_units_and_multiple_geometry_containers(tmp_path):
    path = write_xml(tmp_path, unit='<Units><Metric linearUnit="meter"/><Metric linearUnit="meter"/></Units>')
    with pytest.raises(AlignmentError, match='Niejednoznaczne jednostki'):
        list_alignments(path)
    path = write_xml(tmp_path)
    path.write_text(path.read_text(encoding='utf-8').replace('</Alignment>', '<CoordGeom/></Alignment>'), encoding='utf-8')
    with pytest.raises(AlignmentError, match='dokładnie jednego'):
        load_alignment(path)


def test_iso_8859_2_encoding_and_profile_name(tmp_path):
    path = write_xml(tmp_path, namespace='http://www.landxml.org/schema/LandXML-1.0',
                     extra='<Profile><ProfAlign name="Żółć"/></Profile>')
    text = '<?xml version="1.0" encoding="iso-8859-2"?>' + path.read_text(encoding='utf-8')
    path.write_bytes(text.encode('iso-8859-2'))
    assert list_alignments(path)[0].profiles[0].name == 'Żółć'


@pytest.mark.parametrize('bad', ['NaN', 'INF', '-INF'])
def test_nonfinite_axis_station_is_rejected(tmp_path, bad):
    with pytest.raises(AlignmentError, match='NaN i nieskończoność'):
        load_alignment(write_xml(tmp_path, axis_attrs=f'length="10" staStart="{bad}"'))


def test_surface_and_alignment_readers_coexist_in_one_file(tmp_path):
    from obmiarownia.landxml import load as load_surface
    surface = '''<Surfaces><Surface name="TIN"><Definition surfType="TIN"><Pnts>
      <P id="1">100 200 3</P><P id="2">100 210 3</P><P id="3">110 200 3</P>
      </Pnts><Faces><F>1 2 3</F></Faces></Definition></Surface></Surfaces>'''
    path = write_xml(tmp_path)
    path.write_text(path.read_text(encoding='utf-8').replace('<Alignments>', surface+'<Alignments>'), encoding='utf-8')
    assert load_alignment(path).info.name == 'Oś'
    mesh = load_surface(path)
    assert mesh.name == 'TIN' and mesh.stats['area2d'] == 50


def test_unknown_namespace_is_not_treated_as_landxml(tmp_path):
    with pytest.raises(UnsupportedAlignmentError, match='przestrzeń nazw'):
        list_alignments(write_xml(tmp_path, namespace='urn:not-landxml'))


def test_station_equations_are_explicitly_unsupported(tmp_path):
    path = write_xml(tmp_path, extra='<StaEquation staBack="1240" staAhead="1300"/>')
    assert list_alignments(path)[0].station_equations
    with pytest.raises(UnsupportedAlignmentError, match='StaEquation'):
        load_alignment(path)


@pytest.mark.parametrize('index', [-1, 1, '0', True])
def test_invalid_selection(tmp_path, index):
    with pytest.raises(AlignmentError, match='indeks'):
        load_alignment(write_xml(tmp_path), index)


@pytest.mark.parametrize('text,message', [
    ('<notLandXML/>', 'główny'),
    ('<LandXML/>', 'nie zawiera osi'),
    ('<LandXML><Surfaces><Surface/></Surfaces></LandXML>', 'nie zawiera osi'),
    ('<LandXML>', 'Nie można odczytać'),
    ('<!DOCTYPE LandXML [<!ENTITY x "unsafe">]><LandXML>&x;</LandXML>', 'Nie można odczytać'),
])
def test_bad_document_and_no_axes(tmp_path, text, message):
    path = tmp_path / 'invalid.xml'
    path.write_text(text, encoding='utf-8')
    with pytest.raises(AlignmentError, match=message):
        list_alignments(path)


def test_unreadable_file_and_foreign_geometry_namespace(tmp_path):
    with pytest.raises(AlignmentError, match='Nie można odczytać'):
        list_alignments(tmp_path/'missing.xml')
    path = write_xml(tmp_path, '<foreign:Line xmlns:foreign="urn:other"/>')
    with pytest.raises(UnsupportedAlignmentError, match='urn:other'):
        load_alignment(path)


@pytest.mark.parametrize('relative', ['_DATA/synt1/droga_Synt1.xml', '_DATA/synt2/droga_synt2.xml', '_DATA/real1/DK29.xml'])
def test_optional_local_sources(relative):
    path = ROOT / relative
    if not path.is_file():
        pytest.skip(f'Lokalne dane niedostępne: {relative}')
    golden = reference()
    check_source(path, relative, golden)
    info, = list_alignments(path)
    if relative.endswith('DK29.xml'):
        assert info.name == golden['real1']['axis']['name']
        from collections import Counter
        assert dict(Counter(info.geometry_types)) == golden['real1']['segment_counts']
        assert [(p.name, p.element_counts) for p in info.profiles] == [
            ('L_row_DK29', {'PVI': 126, 'Feature': 1}),
            ('niweleta_DK29', {'PVI': 13, 'ParaCurve': 30, 'Feature': 1}),
            ('P_row_DK29', {'PVI': 113, 'Feature': 1})]
        assert len(load_alignment(path).segments) == 47
    else:
        assert len(load_alignment(path).segments) == (1 if '/synt1/' in relative else 2)
