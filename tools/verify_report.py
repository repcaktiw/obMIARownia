"""Generate and render client report fixtures. Run from the repository root.

Optional QA dependency: PyMuPDF (not required by the application).
"""
from pathlib import Path
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pymupdf as fitz
import numpy as np
from obmiarownia.landxml import load
from obmiarownia.model import Mesh
from obmiarownia.engine import Options, analyze, calculate
from obmiarownia.report import export_pdf, number
from obmiarownia.view import render


def verify(name, analysis, title, **metadata):
    result = calculate(analysis,True)
    out = Path('output/pdf')
    out.mkdir(parents=True,exist_ok=True)
    path = out/f'{name}.pdf'
    export_pdf(path,title,'2026-12-04',result,
               lambda w,h: render(analysis.top,75,report=True,height=8*h/w),75,
               reference_level=analysis.options.level,
               reference_name=analysis.bottom.name if analysis.bottom else None,
               filled_bottom=bool(result.mode == 'A' and analysis.options.fill_bottom and analysis.bottom and analysis.bottom.modified),
               **metadata)
    with fitz.open(path) as pdf:
        assert len(pdf)==1
        page = pdf[0]
        assert abs(page.rect.width-210/25.4*72)<.01
        assert abs(page.rect.height-297/25.4*72)<.01
        text=page.get_text()
        for value in (result.above,result.below,result.balance,result.area,*[result.stats[k] for k in ('area2d','area3d','zmin','zmax')]):
            assert number(value) in text, (name,value)
        assert not any(word in text for word in ('EPSG','LandXML','Podpis','Pieczątka'))
        # 35 mm reserved between content and footer. All text stays inside margins.
        for block in page.get_text('dict')['blocks']:
            if block['type'] != 0:
                continue
            x0,y0,x1,y1=block['bbox']
            assert x0>=14/25.4*72 and x1<=196/25.4*72
            assert y0>282/25.4*72 or y1<247/25.4*72
        pix=page.get_pixmap(matrix=fitz.Matrix(1.7,1.7))
        pix.save(out/f'{name}.png')
        from PIL import Image
        Image.open(out/f'{name}.png').convert('L').save(out/f'{name}-bw.png')
    return {'above':result.above,'below':result.below,'balance':result.balance,'area':result.area,
            'omitted':result.omitted,'extrapolated':result.extrapolated,
            'extrapolated_percent':result.extrapolated_percent,**result.stats}


if __name__ == '__main__':
    results={}
    results['demo']=verify('raport-demo',analyze(load('examples/demo.xml'),options=Options('C')),'Hałda demonstracyjna — Łódź')
    if Path('_haldy/H1G.xml').exists():
        print('Analiza H1',flush=True)
        results['H1']=verify('raport-H1',analyze(load('_haldy/H1G.xml'),load('_haldy/H1D.xml')),'Hałda H1')
    xy=np.array([[0,0],[3,0],[3,3],[0,3],[1,1],[2,1],[2,2],[1,2]],dtype=float)
    bottom=Mesh('Odniesienie',np.column_stack((xy,np.ones(8))),
                [[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]],'meter')
    top=Mesh('Góra',[[-1,0,3],[4,0,3],[4,3,3],[-1,3,3]],[[0,1,2],[0,2,3]],'meter')
    results['long']=verify('raport-dlugie-dane',analyze(top,bottom),
        'Zakład składowania materiałów sypkich — hałda żwiru i piasku w Łodzi, sektor północno-wschodni nr 123',
        location='Łódź, działka 123/45',contractor='Pracownia pomiarowa Żółć')
    results['filled']=verify('raport-wypelnienie',analyze(bottom,options=Options('C',fill_top=True)),
                              'Hałda — powierzchnia po wypełnieniu dziur')
    Path('output/pdf/weryfikacja.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Zweryfikowano raporty:', ', '.join(results),flush=True)
