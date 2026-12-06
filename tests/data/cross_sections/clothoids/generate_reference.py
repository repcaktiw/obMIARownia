"""Maintenance only, never imported by tests; no application imports.

Run from any directory with the two original local XML files present.
Independent 60-digit direct polynomial expansion of exp(i*(a*x+b*x*x)).
Sources are hash-checked before any fixture/reference is written.
"""
from decimal import Decimal as D, localcontext
import hashlib
import json
from math import comb, factorial
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCES = {
    '_DATA/real2/DP1163F.xml': '41e17753fbe99d0e213561afe90c06bb9d1b4c9c20d116d09d0b152083ee9ca3',
    '_DATA/real1/DK29.xml': '19fe5340ef4c79423f298d3b6f8c345c94ff6917e5d309e1320115c728ade982',
}


def point(element, tag):
    n, e, *_ = map(D, element.findtext('{*}'+tag).split())
    return e, n


def unit(vector):
    norm = sum(x*x for x in vector).sqrt()
    return tuple(x/norm for x in vector)


def trig(angle):
    sine, cosine = angle, D(1)
    ts, tc = sine, cosine
    for k in range(1, 80):
        ts *= -angle*angle/D((2*k)*(2*k+1))
        tc *= -angle*angle/D((2*k-1)*(2*k))
        sine += ts
        cosine += tc
    return sine, cosine


def spiral(element, distance):
    start, pi = point(element, 'Start'), point(element, 'PI')
    u = unit(tuple(y-x for x, y in zip(start, pi)))
    sign = D(1) if element.get('rot') == 'ccw' else D(-1)
    k0, k1 = [D(0) if element.get(key) == 'INF' else sign/D(element.get(key))
              for key in ('radiusStart', 'radiusEnd')]
    length = D(element.get('length'))
    a, b = k0*distance, (k1-k0)*distance*distance/(2*length)
    real, imag = D(0), D(0)
    # Integrate each term of exp(i*(a*x+b*x*x)) after binomial expansion.
    # Different algorithm from the float64 recurrence used in production.
    for n in range(61):
        total = sum(D(comb(n, j))*(a**(n-j) if n != j else D(1)) *
                    (b**j if j else D(1))/D(n+j+1) for j in range(n+1))/D(factorial(n))
        if n % 4 == 0: real += total
        elif n % 4 == 1: imag += total
        elif n % 4 == 2: real -= total
        else: imag -= total
    position = (start[0]+distance*(u[0]*real-u[1]*imag),
                start[1]+distance*(u[1]*real+u[0]*imag))
    sn, cs = trig(a+b)
    tangent = (u[0]*cs-u[1]*sn, u[1]*cs+u[0]*sn)
    return position, tangent


def at(element, distance, *, raw=True):
    start, end = point(element, 'Start'), point(element, 'End')
    length = D(element.get('length'))
    kind = element.tag.rsplit('}', 1)[-1]
    if kind == 'Spiral':
        position, tangent = spiral(element, distance)
    elif kind == 'Line':
        tangent = unit(tuple(y-x for x, y in zip(start, end)))
        position = tuple(x+distance*t for x, t in zip(start, tangent))
    else:
        center = point(element, 'Center')
        q = unit(tuple(x-c for x, c in zip(start, center)))
        sign = D(1) if element.get('rot') == 'ccw' else D(-1)
        sn, cs = trig(distance/D(element.get('radius')))
        q = (q[0]*cs-sign*q[1]*sn, q[1]*cs+sign*q[0]*sn)
        if raw and distance in (D(0), length):
            endpoint = start if distance == 0 else end
            q = unit(tuple(x-c for x, c in zip(endpoint, center)))
        position = tuple(c+D(element.get('radius'))*v for c, v in zip(center, q))
        tangent = (-sign*q[1], sign*q[0])
    if raw and distance == 0: position = start
    if raw and distance == length: position = end
    return position, tangent


def row(position, tangent):
    return {'center_en': list(map(str, position)), 'tangent_en': list(map(str, tangent)),
            'normal_en': [str(-tangent[1]), str(tangent[0])]}


