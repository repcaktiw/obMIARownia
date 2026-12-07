"""Read the actual saved DXFs; hand-defined TINs and analytical expectations."""
import hashlib
import json
import os
from dataclasses import replace
from math import nextafter
from pathlib import Path

import ezdxf
from ezdxf.query import EntityQuery
import pytest
from shapely.geometry import Polygon,LineString,Point

from obmiarownia.alignment import load_alignment
from obmiarownia.earthworks_process import run_earthworks
from obmiarownia.model import Mesh
from obmiarownia.dxf_export import (
    APPID,DXFExportError,export_sections_dxf,station_layer_prefix,export_paths,
    AXIS_CHORD_ERROR_M,
)


DATA=Path(__file__).parent/'data/cross_sections'


def axis(tmp_path):
    p=tmp_path/'axis.xml'
    p.write_text('<LandXML><Units><Metric linearUnit="meter"/></Units><Alignments>'
        '<Alignment name="test" staStart="0" length="10"><CoordGeom>'
        '<Line length="10"><Start>0 0</Start><End>0 10</End></Line>'
        '</CoordGeom></Alignment></Alignments></LandXML>',encoding='utf-8')
    return load_alignment(p)


def boxes(items,height=lambda n:0):
    points,faces=[],[]
    for e0,e1,n0,n1 in items:
        i=len(points)
        points.extend((e,n,height(n)) for e,n in ((e0,n0),(e1,n0),(e1,n1),(e0,n1)))
        faces.extend(((i,i+1,i+2),(i,i+2,i+3)))
    return Mesh('analytic',points,faces,unit='meter')


def metadata(entity):
    return json.loads(''.join(tag.value for tag in entity.get_xdata(APPID)))


def saved(run,tmp_path,**options):
    result=export_sections_dxf(run,tmp_path/'sections.dxf',**options)
    docs=tuple(ezdxf.readfile(p) for p in (result.path_2d,result.path_3d))
    for doc in docs:
        assert doc.dxfversion=='AC1021' and doc.units==6
        auditor=doc.audit()
        assert not auditor.errors and not auditor.fixes
        assert not list(doc.modelspace().query('INSERT'))
        assert not len(doc.groups)
        assert not any(b.name.startswith('PRZEKROJ_') for b in doc.blocks)
    return result,*docs


def entities(doc,section_id,*,local=True):
    """Select saved modelspace objects; optionally undo sheet placement on copies."""
    result=[]
    for entity in doc.modelspace():
        if not entity.has_xdata(APPID) or metadata(entity).get('section_id')!=section_id:continue
        if local:
            dx,dy=metadata(entity)['sheet_translation_xy']
            entity=entity.copy()
            entity.translate(-dx,-dy,0)
        result.append(entity)
    return EntityQuery(result)


def section_frames(doc):
    return [e for e in doc.modelspace().query('LWPOLYLINE')
            if e.has_xdata(APPID) and metadata(e).get('origin')=='section_frame']


def tagged(layout,kind,role=None,origin=None):
    return [e for e in layout if e.has_xdata(APPID)
            and metadata(e).get('entity_kind')==kind
            and (role is None or metadata(e)['role']==role)
            and (origin is None or metadata(e)['origin']==origin)]


@pytest.mark.parametrize('value,name',[(0,'0000'),(25,'0025'),(112.0830532,'0112.0830532'),
    (1025,'1025'),(-25,'-0025'),(-.01,'-0000.01'),(1000,'1000'),
    (100.319,'0100.319'),(10101.200099,'10101.200099'),(-.001,'-0000.001'),
    (-0.0,'0000'),(1e-8,'0000.00000001'),(1e8,'100000000')])
def test_approved_prefix(value,name):
    assert station_layer_prefix(value)==name


