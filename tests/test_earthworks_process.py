"""Pipeline integration: saved stage-2 oracles and hand analytic source TINs."""
import hashlib
import json
import os
from pathlib import Path

import pytest

from obmiarownia.alignment import load_alignment
from obmiarownia.earthworks_process import EarthworksProcessError, run_earthworks
from obmiarownia.landxml import load
from obmiarownia.model import Mesh
from reference_categories import stage2_categories


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'tests/data/cross_sections'
RAW = (DATA/'reference-values.json').read_bytes()
assert hashlib.sha256(RAW).hexdigest() == '4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455'
GOLDEN = stage2_categories(json.loads(RAW))
HASHES = {k.replace('\\','/'):v for k,v in GOLDEN['source_sha256'].items()}
MANIFEST = json.loads((DATA/'tin_profiles/sources.json').read_bytes())
LOCAL_DATA = Path(os.environ.get('OBMIAROWNIA_PROFILE_DATA_DIR',ROOT/'_DATA'))


def checked(path, expected):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, f'Niezgodny hash {path}'
    return path


def axis_file(dataset):
    name = 'droga_Synt1.xml' if dataset == 'synt1' else 'droga_synt2.xml'
    return checked(DATA/'alignments'/name,HASHES[f'_DATA/{dataset}/{name}'])


def source_model(name):
    item = MANIFEST['portable_sources'][name]
    assert item['sha256'] == HASHES[item['source']]
    return load(checked(DATA/'tin_profiles'/name,item['sha256']))


@pytest.mark.parametrize('case,model,width', [
    ('synt1_flat','synt1_102.xml',20),
    ('synt1_A','synt1_modelA.xml',200),
    ('synt1_V','synt1_modelV.xml',200),
])
@pytest.mark.parametrize('swap', [False,True])
def test_synt1_end_to_end_golden_volumes_fields_and_provenance(case,model,width,swap):
    axis = load_alignment(axis_file('synt1'))
    m,r = source_model(model),source_model('synt1_odniesienie.xml')
    if swap: m,r = r,m
    result = run_earthworks(axis,m,r,0,750,250,mode='from_start',t_range=(-width,width))
    table = result.require_table()
    cut_key,fill_key = ('fill','cut') if swap else ('cut','fill')
    expected = GOLDEN['volumes'][case]
    assert result.complete and result.issues == ()
    assert [s.station for s in result.sections] == [0,250,500,750]
    assert len(result.sections) == len(result.layout.sections) == len(table.rows)
    for section,row,station in zip(result.sections,table.rows,['0','250','500','750'],strict=True):
        areas = GOLDEN['sections'][f'{case}_{station}']['areas']
        assert section.areas is row.source
        assert row.fill_area == pytest.approx(float(areas[fill_key]),abs=1e-4,rel=0)
        assert row.cut_area == pytest.approx(float(areas[cut_key]),abs=1e-4,rel=0)
        assert section.status == 'valid' and section.frame.reasons
        assert section.comparison.measurement is section.measurement_profile
        assert section.comparison.reference is section.reference_profile
        assert section.measurement_profile.frame is section.frame
        assert section.reference_profile.frame is section.frame
        assert all(p.vertices[0] == p.vertices[-1] for p in section.comparison.regions)
        assert all(edge.origin == 'tin' for p in section.comparison.regions
                   for edge in p.measurement_spans+p.reference_spans)
    assert table.total_fill_volume == pytest.approx(float(expected['total'][fill_key]),abs=0.01,rel=0)
    assert table.total_cut_volume == pytest.approx(float(expected['total'][cut_key]),abs=0.01,rel=0)
    for row,saved in zip(table.rows[1:],expected['intervals'],strict=True):
        assert row.interval.fill_volume == pytest.approx(float(saved[fill_key]),abs=0.01,rel=0)
        assert row.interval.cut_volume == pytest.approx(float(saved[cut_key]),abs=0.01,rel=0)
    # Saved, independently determined totals; no production-derived expected area.
    expected_balance = float(expected['total'][fill_key])-float(expected['total'][cut_key])
    assert table.balance == pytest.approx(expected_balance,abs=0.01,rel=0)


