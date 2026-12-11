"""DXF 2007 snapshots of computed sections; no TIN/area/volume calculations.

2D: independent modelspace entities, translated top to bottom at scale 1:1.
3D: world E/N/H from the engine's actual sampling plane, never table frames.
"""
from dataclasses import dataclass, fields
from decimal import Decimal,InvalidOperation
from math import ceil,floor,log10,sqrt,hypot,cos,sin
from pathlib import Path
from textwrap import wrap
from itertools import islice
import json
import os
import tempfile

import ezdxf
from ezdxf import units

from .alignment import LineSegment,ArcSegment,ClothoidSegment
from .earthworks_snapshot import ProfilesSnapshot
from .additional_models import visible_profiles, model_label
from .optional_profile import conflict_gaps
from .cross_section_ui import format_chainage,diagnostic_summary,diagnostic_level


APPID='OBMIAROWNIA'
SHEET_GAP_M=10.0
AXIS_CHORD_ERROR_M=.001
MAX_AXIS_VERTICES=1_000_000
LAYERS={
    'cut':('_WYKOP',1,0xFF0000,'CONTINUOUS'),
    'fill':('_NASYP',5,0x0000FF,'CONTINUOUS'),
    'measurement':('_pomiar',30,0xED9853,'CONTINUOUS'),
    'reference':('_odniesienie',4,0x75C9FF,'CONTINUOUS'),
    'measurement:gap_bridge':('_pomiar_luki',30,0xED9853,'OBM_GAP'),
    'reference:gap_bridge':('_odniesienie_luki',4,0x75C9FF,'OBM_GAP'),
    'reference:reference_extrapolation':('_odniesienie_ekstrapolacja',4,0x75C9FF,'OBM_EXTRAP'),
    'annotation':('_opis',7,None,'CONTINUOUS'),
    'frame':('_ramka',8,None,'CONTINUOUS'),
    'plan':('_linia_przekroju',3,0x00A060,'CONTINUOUS'),
}


class DXFExportError(ValueError):
    """The result cannot be exported as a complete, unambiguous snapshot."""


@dataclass(frozen=True)
class DXFExportResult:
    path_2d: Path
    path_3d: Path
    section_indices: tuple[int,...]
    section_ids: tuple[str,...]
    warnings: tuple[str,...] = ()


@dataclass(frozen=True)
class ExportLine:
    role: str
    origin: str
    local: tuple[tuple[float,float],...]
    world: tuple[tuple[float,float,float],...]


def station_layer_prefix(station):
    """Lossless decimal station name, independent of presentation rounding."""
    try:
        value=Decimal(str(station))
    except InvalidOperation as exc:
        raise DXFExportError('Kilometraż identyfikatora musi być skończoną liczbą.') from exc
    if not value.is_finite():
        raise DXFExportError('Kilometraż identyfikatora musi być skończoną liczbą.')
    # copy_abs avoids Decimal context rounding of long coefficients.
    whole,_,fraction=format(value.copy_abs(),'f').partition('.')
    fraction=fraction.rstrip('0')
    name=('-' if value<0 else '')+whole.zfill(4)+('.'+fraction if fraction else '')
    if len(name)+max(len(v[0]) for v in LAYERS.values())>255:
        raise DXFExportError('Kilometraż tworzy nazwę warstwy dłuższą niż 255 znaków.')
    return name


def export_paths(base_path):
    path=Path(base_path)
    if path.suffix.lower()=='.dxf':path=path.with_suffix('')
    name=path.name
    for suffix in ('_przekroje_2D','_profile_3D'):
        if name.endswith(suffix):name=name[:-len(suffix)];break
    return path.with_name(name+'_przekroje_2D.dxf'),path.with_name(name+'_profile_3D.dxf')


def _section_ids(sections):
    seen={};result=[]
    for index,section in enumerate(sections):
        base=station_layer_prefix(section.station)
        if base in seen:
            raise DXFExportError(f'Kolizja identyfikatora {base}: przekroje {seen[base]+1} '
                                 f'i {index+1}, kilometraż {section.station!r} m. '
                                 'Pełny zapis nie pozwala rozróżnić przekrojów.')
        seen[base]=index
        result.append(base)
    return tuple(result)