def test_asymmetric_geometry_closed_polygons_units_and_vertical_layout(tmp_path):
    a=axis(tmp_path)
    m=boxes([(-1,11,-3,5)],lambda n:4+n)
    r=boxes([(-1,11,-10,10)])
    before=m.points.copy()
    run=run_earthworks(a,m,r,0,10,5,sampling_policy=None)
    _,d2,d3=saved(run,tmp_path)
    assert (m.points==before).all()
    placements=section_frames(d2)
    assert [metadata(e)['nominal_station_m'] for e in placements]==[0,5,10]
    frames=[]
    for frame in placements:
        ys=[p[1] for p in frame.get_points('xy')]
        frames.append((min(ys),max(ys)))
    assert all(frames[i][0]-frames[i+1][1]==pytest.approx(10) for i in range(2))
    block=entities(d2,'0005')
    profile,=tagged(block,'profile','measurement')
    xy=list(profile.get_points('xy'))
    assert xy[0]==(-5,9) and xy[-1]==(3,1)  # left N=5, right N=-3
    assert all(xy[i][0]<xy[i+1][0] for i in range(len(xy)-1))
    raw_profile,=tagged(entities(d2,'0005',local=False),'profile','measurement')
    dy=metadata(raw_profile)['sheet_translation_xy'][1]
    assert metadata(raw_profile)['space']=='sheet_dH'
    assert all(tuple(p)==pytest.approx((t,h+dy))
               for p,(t,h) in zip(raw_profile.get_points('xy'),xy,strict=True))
    reference=tagged(block,'profile','reference')
    assert min(p[0] for e in reference for p in e.get_points('xy'))==-5
    assert max(p[0] for e in reference for p in e.get_points('xy'))==3
    area,=tagged(block,'area','fill')
    assert area.closed and Polygon(area.get_points('xy')).area==40
    assert run.table.total_fill_volume==400
    h,=tagged(block,'hatch','fill')
    assert h.paths.paths[0].is_closed and h.pattern.lines[0].angle==135
    assert d2.layers.get('0005_NASYP').dxf.true_color==0x0000FF
    assert d2.layers.get('0005_WYKOP').dxf.true_color==0xFF0000
    assert {'Domiar [m]','Rzędna [m]'} <= {e.dxf.text for e in block.query('TEXT')}
    world=[e for e in tagged(d3.modelspace(),'profile','measurement')
           if metadata(e)['nominal_station_m']==5]
    assert all(e.dxftype()=='POLYLINE' and e.is_3d_polyline for e in world)
    points=[tuple(p) for e in world for p in e.points()]
    assert points[0]==(5,5,9) and points[-1]==(5,-3,1)
    polygons=tagged(d3.modelspace(),'area')
    assert all(e.is_closed and e.is_3d_polyline for e in polygons)
    polygon3,=[e for e in polygons if metadata(e)['nominal_station_m']==5]
    assert [tuple(p) for p in polygon3.points()]==[(5,-d,h) for d,h in area.get_points('xy')]


def test_both_classes_and_opposite_diagonal_hatching(tmp_path):
    run=run_earthworks(axis(tmp_path),boxes([(-1,11,-3,2)],lambda n:-n),
        boxes([(-1,11,-3,2)]),5,6,1,sampling_policy=None)
    _,d2,_=saved(run,tmp_path)
    block=entities(d2,'0005')
    for role,area,angle in [('cut',2,45),('fill',4.5,135)]:
        polygon,=tagged(block,'area',role)
        hatch,=tagged(block,'hatch',role)
        assert Polygon(polygon.get_points('xy')).area==area
        assert hatch.pattern.lines[0].angle==angle


def test_extrapolation_is_separate_and_reference_is_clipped(tmp_path):
    run=run_earthworks(axis(tmp_path),boxes([(-1,11,0,10)],lambda n:10),
        boxes([(-1,11,2,8)],lambda n:3+n),5,6,1,sampling_policy=None)
    _,d2,d3=saved(run,tmp_path)
    block=entities(d2,'0005')
    extensions=tagged(block,'profile','reference','reference_extrapolation')
    assert len(extensions)==2
    assert {e.dxf.layer for e in extensions}=={'0005_odniesienie_ekstrapolacja'}
    assert [tuple(p) for e in extensions for p in e.get_points('xy')]==[(-10,13),(-8,11),(-2,5),(0,3)]
    assert Polygon(tagged(block,'area','cut')[0].get_points('xy')).area==4.5
    assert Polygon(tagged(block,'area','fill')[0].get_points('xy')).area==24.5
    assert len(tagged(d3.modelspace(),'profile','reference','reference_extrapolation'))==4


