"""Strumieniowy odczyt: brak pełnego drzewa XML, osobny wybór powierzchni."""
from array import array
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
import json
import tempfile
from xml.sax.saxutils import quoteattr
from defusedxml.ElementTree import iterparse
import numpy as np
from .model import Mesh, GeometryError
from .crs import Declaration, parse_metadata, FEATURE_CODE, SUPPORTED


@dataclass(frozen=True)
class SurfaceInfo:
    index: int
    name: str
    points: int
    faces: int
    description: str = ''
    crs_metadata: Declaration | None = None
    user_crs: str | None = None
    axis_order: str | None = None


def events(path):
    """Yield detached events and release every child, including ignored surfaces."""
    stack = []
    with open(path, "rb") as stream:
        for event, elem in iterparse(stream, events=("start", "end"), forbid_dtd=True):
            tag = elem.tag.rsplit("}", 1)[-1]
            if event == "start":
                stack.append(elem)
                yield event, tag, dict(elem.attrib), None
            else:
                yield event, tag, dict(elem.attrib), elem.text
                stack.pop()
                if stack:
                    stack[-1].remove(elem)
                elem.clear()


def metadata(path):
    return _metadata(events(path))


def _metadata(event_stream):
    surfaces, unit, records = [], None, []
    current = None
    cs_attributes = None
    surface_records = []
    feature = False
    properties = {}
    root_seen = False
    for event, tag, attrs, value in event_stream:
        if event == "start":
            if not root_seen:
                root_seen = True
                if tag != 'LandXML':
                    raise GeometryError('To nie jest dokument LandXML (nieprawidłowy element główny).')
            if tag in ("Metric", "Imperial"):
                unit = attrs.get("linearUnit")
                if attrs.get("elevationUnit", unit) != unit:
                    unit = f"{unit}; wysokości: {attrs['elevationUnit']}"
            elif tag == "CoordinateSystem":
                cs_attributes = dict(attrs)
            elif tag == "Surface":
                current = [len(surfaces), attrs.get("name", "Bez nazwy"), 0, 0, attrs.get('desc','')]
                surface_records = []
                properties = {}
            elif tag == 'Feature' and current is not None:
                feature = attrs.get('code') == FEATURE_CODE
            elif tag == 'Property' and feature:
                properties[attrs.get('label','')] = attrs.get('value','')
        elif tag == "CoordinateSystem":
            record=json.dumps({'attributes':cs_attributes or {},'text':value or ''},ensure_ascii=False)
            (surface_records if current is not None else records).append(record)
            cs_attributes=None
        elif current is not None:
            if tag == "P":
                current[2] += 1
            elif tag == "F":
                current[3] += 1
            elif tag == "Surface":
                surfaces.append((current,list(surface_records),dict(properties)))
                current = None
            elif tag == 'Feature':
                feature=False
    if not surfaces:
        raise GeometryError("Plik nie zawiera powierzchni LandXML.")
    result=[]
    for fields,local,props in surfaces:
        selected=local or records
        if props.get('originalMetadata'):
            try:
                original=json.loads(props['originalMetadata'])
                # Preserve ambiguous source text instead of manufacturing a declaration.
                if isinstance(original,list) and all(isinstance(s,str) for s in original):
                    for s in original:
                        if not isinstance(json.loads(s),dict):
                            raise ValueError('Nieprawidłowe metadane źródłowe CRS')
                    selected=list(original)+[s for s in selected if s not in original]
            except (ValueError,TypeError):
                raise GeometryError('Nieprawidłowe rozszerzenie metadanych CRS obMIARownia.')
        declaration=parse_metadata(selected)
        manual=props.get('userCRS') or None
        if manual is not None and manual not in SUPPORTED:
            raise GeometryError('Nieobsługiwany ręczny CRS w rozszerzeniu obMIARownia.')
        axis=props.get('axisOrder') or None
        if axis not in (None,'NE','EN'):
            raise GeometryError('Nieprawidłowa kolejność osi w rozszerzeniu obMIARownia.')
        result.append(SurfaceInfo(*fields,declaration,manual,axis))
    codes={s.crs_metadata.code for s in result}
    crs=next(iter(codes)) if len(codes)==1 else None
    return result, unit, crs


