"""Variant A clips ambiguous intervals; strict earthworks profiles do not change."""
from dataclasses import replace
from math import nextafter

import ezdxf
import pytest
from matplotlib.figure import Figure

from obmiarownia.model import Mesh, GeometryError
from obmiarownia.terrain_profile import (intersect_tin, intersect_optional_tin, SectionLine,
                                        HEIGHT_TOLERANCE_M as TOL)
from obmiarownia.optional_profile import conflict_gaps
from obmiarownia.additional_models import (load_additional, regenerate_models, attach_models,
                                          generate_profiles, visible_profiles, profile_status, import_messages)
from obmiarownia.earthworks_snapshot import SectionOptions
from obmiarownia.cross_section_ui import SectionRequest
from obmiarownia.cross_section_view import draw_section, legend_items
from obmiarownia.project_session import save_session, SaveOptions
from obmiarownia.project_file import load_project, ProjectError
from obmiarownia.landxml import save
from obmiarownia.dxf_export import export_sections_dxf
from obmiarownia._snapshot_codec import encode_snapshot
from test_project_file import with_sources
from test_additional_models import metadata

LINE = SectionLine((0,0),(1,0))


def strips(items,axis='E'):
    points,faces = [],[]
    for lo,hi,height in items:
        start = len(points)
        for t,side in ((lo,-1),(hi,-1),(hi,1),(lo,1)):
            points.append((t,side,height(t)) if axis=='E' else (side*20,-t,height(t)))
        faces.extend(((start,start+1,start+2),(start,start+2,start+3)))
    return Mesh('conflict fixture',points,faces,unit='meter')


def flat(lo,hi,h=0):return (lo,hi,lambda t:h)


def ranges(profile):return [(f.t_start,f.t_end) for f in profile.fragments]


def assert_disjoint(profile):
    for gap in conflict_gaps(profile):
        for fragment in profile.fragments:
            assert not (fragment.t_start<gap.t_end and gap.t_start<fragment.t_end)
        assert not any(gap.t_start<p.t<gap.t_end for p in profile.isolated_points)


@pytest.mark.parametrize('bad,expected',[
    ((-2,2),[(-10,-2),(2,10)]),
    ((-10,-4),[(-4,10)]),
    ((4,10),[(-10,4)]),
])
def test_internal_and_edge_conflicts_preserve_all_unique_sides(bad,expected):
    mesh = strips([flat(-10,10),flat(*bad,1)])
    profile = intersect_optional_tin(mesh,LINE)
    assert profile.status == 'partial_conflict'
    assert len(ranges(profile)) == len(expected)
    for actual,pair in zip(ranges(profile),expected):assert actual == pytest.approx(pair,abs=1e-14)
    gap, = conflict_gaps(profile)
    assert (gap.t_start,gap.t_end) == pytest.approx(bad,abs=1e-14)
    assert all(p.h==0 for f in profile.fragments for s in f.spans for p in (s.start,s.end))
    assert_disjoint(profile)
    with pytest.raises(GeometryError):intersect_tin(mesh,LINE)


def test_several_disconnected_conflicts_and_a_real_coverage_gap():
    mesh = strips([flat(-10,-1),flat(1,10),flat(-6,-4,2),flat(3,5,3)])
    profile = intersect_optional_tin(mesh,LINE)
    assert len(profile.fragments) == 4
    assert len(conflict_gaps(profile))==2
    for gap,pair in zip(conflict_gaps(profile),[(-6,-4),(3,5)]):
        assert (gap.t_start,gap.t_end)==pytest.approx(pair,abs=1e-14)
    assert any(g.kind=='no_coverage' and (g.t_start,g.t_end)==(-1,1) for g in profile.gaps)
    assert_disjoint(profile)


@pytest.mark.parametrize('height,ambiguous',[(nextafter(TOL,0),False),(TOL,False),
                                           (nextafter(TOL,float('inf')),True)])
def test_existing_tolerance_including_adjacent_floats_is_not_increased(height,ambiguous):
    mesh = strips([flat(-5,5),flat(-5,5,height)])
    profile = intersect_optional_tin(mesh,LINE)
    assert bool(conflict_gaps(profile)) == ambiguous
    if ambiguous:
        assert profile.status=='height_conflict' and not profile.fragments and not profile.isolated_points
    else:
        assert ranges(profile)==[(-5,5)] and profile.status=='profile'
    with pytest.raises(GeometryError):intersect_tin(mesh,LINE)