def _indices(run,indices):
    if not isinstance(run,ProfilesSnapshot) and not run.complete:raise DXFExportError('DXF wymaga kompletnego wyniku procesu; sprawdź diagnostykę.')
    chosen=tuple(range(len(run.sections))) if indices is None else tuple(indices)
    if not chosen:raise DXFExportError('Nie wybrano przekrojów do eksportu.')
    if any(type(i) is not int or not 0<=i<len(run.sections) for i in chosen):
        raise DXFExportError('Nieprawidłowy indeks przekroju.')
    if len(set(chosen))!=len(chosen):raise DXFExportError('Powtórzony indeks przekroju.')
    chosen=tuple(sorted(chosen,key=lambda i:(run.sections[i].station,i)))
    if isinstance(run,ProfilesSnapshot):return chosen
    for i in chosen:
        s=run.sections[i]
        if s.areas is None or s.issues or (s.comparison is not None and not s.comparison.complete):
            raise DXFExportError(f'Przekrój {format_chainage(s.station)} ma niepełny wynik.')
    return chosen


def _domain(section):
    # A missing/degenerate measurement does not establish a drawable width.
    if section.areas.measurement_missing:return None
    comp=section.comparison
    ranges=comp.measurement_ranges if comp else ()
    return (ranges[0][0],ranges[-1][1]) if ranges else None


def section_lines(section):
    """Prepared source/bridge/extension lines, clipped reference, no gap joins.

    Clipping only interpolates existing line endpoints, never intersects TIN
    or recomputes comparison geometry. 3D endpoints come from the engine.
    """
    domain=_domain(section)
    if domain is None:return ()
    result=[]
    for role in ('measurement','reference'):
        profile=getattr(section,role+'_profile')
        if profile is None:continue
        spans=getattr(section.comparison,role+'_spans') if section.comparison else tuple(
            span for fragment in profile.fragments for span in fragment.spans)
        world=section.profile_spans_3d(role)
        for span,(origin,w0,w1,_) in zip(spans,world,strict=True):
            lo,hi=max(domain[0],span.start.t),min(domain[1],span.end.t)
            if hi<=lo:continue
            def at(value):
                if value==span.start.t:return (value,span.start.h),tuple(w0)
                if value==span.end.t:return (value,span.end.h),tuple(w1)
                fraction=(value-span.start.t)/(span.end.t-span.start.t)
                p=tuple(a+fraction*(b-a) for a,b in zip(w0,w1,strict=True))
                return (value,p[2]),p
            a,wa=at(lo);b,wb=at(hi)
            if (result and result[-1].role==role and result[-1].origin==origin
                    and result[-1].local[-1]==a and result[-1].world[-1]==wa):
                last=result[-1]
                result[-1]=ExportLine(role,origin,(*last.local,b),(*last.world,wb))
            else:result.append(ExportLine(role,origin,(a,b),(wa,wb)))
    return tuple(result)


def _metadata(section,index,section_id,space,dy):
    sampling=section.sampling
    return dict(schema=3,section_index=index,section_id=section_id,space=space,units='m',
        view_scale_xy=(1,1),sampling_offset_m=section.geometry_frame.station-section.station,
        nominal_station_m=section.station,sampling_station_m=section.geometry_frame.station,
        shifted=bool(sampling and sampling.shifted),sampling_reason=sampling.reason if sampling else 'raw',
        original_width_m=sampling.original.width if sampling else None,
        selected_width_m=sampling.selected.width if sampling else None,
        width_gain_m=sampling.width_gain if sampling else None,
        nominal_center_en=section.frame.center_en,sampling_center_en=section.geometry_frame.center_en,
        normal_en=section.geometry_frame.normal_en,sheet_translation_xy=(0,dy),
        measurement_range_m=_domain(section),reference_clipped_to_measurement=True,
        cut_area_m2=section.areas.cut_area,fill_area_m2=section.areas.fill_area,
        measurement_missing=section.areas.measurement_missing,
        alert_codes=sorted({n.code for n in section.diagnostics if diagnostic_level(n)=='alert'}))


def _tag(entity,metadata,**extra):
    content=json.dumps(dict(metadata,**extra),ensure_ascii=True,separators=(',',':'),allow_nan=False)
    # DXF XDATA strings have a 255-byte limit; ASCII chunks preserve all JSON.
    if len(content)>15000:raise DXFExportError('Metadane przekroju przekraczają limit XDATA.')
    entity.set_xdata(APPID,[(1000,content[i:i+200]) for i in range(0,len(content),200)])
    return entity


