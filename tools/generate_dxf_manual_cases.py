"""Reproducible CAD samples; never edit input XML or golden fixtures.

Run from the repository root. Output paths and provenance in the report are
relative to that root. Existing output pairs require explicit --overwrite.
"""
import argparse
from collections import Counter
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import ezdxf
from shapely.geometry import Polygon
from obmiarownia.alignment import load_alignment,PointEN
from obmiarownia.landxml import load
from obmiarownia.model import Mesh
from obmiarownia.earthworks_process import run_earthworks
from obmiarownia.dxf_export import APPID,export_sections_dxf

DATA=ROOT/'tests/data/cross_sections'


def relative(path):
    return Path(os.path.relpath(path,ROOT)).as_posix()


def metadata(entity):
    return json.loads(''.join(tag.value for tag in entity.get_xdata(APPID)))


def boxes(items,height):
    points,faces=[],[]
    for e0,e1,n0,n1 in items:
        i=len(points)
        points.extend((e,n,height(n)) for e,n in ((e0,n0),(e1,n0),(e1,n1),(e0,n1)))
        faces.extend(((i,i+1,i+2),(i,i+2,i+3)))
    return Mesh('analytic',points,faces,unit='meter')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=Path('output/cad_dxf_flat'))
    parser.add_argument('--overwrite',action='store_true')
    args=parser.parse_args()
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    if (out/'kontrola.json').exists() and not args.overwrite:
        raise FileExistsError('Raport już istnieje; wybierz inny katalog lub --overwrite.')
    reports=[]

    def generate(name,axis,measurement,reference,start,end,step,**options):
        run=run_earthworks(axis,measurement,reference,start,end,step,**options)
        result=export_sections_dxf(run,out/name,overwrite=args.overwrite)
        doc=ezdxf.readfile(result.path_2d)
        assert not list(doc.modelspace().query('INSERT')) and not len(doc.groups)
        frames=[e for e in doc.modelspace().query('LWPOLYLINE')
                if e.has_xdata(APPID) and metadata(e).get('origin')=='section_frame']
        assert len(frames)==len(run.sections)
        for frame in frames:
            section_id=metadata(frame)['section_id']
            for role,key in (('cut','cut_area_m2'),('fill','fill_area_m2')):
                polygons=[e for e in doc.modelspace() if e.has_xdata(APPID)
                          and metadata(e).get('entity_kind')=='area' and metadata(e)['role']==role
                          and metadata(e)['section_id']==section_id]
                area=sum(Polygon(e.get_points('xy')).area for e in polygons)
                assert abs(area-metadata(frame)[key])<1e-7*max(1,area)
        for path in (result.path_2d,result.path_3d):
            d=ezdxf.readfile(path);audit=d.audit()
            assert d.dxfversion=='AC1021' and d.units==6
            assert not audit.errors and not audit.fixes
        sources=[]
        for source in (axis.info.source,measurement.source,reference.source):
            if source and Path(source).is_file():
                p=Path(source)
                sources.append(dict(path=relative(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
        report=dict(name=name,path_2d=relative(result.path_2d),path_3d=relative(result.path_3d),
            sources=sources,settings=dict(start=start,end=end,step=step,
                t_range=options.get('t_range'),sampling_policy='none' if options.get('sampling_policy','default') is None else 'default'),
            sections=[dict(nominal_station_m=s.station,sampling_station_m=s.geometry_frame.station,
                measurement_missing=s.areas.measurement_missing,cut_area_m2=s.areas.cut_area,
                fill_area_m2=s.areas.fill_area) for s in run.sections],
            diagnostics=dict(Counter(n.code for s in run.sections for n in s.diagnostics)),
            total_cut_m3=run.table.total_cut_volume,total_fill_m3=run.table.total_fill_volume,
            balance_m3=run.table.balance,warnings=result.warnings,cad_verified=False)
        reports.append(report)
        print(name,relative(result.path_2d),relative(result.path_3d))

    a=load_alignment(DATA/'alignments/droga_Synt1.xml')
    generate('synt1_modelV',a,load(DATA/'tin_profiles/synt1_modelV.xml'),
             load(DATA/'tin_profiles/synt1_odniesienie.xml'),0,750,250)
    folder=ROOT/'_DATA/real2'
    if all((folder/p).is_file() for p in ('JD3a.xml','real2_pomiarB.xml','real2_odniesienie.xml')):
        real_axis=load_alignment(folder/'JD3a.xml')
        generate('real2_pomiarB',real_axis,load(folder/'real2_pomiarB.xml'),
                 load(folder/'real2_odniesienie.xml'),0,real_axis.station_end,20)
    else:print('SKIP JD3a: brak lokalnych źródeł real2.')

    # In-memory analytic cases from the existing exporter test scenarios.
    line=replace(a.segments[0],start=PointEN(0,0),end=PointEN(10,0),station_start=0,length=10,
                 attributes=(),station_source='sequence',length_source='coordinates')
    analytic=replace(a,info=replace(a.info,name='Analityczna 0..10',source='',
                                  station_start=0,declared_length=10),segments=(line,),notices=())
    generate('analityczny_ekstrapolacja',analytic,boxes([(-1,11,0,10)],lambda n:10),
             boxes([(-1,11,2,8)],lambda n:3+n),5,6,1,sampling_policy=None)
    generate('analityczny_rozlaczny',analytic,boxes([(-1,11,0,2),(-1,11,10,13)],lambda n:2),
             boxes([(-1,11,-20,20)],lambda n:0),5,6,1,sampling_policy=None)
    case=json.loads((DATA/'reference-values.json').read_bytes())['proposed_small_fixtures']['internal_hole']
    ring=Mesh('ring',case['measurement_outer_E_N_H']+case['measurement_inner_E_N_H'],
              case['faces_0based'],unit='meter')
    generate('analityczny_luki',analytic,ring,boxes([(-1,11,0,10)],lambda n:0),
             5,6,1,sampling_policy=None)
    (out/'kontrola.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2,
                                              allow_nan=False)+'\n',encoding='utf-8')


if __name__=='__main__':main()