def test_disjoint_measurement_has_no_bridge_or_area_over_gap(tmp_path):
    run=run_earthworks(axis(tmp_path),boxes([(-1,11,0,2),(-1,11,10,13)],lambda n:2),
        boxes([(-1,11,-20,20)]),5,6,1,sampling_policy=None)
    _,d2,_=saved(run,tmp_path)
    block=entities(d2,'0005')
    assert len(tagged(block,'profile','measurement'))==2
    assert not tagged(block,'profile','measurement','gap_bridge')
    polygons=[Polygon(e.get_points('xy')) for e in tagged(block,'area')]
    assert sum(p.area for p in polygons)==10
    assert all(not p.intersects(Polygon([(-9,0),(-3,0),(-3,2),(-9,2)])) for p in polygons)


@pytest.mark.parametrize('role',['measurement','reference'])
def test_internal_hole_keeps_bridge_layer_and_source_fragments(tmp_path,role):
    golden=json.loads((DATA/'reference-values.json').read_bytes())
    case=golden['proposed_small_fixtures']['internal_hole']
    ring=Mesh('ring',case['measurement_outer_E_N_H']+case['measurement_inner_E_N_H'],
              case['faces_0based'],unit='meter')
    flat=boxes([(-1,11,0,10)])
    m,r=(ring,flat) if role=='measurement' else (flat,ring)
    run=run_earthworks(axis(tmp_path),m,r,5,6,1,sampling_policy=None)
    _,d2,_=saved(run,tmp_path)
    block=entities(d2,'0005')
    bridge,=tagged(block,'profile',role,'gap_bridge')
    assert bridge.dxf.layer=='0005_'+('pomiar' if role=='measurement' else 'odniesienie')+'_luki'
    assert list(bridge.get_points('xy'))==[(-6,8),(-4,4)]
    assert len(tagged(block,'profile',role,'tin'))>=2
    assert sum(Polygon(e.get_points('xy')).area for e in tagged(block,'area'))==60


def test_shifted_plane_exact_metadata_and_collision_names(tmp_path):
    # Width at E=5 is 2, at E=4.99 is 2.06, forcing boundary replacement.
    m=Mesh('wedge',[(e,n,2) for e,w in [(4.98,2.12),(5.02,1.88)] for n in (0,w)],
           [(0,2,3),(0,3,1)],unit='meter')
    run=run_earthworks(axis(tmp_path),m,boxes([(-1,11,-10,10)]),5,5.002,1)
    result,d2,d3=saved(run,tmp_path)
    assert result.section_ids==('0005','0005.002')
    for e in tagged(d3.modelspace(),'profile')+tagged(d3.modelspace(),'area'):
        meta=metadata(e)
        assert meta['shifted']
        actual=meta['sampling_station_m']
        assert actual==pytest.approx(meta['nominal_station_m']-.01)
        assert all(p.x==pytest.approx(actual) for p in e.points())
        assert meta['width_gain_m']==pytest.approx(.06)
    assert [metadata(e)['nominal_station_m'] for e in section_frames(d2)]==[5,5.002]
    subset=export_sections_dxf(run,tmp_path/'subset',indices=[1])
    assert subset.section_ids==('0005.002',)


def test_missing_measurement_annotations_only_and_incomplete_rejected(tmp_path):
    a=axis(tmp_path)
    missing=run_earthworks(a,boxes([(20,21,0,1)]),boxes([(-1,11,-10,10)]),5,6,1)
    _,d2,d3=saved(missing,tmp_path)
    assert not tagged(entities(d2,'0005'),'profile')
    assert not tagged(d3.modelspace(),'area')
    meta=metadata(section_frames(d2)[0])
    assert meta['measurement_missing'] and meta['cut_area_m2']==meta['fill_area_m2']==0
    incomplete=run_earthworks(a,boxes([(-1,11,0,1)],lambda n:1),boxes([(20,21,0,1)]),5,6,1)
    with pytest.raises(DXFExportError,match='kompletnego'):
        export_sections_dxf(incomplete,tmp_path/'bad')
    assert not (tmp_path/'bad_przekroje_2D.dxf').exists()


def test_no_overwrite_and_invalid_selection(tmp_path):
    run=run_earthworks(axis(tmp_path),boxes([(-1,11,0,1)],lambda n:1),
                      boxes([(-1,11,0,1)]),5,6,1)
    result,_,_=saved(run,tmp_path)
    before=result.path_2d.read_bytes()
    with pytest.raises(FileExistsError):export_sections_dxf(run,tmp_path/'sections')
    assert result.path_2d.read_bytes()==before
    for indices in ([],[0,0],[-1],[True],[2]):
        with pytest.raises(DXFExportError):export_sections_dxf(run,tmp_path/'bad',indices=indices)
    assert not list(tmp_path.glob('.obmiarownia-dxf-*'))