def _new_document():
    doc=ezdxf.new('R2007')
    doc.units=units.M
    doc.header['$MEASUREMENT']=1
    doc.header['$LUNITS']=2
    doc.header['$LUPREC']=4
    doc.header['$PDMODE']=3
    doc.header['$PDSIZE']=.15
    doc.appids.new(APPID)
    doc.linetypes.new('OBM_GAP',dxfattribs={'description':'Luka polaczona','pattern':[.4,.2,-.2]})
    doc.linetypes.new('OBM_EXTRAP',dxfattribs={'description':'Ekstrapolacja','pattern':[.6,.4,-.2]})
    doc.styles.get('Standard').dxf.font='Arial.ttf'
    return doc


def _layers(doc,prefix):
    names={}
    for key,(suffix,aci,rgb,line_type) in LAYERS.items():
        name=prefix+suffix
        attributes={'color':aci,'linetype':line_type}
        if rgb is not None:attributes['true_color']=rgb
        doc.layers.new(name,dxfattribs=attributes)
        names[key]=name
    return names


def _line_layer(line):
    return line.role if line.origin=='tin' else line.role+':'+line.origin


def _nice_step(span,count=6,minimum=.5):
    value=max(span/count,minimum)
    power=10**floor(log10(value))
    return next(factor*power for factor in (1,2,5,10) if factor*power>=value)


def _ticks(lo,hi):
    step=_nice_step(hi-lo)
    return tuple(k*step for k in range(ceil(lo/step),floor(hi/step)+1))


def _contacts(section):
    """The exact set of genuine points drawn in both files."""
    domain=_domain(section)
    for role in ('measurement','reference'):
        profile=getattr(section,role+'_profile')
        if profile is None or (role=='reference' and domain is None):continue
        for point in profile.isolated_points:
            if domain and not domain[0]<=point.t<=domain[1]:continue
            yield role,profile,point


def _plot_bounds(prepared):
    # One independent X/H range for the whole selected export, AFTER clipping.
    points=[]
    for section,lines in prepared:
        points.extend(p for line in lines for p in line.local)
        points.extend((p.t,p.h) for _,_,p in _contacts(section))
        if section.comparison:
            points.extend(p for r in section.comparison.regions for p in r.vertices)
    if not points:return (-1,-1,1,1)  # presentation only; never fake a profile
    xmin,xmax=min(0,min(p[0] for p in points)),max(0,max(p[0] for p in points))
    ymin,ymax=min(p[1] for p in points),max(p[1] for p in points)
    return xmin-1,ymin-1,xmax+1,ymax+1


def _description(section,section_id):
    text=[f'PRZEKRÓJ km {format_chainage(section.station)} / ID {section_id}',
        f'Kilometraż nominalny: {section.station!r} m; pobranie: {section.geometry_frame.station!r} m',
        f'Przesunięcie pobrania: {section.geometry_frame.station-section.station:+.9g} m; skala 2D 1:1 (m)',
        f'Wykop {section.areas.cut_area:.6f} m²; nasyp {section.areas.fill_area:.6f} m²']
    if section.sampling and section.sampling.shifted:
        text.append(f'Profil zastępczy; szerokość {section.sampling.original.width:.6f} → '
                    f'{section.sampling.selected.width:.6f} m; zmiana {section.sampling.width_gain:+.6f} m')
    alerts=diagnostic_summary(section.diagnostics)
    if alerts!='—':text.append(alerts)
    # Explicit bounded lines, also for very long stations and alert lists.
    return '\\P'.join(part for line in text for part in wrap(line,width=90))


