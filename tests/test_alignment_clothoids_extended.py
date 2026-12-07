"""Extended integration domain, independent Decimal oracles and real axes."""
import hashlib
import json
from math import hypot
import os
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

import obmiarownia.alignment as alignment
from obmiarownia.alignment import ClothoidSegment,load_alignment,list_alignments,UnsupportedAlignmentError
from obmiarownia.stationing import locate_section,generate_sections
from obmiarownia.landxml import load
from obmiarownia.earthworks_process import run_earthworks

ROOT=Path(__file__).resolve().parents[1]
DATA=Path(__file__).parent/'data/cross_sections/clothoids_extended'
REFERENCE_HASH='d49a95f2d8991d4b10fec43c2bb2e59fb54aa797a3a83fa1621fd64b0f8de5d2'
RAW=(DATA/'reference-values.json').read_bytes()
assert hashlib.sha256(RAW).hexdigest()==REFERENCE_HASH
REFERENCE=json.loads(RAW)


@pytest.mark.parametrize('name',list(REFERENCE['cases']))
def test_original_clothoids_match_independent_decimal_oracle(name):
    expected=REFERENCE['cases'][name]
    path=DATA/(name+'.xml');before=path.read_bytes()
    assert hashlib.sha256(before).hexdigest()==expected['sha256']
    axis=load_alignment(path);segment,=axis.segments
    assert isinstance(segment,ClothoidSegment)
    assert dict(segment.attributes)==expected['attributes']
    assert segment.station_start==float(expected['station_start'])
    assert segment.station_end==segment.station_start+segment.length
    source=ET.fromstring(before).find('.//{*}Spiral')
    assert [(e.tag.rsplit('}',1)[-1],dict(e.attributes),e.text) for e in segment.elements]==[
        (e.tag.rsplit('}',1)[-1],e.attrib,(e.text or '').strip()) for e in source]
    xy=1e-11 if expected['provenance'].get('synthetic') else 1e-8
    direction=1e-14 if expected['provenance'].get('synthetic') else 2e-10
    for row in expected['samples']:
        distance=float(row['local_s'])
        assert segment.position_en_at(distance)==pytest.approx(
            tuple(map(float,row['center_en'])),abs=xy,rel=0)
        assert segment._computed_position_en_at(distance)==pytest.approx(
            tuple(map(float,row['computed_en'])),abs=xy,rel=0)
        assert segment.tangent_en_at(distance)==pytest.approx(
            tuple(map(float,row['tangent_en'])),abs=direction,rel=0)
        if 0<distance<segment.length:
            frame=locate_section(axis,segment.station_start+distance)
            assert frame.center_en==pytest.approx(tuple(map(float,row['center_en'])),abs=xy,rel=0)
            assert frame.normal_en==pytest.approx(tuple(map(float,row['normal_en'])),abs=direction,rel=0)
    assert segment.position_en_at(0)==(segment.start.e,segment.start.n)
    assert segment.position_en_at(segment.length)==(segment.end.e,segment.end.n)
    assert path.read_bytes()==before


def test_subdivision_bounds_each_series_without_changing_agreement_tolerances(monkeypatch):
    original=alignment._clothoid_series
    phases=[]
    def checked(distance,a,b):
        phases.append(abs(a)+abs(b))
        assert abs(a)+abs(b)<=alignment.MAX_CLOTHOID_PHASE
        return original(distance,a,b)
    monkeypatch.setattr(alignment,'_clothoid_series',checked)
    axis=load_alignment(DATA/'exit-ccw-L80-R30.xml')
    assert axis.segments[0].length==80
    assert len(phases)>2
    assert alignment.XY_TOLERANCE_M==alignment.LENGTH_TOLERANCE_M==alignment.STATION_TOLERANCE_M==1e-4


@pytest.mark.parametrize('args',[(1,1e9,0),(1,float('inf'),1),(1,0,float('nan'))])
def test_unbounded_or_nonfinite_work_is_rejected(args):
    with pytest.raises(UnsupportedAlignmentError,match='numeryczny'):
        alignment._clothoid_integral(*args)


