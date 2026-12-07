"""Hand-defined source TINs; no production-generated numeric expectations."""
from pathlib import Path
import json
import hashlib
import os

import numpy as np
import pytest
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg

from obmiarownia.alignment import load_alignment
from obmiarownia.stationing import locate_section
from obmiarownia.model import Mesh
from obmiarownia.earthworks_process import run_earthworks
from obmiarownia.profile_sampling import (
    DEFAULT_SAMPLING_POLICY as POLICY,sample_measurement,exceeds_width_gain,
)
from obmiarownia.terrain_profile import intersect_tin,DegenerateProfileError
from obmiarownia.cross_section_ui import table_values
from obmiarownia.cross_section_view import draw_section


def axis(tmp_path,end=10):
    path=tmp_path/'axis.xml'
    path.write_text('<LandXML><Units><Metric linearUnit="meter"/></Units><Alignments>'
        f'<Alignment name="analytic" staStart="0" length="{end}"><CoordGeom>'
        f'<Line length="{end}"><Start>0 0</Start><End>0 {end}</End></Line>'
        '</CoordGeom></Alignment></Alignments></LandXML>',encoding='utf-8')
    return load_alignment(path)


def strip(es,widths,height=2):
    points=[(e,n,height) for e,w in zip(es,widths,strict=True) for n in (0,w)]
    faces=[face for i in range(len(es)-1) for face in [(2*i,2*i+2,2*i+3),(2*i,2*i+3,2*i+1)]]
    return Mesh('analytic strip',points,faces,unit='meter')


def combine(*meshes):
    points,faces=[],[]
    for m in meshes:
        faces.extend(m.faces+len(points));points.extend(m.points)
    return Mesh('combined',points,faces,unit='meter')


def reference(height=lambda e:0):
    return Mesh('reference',[(-1,-10,height(-1)),(11,-10,height(11)),
        (11,210,height(11)),(-1,210,height(-1))],[(0,1,2),(0,2,3)],unit='meter')


@pytest.mark.parametrize('gain',[.049,.05,.051])
@pytest.mark.parametrize('direction',[-1,1])
def test_boundary_threshold_and_widest_before_or_after(tmp_path,gain,direction):
    a=axis(tmp_path);slope=direction*gain/.01
    m=strip([4.98,5.02],[2-.02*slope,2+.02*slope])
    before=m.points.copy();sample=sample_measurement(a,locate_section(a,5),m,None,boundary=True,policy=POLICY)
    expected=5+direction*.01 if gain>.05 else 5
    assert sample.selected.frame.station==expected
    assert sample.original.width==pytest.approx(2,abs=1e-14)
    assert sample.shifted==(gain>.05)
    assert len(sample.candidates)==3 and np.array_equal(before,m.points)


def test_width_gain_decimal_comparison_preserves_inclusive_threshold():
    assert not exceeds_width_gain(2,2.049)
    assert not exceeds_width_gain(2,2.05)
    assert exceeds_width_gain(2,2.051)


def test_equal_widest_boundary_variants_choose_earlier(tmp_path):
    a=axis(tmp_path);m=strip([4.98,5,5.02],[4,2,4])
    sample=sample_measurement(a,locate_section(a,5),m,None,boundary=True,policy=POLICY)
    assert sample.selected.frame.station==4.99
    assert sample.selected.width==3 and sample.reason=='boundary_width'


def test_first_last_internal_range_keep_nominal_volume_distances_and_real_3d(tmp_path):
    a=axis(tmp_path)
    m=combine(*(strip([s-.02,s+.02],[2.12,1.88]) for s in (5,6)))
    run=run_earthworks(a,m,reference(),5,6,1)
    assert run.complete and [s.station for s in run.sections]==[5,6]
    assert [s.geometry_frame.station for s in run.sections]==[4.99,5.99]
    assert run.table.rows[1].interval.distance==1
    assert run.table.total_fill_volume==pytest.approx(4.12,abs=1e-12)
    for s in run.sections:
        assert s.areas.station==s.station
        assert s.measurement_profile.frame is s.reference_profile.frame is s.geometry_frame
        assert s.comparison.measurement.line==s.comparison.reference.line
        assert s.frame.center_en==(s.station,0)
        lines=s.profile_spans_3d('measurement')
        assert all(start[0]==end[0]==s.geometry_frame.station for _,start,end,_ in lines)
        assert all(origin=='tin' for origin,*_ in lines)
        assert any(d.code=='profile_replaced' for d in s.diagnostics)
    assert {r.section_index for r in run.table.rows[1].interval.diagnostics if r.diagnostic.code=='profile_replaced'}=={0,1}
    # Comparison itself still correctly refers to the actual sampling mark.
    assert run.sections[0].comparison.to_section_areas().station==4.99