def test_consensus_is_a_geometric_subinterval_not_just_an_event_point():
    mesh = strips([flat(-4,4),(-4,4,lambda t:(t+1)*TOL)])
    profile = intersect_optional_tin(mesh,LINE)
    assert len(profile.fragments)==1
    lo,hi = ranges(profile)[0]
    assert lo == pytest.approx(-2,abs=1e-14)
    assert hi == pytest.approx(0,abs=1e-14)
    assert len(conflict_gaps(profile))==2
    # Retained endpoints respect the original threshold, including rounded roots.
    assert abs((lo+1)*TOL)<=TOL
    assert abs((hi+1)*TOL)<=TOL
    assert_disjoint(profile)


def test_conflicting_shared_endpoint_does_not_join_one_sided_profiles():
    profile = intersect_optional_tin(strips([flat(-5,0),flat(0,5,2)]),LINE)
    assert len(profile.fragments)==2
    assert profile.fragments[0].t_end==nextafter(0,-5)
    assert profile.fragments[1].t_start==nextafter(0,5)
    assert len(conflict_gaps(profile))==1
    assert_disjoint(profile)


def test_no_coverage_and_entirely_ambiguous_are_distinct_without_fake_points():
    mesh = strips([flat(-5,5),flat(-5,5,1)])
    conflict = intersect_optional_tin(mesh,LINE)
    missing = intersect_optional_tin(mesh,LINE,t_range=(20,30))
    assert conflict.status=='height_conflict' and missing.status=='no_intersection'
    assert not conflict.fragments and not missing.fragments
    assert not conflict.isolated_points and not missing.isolated_points
    assert conflict_gaps(conflict) and not conflict_gaps(missing)


def test_conflicting_isolated_contact_is_not_mislabeled_as_missing_coverage():
    # Both triangles touch N=0 only at their first vertex.
    mesh = Mesh('contacts',[(0,0,0),(-1,1,0),(1,1,0),
                           (0,0,1),(-1,1,1),(1,1,1)],[(0,1,2),(3,4,5)],unit='meter')
    p = intersect_optional_tin(mesh,LINE,t_range=(-2,2))
    assert not p.fragments and not p.isolated_points
    assert p.status=='height_conflict'
    gap, = conflict_gaps(p)
    assert gap.t_start==gap.t_end==0
    assert any(g.kind=='no_coverage' for g in p.gaps)


def test_crossing_surfaces_keep_consensus_near_their_thresholds():
    mesh = strips([flat(-1,1),(-1,1,lambda t:TOL*(1+t)),(-1,1,lambda t:TOL*(1-t))])
    p = intersect_optional_tin(mesh,LINE)
    assert p.status=='partial_conflict'
    assert len(conflict_gaps(p))==2
    # All distinguishable consensus is at/very near t=0. It is not discarded
    # just because the two surrounding open intervals are conflicting.
    retained = [v.t for f in p.fragments for s in f.spans for v in (s.start,s.end)]
    retained.extend(v.t for v in p.isolated_points)
    assert retained and max(map(abs,retained))<1e-14
    assert min(retained)<=0<=max(retained)
    assert_disjoint(p)


@pytest.mark.parametrize('profiles_only',[False,True])
@pytest.mark.parametrize('kind',['height_conflict','no_intersection'])
def test_empty_states_save_without_xml_and_export_no_invented_geometry(tmp_path,profiles_only,kind):
    original,axis,_ = with_sources(tmp_path)
    source = tmp_path/'empty_state.xml'
    items = [flat(-10,0),flat(-10,0,1)] if kind=='height_conflict' else [flat(20,30)]
    save(source,[strips(items,axis='N')])
    model,file,path = load_additional(source,0,1)
    if profiles_only:
        snap,_ = generate_profiles(SectionRequest(str(axis),0,None,0,None,0,step='5',t_min='-10',t_max='0'),
                                    (model,),(file,),{file.file_id:path},2,SectionOptions('range','range'))
    else:snap = regenerate_models(original,(model,),(file,),{file.file_id:path},2,SectionOptions())
    saved = save_session(tmp_path/'empty.obmiar',snap,None,{file.file_id:path},SaveOptions(),overwrite=False)
    source.unlink();axis.unlink()
    snap = load_project(saved.path).snapshot
    assert all(p.status==kind and not p.fragments and not p.isolated_points for p in snap.additional_models[0].profiles)
    assert all(bool(conflict_gaps(p))==(kind=='height_conflict') for p in snap.additional_models[0].profiles)
    ax = Figure().subplots()
    draw_section(ax,snap.sections[0],additional=visible_profiles(snap.additional_models,0))
    if kind=='height_conflict':
        entry = next(c for c in ax.collections if '01.' in c.get_label())
        assert not len(entry.get_segments()) and 'cały profil: konflikt' in entry.get_label()
        assert any('cały profil: konflikt' in label for _,label,_ in legend_items(ax))
    exported = export_sections_dxf(snap,tmp_path/'s',indices=(0,))
    for path in (exported.path_2d,exported.path_3d):
        doc = ezdxf.readfile(path)
        assert not any(e.has_xdata('OBMIAROWNIA') and metadata(e).get('role')=='additional_1' for e in doc.modelspace())