def test_isolated_contact_is_a_point_not_a_fake_profile(tmp_path):
    # Contact at the axis end: no useful replacement within the axis.
    contact=Mesh('contact',[(10,0,3),(11,-1,3),(11,1,3)],[(0,1,2)],unit='meter')
    run=run_earthworks(axis(tmp_path),contact,boxes([(-1,11,-10,10)]),9,10,1)
    _,d2,d3=saved(run,tmp_path)
    block=entities(d2,'0010')
    assert not tagged(block,'profile') and not tagged(block,'area')
    point,=tagged(block,'contact','measurement')
    assert tuple(point.dxf.location)==(0,3,0)
    point3,=tagged(d3.modelspace(),'contact','measurement')
    assert tuple(point3.dxf.location)==(10,0,3)


def test_staging_failure_leaves_existing_pair_untouched(tmp_path,monkeypatch):
    run=run_earthworks(axis(tmp_path),boxes([(-1,11,0,1)],lambda n:1),
                      boxes([(-1,11,0,1)]),5,6,1)
    result,_,_=saved(run,tmp_path)
    before=[p.read_bytes() for p in (result.path_2d,result.path_3d)]
    original=ezdxf.document.Drawing.saveas
    count=0
    def failing_save(doc,*args,**kwargs):
        nonlocal count
        count+=1
        if count==2:raise OSError('simulated disk failure')
        return original(doc,*args,**kwargs)
    monkeypatch.setattr(ezdxf.document.Drawing,'saveas',failing_save)
    with pytest.raises(OSError,match='simulated'):
        export_sections_dxf(run,tmp_path/'sections',overwrite=True)
    assert [p.read_bytes() for p in (result.path_2d,result.path_3d)]==before
    assert not list(tmp_path.glob('.obmiarownia-dxf-*'))


def test_local_jd3a_endpoint(tmp_path):
    from obmiarownia.landxml import load
    folder=Path(os.environ.get('OBMIAROWNIA_PROFILE_DATA_DIR',DATA.parents[2]/'_DATA'))
    manifest=json.loads((DATA/'tin_profiles/sources.json').read_bytes())
    ah=json.loads((DATA/'arcs/reference-values.json').read_bytes())['sources_sha256']['_DATA/real2/JD3a.xml']
    paths=[folder/'real2/JD3a.xml']+[folder/Path(manifest['local_cases'][i]['path']).relative_to('_DATA') for i in (1,2)]
    for p in paths:
        if not p.is_file():pytest.skip(f'Brak lokalnego źródła {p}')
    for p,digest in zip(paths,[ah]+[manifest['local_cases'][i]['sha256'] for i in (1,2)],strict=True):
        assert hashlib.sha256(p.read_bytes()).hexdigest()==digest,f'Niezgodny hash {p}'
    a=load_alignment(paths[0]);m,r=map(load,paths[1:])
    run=run_earthworks(a,m,r,0,a.station_end,20)
    result,d2,d3=saved(run,tmp_path,indices=[len(run.sections)-1])
    for entity in tagged(d3.modelspace(),'profile'):
        meta=metadata(entity)
        assert meta['nominal_station_m']==112.0830532
        assert meta['sampling_station_m']==112.0730532 and meta['shifted']
    s=run.sections[-1]
    exported=[tuple(p) for e in tagged(d3.modelspace(),'profile','measurement') for p in e.points()]
    assert exported[0]==pytest.approx(s.profile_spans_3d('measurement')[0][1])
    assert exported[-1]==pytest.approx(s.profile_spans_3d('measurement')[-1][2])


def test_filenames_and_full_precision_collisions(tmp_path):
    expected=(tmp_path/'pomiar_przekroje_2D.dxf',tmp_path/'pomiar_profile_3D.dxf')
    for base in ('pomiar','pomiar.dxf','pomiar_przekroje_2D.dxf','pomiar_profile_3D.dxf'):
        assert export_paths(tmp_path/base)==expected
    assert station_layer_prefix(5)!=station_layer_prefix(nextafter(5,6))
    run=run_earthworks(axis(tmp_path),boxes([(-1,11,0,1)],lambda n:1),
                      boxes([(-1,11,0,1)]),5,6,1)
    duplicate=replace(run,sections=(run.sections[0],run.sections[0]))
    with pytest.raises(DXFExportError,match='Kolizja identyfikatora'):
        export_sections_dxf(duplicate,tmp_path/'collision')
    assert not list(tmp_path.glob('collision*.dxf'))
    for station in (float('nan'),float('inf'),float('-inf'),1e250):
        with pytest.raises(DXFExportError):station_layer_prefix(station)