def test_axis_ends_skip_out_of_axis_but_allow_out_of_calculation_range(tmp_path):
    a=axis(tmp_path)
    m=combine(strip([-.02,.02],[1.8,2.2]),strip([9.98,10.02],[2.2,1.8]))
    run=run_earthworks(a,m,reference(),0,10,10)
    assert run.complete
    assert [s.geometry_frame.station for s in run.sections]==[.01,9.99]
    assert run.sections[0].sampling.skipped_offsets==(-.01,)
    assert run.sections[-1].sampling.skipped_offsets==(.01,)
    assert run.table.rows[1].interval.distance==10


def test_internal_empty_recovers_nearest_grid_sample_and_both_models_same_plane(tmp_path):
    a=axis(tmp_path)
    m=combine(strip([0,4.997],[2,2],10),strip([5.002,10],[2,2],10))
    run=run_earthworks(a,m,reference(lambda e:e),4.99,5.01,.01,mode='from_start')
    assert run.complete
    s=run.sections[1]
    assert s.station==5 and s.geometry_frame.station==5.002
    assert s.sampling.reason=='empty_recovery' and s.sampling.original.profile.status=='no_intersection'
    assert s.areas.fill_area==pytest.approx(9.996,abs=1e-12)
    assert run.table.total_fill_volume==pytest.approx(.19996,abs=1e-12)
    assert [r.interval.distance for r in run.table.rows[1:]]==pytest.approx([.01,.01],abs=1e-15)
    for _,start,end,_ in s.profile_spans_3d('reference'):
        assert start[0]==end[0]==5.002 and start[2]==pytest.approx(5.002,abs=1e-12)
    for row in run.table.rows[1:]:
        assert any(r.section_index==1 and r.station==5 and r.diagnostic.code=='profile_replaced' for r in row.interval.diagnostics)


@pytest.mark.parametrize('widths,chosen',[((2,3),5.001),((3,2),4.999),((2,2),4.999)])
def test_two_correct_replacements_choose_wider_then_earlier(tmp_path,widths,chosen):
    a=axis(tmp_path)
    m=combine(strip([4.98,4.9995],[widths[0]]*2),strip([5.0005,5.02],[widths[1]]*2))
    sample=sample_measurement(a,locate_section(a,5),m,None,boundary=False,policy=POLICY)
    assert sample.selected.frame.station==chosen and sample.reason=='empty_recovery'


def test_point_contact_is_degenerate_for_search_and_preserves_original_contact(tmp_path):
    a=axis(tmp_path)
    m=Mesh('triangle',[(5,0,2),(5.01,-1,2),(5.01,1,2)],[(0,1,2)],unit='meter')
    run=run_earthworks(a,m,reference(),4.99,5.01,.01,mode='from_start')
    assert run.complete
    s=run.sections[1]
    assert s.geometry_frame.station==5.001
    assert s.sampling.original.profile.status=='point_contact'
    assert len(s.sampling.original.profile.isolated_points)==1
    assert s.areas.fill_area==pytest.approx(.4,abs=1e-11)


def test_valid_equal_profiles_are_never_recovered_because_of_zero_area(tmp_path):
    a=axis(tmp_path);m=strip([0,10],[2,2],0)
    run=run_earthworks(a,m,reference(),2,8,3)
    assert run.complete and run.table.balance==0
    assert all(not s.sampling.shifted and s.status=='valid' for s in run.sections)
    assert len(run.sections[1].sampling.candidates)==1


def test_boundary_empty_recovery_is_not_blocked_by_a_small_usable_width(tmp_path):
    a=axis(tmp_path)
    m=Mesh('narrow wedge',[(5,0,2),(5.01,-.02,2),(5.01,.02,2)],[(0,1,2)],unit='meter')
    run=run_earthworks(a,m,reference(),5,5.01,.01)
    s=run.sections[0]
    assert run.complete and s.sampling.reason=='empty_recovery'
    assert s.geometry_frame.station==5.001 and 0<s.sampling.selected.width<.05
    assert s.areas.fill_area==pytest.approx(.008,abs=1e-12)