@pytest.mark.parametrize('axis_name,count', [('JD1',14),('JD2',16)])
def test_full_local_real3_axis_profiles_and_stationing(axis_name,count):
    folder=Path(os.environ.get('OBMIAROWNIA_PROFILE_DATA_DIR',ROOT/'_DATA'))
    path=folder/'real3/JD1_JD2.xml'
    if not path.is_file():pytest.skip('Brak lokalnej osi JD1/JD2.')
    raw=path.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==REFERENCE['sources_sha256']['_DATA/real3/JD1_JD2.xml']
    info,=[a for a in list_alignments(path) if a.name==axis_name]
    axis=load_alignment(path,index=info.index)
    assert len(axis.segments)==count
    assert axis.info.profiles==info.profiles
    assert len(axis.info.profiles)==(2 if axis_name=='JD1' else 3)
    layout=generate_sections(axis,axis.info.station_start,axis.station_end,25,include_vertices=True)
    assert len(layout.sections)==(34 if axis_name=='JD1' else 35)
    for left,right in zip(axis.segments,axis.segments[1:]):
        for station in (left.station_end,right.station_start):
            if axis.info.station_start<=station<=axis.station_end:
                frame=locate_section(axis,station)
                assert frame.segment_indices==(left.index,right.index)
                assert hypot(*frame.normal_en)==pytest.approx(1,abs=1e-15,rel=0)
    assert path.read_bytes()==raw


def test_all_41_local_civil_axes_are_loaded_in_full():
    folder=Path(os.environ.get('OBMIAROWNIA_DK29_DATA_DIR',ROOT/'_DATA/osie'))
    path=folder/'03_DK29_civil.xml'
    if not path.is_file():pytest.skip('Brak lokalnego eksportu Civil.')
    raw=path.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==REFERENCE['sources_sha256']['_DATA/osie/03_DK29_civil.xml']
    catalogue=list_alignments(path)
    assert len(catalogue)==41
    for info in catalogue:
        axis=load_alignment(path,index=info.index)
        assert len(axis.segments)==len(info.geometry_types)
        assert tuple(type(s).__name__ for s in axis.segments)==tuple(
            {'Line':'LineSegment','Curve':'ArcSegment','Spiral':'ClothoidSegment'}[kind] for kind in info.geometry_types)
    assert path.read_bytes()==raw


@pytest.mark.parametrize('index,missing',[(0,19),(1,2)])
def test_local_real3_earthworks_keep_original_missing_measurement_rules(index,missing):
    folder=Path(os.environ.get('OBMIAROWNIA_PROFILE_DATA_DIR',ROOT/'_DATA'))/'real3'
    names=('JD1_JD2.xml','real3_pomiar.xml','real3_odniesienie.xml')
    if not all((folder/name).is_file() for name in names):pytest.skip('Brak lokalnych źródeł real3.')
    hashes=(REFERENCE['sources_sha256']['_DATA/real3/JD1_JD2.xml'],
            '35c372da2b9a9f5a9dbb1f5eee33699584bd909fb5f75e662254825f2e7383bd',
            'b1a5f6981261137c6f1aa2728856fe18fb79ebdc4bf44b8acefe8d426909d659')
    for name,digest in zip(names,hashes,strict=True):
        assert hashlib.sha256((folder/name).read_bytes()).hexdigest()==digest
    axis=load_alignment(folder/names[0],index=index)
    run=run_earthworks(axis,load(folder/names[1]),load(folder/names[2]),0,axis.station_end,25)
    assert run.complete
    assert len(run.sections)==(21 if index==0 else 20)
    assert sum(s.areas.measurement_missing for s in run.sections)==missing
    assert all(s.station==row.station for s,row in zip(run.sections,run.table.rows,strict=True))
    assert run.table.balance==run.table.total_fill_volume-run.table.total_cut_volume
