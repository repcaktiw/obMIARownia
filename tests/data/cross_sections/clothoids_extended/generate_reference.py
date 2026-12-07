"""Maintenance only: new fixtures, never rewrite the earlier golden files.

Uses the independent Decimal/binomial oracle from the earlier fixture generator,
not the application's recurrence or subdivided integrator. Run from repo root.
"""
from copy import deepcopy
from decimal import Decimal as D, localcontext
import hashlib
import json
from pathlib import Path
import runpy
from xml.etree import ElementTree as ET

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
ORACLE=runpy.run_path(str(HERE.parent/'clothoids/generate_reference.py'))
SOURCES={
    '_DATA/real3/JD1_JD2.xml':'f883b75f73ea4eb89aacf23346a2dc7ca6a88a83e7044e2e5a33b5c473ddcb8b',
    '_DATA/osie/03_DK29_civil.xml':None,
}


def build():
    # Civil's expected digest is already secured by the earlier audit.
    prior=json.loads((HERE.parent/'dk29_exports/audit-summary.json').read_bytes())
    SOURCES['_DATA/osie/03_DK29_civil.xml']=prior['sources']['civil']['sha256']
    report=dict(method='80-digit Decimal, independent direct binomial expansion (61 exponential terms)',
                sources_sha256=SOURCES,cases={})

    def save(name,root,axis,node,station,provenance):
        ns=root.tag.split('}')[0]+'}' if '}' in root.tag else ''
        output=ET.Element(root.tag,root.attrib)
        output.append(deepcopy(root.find(ns+'Units')))
        alignment=ET.SubElement(ET.SubElement(output,ns+'Alignments'),ns+'Alignment',
                                name=name,staStart=str(station),length=node.get('length'))
        ET.SubElement(alignment,ns+'CoordGeom').append(deepcopy(node))
        raw=ET.tostring(output,encoding='utf-8',xml_declaration=True)
        path=HERE/(name+'.xml');path.write_bytes(raw)
        L=D(node.get('length'))
        distances=(D(0),D('.001'),L/4,L/2,3*L/4,L-D('.001'),L)
        samples=[]
        for distance in distances:
            computed,tangent=ORACLE['spiral'](node,distance)
            position,_=ORACLE['at'](node,distance)
            samples.append(dict(local_s=str(distance),center_en=list(map(str,position)),
                computed_en=list(map(str,computed)),tangent_en=list(map(str,tangent)),
                normal_en=[str(tangent[1]),str(-tangent[0])]))
        report['cases'][name]=dict(sha256=hashlib.sha256(raw).hexdigest(),
            provenance=provenance,attributes=dict(node.attrib),station_start=str(station),samples=samples)

    for source,digest in SOURCES.items():
        raw=(ROOT/source).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==digest,source
        root=ET.fromstring(raw);ns=root.tag.split('}')[0]+'}'
        for axis_index,axis in enumerate(root.findall('.//'+ns+'Alignment')):
            selected={'JD1':(8,),'JD2':(2,14),'JD13_dodatkowa_jezdnia(klasaD)':(3,)}
            indices=selected.get(axis.get('name'),())
            station=D(axis.get('staStart'))
            for index,node in enumerate(axis.find(ns+'CoordGeom')):
                if node.get('staStart') is not None:station=D(node.get('staStart'))
                if index in indices:
                    name=('Civil-JD13' if axis.get('name').startswith('JD13') else axis.get('name'))+f'-spiral-{index+1}'
                    save(name,root,axis,node,station,
                         dict(source=source,axis_name=axis.get('name'),axis_index=axis_index,segment_index=index))
                station+=D(node.get('length'))

    for rotation in ('cw','ccw'):
        for transition in ('enter','exit'):
            for length in (20,80):
                name=f'{transition}-{rotation}-L{length}-R30'
                r0,r1=('INF','30') if transition=='enter' else ('30','INF')
                node=ET.fromstring(f'<Spiral spiType="clothoid" rot="{rotation}" length="{length}" '
                    f'radiusStart="{r0}" radiusEnd="{r1}" staStart="1000">'
                    '<Start>0 0</Start><PI>0 1</PI><End>1 1</End></Spiral>')
                end,tangent=ORACLE['spiral'](node,D(length))
                pi_e=end[0]-end[1]*tangent[0]/tangent[1]
                assert pi_e>0
                node.find('PI').text='0 '+str(pi_e)
                node.find('End').text=str(end[1])+' '+str(end[0])
                root=ET.fromstring('<LandXML><Units><Metric linearUnit="meter"/></Units></LandXML>')
                save(name,root,None,node,D(1000),dict(synthetic=True))
    (HERE/'reference-values.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    with localcontext() as context:
        context.prec=80
        build()