def test_no_usable_profile_keeps_missing_zero_and_alert(tmp_path):
    a=axis(tmp_path);m=strip([0,1],[2,2])
    run=run_earthworks(a,m,reference(),4,6,1)
    assert run.complete and run.table.balance==0
    assert all(s.status=='measurement_missing' and s.areas.measurement_missing for s in run.sections)
    assert all(s.sampling.reason=='not_found' for s in run.sections)
    assert len(run.sections[1].sampling.candidates)==21
    assert any(r.diagnostic.code=='measurement:replacement_not_found' for r in run.table.rows[1].interval.diagnostics)


def test_finite_grid_can_miss_submillimetre_coverage_without_inventing_a_profile(tmp_path):
    a=axis(tmp_path)
    m=Mesh('sub-mm wedge',[(5,0,2),(5.0004,-1,2),(5.0004,1,2)],[(0,1,2)],unit='meter')
    assert intersect_tin(m,locate_section(a,5.0002)).status=='profile'
    run=run_earthworks(a,m,reference(),4.99,5.01,.01)
    s=run.sections[1]
    assert run.complete and s.status=='measurement_missing' and s.areas.measurement_missing
    assert s.sampling.original.profile.status=='point_contact'
    assert s.comparison.measurement.isolated_points  # preserved, not silently deleted
    assert s.areas.cut_area==s.areas.fill_area==0


def test_recovered_plane_preserves_reference_extrapolation_and_its_3d_location(tmp_path):
    a=axis(tmp_path)
    m=combine(strip([0,4.997],[2,2],10),strip([5.002,10],[2,2],10))
    r=Mesh('R=E+N',[(-1,0,-1),(11,0,11),(11,.5,11.5),(-1,.5,-.5)],[(0,1,2),(0,2,3)],unit='meter')
    run=run_earthworks(a,m,r,4.99,5.01,.01)
    s=run.sections[1]
    assert run.complete and s.geometry_frame.station==5.002
    assert s.areas.fill_area==pytest.approx(7.996,abs=1e-12)
    assert [e.side for e in s.comparison.reference_extensions]==['left']
    lines=s.profile_spans_3d('reference')
    assert any(origin=='reference_extrapolation' for origin,*_ in lines)
    assert all(start[0]==end[0]==5.002 for _,start,end,_ in lines)


def test_unresolved_thin_plane_is_distinct_from_invalid_tin_and_can_recover(tmp_path):
    a=axis(tmp_path)
    thin=Mesh('thin',[(5-1e-10,0,2),(5+1e-10,100,2),(5,200,2)],[(0,1,2)],unit='meter')
    with pytest.raises(DegenerateProfileError):intersect_tin(thin,locate_section(a,5))
    m=combine(thin,strip([5.001,5.002],[2,2]))
    run=run_earthworks(a,m,reference(),4.99,5.01,.01)
    s=run.sections[1]
    assert run.complete and s.geometry_frame.station==5.001
    assert s.sampling.original.failure and s.sampling.original.profile is None
    assert s.areas.fill_area==4
    failed=run_earthworks(a,thin,reference(),4.99,5.01,.01)
    s=failed.sections[1]
    assert failed.complete and s.status=='measurement_missing' and s.comparison is None
    assert table_values(failed,1)[1:3]==('0.000','0.000')
    fig=Figure();FigureCanvasAgg(fig);ax=fig.add_subplot();draw_section(ax,s);fig.canvas.draw()
    assert 'Brak pomiaru' in ax.get_title()


def test_invalid_overlapping_tin_is_not_hidden_by_recovery(tmp_path):
    a=axis(tmp_path);m=strip([0,10],[2,2]);invalid=combine(m,m)
    run=run_earthworks(a,invalid,reference(),4,6,1)
    assert run.table is None and all(s.status=='error' for s in run.sections)
    assert all('Nakładające' in s.issues[0].message for s in run.sections)


def test_disconnected_width_excludes_gap_and_does_not_create_bridge(tmp_path):
    a=axis(tmp_path);m=combine(strip([0,10],[2,2]),
        Mesh('other',[ (0,10,2),(10,10,2),(10,13,2),(0,13,2)],[(0,1,2),(0,2,3)],unit='meter'))
    run=run_earthworks(a,m,reference(),4,6,1)
    s=run.sections[1]
    assert s.sampling.original.width==5
    assert s.status=='measurement_disconnected' and s.areas.fill_area==10
    assert all(origin=='tin' for origin,*_ in s.profile_spans_3d('measurement'))
    assert any(g.action=='excluded' for g in s.comparison.gap_treatments)