def build():
    for path, digest in SOURCES.items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest() == digest, path
    report = {'method': '60-digit Decimal direct binomial expansion, 61 exponential terms; independent of application code',
              'sources_sha256': SOURCES, 'axes': {}}
    report['synthetic'] = {}
    for rotation in ('cw', 'ccw'):
        for transition in ('enter', 'exit'):
            name = transition+'-'+rotation
            r0, r1 = ('INF', '1000') if transition == 'enter' else ('1000', 'INF')
            element = ET.fromstring(f'<Spiral spiType="clothoid" rot="{rotation}" length="200" '
                                    f'radiusStart="{r0}" radiusEnd="{r1}" staStart="1000">'
                                    '<Start>0 0</Start><PI>0 100</PI><End>1 1</End></Spiral>')
            end, tangent = spiral(element, D(200))
            # Intersect end tangent with the initial eastward tangent, N=0.
            pi_e = end[0]-end[1]*tangent[0]/tangent[1]
            element.find('PI').text = '0 '+str(pi_e)
            element.find('End').text = str(end[1])+' '+str(end[0])
            content = ('<LandXML><Units><Metric linearUnit="meter"/></Units><Alignments>'
                       '<Alignment name="'+name+'" staStart="1000" length="200"><CoordGeom>'+
                       ET.tostring(element, encoding='unicode')+'</CoordGeom></Alignment></Alignments></LandXML>')
            (HERE/(name+'.xml')).write_bytes(content.encode('utf-8'))
            report['synthetic'][name] = [{**row(*at(element, D(d))), 'local_s': str(d)}
                                         for d in (0, 50, 100, 150, 200)]
    for path in SOURCES:
        root = ET.parse(ROOT/path).getroot()
        axis = root.find('.//{*}Alignment')
        geometry = list(axis.find('{*}CoordGeom'))
        cases = []
        for index, element in enumerate(geometry):
            if not element.tag.endswith('Spiral'): continue
            length = D(element.get('length'))
            samples = []
            for distance in (D(0), length/2, length):
                actual = row(*at(element, distance))
                actual['local_s'] = str(distance)
                actual['computed_en'] = list(map(str, at(element, distance, raw=False)[0]))
                samples.append(actual)
            cases.append({'segment_index': index, 'attributes': element.attrib, 'samples': samples})
        frames, gaps = [], []
        for index, (left, right) in enumerate(zip(geometry, geometry[1:])):
            station = D(left.get('staStart'))+D(left.get('length'))
            gap = D(right.get('staStart'))-station
            p, u1 = at(left, D(left.get('length')))
            _, u2 = at(right, D(0))
            tangent = unit(tuple(x+y for x, y in zip(u1, u2)))
            frames.append({'station': str(station), 'indices': [index, index+1], **row(p, tangent)})
            gaps.append({'left_index': index, 'left_end': str(station), 'right_start': right.get('staStart'), 'gap': str(gap)})
        report['axes'][axis.get('name')] = {'spirals': cases, 'joints': frames, 'station_gaps': gaps}
        if path.endswith('DP1163F.xml'):
            (HERE/'DP1163F.xml').write_bytes((ROOT/path).read_bytes())
        else:
            first = next(x for x in geometry if x.tag.endswith('Spiral'))
            ns = root.tag[1:].split('}')[0]
            text = (f'<LandXML xmlns="{ns}"><Units><Metric linearUnit="meter"/></Units><Alignments>'
                    f'<Alignment name="DK29-first-clothoid" staStart="{first.get("staStart")}" length="{first.get("length")}">'
                    '<CoordGeom>'+ET.tostring(first, encoding='unicode')+'</CoordGeom></Alignment></Alignments></LandXML>')
            (HERE/'DK29-first-clothoid.xml').write_bytes(text.encode('utf-8'))
    report['fixtures_sha256'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(HERE.glob('*.xml'))}
    (HERE/'reference-values.json').write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))


if __name__ == '__main__':
    with localcontext() as context:
        context.prec = 60
        build()