OPTIONAL_IMPORT_PREFIX = '[LandXML wariant A] '


def load_optional(path, index=0, progress=lambda *_: None):
    """One XML pass for display models; omit ONLY exactly zero XY faces.

    Ordinary point-before-face files resolve in bounded batches. If a face
    precedes its points, spool that suffix to disk and resolve after the XML
    pass. Keep source order, point IDs in diagnostic examples, and all points.
    Mesh still enforces the strict nonzero-area threshold on surviving faces.
    """
    if index < 0:
        raise GeometryError('Nie istnieje wybrana powierzchnia.')
    points, faces, mapping, batch = array('d'), array('q'), {}, []
    current, tin, hidden, ordinal, omitted = -1, False, 0, 0, 0
    deferred = False
    examples = []

    def flush():
        nonlocal omitted
        if not batch:
            return
        try:
            indices = np.array([tuple(mapping[k] for k in refs) for _,_,refs in batch], dtype=np.int64)
        except KeyError as exc:
            raise GeometryError(f'Brak punktu wskazanego przez trójkąt: {exc}.') from exc
        values = np.frombuffer(points, dtype=np.float64).reshape(-1,3)
        tri = values[indices, :2]
        u, v = tri[:,1]-tri[:,0], tri[:,2]-tri[:,0]
        zero = (u[:,0]*v[:,1]-u[:,1]*v[:,0]) == 0.0
        omitted += int(zero.sum())
        for i in np.flatnonzero(zero)[:max(0,8-len(examples))]:
            number, identifier, refs = batch[i]
            examples.append(f'F nr {number}'+(f' (id={identifier})' if identifier else '')+
                            ': punkty '+', '.join(refs))
        faces.frombytes(indices[~zero].tobytes())
        batch.clear()

    with tempfile.SpooledTemporaryFile(mode='w+t', max_size=1_048_576, encoding='utf-8') as pending:
        def observed():
            nonlocal current, tin, hidden, ordinal, deferred
            for event, tag, attrs, value in events(path):
                if event == 'start':
                    if tag == 'Surface':
                        current += 1
                    if tag == 'Definition' and current == index:
                        if attrs.get('surfType','').upper() != 'TIN':
                            raise GeometryError('Obsługiwane są wyłącznie Definition surfType=TIN.')
                        tin = True
                elif current == index:
                    if tag == 'P' and tin:
                        flush()  # release any exported array view before extending points
                        key = attrs.get('id')
                        if not key or key in mapping:
                            raise GeometryError('Brak identyfikatora lub powielony identyfikator punktu.')
                        try:
                            n,e,h = map(float,(value or '').split())
                        except ValueError as exc:
                            raise GeometryError(f'Nieprawidłowy punkt {key}: wymagane N E H.') from exc
                        if not all(map(isfinite,(n,e,h))):
                            raise GeometryError('Współrzędne zawierają NaN lub nieskończoność.')
                        mapping[key] = len(mapping)
                        points.extend((e,n,h))  # input axis order is applied after metadata is known
                    elif tag == 'F' and tin:
                        ordinal += 1
                        if attrs.get('i','0').lower() in ('1','true'):
                            hidden += 1
                        else:
                            refs = (value or '').split()
                            if len(refs) != 3:
                                raise GeometryError('Element F nie jest trójkątem.')
                            item = (ordinal,attrs.get('id'),refs)
                            if not deferred and any(k not in mapping for k in refs):
                                flush()
                                deferred = True
                            if deferred:
                                pending.write(json.dumps(item)+'\n')
                            else:
                                batch.append(item)
                                if len(batch) >= 65536:
                                    flush()
                    elif tag in ('Definition','Surface'):
                        tin = False
                yield event,tag,attrs,value

        surfaces,unit,_ = _metadata(observed())
        if index >= len(surfaces):
            raise GeometryError('Nie istnieje wybrana powierzchnia.')
        flush()
        pending.seek(0)
        for line in pending:
            batch.append(json.loads(line))
            if len(batch) >= 65536:
                flush()
        flush()
    if not faces:
        raise GeometryError('Brak użytecznych trójkątów po pominięciu elementów o zerowym polu XY.')
    info = surfaces[index]
    order = info.axis_order or 'NE'
    values = np.frombuffer(points,dtype=np.float64).reshape(-1,3)
    if order == 'EN':
        values = values[:,[1,0,2]]
    notes = [f'ℹ Pominięto {hidden} trójkątów oznaczonych i=1 (niewidoczne).'] if hidden else []
    if omitted:
        noun = ('trójkąt' if omitted == 1 else 'trójkąty'
                if 2 <= omitted % 10 <= 4 and not 12 <= omitted % 100 <= 14 else 'trójkątów')
        notes.append(OPTIONAL_IMPORT_PREFIX+f'Pominięto {omitted} {noun} o zerowym polu XY. '
                     'Mogą obejmować pionowe ściany poprawne w 3D; bez wypełniania luk. '
                     'Przykłady: '+'; '.join(examples))
    if info.description:
        notes.append('Opis powierzchni: '+info.description)
    progress(.75,'Odczyt dodatkowego TIN')
    return Mesh(info.name,values,np.frombuffer(faces,dtype=np.int64).reshape(-1,3),unit,
                info.crs_metadata.code,str(path),notes,bool(omitted),info.crs_metadata,info.user_crs,
                order,'file' if info.axis_order else 'standard')