def test_shared_bounds_missing_measurement_and_long_descriptions(tmp_path):
    from obmiarownia.earthworks_table import SectionDiagnostic
    from ezdxf import bbox
    a=axis(tmp_path)
    low=boxes([(4,6,0,2)],lambda n:-30+n)
    high=boxes([(9,11,0,10)],lambda n:100+n)
    m=Mesh('varied',list(low.points)+list(high.points),
           list(low.faces)+[tuple(int(v)+len(low.points) for v in f) for f in high.faces],unit='meter')
    run=run_earthworks(a,m,boxes([(-1,11,-1000,1000)]),0,10,5,sampling_policy=None)
    sections=list(run.sections)
    sections[1]=replace(sections[1],diagnostics=(*sections[1].diagnostics,
        SectionDiagnostic('manual_alert','Długi komunikat '+('ostrzeżenie '*100))))
    run=replace(run,sections=tuple(sections))
    _,d2,d3=saved(run,tmp_path)
    placements=section_frames(d2)
    frames=[];plots=[]
    for placement in placements:
        meta=metadata(placement)
        assert meta['plot_bounds_dH']==[-11,-31,1,111]
        assert meta['view_scale_xy']==[1,1] and meta['units']=='m'
        assert meta['space']=='sheet_dH'
        block=entities(d2,meta['section_id'])
        frame=next(e for e in block if metadata(e).get('origin')=='section_frame')
        plot=next(e for e in block if metadata(e).get('origin')=='plot_frame')
        frames.append(list(frame.get_points('xy')));plots.append(list(plot.get_points('xy')))
        xs,ys=zip(*frame.get_points('xy'))
        # Actual ezdxf font metrics, not just insertion points: no text escapes its frame.
        for e in block.query('TEXT MTEXT'):
            ext=bbox.extents([e])
            assert min(xs)<=ext.extmin.x<=ext.extmax.x<=max(xs)
            assert min(ys)<=ext.extmin.y<=ext.extmax.y<=max(ys)
        for key in ('NASYP','WYKOP'):
            assert meta['section_id']+'_'+key in d2.layers
        # Reference outside the measurement bounds never reappears in the export.
        if not meta['measurement_missing']:
            lo,hi=meta['measurement_range_m']
            for e in tagged(block,'profile','reference'):
                assert all(lo<=p[0]<=hi for p in e.get_points('xy'))
    assert all(tuple(a)==pytest.approx(tuple(b),abs=1e-10) for f in frames
               for a,b in zip(f,frames[0],strict=True))
    assert all(tuple(a)==pytest.approx(tuple(b),abs=1e-10) for p in plots
               for a,b in zip(p,plots[0],strict=True))
    assert not tagged(entities(d2,'0000'),'area')
    assert not tagged(entities(d2,'0000'),'profile')
    plan=tagged(d3.modelspace(),'plan_section')
    assert len(plan)==3 and metadata(plan[0])['extent_origin']=='shared_view_no_measurement'