@pytest.mark.parametrize('vertices', [False,True])
@pytest.mark.parametrize('width', [20,None])
def test_synt2_bend_optional_characteristics_and_saved_volumes(vertices,width):
    result = run_earthworks(load_alignment(axis_file('synt2')),
        source_model('synt2_A.xml'),source_model('synt2_B.xml'),50,150,100,
        mode='from_start',include_vertices=vertices,t_range=(-width,width) if width else None)
    prefix = 'synt2_fixed' if width else 'synt2_full'
    expected = GOLDEN['volumes'][prefix+('_with_bend' if vertices else '_without_bend')]
    assert [s.station for s in result.sections] == ([50,100.318563,150] if vertices else [50,150])
    assert result.table.total_fill_volume == 0
    assert result.table.total_cut_volume == pytest.approx(float(expected['total']['cut']),abs=0.01,rel=0)
    assert result.table.balance < 0
    if vertices:
        section = result.sections[1]
        saved = GOLDEN['sections']['synt2_fixed_100.318563']
        assert section.frame.normal_en == pytest.approx(tuple(-float(v) for v in saved['positive_offset_normal_E_N']),abs=1e-12,rel=0)
        assert {'segment_start','segment_end'} <= {r.kind for r in section.frame.reasons}
    else:
        assert all(r.kind not in ('segment_start','segment_end') for s in result.sections for r in s.frame.reasons)


def straight_axis(tmp_path,length=50):
    path = tmp_path/'axis.xml'
    path.write_text(f'<LandXML><Units><Metric linearUnit="meter"/></Units><Alignments>'
        f'<Alignment name="analytic" staStart="0" length="{length}"><CoordGeom>'
        f'<Line staStart="0" length="{length}"><Start>0 0</Start><End>0 {length}</End>'
        '</Line></CoordGeom></Alignment></Alignments></LandXML>',encoding='utf-8')
    return load_alignment(path)


def rectangles(boxes):
    # Source geometry explicitly defined in the test. Each rectangle is two
    # source triangles: E_min,E_max,N_min,N_max,H (constant analytical height).
    points,faces = [],[]
    for e0,e1,n0,n1,h in boxes:
        i = len(points)
        points.extend([(e0,n0,h),(e1,n0,h),(e1,n1,h),(e0,n1,h)])
        faces.extend([(i,i+1,i+2),(i,i+2,i+3)])
    return Mesh('analytic rectangles',points,faces,unit='meter')


@pytest.mark.parametrize('mode,stations', [
    ('full_chainage',[13,25,50,75,88]), ('from_start',[13,38,63,88]),
])
def test_both_station_grids_and_non_grid_endpoint(tmp_path,mode,stations):
    m = rectangles([(-1,101,0,4,2)])
    r = rectangles([(-1,101,0,4,0)])
    result = run_earthworks(straight_axis(tmp_path,100),m,r,13,88,25,mode=mode)
    assert [s.station for s in result.sections] == stations
    assert result.table.total_fill_volume == 600  # width 4 * difference 2 * length 75
    assert result.table.balance == 600


def test_missing_middle_measurement_keeps_zero_and_both_neighbouring_alerts(tmp_path):
    m = rectangles([(-1,1,0,10,1),(49,51,0,10,2)])
    r = rectangles([(-1,51,0,10,0)])
    result = run_earthworks(straight_axis(tmp_path),m,r,0,50,25)
    assert result.complete and result.issues == ()
    assert [s.status for s in result.sections] == ['valid','measurement_missing','valid']
    assert [s.areas.fill_area for s in result.sections] == [10,0,20]
    assert [row.interval.fill_volume for row in result.table.rows[1:]] == [125,250]
    assert result.table.total_fill_volume == 375 and result.table.balance == 375
    assert result.sections[1].comparison.measurement_missing
    for row in result.table.rows[1:]:
        assert any(ref.section_index == 1 and ref.station == 25 and ref.diagnostic.code == 'missing_measurement'
                   for ref in row.interval.diagnostics)
    assert any(ref.section_index == 1 and ref.diagnostic.code == 'missing_measurement' for ref in result.diagnostics)


def test_disconnected_measurement_parts_are_excluded_but_alerted(tmp_path):
    m = rectangles([(-1,51,-3,-1,3),(-1,51,1,3,3)])
    r = rectangles([(-1,51,-3,3,0)])
    result = run_earthworks(straight_axis(tmp_path),m,r,0,50,25)
    assert result.complete and all(s.status == 'measurement_disconnected' for s in result.sections)
    assert result.table.total_fill_volume == 600  # (2+2) m * 3 m * 50 m
    for section in result.sections:
        assert not section.areas.measurement_missing
        assert section.areas.fill_area == 12
        assert section.comparison.measurement_ranges == ((-3,-1),(1,3))
        assert all(s.origin == 'tin' for s in section.comparison.measurement_spans)
    assert any(ref.diagnostic.code == 'measurement:disconnected_measurement'
               for ref in result.table.rows[1].interval.diagnostics)