def test_growing_disconnected_gap_does_not_make_measurement_wider(tmp_path):
    a=axis(tmp_path)
    shifted=Mesh('sheared component',[(4.98,10,2),(5.02,30,2),(5.02,33,2),(4.98,13,2)],
                 [(0,1,2),(0,2,3)],unit='meter')
    m=combine(strip([4.98,5.02],[2,2]),shifted)
    sample=sample_measurement(a,locate_section(a,5),m,None,boundary=True,policy=POLICY)
    assert sample.original.width==pytest.approx(5,abs=1e-12)
    assert not sample.shifted and len(sample.original.profile.fragments)==2
    assert max(c.profile.fragments[-1].t_end-c.profile.fragments[0].t_start for c in sample.candidates)>20


def test_selected_measurement_does_not_silently_fall_back_when_reference_is_missing(tmp_path):
    a=axis(tmp_path);m=strip([4.98,5.02],[1.88,2.12])
    r=strip([4.999,5.001],[20,20],0)
    raw=run_earthworks(a,m,r,5,5.0005,.0005,sampling_policy=None)
    run=run_earthworks(a,m,r,5,5.0005,.0005)
    assert raw.complete and run.table is None
    s=run.sections[0]
    assert s.sampling.shifted and s.geometry_frame.station==5.01
    assert s.measurement_profile.frame is s.reference_profile.frame is s.geometry_frame
    assert s.status=='incomplete' and s.areas is None and not s.comparison.measurement_missing
    assert any(d.code=='reference_missing' for d in s.diagnostics)


@pytest.mark.parametrize('step,vertices',[(20,False),(25,True)])
def test_local_jd3a_end_uses_same_actual_plane_but_original_volume_stations(step,vertices):
    from obmiarownia.landxml import load
    root=Path(__file__).resolve().parents[1]
    folder=Path(os.environ.get('OBMIAROWNIA_PROFILE_DATA_DIR',root/'_DATA'))
    data=root/'tests/data/cross_sections'
    manifest=json.loads((data/'tin_profiles/sources.json').read_bytes())
    axis_hash=json.loads((data/'arcs/reference-values.json').read_bytes())['sources_sha256']['_DATA/real2/JD3a.xml']
    paths=[folder/'real2/JD3a.xml']+[folder/Path(manifest['local_cases'][i]['path']).relative_to('_DATA') for i in (1,2)]
    for path in paths:
        if not path.is_file():pytest.skip(f'Brak lokalnego źródła {path}')
    for path,digest in zip(paths,[axis_hash]+[manifest['local_cases'][i]['sha256'] for i in (1,2)],strict=True):
        assert hashlib.sha256(path.read_bytes()).hexdigest()==digest,f'Niezgodny hash {path}'
    a=load_alignment(paths[0]);m,r=map(load,paths[1:])
    raw=run_earthworks(a,m,r,0,a.station_end,step,include_vertices=vertices,sampling_policy=None)
    adjusted=run_earthworks(a,m,r,0,a.station_end,step,include_vertices=vertices)
    s=adjusted.sections[-1]
    assert adjusted.complete and raw.complete and raw.sections[-1].areas.measurement_missing
    assert s.station==a.station_end==112.0830532
    assert s.geometry_frame.station==112.0730532 and s.sampling.selected.width>4
    assert s.sampling.skipped_offsets==(.01,)
    assert not s.areas.measurement_missing and s.areas.cut_area>0
    assert [section.station for section in raw.sections]==[section.station for section in adjusted.sections]
    distance=adjusted.table.rows[-1].interval.distance
    assert distance==raw.table.rows[-1].interval.distance
    for name in ('cut','fill'):
        change=getattr(adjusted.table,'total_'+name+'_volume')-getattr(raw.table,'total_'+name+'_volume')
        expected=getattr(s.areas,name+'_area')*distance/2
        assert change==pytest.approx(expected,abs=1e-10)
    assert s.measurement_profile.frame is s.reference_profile.frame is s.geometry_frame
    assert any(ref.diagnostic.code=='profile_replaced' for ref in adjusted.table.rows[-1].interval.diagnostics)
