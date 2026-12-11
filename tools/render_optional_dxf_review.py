"""Synthetic CAD review: 38 source spans -> one 39-vertex editable polyline."""
from dataclasses import replace
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ezdxf.addons.drawing.matplotlib import qsave
from obmiarownia.alignment import load_alignment
from obmiarownia.model import Mesh
from obmiarownia.landxml import save
from obmiarownia.additional_models import load_additional, generate_profiles, attach_models
from obmiarownia.earthworks_process import run_earthworks
from obmiarownia.earthworks_snapshot import snapshot_from_run, SectionOptions
from obmiarownia.cross_section_ui import SectionRequest
from obmiarownia.dxf_export import build_dxf_documents, export_sections_dxf, optional_geometry

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'output/optional_models_cad_review'


def strips(ranges,height):
    points,faces = [],[]
    for coordinates in ranges:
        start = len(points)
        for n in coordinates:
            points.extend(((-1,n,height),(51,n,height)))
        for i in range(len(coordinates)-1):
            a = start+2*i
            faces.extend(((a,a+1,a+3),(a,a+3,a+2)))
    return Mesh('Próba CAD',points,faces,unit='meter')


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    axis_path = OUT/'axis.xml'
    axis_path.write_text('<LandXML><Units><Metric linearUnit="meter"/></Units><Alignments>'
        '<Alignment name="QA" staStart="0" length="50"><CoordGeom><Line length="50">'
        '<Start>0 0</Start><End>0 50</End></Line></CoordGeom></Alignment></Alignments></LandXML>',encoding='utf-8')
    primary = strips(([i-9.5 for i in range(20)],),103)
    gap = strips(([-9.5,-5,-1],[1,5,9.5]),105)
    file_path = OUT/'synthetic.xml'
    save(file_path,[primary,gap])
    run = run_earthworks(load_alignment(axis_path),strips(([-12,12],),102),
                        strips(([-12,12],),100),0,50,25)
    earth = snapshot_from_run(run)
    models,files,paths = [],[],{}
    for i,name,color in ((0,'38 odcinków — jedna polilinia','#9B59B6'),
                         (1,'Rzeczywista luka — dwie polilinie','#248B85')):
        model,file,path = load_additional(file_path,i,i+1,earth)
        models.append(replace(model,name=name,color=color));files.append(file);paths[file.file_id] = path
    models.append(replace(models[0],number=3,name='Ukryty model',visible=False))
    earth = attach_models(earth,models,files,4)
    profiles,_ = generate_profiles(SectionRequest(str(axis_path),0,None,0,None,0,step='25'),
                                   models,files,paths,4,SectionOptions('whole_axis','models'))
    for name,snapshot in (('earthworks',earth),('profiles',profiles)):
        lines = [line for m,line in optional_geometry(snapshot.additional_models,0) if m.number == 1]
        assert len(lines) == 1 and len(lines[0].local) == 39
        export_sections_dxf(snapshot,OUT/name,overwrite=True)
        document = build_dxf_documents(snapshot,indices=(0,))[0]
        qsave(document.modelspace(),OUT/f'{name}_first_section.png',bg='#FFFFFF',dpi=180,size_inches=(10,8))
        print(name,': model 01 has one polyline, 39 vertices; model 02 retains gap; model 03 hidden')
    many = tuple(replace(models[0],number=i,name=f'Próba legendy {i:02d}: '+('długa nazwa ' * 14),
                         color=f'#{0x123400+i:06X}') for i in range(1,19))
    review = attach_models(earth,many,files,19)
    document = build_dxf_documents(review,indices=(0,))[0]
    document.saveas(OUT/'many_models_first_section.dxf')
    qsave(document.modelspace(),OUT/'many_models_first_section.png',bg='#FFFFFF',dpi=180,size_inches=(10,12))


if __name__ == '__main__':
    main()