def test_internal_hole_bridge_and_source_provenance_survive_process(tmp_path):
    points = [(-1,-3,2),(51,-3,2),(51,3,2),(-1,3,2),
              (10,-1,2),(40,-1,2),(40,1,2),(10,1,2)]
    faces = GOLDEN['proposed_small_fixtures']['internal_hole']['faces_0based']
    m = Mesh('ring',points,faces,unit='meter')
    result = run_earthworks(straight_axis(tmp_path),m,rectangles([(-1,51,-3,3,0)]),0,50,25)
    assert result.complete and result.table.total_fill_volume == 600
    middle = result.sections[1]
    assert any(s.origin == 'gap_bridge' for s in middle.comparison.measurement_spans)
    assert all(s.origin == 'tin' for f in middle.measurement_profile.fragments for s in f.spans)
    assert any(ref.diagnostic.code == 'measurement:hole_bridged'
               for ref in result.table.rows[2].interval.diagnostics)


def test_reference_edge_extension_contributes_to_fields_volumes_and_alerts(tmp_path):
    result = run_earthworks(straight_axis(tmp_path),rectangles([(-1,51,-3,3,3)]),
                           rectangles([(-1,51,-2,2,0)]),0,50,25)
    assert result.complete and result.issues == ()
    assert all(s.status == 'valid' and s.areas.fill_area == 18 for s in result.sections)
    assert result.table.total_fill_volume == 900 and result.table.balance == 900
    assert all(len(s.comparison.reference_extensions) == 2 for s in result.sections)
    for row in result.table.rows[1:]:
        assert {ref.diagnostic.code for ref in row.interval.diagnostics} >= {
            'reference:extrapolated_left','reference:extrapolated_right'}


def test_missing_reference_in_middle_is_not_omitted_or_reclassified_as_missing_measurement(tmp_path):
    m = rectangles([(-1,51,0,10,1)])
    r = rectangles([(-1,1,0,10,0),(49,51,0,10,0)])
    result = run_earthworks(straight_axis(tmp_path),m,r,0,50,25)
    assert [s.station for s in result.sections] == [0,25,50]
    assert [s.status for s in result.sections] == ['valid','incomplete','valid']
    assert result.table is None and [issue.station for issue in result.issues] == [25]
    assert not result.sections[1].comparison.measurement_missing
    assert result.sections[0].areas.fill_area == result.sections[2].areas.fill_area == 10
    with pytest.raises(EarthworksProcessError,match='Pikieta 25 m.*spadku'):
        result.require_table()


def test_sloping_reference_extensions_are_included_in_fill_cut_and_balance(tmp_path):
    m = rectangles([(-1,51,0,10,10)])
    # Reference H=3+N, originally only N=2..8; it extrapolates to0 and10.
    r = Mesh('sloping reference',[(-1,2,5),(51,2,5),(51,8,11),(-1,8,11)],
             [[0,1,2],[0,2,3]],unit='meter')
    result = run_earthworks(straight_axis(tmp_path),m,r,0,50,25)
    assert result.complete
    assert all(s.areas.fill_area == pytest.approx(24.5,abs=1e-12) for s in result.sections)
    assert all(s.areas.cut_area == pytest.approx(4.5,abs=1e-12) for s in result.sections)
    assert result.table.total_fill_volume == pytest.approx(1225,abs=1e-10)
    assert result.table.total_cut_volume == pytest.approx(225,abs=1e-10)
    assert result.table.balance == pytest.approx(1000,abs=1e-10)
    for index,row in enumerate(result.table.rows[1:],start=1):
        for side in ('left','right'):
            refs = [ref for ref in row.interval.diagnostics if ref.diagnostic.code == f'reference:extrapolated_{side}']
            assert {ref.section_index for ref in refs} == {index-1,index}


def test_valid_zero_is_distinct_from_missing_measurement(tmp_path):
    model = rectangles([(-1,51,0,10,1)])
    result = run_earthworks(straight_axis(tmp_path),model,model,0,50,25)
    assert result.complete and result.table.balance == 0
    assert all(s.status == 'valid' and not s.areas.measurement_missing for s in result.sections)
    assert all(s.comparison.fill_area == s.comparison.cut_area == 0 for s in result.sections)