def load(path, index=0, progress=lambda *_: None):
    surfaces, unit, crs = metadata(path)
    if index < 0 or index >= len(surfaces):
        raise GeometryError("Nie istnieje wybrana powierzchnia.")
    info=surfaces[index]
    crs=info.crs_metadata.code
    order=info.axis_order or 'NE'
    points, mapping = array("d"), {}
    # Two passes support even Faces before Pnts and nonconsecutive string IDs.
    for pass_no in (0, 1):
        current, active, tin = -1, False, False
        faces, hidden = array("q"), 0
        for event, tag, attrs, value in events(path):
            if event == "start":
                if tag == "Surface":
                    current += 1
                    active = current == index
                if active and tag == "Definition":
                    if attrs.get("surfType", "").upper() != "TIN":
                        raise GeometryError("Obsługiwane są wyłącznie Definition surfType=TIN.")
                    tin = True
                continue
            if active and tin and tag == "P" and pass_no == 0:
                key = attrs.get("id")
                if not key or key in mapping:
                    raise GeometryError("Brak identyfikatora lub powielony identyfikator punktu.")
                try:
                    n, e, z = map(float, (value or "").split())
                except ValueError as exc:
                    raise GeometryError(f"Nieprawidłowy punkt {key}: wymagane N E H.") from exc
                mapping[key] = len(mapping)
                points.extend((e, n, z) if order=='NE' else (n,e,z))
            elif active and tin and tag == "F" and pass_no == 1:
                if attrs.get("i", "0").lower() in ("1", "true"):
                    hidden += 1
                    continue
                refs = (value or "").split()
                if len(refs) != 3:
                    raise GeometryError("Element F nie jest trójkątem.")
                try:
                    faces.extend(mapping[k] for k in refs)
                except KeyError as exc:
                    raise GeometryError(f"Brak punktu wskazanego przez trójkąt: {exc}.") from exc
            if active and tag == "Definition":
                tin = False
            if tag == "Surface":
                active = False
        progress(0.25 + pass_no * 0.25, "Wczytywanie TIN")
    notes = [f"ℹ Pominięto {hidden} trójkątów oznaczonych i=1 (niewidoczne)."] if hidden else []
    if surfaces[index].description:
        notes.append('Opis powierzchni: '+surfaces[index].description)
    return Mesh(surfaces[index].name, np.frombuffer(points, dtype=np.float64).reshape(-1, 3),
                np.frombuffer(faces, dtype=np.int64).reshape(-1, 3), unit, crs, str(path), notes,
                any('Wypełniono dziury' in n for n in notes),info.crs_metadata,info.user_crs,
                order,'file' if info.axis_order else 'standard')