def _annotations(layout,section,section_id,names,meta,bounds,header_rows,models=()):
    xmin,ymin,xmax,ymax=bounds
    layer=names['frame']
    # Reserve description, base legend, and all wrapped additional-model rows.
    extra_height = optional_legend_height(models)
    rect=(xmin-4,ymin-2,max(xmax+1,xmin+50),ymax+4+header_rows*.55+extra_height)
    for value in sorted(set((*_ticks(xmin,xmax),0.0))):
        _tag(layout.add_line((value,ymin),(value,ymin-.12),dxfattribs={'layer':layer}),meta,role='annotation',origin='offset_tick')
        _tag(layout.add_text(f'{value:.2f}',dxfattribs={'layer':layer,'height':.22,
            'insert':(value-.3,ymin-.5)}),meta,role='annotation',origin='offset_label')
    for value in _ticks(ymin,ymax):
        _tag(layout.add_line((xmin,value),(xmin-.12,value),dxfattribs={'layer':layer}),meta,role='annotation',origin='height_tick')
        _tag(layout.add_text(f'{value:.2f}',dxfattribs={'layer':layer,'height':.22,
            'insert':(xmin-3.5,value-.1)}),meta,role='annotation',origin='height_label')
    _tag(layout.add_line((0,ymin),(0,ymax),dxfattribs={'layer':layer,'linetype':'OBM_GAP'}),meta,role='annotation',origin='axis')
    _tag(layout.add_text('Domiar [m]',dxfattribs={'layer':layer,'height':.25,
        'insert':((xmin+xmax)/2-1,ymin-1.1)}),meta,role='annotation',origin='axis_label')
    _tag(layout.add_text('Rzędna [m]',dxfattribs={'layer':layer,'height':.25,'rotation':90,
        'insert':(xmin-3.5,ymin)}),meta,role='annotation',origin='axis_label')
    _tag(layout.add_lwpolyline([(xmin,ymin),(xmax,ymin),(xmax,ymax),(xmin,ymax)],close=True,
        dxfattribs={'layer':layer}),meta,role='annotation',origin='plot_frame')
    _tag(layout.add_lwpolyline([(rect[0],rect[1]),(rect[2],rect[1]),(rect[2],rect[3]),(rect[0],rect[3])],
        close=True,dxfattribs={'layer':layer}),meta,role='annotation',origin='section_frame')
    for row,text in enumerate(_description(section,section_id).split('\\P')):
        _tag(layout.add_text(text,dxfattribs={'layer':names['annotation'],
            'insert':(rect[0]+.5,rect[3]-.65-row*.55),'height':.4 if row==0 else .28}),
            meta,role='annotation',origin='description')
    legend=[('measurement','Pomiar'),('reference','Odniesienie'),
            ('measurement:gap_bridge','Pomiar — luki'),('reference:gap_bridge','Odniesienie — luki'),
            ('reference:reference_extrapolation','Odniesienie — ekstrapolacja'),
            ('cut','Wykop — czerwony, 45°'),('fill','Nasyp — niebieski, 135°')]
    for index,(key,label) in enumerate(legend):
        _,aci,rgb,style=LAYERS[key]
        x=rect[0]+.5+(index%2)*26
        y=ymax+2.55-(index//2)*.65
        _tag(layout.add_line((x,y),(x+1.5,y),dxfattribs={'layer':names['annotation'],
            'color':aci,'true_color':rgb,'linetype':style}),meta,role='annotation',origin='legend')
        _tag(layout.add_text(label,dxfattribs={'layer':names['annotation'],
            'insert':(x+2,y-.08),'height':.23}),meta,role='annotation',origin='legend')
    draw_optional_legend(layout,models,section_id,meta,rect[0]+.5,ymax+2.7+extra_height)
    return rect


def _draw_geometry(layout,section,lines,names,meta,*,world):
    # Background first; source lines must remain visible over area outlines.
    _draw_regions(layout,section,names,meta,world=world)
    for line in lines:
        attributes={'layer':names[_line_layer(line)]}
        entity=(layout.add_polyline3d(line.world,dxfattribs=attributes) if world
                else layout.add_lwpolyline(line.local,format='xy',dxfattribs=attributes))
        _tag(entity,meta,role=line.role,origin=line.origin,entity_kind='profile')
    # Preserve genuine isolated contacts as POINT, never as invented segments.
    for role,profile,point in _contacts(section):
        c,n=profile.line.center_en,profile.line.normal_en
        position=(c[0]+point.t*n[0],c[1]+point.t*n[1],point.h) if world else (point.t,point.h,0)
        _tag(layout.add_point(position,dxfattribs={'layer':names[role]}),meta,role=role,origin='tin_point',entity_kind='contact')


def _draw_regions(layout,section,names,meta,*,world):
    if section.comparison is None:return
    line=section.comparison.measurement.line
    for index,region in enumerate(section.comparison.regions):
        vertices=region.vertices[:-1] if region.vertices[0]==region.vertices[-1] else region.vertices
        if len(vertices)<3:raise DXFExportError('Obszar ma mniej niż trzy wierzchołki.')
        attributes={'layer':names[region.kind]}
        if world:
            c,n=line.center_en,line.normal_en
            points=[(c[0]+t*n[0],c[1]+t*n[1],h) for t,h in vertices]
            entity=layout.add_polyline3d(points,close=True,dxfattribs=attributes)
        else:entity=layout.add_lwpolyline(vertices,format='xy',close=True,dxfattribs=attributes)
        extra=dict(role=region.kind,origin='comparison',entity_kind='area',region_index=index,area_m2=region.area)
        _tag(entity,meta,**extra)
        if not world:
            # ANSI31 already has a 45-degree base line; rotate fill by 90.
            angle=0 if region.kind=='cut' else 90
            hatch=layout.add_hatch(color=LAYERS[region.kind][1],dxfattribs=attributes)
            hatch.set_pattern_fill('ANSI31',color=LAYERS[region.kind][1],angle=angle,scale=.12)
            hatch.paths.add_polyline_path(vertices,is_closed=True)
            _tag(hatch,meta,**dict(extra,entity_kind='hatch'))


def _axis_vertices(segment):
    """Bound interpolation error by max(|curvature|)*step²/8.

    Arc length parameterization has |C''|=|curvature|. Linear interpolation
    therefore has this norm bound. Raw source endpoint closure contributes
    at most the maximum endpoint discrepancy, reported separately. This is
    a geometric bound, excluding float64 evaluation/serialization roundoff.
    """
    endpoint_error=0.0
    if isinstance(segment,LineSegment):
        return ((segment.start.e,segment.start.n),(segment.end.e,segment.end.n)),0.0,0.0
    if isinstance(segment,ArcSegment):
        curvature=1/segment.radius
        def natural(distance):
            angle=segment.start_angle+segment.direction_sign*distance/segment.radius
            return (segment.center.e+segment.radius*cos(angle),segment.center.n+segment.radius*sin(angle))
    elif isinstance(segment,ClothoidSegment):
        curvature=max(abs(segment.curvature_start),abs(segment.curvature_end))
        natural=segment._computed_position_en_at
    else:raise DXFExportError(f'Nieobsługiwany typ osi: {type(segment).__name__}.')
    for distance,p in ((0,segment.start),(segment.length,segment.end)):
        e,n=natural(distance)
        endpoint_error=max(endpoint_error,hypot(e-p.e,n-p.n))
    count=max(1,ceil(segment.length*sqrt(curvature/(8*AXIS_CHORD_ERROR_M))))
    if count+1>MAX_AXIS_VERTICES:
        raise DXFExportError('Zbyt wiele wierzchołków aproksymacji osi; nie zmniejszono dokładności.')
    points=tuple(segment.position_en_at(segment.length if i==count else segment.length*(i/count))
                 for i in range(count+1))
    return points,curvature*(segment.length/count)**2/8,endpoint_error


def _draw_plan(doc,run):
    doc.layers.new('OS_DROGI',dxfattribs={'color':6,'true_color':0xC060D0})
    for segment in run.axis.segments:
        if hasattr(segment,'kind'):
            cls = {'line':LineSegment,'arc':ArcSegment,'clothoid':ClothoidSegment}[segment.kind]
            values = {f.name:getattr(segment,f.name) for f in fields(cls) if f.init}
            for key in ('radius_start','radius_end'):
                if key in values and values[key] is None:values[key] = float('inf')
            segment = cls(**values)
        points,bound,endpoint_error=_axis_vertices(segment)
        _tag(doc.modelspace().add_lwpolyline(points,dxfattribs={'layer':'OS_DROGI'}),
            dict(schema=2,units='m',space='world_EN_plan',role='axis',origin='alignment',
                 entity_kind='plan_axis',segment_index=segment.index,
                 station_start_m=segment.station_start,station_end_m=segment.station_end,
                 source_type=type(segment).__name__,method='curvature_bound_linear_interpolation',
                 chord_error_bound_m=bound,endpoint_deviation_m=endpoint_error,
                 approximation_bound_m=bound+endpoint_error))


def optional_geometry(models,index):
    result = []
    for model,profile in visible_profiles(models,index):
        c,n = profile.line.center_en,profile.line.normal_en
        def world(t,h):return c[0]+t*n[0],c[1]+t*n[1],h
        for fragment in profile.fragments:
            local = []
            def finish():
                if local:
                    result.append((model,ExportLine(f'additional_{model.number}','tin',tuple(local),
                                                   tuple(world(t,h) for t,h in local))))
            for span in fragment.spans:
                a,b = (span.start.t,span.start.h),(span.end.t,span.end.h)
                # Fragment identity AND exact t,H equality. Keep genuine gaps
                # and even accepted height roundoff as separate source lines.
                if local and local[-1] != a:
                    finish()
                    local = []
                if not local:
                    local.append(a)
                local.append(b)
            finish()
        for point in profile.isolated_points:
            result.append((model,ExportLine(f'additional_{model.number}','tin_point',
                ((point.t,point.h),),(world(point.t,point.h),))))
    return tuple(result)


def exported_models(geometry):
    return tuple({m.number:m for m,_ in geometry}.values())


def optional_legend_height(models):
    return .6*sum(len(wrap(model_label(m),width=86)) for m in models)+.3 if models else 0.


def draw_optional_legend(layout,models,prefix,meta,x,top,frame=None):
    """One colored sample per model, wrapped labels, in sheet or section plane."""
    def point(t,h):
        if frame is None:return (t,h,0)
        c,n = frame.center_en,frame.normal_en
        return (c[0]+t*n[0],c[1]+t*n[1],h)
    row = 0
    for model in models:
        attributes = {'layer':prefix+'_opis','color':7,'true_color':int(model.color[1:],16)}
        for line_index,label in enumerate(wrap(model_label(model),width=86)):
            y = top-row*.6
            extra = dict(role='annotation',origin='legend',model_number=model.number,model_name=model.name)
            if line_index == 0:
                _tag(layout.add_line(point(x,y),point(x+1.5,y),dxfattribs=attributes),meta,
                     **extra,entity_kind='legend_sample')
            if frame is None:
                entity = layout.add_text(label,dxfattribs={**attributes,'insert':point(x+2,y-.08),'height':.25})
            else:
                n = frame.normal_en
                # Surface names are literal text, never MTEXT formatting codes.
                literal = label.replace('\\','\\\\').replace('{','\\{').replace('}','\\}')
                entity = layout.add_mtext(literal,dxfattribs={**attributes,'insert':point(x+2,y+.12),
                    'char_height':.25,'width':45,'text_direction':(*n,0),'extrusion':(n[1],-n[0],0)})
            _tag(entity,meta,**extra,entity_kind='legend_label')
            row += 1


def optional_layers(doc,prefix,models):
    for model in models:
        if model.visible:
            doc.layers.new(f'{prefix}_dodatkowy_model_{model.number:02d}',
                dxfattribs={'color':7,'true_color':int(model.color[1:],16)})


def draw_optional(layout,geometry,prefix,meta,*,world):
    for model,line in geometry:
        index = meta['section_index']
        conflicts = conflict_gaps(model.profiles[index])
        attributes = {'layer':f'{prefix}_dodatkowy_model_{model.number:02d}'}
        if len(line.local) == 1:
            entity = layout.add_point(line.world[0] if world else line.local[0],dxfattribs=attributes)
        elif world:entity = layout.add_polyline3d(line.world,dxfattribs=attributes)
        else:entity = layout.add_lwpolyline(line.local,format='xy',dxfattribs=attributes)
        _tag(entity,meta,role=line.role,origin=line.origin,
             entity_kind='contact' if len(line.local)==1 else 'profile',model_name=model.name,
             **({'height_conflicts_m':[(g.t_start,g.t_end) for g in conflicts]} if conflicts else {}))


def build_profiles_documents(run,models,indices=None):
    """Geometry-only sheets with their own annotations; no fictitious areas."""
    chosen = _indices(run,indices)
    ids = _section_ids(run.sections)
    prepared = {i:optional_geometry(models,i) for i in chosen}
    points = [p for geometry in prepared.values() for _,line in geometry for p in line.local]
    if points:
        bounds = (min(0,min(p[0] for p in points))-1,min(p[1] for p in points)-1,
                  max(0,max(p[0] for p in points))+1,max(p[1] for p in points)+1)
    else:bounds = (-1,-1,1,1)  # view frame only, no invented profile geometry
    xmin,ymin,xmax,ymax = bounds
    d2,d3 = _new_document(),_new_document()
    _draw_plan(d3,run)
    cursor = 0.0
    for i in chosen:
        section,prefix = run.sections[i],ids[i]
        optional_layers(d2,prefix,models);optional_layers(d3,prefix,models)
        for doc in (d2,d3):
            for key in ('annotation','frame','plan'):
                suffix,aci,rgb,style = LAYERS[key]
                attrs = {'color':aci}
                if rgb is not None:attrs['true_color']=rgb
                doc.layers.new(prefix+suffix,dxfattribs=attrs)
        active = exported_models(prepared[i])
        top = ymax+3+optional_legend_height(active)
        dy = cursor-top
        frame = section.geometry_frame
        common = dict(schema=3,result_kind='profiles_only',section_index=i,section_id=prefix,units='m',
            nominal_station_m=section.station,sampling_station_m=frame.station,
            sampling_center_en=frame.center_en,normal_en=frame.normal_en,plot_bounds_dH=bounds)
        meta2 = dict(common,space='sheet_dH',sheet_translation_xy=(0,dy))
        meta3 = dict(common,space='world_ENH',sheet_translation_xy=(0,0))
        layout = d2.modelspace();first = len(layout)
        draw_optional(layout,prepared[i],prefix,meta2,world=False)
        draw_optional(d3.modelspace(),prepared[i],prefix,meta3,world=True)
        layer = prefix+LAYERS['frame'][0]
        rect = (xmin-4,ymin-2,max(xmax+1,xmin+50),top)
        for vertices in ([(xmin,ymin),(xmax,ymin),(xmax,ymax),(xmin,ymax)],
                         [(rect[0],rect[1]),(rect[2],rect[1]),(rect[2],rect[3]),(rect[0],rect[3])]):
            _tag(layout.add_lwpolyline(vertices,close=True,dxfattribs={'layer':layer}),meta2,role='annotation',origin='frame')
        _tag(layout.add_line((0,ymin),(0,ymax),dxfattribs={'layer':layer}),meta2,role='annotation',origin='axis')
        text = f'PRZEKRÓJ km {format_chainage(section.station)} / ID {prefix} — same profile'
        _tag(layout.add_text(text,dxfattribs={'layer':prefix+'_opis','height':.35,
             'insert':(xmin,top-.7)}),meta2,role='annotation',origin='description')
        draw_optional_legend(layout,active,prefix,meta2,xmin,top-1.5)
        draw_optional_legend(d3.modelspace(),active,prefix,meta3,xmin,
                             ymax+2+optional_legend_height(active),frame)
        _tag(d3.modelspace().add_mtext(text,dxfattribs={'layer':prefix+'_opis',
             'insert':(*frame.center_en,ymax+4+optional_legend_height(active)),
             'char_height':.35,'width':45}),meta3,role='annotation',origin='description')
        for value in _ticks(xmin,xmax):
            _tag(layout.add_text(f'{value:.2f}',dxfattribs={'layer':layer,'height':.22,
                'insert':(value,ymin-.5)}),meta2,role='annotation',origin='offset_label')
        for value in _ticks(ymin,ymax):
            _tag(layout.add_text(f'{value:.2f}',dxfattribs={'layer':layer,'height':.22,
                'insert':(xmin-3.5,value)}),meta2,role='annotation',origin='height_label')
        for entity in islice(layout,first,None):entity.translate(0,dy,0)
        cursor = rect[1]+dy-SHEET_GAP_M
        c,n = frame.center_en,frame.normal_en
        domain = run.settings.t_range or (xmin+1,xmax-1)
        _tag(d3.modelspace().add_lwpolyline([(c[0]+t*n[0],c[1]+t*n[1]) for t in domain],
            dxfattribs={'layer':prefix+'_linia_przekroju'}),meta3,role='section_plan',origin='frame')
    for doc in (d2,d3):
        audit = doc.audit()
        if audit.errors or audit.fixes:raise DXFExportError('Wewnętrzna kontrola struktury DXF wykryła problem.')
    return d2,d3,chosen,tuple(ids[i] for i in chosen)


def build_dxf_documents(run,*,indices=None,additional_models=None):
    """Build both complete documents before writing any file."""
    models = getattr(run,'additional_models',()) if additional_models is None else additional_models
    if isinstance(run,ProfilesSnapshot):return build_profiles_documents(run,models,indices)
    chosen=_indices(run,indices)
    ids=_section_ids(run.sections)
    d2,d3=_new_document(),_new_document()
    prepared=tuple((run.sections[i],section_lines(run.sections[i])) for i in chosen)
    optional = {i:optional_geometry(models,i) for i in chosen}
    bounds=_plot_bounds(tuple((section,(*lines,*(line for _,line in optional[i])))
                             for i,(section,lines) in zip(chosen,prepared,strict=True)))
    header_rows=max(len(_description(section,ids[i]).split('\\P'))
                    for i,(section,_) in zip(chosen,prepared,strict=True))
    _draw_plan(d3,run)
    cursor=0.0
    for index,(section,lines) in zip(chosen,prepared,strict=True):
        section=run.sections[index];section_id=ids[index]
        names2,names3=_layers(d2,section_id),_layers(d3,section_id)
        optional_layers(d2,section_id,models);optional_layers(d3,section_id,models)
        layout=d2.modelspace()
        first_entity=len(layout)
        active=exported_models(optional[index])
        top=bounds[3]+4+header_rows*.55+optional_legend_height(active)
        dy=cursor-top
        meta2=_metadata(section,index,section_id,'sheet_dH',dy)
        meta2.update(plot_bounds_dH=bounds,description_rows=header_rows)
        meta3=_metadata(section,index,section_id,'world_ENH',0)
        _draw_geometry(layout,section,lines,names2,meta2,world=False)
        draw_optional(layout,optional[index],section_id,meta2,world=False)
        draw_optional(d3.modelspace(),optional[index],section_id,meta3,world=True)
        rect=_annotations(layout,section,section_id,names2,meta2,bounds,header_rows,active)
        draw_optional_legend(d3.modelspace(),active,section_id,meta3,bounds[0],
                             bounds[3]+2+optional_legend_height(active),section.geometry_frame)
        # Bake placement into each entity. No INSERT, section block or GROUP:
        # outlines, hatches, profiles, texts and frame elements are independent.
        for entity in islice(layout,first_entity,None):
            entity.translate(0,dy,0)
        cursor=rect[1]+dy-SHEET_GAP_M
        _draw_geometry(d3.modelspace(),section,lines,names3,meta3,world=True)
        c=section.geometry_frame.center_en
        n=section.geometry_frame.normal_en
        domain=_domain(section)
        lo,hi=domain if domain else (bounds[0],bounds[2])
        _tag(d3.modelspace().add_lwpolyline(
            [(c[0]+t*n[0],c[1]+t*n[1]) for t in (lo,hi)],
            dxfattribs={'layer':names3['plan']}),meta3,role='section_plan',
            origin='sampling_frame',entity_kind='plan_section',axis_layer='OS_DROGI',
            extent_origin='measurement' if domain else 'shared_view_no_measurement')
        heights=[p[2] for line in lines for p in line.world]
        description_height = bounds[3]+4+optional_legend_height(active) if active else max(heights,default=0)
        _tag(d3.modelspace().add_mtext(_description(section,section_id),dxfattribs={
            'layer':names3['annotation'],'insert':(*c,description_height),
            'char_height':.25,'width':30}),meta3,role='annotation',origin='description')
    for doc in (d2,d3):
        auditor=doc.audit()
        if auditor.errors or auditor.fixes:raise DXFExportError('Wewnętrzna kontrola struktury DXF wykryła problem.')
    return d2,d3,chosen,tuple(ids[i] for i in chosen)


def export_sections_dxf(run,base_path,*,indices=None,overwrite=False,additional_models=None):
    """Save <base>_przekroje_2D.dxf and <base>_profile_3D.dxf.

    Stage both files before publishing. Each file replacement is atomic;
    the pair is not a filesystem transaction (e.g. a CAD lock can block one).
    """
    paths=export_paths(base_path)
    if not overwrite:
        for path in paths:
            if path.exists():raise FileExistsError(f'Plik już istnieje: {path}')
    d2,d3,chosen,ids=build_dxf_documents(run,indices=indices,additional_models=additional_models)
    staged=[]
    try:
        for doc,path in zip((d2,d3),paths,strict=True):
            path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(prefix='.obmiarownia-dxf-',suffix='.dxf',dir=path.parent,delete=False) as handle:
                temporary=Path(handle.name)
            staged.append(temporary)
            doc.saveas(temporary)
        for temporary,path in zip(staged,paths,strict=True):
            if not overwrite and path.exists():raise FileExistsError(f'Plik już istnieje: {path}')
            os.replace(temporary,path)
    finally:
        for path in staged:path.unlink(missing_ok=True)
    tags=next(iter(d2.modelspace())).get_xdata(APPID)
    meta=json.loads(''.join(tag.value for tag in tags))
    xmin,ymin,xmax,ymax=meta['plot_bounds_dH']
    warnings=()
    if max(xmax-xmin,ymax-ymin)>200:
        warnings=('Wspólna ramka przekracza 200 m przy skali 1:1; sprawdź czytelność i wydruk w CAD.',)
    return DXFExportResult(*paths,chosen,ids,warnings)