def test_characteristic_on_regular_station_preserves_all_reasons(tmp_path):
    path = tmp_path/'two-lines.xml'
    path.write_text('<LandXML><Units><Metric linearUnit="meter"/></Units><Alignments>'
        '<Alignment name="two-lines" staStart="0" length="50"><CoordGeom>'
        '<Line staStart="0" length="25"><Start>0 0</Start><End>0 25</End></Line>'
        '<Line staStart="25" length="25"><Start>0 25</Start><End>0 50</End></Line>'
        '</CoordGeom></Alignment></Alignments></LandXML>',encoding='utf-8')
    m = rectangles([(-1,51,0,4,2)])
    r = rectangles([(-1,51,0,4,0)])
    result = run_earthworks(load_alignment(path),m,r,0,50,25,include_vertices=True)
    assert [s.station for s in result.sections] == [0,25,50]
    assert {'regular','segment_start','segment_end'} <= {r.kind for r in result.sections[1].frame.reasons}
    assert result.table.total_fill_volume == 400


def test_bad_tin_reports_each_station_without_losing_other_model(tmp_path):
    m = rectangles([(-1,51,0,10,1),(-1,51,0,10,1)])
    r = rectangles([(-1,51,0,10,0)])
    result = run_earthworks(straight_axis(tmp_path),m,r,0,50,25)
    assert result.table is None and [i.station for i in result.issues] == [0,25,50]
    assert all(s.status == 'error' and s.measurement_profile is None for s in result.sections)
    assert all(s.reference_profile is not None and s.areas is None for s in result.sections)
    assert all(i.stage == 'measurement_profile' and 'Nakładające' in i.message for i in result.issues)


def test_table_overflow_is_not_presented_as_success(tmp_path):
    m = rectangles([(-1,51,0,1,1e308)])
    r = rectangles([(-1,51,0,1,0)])
    result = run_earthworks(straight_axis(tmp_path),m,r,0,50,25)
    assert result.table is None and not result.complete
    issue, = result.issues
    assert issue.stage == 'table' and issue.station is None
    assert all(s.areas.fill_area == pytest.approx(1e308,rel=1e-14) for s in result.sections)


@pytest.mark.parametrize('kwargs', [dict(step=0),dict(start=30,end=20),dict(mode='other'),
                                   dict(include_vertices=1),dict(t_range=(2,1))])
def test_invalid_settings_are_clear_errors(tmp_path,kwargs):
    model = rectangles([(-1,51,0,10,1)])
    settings = dict(start=0,end=50,step=25)
    settings.update(kwargs)
    with pytest.raises(EarthworksProcessError):
        run_earthworks(straight_axis(tmp_path),model,model,**settings)


@pytest.mark.parametrize('axis_name,model_index,axis_hash_file', [
    ('DP1163F.xml',0,'clothoids'), ('JD3a.xml',1,'arcs'),
])
def test_local_real2_full_process(axis_name,model_index,axis_hash_file):
    paths = [LOCAL_DATA/'real2'/axis_name]
    hashes = json.loads((DATA/axis_hash_file/'reference-values.json').read_bytes())['sources_sha256']
    expected = [hashes[f'_DATA/real2/{axis_name}']]
    for index in (model_index,2):
        case = MANIFEST['local_cases'][index]
        paths.append(LOCAL_DATA/Path(case['path']).relative_to('_DATA'))
        expected.append(case['sha256'])
    for path in paths:
        if not path.is_file(): pytest.skip(f'Brak lokalnego źródła {path}')
    for path,digest in zip(paths,expected,strict=True): checked(path,digest)
    axis = load_alignment(paths[0])
    result = run_earthworks(axis,load(paths[1]),load(paths[2]),axis.info.station_start,axis.station_end,
                           25,include_vertices=True)
    assert len(result.sections) == len(result.layout.sections)
    assert result.elapsed_seconds > 0
    assert all(s.status != 'error' for s in result.sections)
    for section in result.sections:
        if section.status == 'incomplete':
            assert section.areas is None and not section.comparison.complete
        elif section.status == 'measurement_missing':
            assert section.areas.measurement_missing and section.areas.fill_area == section.areas.cut_area == 0
    assert (result.table is None) == bool(result.issues)
    if result.complete:
        assert len(result.table.rows) == len(result.sections)
    # Observational run only: no CAD-independent volume oracle for real2.