def test_layers_styles_plan_and_zero_area(tmp_path):
    run=run_earthworks(axis(tmp_path),boxes([(-1,11,-2,2)]),
                      boxes([(-1,11,-3,3)]),5,6,1)
    result,d2,d3=saved(run,tmp_path)
    assert result.path_2d.name=='sections_przekroje_2D.dxf'
    assert result.path_3d.name=='sections_profile_3D.dxf'
    required={'NASYP','WYKOP','pomiar','odniesienie','pomiar_luki','odniesienie_luki',
              'odniesienie_ekstrapolacja','opis','ramka','linia_przekroju'}
    for doc in (d2,d3):
        assert required<={layer.dxf.name.removeprefix('0005_') for layer in doc.layers}
        assert doc.layers.get('0005_pomiar').dxf.true_color==0xED9853
        assert doc.layers.get('0005_odniesienie').dxf.true_color==0x75C9FF
        for layer in ('pomiar_luki','odniesienie_luki','odniesienie_ekstrapolacja'):
            style=doc.linetypes.get(doc.layers.get('0005_'+layer).dxf.linetype)
            assert all(t.value!=0 for t in style.pattern_tags.tags if t.code==49)
    block=entities(d2,'0005')
    assert not tagged(block,'area') and not list(block.query('HATCH'))
    assert all(e.dxf.layer=='0005_ramka' for e in block
               if metadata(e).get('origin') in ('section_frame','plot_frame','axis','height_label','offset_label'))
    assert all(e.dxf.layer=='0005_opis' for e in block
               if metadata(e).get('origin') in ('description','legend'))
    assert not list(d3.modelspace().query('HATCH'))
    road,=d3.modelspace().query('LWPOLYLINE[layer=="OS_DROGI"]')
    assert list(road.get_points('xy'))==[(0,0),(10,0)]
    for e in tagged(d3.modelspace(),'plan_section'):
        assert e.dxf.layer==metadata(e)['section_id']+'_linia_przekroju'
        assert all(p[0]==metadata(e)['sampling_station_m'] for p in e.get_points('xy'))


@pytest.mark.parametrize('fixture',[
    'arcs/real1-first-arc.xml','clothoids/enter-ccw.xml','clothoids/exit-cw.xml'])
def test_plan_axis_curve_approximation_saved_and_bounded(tmp_path,fixture):
    a=load_alignment(DATA/fixture)
    # Missing measurement is a valid export with no invented profile geometry.
    run=run_earthworks(a,boxes([(-100,-99,-100,-99)]),boxes([(-100,-99,-100,-99)]),
                      a.info.station_start,a.station_end,a.length,sampling_policy=None)
    _,_,d3=saved(run,tmp_path)
    axis_lines=list(d3.modelspace().query('LWPOLYLINE[layer=="OS_DROGI"]'))
    assert len(axis_lines)==len(a.segments)
    for entity,segment in zip(axis_lines,a.segments,strict=True):
        meta=metadata(entity)
        assert meta['chord_error_bound_m']<=AXIS_CHORD_ERROR_M*(1+1e-12)
        line=LineString(entity.get_points('xy'))
        assert tuple(line.coords[0])==(segment.start.e,segment.start.n)
        assert tuple(line.coords[-1])==(segment.end.e,segment.end.n)
        for i in range(501):
            distance=segment.length*(i/500)
            assert line.distance(Point(segment.position_en_at(distance)))<=meta['approximation_bound_m']+1e-8


def test_negative_chainage_saved_without_collision_suffixes(tmp_path):
    a=axis(tmp_path)
    a=replace(a,info=replace(a.info,station_start=-25),
              segments=(replace(a.segments[0],station_start=-25),))
    run=run_earthworks(a,boxes([(-1,11,0,2)],lambda n:2),
                      boxes([(-1,11,0,2)]),-25,-15,5,sampling_policy=None)
    result,d2,d3=saved(run,tmp_path)
    assert result.section_ids==('-0025','-0020','-0015')
    assert '-0025_NASYP' in d2.layers and '-0025_NASYP' in d3.layers


def test_independent_modelspace_entities_preserve_area_after_move(tmp_path):
    run=run_earthworks(axis(tmp_path),boxes([(-1,11,0,2)],lambda n:2),
                      boxes([(-1,11,0,2)]),5,6,1)
    _,doc,_=saved(run,tmp_path)
    section=entities(doc,'0005',local=False)
    assert section and all(e.get_layout() is doc.modelspace() for e in section)
    assert {'LWPOLYLINE','HATCH','TEXT','LINE'}<={e.dxftype() for e in section}
    def area():
        return sum(Polygon(e.get_points('xy')).area for e in section
                   if e.dxftype()=='LWPOLYLINE' and e.dxf.layer.endswith('_NASYP'))
    before=area()
    assert before==pytest.approx(4)
    for entity in section:entity.translate(10000,-2000,0)
    assert area()==pytest.approx(before)
    # Moving one outline does not move its hatch, profile, text or frame.
    outline,=tagged(section,'area','fill')
    hatch,=tagged(section,'hatch','fill')
    path_before=list(hatch.paths.paths[0].vertices)
    outline.translate(1,2,0)
    assert list(hatch.paths.paths[0].vertices)==path_before
