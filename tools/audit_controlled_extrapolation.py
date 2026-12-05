"""Controlled crop/hole experiments on real H1 data; all copies are labelled."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import shapely
from obmiarownia.engine import Options, analyze, calculate, plane
from obmiarownia.landxml import load, save
from obmiarownia.model import GeometryError, Mesh, parts
from tools.audit_datasets import run_worker


def clipped_mesh(bottom, domain, name):
    triangles=[]
    for i,polygon in enumerate(bottom.polygons):
        for part in parts(polygon.intersection(domain)):
            for triangle in shapely.constrained_delaunay_triangles(part).geoms:
                xy=np.array(triangle.exterior.coords)[:3]
                triangles.append(np.column_stack((xy,plane(bottom,i,xy))))
    points,inverse=np.unique(np.array(triangles).reshape(-1,3),axis=0,return_inverse=True)
    return Mesh(name,points,inverse.reshape(-1,3),bottom.unit,bottom.crs,
                notes=[f'Kopia diagnostyczna: celowo ograniczono zakres modelu {Path(bottom.source).name}.'])


def polupin_control():
    """Known volume and separation of extrapolation from reference changes."""
    folder=Path('output/dataset_audit/controlled-polupin')
    folder.mkdir(parents=True,exist_ok=True)
    full=load('_haldy2/PLAC_Polupin.xml')
    cut=load('_haldy2/PLAC_ektrapolacja_Polupin.xml')
    control=Mesh('KONTROLA: PLAC podniesiony o 2 m',full.points+[0,0,2],full.faces,full.unit,full.crs,
                 notes=['Wyłącznie test: powierzchnia PLAC_Polupin podniesiona o 2 m. Nie jest modelem hałdy.'])
    control_path=folder/'PLAC-plus-2m-CONTROL.xml'
    save(control_path,[control])
    expected=2*full.stats['area2d']
    (folder/'expected.json').write_text(json.dumps({'description':'Known-volume control, not an actual stockpile',
        'true_above':expected,'true_below':0,'true_balance':expected},indent=2),encoding='utf-8')
    run_worker(control_path,['_haldy2/PLAC_Polupin.xml','_haldy2/PLAC_ektrapolacja_Polupin.xml'],folder/'results','BC')
    pure_path=folder/'PLAC-pure-crop-DIAGNOSTIC.xml'
    save(pure_path,[clipped_mesh(full,cut.footprint,'PLAC / dokładne przycięcie bez zmiany wysokości')])
    run_worker(control_path,[pure_path],folder/'pure-crop-results','')
    reference_difference=calculate(analyze(cut,full))
    supplied=json.loads((folder/'results/results.json').read_text(encoding='utf-8'))
    supplied=next(c for c in supplied['cases'] if c['case']=='PLAC_ektrapolacja_Polupin')
    pure=json.loads((folder/'pure-crop-results/results.json').read_text(encoding='utf-8'))['cases'][0]
    exported=load(folder/'results/PLAC_ektrapolacja_Polupin-reference-extrapolated.xml')
    restored_analysis=analyze(control,exported)
    assert restored_analysis.extrapolation_area==0
    restored=calculate(restored_analysis)
    assert abs(restored.balance-supplied['balance'])<1e-6
    result={'expected_m3':expected,'supplied_reference_volume':supplied['result']['above'],
            'pure_crop_volume':pure['result']['above'],
            'pure_extrapolation_difference_percent':(pure['balance']/expected-1)*100,
            'shared_reference_difference_m3':reference_difference.balance,
            'reimport_balance_difference_m3':restored.balance-supplied['balance']}
    (folder/'control_summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':
    folder=Path('output/dataset_audit/controlled')
    folder.mkdir(parents=True,exist_ok=True)
    bottom=load('_haldy/H1D.xml')
    x0,y0,x1,y1=bottom.footprint.bounds
    crop=shapely.box(x0-1,y0-1,x0+(x1-x0)*.72,y1+1)
    cropped=bottom.footprint.intersection(crop)
    centre=cropped.representative_point()
    half_size=min(.5,centre.distance(cropped.boundary)*.3)
    hole=shapely.box(centre.x-half_size,centre.y-half_size,centre.x+half_size,centre.y+half_size)
    assert cropped.contains(hole) and hole.area>1e-6
    variants=[('crop',crop),('crop-and-hole',crop.difference(hole))]
    paths=[]
    for name,domain in variants:
        path=folder/(name+'-H1D-DIAGNOSTIC.xml')
        save(path,[clipped_mesh(bottom,domain,'H1D / test '+name)])
        paths.append((name,path))
    # Real H1 top deliberately paired with a distant reference must stay blocked.
    top=load('_haldy/H1G.xml')
    moved=Mesh('Odniesienie przesunięte / diagnostyka',bottom.points+[10000,10000,0],bottom.faces,bottom.unit,bottom.crs)
    a=analyze(top,moved)
    assert not a.can_calculate and a.extrapolation is None
    try:
        calculate(a,True)
    except GeometryError:
        pass
    else:
        raise AssertionError('No-overlap calculation allowed')
    (folder/'fixture_info.json').write_text(json.dumps({'source':'_haldy/H1D.xml','crop_x':x0+(x1-x0)*.72,
        'deliberate_hole_area':hole.area,'no_overlap_blocked':True,'messages':a.messages},ensure_ascii=False,indent=2),encoding='utf-8')
    del top,a
    def run(item):
        name,path=item
        run_worker(Path('_haldy/H1G.xml'),[path],folder/name,'')
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(run,paths))
    polupin_control()