@pytest.mark.parametrize('profiles_only',[False,True])
def test_partial_profiles_roundtrip_without_xml_and_match_plot_and_both_dxfs(tmp_path,profiles_only):
    original,axis,_ = with_sources(tmp_path)
    source = tmp_path/'conflicts.xml'
    save(source,[strips([flat(-10,0),flat(-7,-3,1)],axis='N')])
    # Retain import-stage information independently of per-section conflicts.
    raw = source.read_text(encoding='utf-8').replace('</Pnts>',
        '<P id="v1">100 100 0</P><P id="v2">100 100 1</P><P id="v3">100 101 0</P></Pnts>')
    raw = raw.replace('</Faces>','<F>v1 v2 v3</F></Faces>')
    source.write_text(raw,encoding='utf-8')
    model,file,path = load_additional(source,0,1)
    if profiles_only:
        snap,_ = generate_profiles(SectionRequest(str(axis),0,None,0,None,0,step='5'),
                                    (model,),(file,),{file.file_id:path},2,SectionOptions())
    else:
        snap = regenerate_models(original,(model,),(file,),{file.file_id:path},2,SectionOptions())
        assert snap.table == original.table and snap.sections == original.sections
    assert all(p is not None and conflict_gaps(p) and len(p.fragments)==2 for p in snap.additional_models[0].profiles)
    assert 'konflikt wysokości' in profile_status(snap,0)
    saved = save_session(tmp_path/'p.obmiar',snap,None,{file.file_id:path},SaveOptions(),overwrite=False)
    source.unlink();axis.unlink()
    snap = load_project(saved.path).snapshot
    model = snap.additional_models[0]
    assert import_messages(model.messages)
    assert any('Konflikt wysokości' in m and '01.' in m for m in model.messages)
    assert snap.schema_version==2
    profile = model.profiles[0]
    ax = Figure().subplots()
    draw_section(ax,snap.sections[0],additional=visible_profiles(snap.additional_models,0))
    collection = next(c for c in ax.collections if '01.' in c.get_label())
    assert len(collection.get_segments()) == sum(len(f.spans) for f in profile.fragments)
    assert 'konflikt wysokości' in collection.get_label()
    output = export_sections_dxf(snap,tmp_path/'s',indices=(0,))
    for world,path in ((False,output.path_2d),(True,output.path_3d)):
        doc = ezdxf.readfile(path)
        lines = [e for e in doc.modelspace() if e.has_xdata('OBMIAROWNIA')
                 and metadata(e).get('role')=='additional_1' and metadata(e).get('entity_kind')=='profile']
        assert len(lines)==2
        for e,fragment in zip(lines,profile.fragments):
            expected = [(fragment.spans[0].start.t,fragment.spans[0].start.h)]+[(s.end.t,s.end.h) for s in fragment.spans]
            meta = metadata(e)
            assert meta['height_conflicts_m'] == [[g.t_start,g.t_end] for g in conflict_gaps(profile)]
            if world:
                c,n = profile.line.center_en,profile.line.normal_en
                assert [tuple(v.dxf.location) for v in e.vertices] == [(c[0]+t*n[0],c[1]+t*n[1],h) for t,h in expected]
            else:
                dy = meta['sheet_translation_xy'][1]
                assert list(e.get_points('xy')) == [(t,h+dy) for t,h in expected]
        assert not doc.audit().errors
    # A corrupted snapshot may not put retained source geometry through a conflict.
    bad = replace(profile,gaps=(replace(conflict_gaps(profile)[0],t_start=-10,t_end=0),))
    corrupt = replace(snap,additional_models=(replace(model,profiles=(bad,*model.profiles[1:])),))
    with pytest.raises(ProjectError,match='przecina konflikt'):
        encode_snapshot(corrupt)
    missing_reason = replace(profile,gaps=tuple(g for g in profile.gaps if g.kind!='height_conflict'))
    corrupt = replace(snap,additional_models=(replace(model,profiles=(missing_reason,*model.profiles[1:])),))
    with pytest.raises(ProjectError,match='stan konfliktu'):
        encode_snapshot(corrupt)