def save(path, meshes):
    """Stream LandXML 1.2; preserve connectivity, 17 significant digits."""
    meshes = list(meshes)
    if not meshes:
        raise GeometryError("Brak powierzchni do zapisu.")
    units = {m.unit for m in meshes}
    crss = {m.crs for m in meshes}
    if len(units) > 1 or len(crss) > 1:
        raise GeometryError("Powierzchnie o różnych metadanych należy eksportować osobno.")
    with open(path, "w", encoding="utf-8", newline="\n") as out:
        now = datetime.now()
        out.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2" version="1.2" date="{now:%Y-%m-%d}" time="{now:%H:%M:%S}" language="Polish" readOnly="false">\n')
        unit = (meshes[0].unit or '').split('; wysokości: ')
        linear = unit[0]
        if linear in ('m','metre'):
            linear = 'meter'
        elevation = f' elevationUnit={quoteattr(unit[1])}' if len(unit) == 2 else ''
        assumed = linear not in ('meter','millimeter','centimeter','kilometer','foot','USSurveyFoot','inch','mile')
        if linear in ('foot','USSurveyFoot','inch','mile'):
            out.write(f'<Units><Imperial areaUnit="squareFoot" linearUnit={quoteattr(linear)} volumeUnit="cubicFeet" temperatureUnit="fahrenheit" pressureUnit="inHG" angularUnit="decimal degrees" directionUnit="decimal degrees"{elevation}/></Units>\n')
        else:
            out.write(f'<Units><Metric areaUnit="squareMeter" linearUnit={quoteattr("meter" if assumed else linear)} volumeUnit="cubicMeter" temperatureUnit="celsius" pressureUnit="milliBars" angularUnit="decimal degrees" directionUnit="decimal degrees"{elevation}/></Units>\n')
        if meshes[0].crs:
            out.write(f'<CoordinateSystem name={quoteattr(meshes[0].crs)} epsgCode={quoteattr(meshes[0].crs.split(":")[-1])}/>\n')
        out.write('<Surfaces>\n')
        for mesh in meshes:
            description = '; '.join(mesh.notes)
            if assumed:
                description += f'; UWAGA: eksport przyjmuje metry bez przeliczenia. Jednostki źródłowe: {mesh.unit or "nieznane"}. Sprawdź interpretację.'
            out.write(f'<Surface name={quoteattr(mesh.name)} desc={quoteattr(description)}><Definition surfType="TIN"><Pnts>\n')
            # Standard CoordinateSystem is reserved for source declarations.
            # User assertions and original ambiguous metadata live in an extension.
            original=mesh.crs_metadata or Declaration(mesh.crs)
            extension=f'<Feature code={quoteattr(FEATURE_CODE)}>'
            for label,value in [('userCRS',mesh.user_crs or ''),('axisOrder','NE'),
                                ('sourceAxisOrder',mesh.axis_order),
                                ('originalMetadata',json.dumps(original.records,ensure_ascii=False))]:
                # An empty record set must not erase a standard declared CRS on import.
                if label=='originalMetadata' and not original.records:
                    continue
                extension+=f'<Property label={quoteattr(label)} value={quoteattr(value)}/>'
            extension+='</Feature>'
            for i, (e, n, z) in enumerate(mesh.points, 1):
                out.write(f'<P id="{i}">{n:.17g} {e:.17g} {z:.17g}</P>\n')
            out.write('</Pnts><Faces>\n')
            for a, b, c in mesh.faces:
                out.write(f'<F>{a + 1} {b + 1} {c + 1}</F>\n')
            out.write('</Faces></Definition>'+extension+'</Surface>\n')
        out.write('</Surfaces></LandXML>\n')
