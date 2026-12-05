"""Inspect raw LandXML faces even when the application correctly rejects TIN.

Writes diagnostics only. With --diagnostic-copy, explicitly removes rejected
XY-degenerate faces into a separate file for experiments, never source inputs.
"""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from obmiarownia.landxml import events, metadata, save
from obmiarownia.model import Mesh


def inspect(path, output, diagnostic_copy=False):
    info,unit,crs=metadata(path)
    if len(info)!=1:
        raise ValueError('This diagnostic expects one surface per file.')
    identifiers=[]
    points=[]
    references=[]
    for event,tag,attrs,value in events(path):
        if event!='end':
            continue
        if tag=='P':
            identifiers.append(attrs['id'])
            n,e,z=map(float,value.split())
            points.append((e,n,z))
        elif tag=='F' and attrs.get('i','0').lower() not in ('1','true'):
            references.append(value.split())
    mapping={key:i for i,key in enumerate(identifiers)}
    points=np.array(points,dtype=float)
    faces=np.array([[mapping[key] for key in face] for face in references])
    tri=points[faces]
    cross=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    bad=np.abs(cross[:,2])<=1e-12
    distinct_xy,inverse=np.unique(points[:,:2],axis=0,return_inverse=True)
    low=np.full(len(distinct_xy),np.inf)
    high=np.full(len(distinct_xy),-np.inf)
    np.minimum.at(low,inverse,points[:,2])
    np.maximum.at(high,inverse,points[:,2])
    details=[]
    for i in np.flatnonzero(bad):
        details.append(dict(face_number=int(i)+1,point_ids=references[i],points=tri[i].tolist(),
                            xy_area=float(abs(cross[i,2])/2),area3d=float(np.linalg.norm(cross[i])/2)))
    data=dict(file=str(path),triangles=len(faces),points=len(points),
              degenerate_count=int(bad.sum()),exact_zero_count=int((cross[:,2]==0).sum()),
              degenerate_area2d=float(np.abs(cross[bad,2]).sum()/2),
              degenerate_area3d=float(np.linalg.norm(cross[bad],axis=1).sum()/2),
              duplicate_xy_count=len(points)-len(distinct_xy),
              conflicting_xy_count=int((high-low>1e-7).sum()),
              max_duplicate_xy_height_range=float(np.max(high-low)),degenerate_faces=details)
    # This is an XY diagnostic only; the masked mesh is not an accepted terrain.
    projected=Mesh(info[0].name,points,faces[~bad],unit,crs)
    data.update(sum_triangle_area=projected.stats['area2d'],union_area=projected.footprint.area,
                overlap_excess=projected.stats['area2d']-projected.footprint.area)
    output.mkdir(parents=True,exist_ok=True)
    if diagnostic_copy and bad.any():
        copy=output/(path.stem+'-DIAGNOSTIC-no-degenerate.xml')
        mesh=Mesh(info[0].name+' [DIAGNOSTYKA: usunięto trójkąty zdegenerowane]',points,faces[~bad],unit,crs,
                  notes=[f'Kopia diagnostyczna: usunięto {bad.sum()} trójkątów zdegenerowanych XY. Nie jest oryginalnym pomiarem.'])
        save(copy,[mesh])
        data['diagnostic_copy']=str(copy)
    (output/(path.stem+'-defects.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(path.name,{k:v for k,v in data.items() if k not in ('degenerate_faces','file')},flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths',nargs='+',type=Path)
    parser.add_argument('--output',type=Path,default=Path('output/dataset_audit/defects'))
    parser.add_argument('--diagnostic-copy',action='store_true')
    args=parser.parse_args()
    for path in args.paths:
        inspect(path,args.output,args.diagnostic_copy)
