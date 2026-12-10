"""Optional profiles: independent math, ranges, archive variants and DXF geometry."""
from dataclasses import replace
import json
from types import SimpleNamespace

import pytest
from matplotlib.figure import Figure
import ezdxf

from obmiarownia.additional_models import (PALETTE, load_additional, regenerate_models,
    attach_models, generate_profiles, visible_profiles, sample_model, section_window)
from obmiarownia.earthworks_snapshot import (AdditionalModel, ProfilesSnapshot, SectionOptions)
from obmiarownia.project_session import ProjectSession, SaveOptions, save_session
from obmiarownia.project_file import save_project, load_project, ProjectError
from obmiarownia._snapshot_codec import encode_snapshot, decode_snapshot
from obmiarownia.cross_section_ui import SectionRequest
from obmiarownia.cross_section_view import draw_section, legend_items
from obmiarownia.dxf_export import export_sections_dxf, build_dxf_documents, APPID
from obmiarownia.landxml import save
from test_project_file import with_sources, result, boxes


def pending(tmp_path, *, meshes=None):
    original, axis, _ = with_sources(tmp_path)
    source = tmp_path/'extra.xml'
    save(source,meshes or [boxes([(-1,11,-4,-1),(-1,11,1,4)],lambda n:7+n)])
    model,file,path = load_additional(source,0,1)
    return original,axis,source,(model,),(file,),{file.file_id:path}


def generated(tmp_path, **kw):
    original,axis,source,models,files,paths = pending(tmp_path,**kw)
    request = SectionRequest(str(axis),0,None,0,None,0,step='5')
    snapshot,axis_paths = generate_profiles(request,models,files,paths,2,SectionOptions('whole_axis','models'))
    return snapshot,{**paths,**axis_paths},source,axis


def metadata(e):
    return json.loads(''.join(t.value for t in e.get_xdata(APPID)))


def test_110_models_stable_numbers_palette_and_saved_counter(tmp_path):
    original,axis,_ = with_sources(tmp_path)
    state = ProjectSession()
    for number in range(1,111):
        model,file,path = load_additional(axis,number%2,number)
        state.next_model_number = number+1
        state.models_changed((*state.models,model),(*state.model_files,file),{file.file_id:path})
        assert model.color == PALETTE[(number-1)%10]
        assert model.name == ('pomiar' if number%2 == 0 else 'odniesienie')
    keep = tuple(m for m in state.models if m.number not in (2,99,110))
    state.models_changed(keep,state.model_files)
    assert [m.number for m in state.models] == [n for n in range(1,111) if n not in (2,99,110)]
    snap = regenerate_models(original,state.models,state.model_files,state.paths,state.next_model_number,SectionOptions())
    assert snap.table == original.table and snap.sections == original.sections
    assert snap.diagnostics == original.diagnostics and snap.issues == original.issues
    snap = decode_snapshot(encode_snapshot(snap))
    save_project(tmp_path/'many.obmiar',snap,file_paths=state.paths)
    opened = load_project(tmp_path/'many.obmiar')
    state.opened(opened,state.token)
    assert state.next_model_number == 111
    model,_,_ = load_additional(axis,0,state.next_model_number)
    assert model.number == 111 and model.color == PALETTE[0]
    assert next(m for m in snap.additional_models if m.number==100).color == PALETTE[9]


def test_added_before_or_after_earthworks_no_recalculation_or_diagnostics_changes(tmp_path,monkeypatch):
    original,axis,source,models,files,paths = pending(tmp_path)
    import obmiarownia.earthworks_process as process
    monkeypatch.setattr(process,'run_earthworks',lambda *a,**k:pytest.fail('earthworks recomputed'))
    before = regenerate_models(original,models,files,paths,2,SectionOptions())
    model,file,path = load_additional(source,0,1,original)
    after = attach_models(original,(model,),(file,),2)
    assert before.additional_models[0].profiles == after.additional_models[0].profiles
    state = ProjectSession();state.calculated(after,{file.file_id:path},state.token)
    for changes in ({'name':'Nowa nazwa'},{'color':'#123ABC'},{'visible':False}):
        model = replace(model,**changes)
        state.models_changed((model,),(file,))
        assert state.can_save and not state.draft and state.dirty
        assert state.snapshot.table is original.table
        assert state.snapshot.sections is original.sections
        assert state.snapshot.diagnostics is original.diagnostics
    state.models_changed((),())
    assert state.snapshot.next_model_number == 2
    assert file.file_id not in {f.file_id for f in state.snapshot.inputs.files}


@pytest.mark.parametrize('whole',[False,True])
@pytest.mark.parametrize('full',[False,True])
def test_independent_chainage_and_width_options_without_base_models(tmp_path,whole,full,monkeypatch):
    original,axis,source,models,files,paths = pending(tmp_path,meshes=[boxes([(-1,11,-4,4)],lambda n:7)])
    import obmiarownia.earthworks_process as process
    monkeypatch.setattr(process,'run_earthworks',lambda *a,**k:pytest.fail('earthworks called'))
    options = SectionOptions('whole_axis' if whole else 'range','models' if full else 'range')
    request = SectionRequest(str(axis),0,None,0,None,0,start='2',end='8',step='3',t_min='-2',t_max='1')
    snap,_ = generate_profiles(request,models,files,paths,2,options)
    assert isinstance(snap,ProfilesSnapshot)
    assert not hasattr(snap,'table') and not hasattr(snap.sections[0],'areas')
    assert (snap.settings.start,snap.settings.end) == ((0,10) if whole else (2,8))
    assert snap.settings.t_range == (None if full else (-2,1))
    for profile in snap.additional_models[0].profiles:
        assert (profile.fragments[0].t_start,profile.fragments[-1].t_end) == ((-4,4) if full else (-2,1))
    assert decode_snapshot(encode_snapshot(snap)) == snap


def test_full_width_is_per_model_but_earthworks_profiles_are_clipped(tmp_path):
    original,axis,source,models,files,paths = pending(tmp_path,meshes=[boxes([(-1,11,-20,20)])])
    second_mesh = boxes([(-1,11,-7,7)])
    save(tmp_path/'second.xml',[second_mesh])
    second,file,path = load_additional(tmp_path/'second.xml',0,2)
    models,files,paths = (*models,second),(*files,file),{**paths,file.file_id:path}
    request = SectionRequest(str(axis),0,None,0,None,0,step='5')
    snap,_ = generate_profiles(request,models,files,paths,3,SectionOptions())
    assert [(m.profiles[1].fragments[0].t_start,m.profiles[1].fragments[-1].t_end)
            for m in snap.additional_models] == [(-20,20),(-7,7)]
    earth = regenerate_models(original,models,files,paths,3,SectionOptions())
    assert [(m.profiles[1].fragments[0].t_start,m.profiles[1].fragments[-1].t_end)
            for m in earth.additional_models] == [(-10,0),(-7,0)]


@pytest.mark.parametrize('boxes_input,counts', [([(-1,11,-4,4)],(1,1,1)),
    ([(2,8,-2,2)],(0,1,0)), ([(20,21,-4,4)],(0,0,0)),
    ([(-1,11,-4,-1),(-1,11,1,4)],(2,2,2))])
def test_full_partial_zero_and_disjoint_coverage(tmp_path,boxes_input,counts):
    snap,_,_,_ = generated(tmp_path,meshes=[boxes(boxes_input,lambda n:7+n)])
    assert tuple(len(p.fragments) for p in snap.additional_models[0].profiles) == counts
    assert all(s.origin=='tin' for p in snap.additional_models[0].profiles for f in p.fragments for s in f.spans)
    if counts == (2,2,2):
        for p in snap.additional_models[0].profiles:
            assert p.fragments[0].t_end == -1 and p.fragments[1].t_start == 1


@pytest.mark.parametrize('profiles_only',[False,True])
@pytest.mark.parametrize('embedded',[False,True])
def test_roundtrip_without_xml_and_dxf_in_both_coordinate_systems(tmp_path,profiles_only,embedded):
    original,axis,source,models,files,paths = pending(tmp_path)
    if profiles_only:
        snap,axis_paths = generate_profiles(SectionRequest(str(axis),0,None,0,None,0,step='5'),
            models,files,paths,2,SectionOptions())
        paths.update(axis_paths)
    else:snap = regenerate_models(original,models,files,paths,2,SectionOptions())
    model = replace(snap.additional_models[0],name='Warstwa',color='#123ABC')
    hidden = replace(model,number=100,name='Ukryty',visible=False)
    snap = attach_models(snap,(model,hidden),files,101)
    opened = save_session(tmp_path/'p.obmiar',snap,None,paths,SaveOptions(embedded),overwrite=False)
    assert opened.snapshot.additional_models == snap.additional_models
    source.unlink();axis.unlink()
    opened = load_project(opened.path)
    state = ProjectSession();state.opened(opened,state.token)
    assert state.next_model_number == 101 and state.options.sources == embedded
    exported = export_sections_dxf(opened.snapshot,tmp_path/'s')
    for doc in (ezdxf.readfile(exported.path_2d),ezdxf.readfile(exported.path_3d)):
        assert doc.dxfversion == 'AC1021' and not doc.audit().errors
        assert not any('dodatkowy_model_100' in layer.dxf.name for layer in doc.layers)
        if profiles_only:
            assert not any('WYKOP' in layer.dxf.name or 'NASYP' in layer.dxf.name for layer in doc.layers)
        lines = [e for e in doc.modelspace() if e.has_xdata(APPID)
                 and metadata(e).get('role') == 'additional_1' and metadata(e).get('entity_kind') == 'profile']
        assert lines
        for e in lines:
            meta = metadata(e)
            assert e.dxf.layer.endswith('_dodatkowy_model_01')
            assert doc.layers.get(e.dxf.layer).dxf.true_color == 0x123ABC
            if e.dxftype() == 'LWPOLYLINE':
                pts = [(p[0],p[1]-meta['sheet_translation_xy'][1]) for p in e.get_points()]
            else:
                c,n = meta['sampling_center_en'],meta['normal_en']
                pts = [((v.dxf.location.x-c[0])*n[0]+(v.dxf.location.y-c[1])*n[1],v.dxf.location.z) for v in e.vertices]
            assert all(t<=-1 for t,h in pts) or all(t>=1 for t,h in pts)
            for t,h in pts:assert h == pytest.approx(7-t)
    if embedded:
        assert opened.read_attachment(model.file_id)
        save_session(tmp_path/'as.obmiar',opened.snapshot,opened,{},SaveOptions(True),overwrite=False)


def test_failed_models_and_stale_geometry_never_damage_earthworks(tmp_path):
    original,axis,source,models,files,paths = pending(tmp_path)
    old = regenerate_models(original,models,files,paths,2,SectionOptions())
    state = ProjectSession();state.calculated(old,paths,state.token)
    state.changed()
    assert state.draft and not state.can_save
    source.write_text('<broken>',encoding='utf-8')
    fresh = regenerate_models(original,old.additional_models,files,paths,2,SectionOptions())
    assert fresh.additional_models[0].profiles == () and fresh.additional_models[0].messages
    assert fresh.sections == original.sections and fresh.table == original.table
    with pytest.raises(ValueError,match='poprawnej'):
        generate_profiles(SectionRequest(str(axis),0,None,0,None,0),models,files,paths,2,SectionOptions())


@pytest.mark.parametrize('dark',[False,True])
def test_plot_and_numbered_legend_without_earthworks_or_gap_connections(tmp_path,dark):
    snap,_,_,_ = generated(tmp_path)
    ax = Figure().subplots()
    draw_section(ax,snap.sections[1],dark,additional=visible_profiles(snap.additional_models,1))
    labels = [label for _,label,_ in legend_items(ax)]
    assert '01. analytic' in labels and 'Wykop' not in labels and 'Nasyp' not in labels
    collection = next(c for c in ax.collections if c.get_label() == '01. analytic')
    assert all(all(p[0]<=-1 for p in seg) or all(p[0]>=1 for p in seg) for seg in collection.get_segments())
    assert ax.get_xlim()[0] < -4 and ax.get_xlim()[1] > 4
    draw_section(ax,snap.sections[1],dark,additional=visible_profiles((replace(snap.additional_models[0],visible=False),),1))
    assert '01. analytic' not in ax.get_legend_handles_labels()[1]


def test_legacy_schema_and_invalid_model_records(tmp_path):
    original,axis,_ = with_sources(tmp_path)
    assert 'additional_models' not in json.loads(encode_snapshot(original))['data']
    assert decode_snapshot(encode_snapshot(original)) == original
    model,file,_ = load_additional(axis,0,1,original)
    snap = attach_models(original,(model,),(file,),2)
    for bad in (replace(snap,next_model_number=1),replace(snap,schema_version=1),
                replace(snap,additional_models=(replace(model,color='red'),)),
                replace(snap,additional_models=(replace(model,file_id='missing'),))):
        with pytest.raises(ProjectError):encode_snapshot(bad)


def test_cancel_system_color_dialog_keeps_model(monkeypatch):
    from obmiarownia import additional_models_gui as gui
    monkeypatch.setattr(gui.colorchooser,'askcolor',lambda *a,**kw:(None,None))
    panel = SimpleNamespace(app=SimpleNamespace(busy=False),edit_additional=lambda *a,**kw:pytest.fail('cancel changed model'))
    gui.AdditionalModelsMixin.choose_additional_color(panel,AdditionalModel(1,'A',PALETTE[0],True,'f',0,'A'))

def test_sampling_uses_actual_shifted_plane(tmp_path):
    original = result(tmp_path,'replacement')
    assert any(s.geometry_frame != s.frame for s in original.sections)
    mesh = boxes([(-1,11,-20,20)],lambda n:5)
    model = sample_model(AdditionalModel(1,'A',PALETTE[0],True,'f',0,'A'),mesh,original)
    for section,profile in zip(original.sections,model.profiles):
        assert profile is not None and profile.frame == section.geometry_frame
        assert profile.requested_range == section_window(original,section)
        assert profile.line.center_en == section.geometry_frame.center_en


def test_missing_one_source_preserves_valid_models_and_trimmed_gaps(tmp_path):
    original,axis,source,models,files,paths = pending(tmp_path)
    missing = replace(models[0],number=2,name='Brak XML',file_id='missing')
    absent_file = replace(files[0],file_id='missing',original_name='missing.xml')
    request = SectionRequest(str(axis),0,None,0,None,0,step='5',t_min='-2',t_max='2')
    snap,_ = generate_profiles(request,(*models,missing),(*files,absent_file),paths,3,SectionOptions('range','range'))
    assert snap.additional_models[1].profiles == () and snap.additional_models[1].messages
    profile = snap.additional_models[0].profiles[1]
    assert [(f.t_start,f.t_end) for f in profile.fragments] == [(-2,-1),(1,2)]
    encoded = json.loads(encode_snapshot(snap));encoded['data']['table'] = None
    with pytest.raises(ProjectError):decode_snapshot(json.dumps(encoded).encode())


def test_three_digit_visible_layer_and_counter_after_removing_all(tmp_path):
    snap,paths,_,_ = generated(tmp_path)
    model = replace(snap.additional_models[0],number=100)
    snap = attach_models(snap,(model,),snap.inputs.files,101)
    d2,d3,_,ids = build_dxf_documents(snap)
    assert all(f'{prefix}_dodatkowy_model_100' in d2.layers for prefix in ids)
    assert all(f'{prefix}_dodatkowy_model_100' in d3.layers for prefix in ids)
    state = ProjectSession();state.calculated(snap,paths,state.token)
    state.models_changed((),())
    opened = save_session(tmp_path/'empty.obmiar',state.snapshot,None,state.paths,SaveOptions(),overwrite=False)
    assert opened.snapshot.next_model_number == 101 and opened.snapshot.additional_models == ()
    assert build_dxf_documents(opened.snapshot)[0].audit().errors == []


def test_saved_axis_clothoids_export_without_xml(tmp_path):
    snap = result(tmp_path,'clothoid')
    d2,d3,_,_ = build_dxf_documents(snap)
    assert not d2.audit().errors and not d3.audit().errors

def test_legacy_explicit_width_survives_adding_a_model(tmp_path):
    from obmiarownia.earthworks_snapshot import FileReference
    original = result(tmp_path,'clothoid')
    mesh = boxes([(-1000,1000,-1000,1000)],lambda n:5)
    model = sample_model(AdditionalModel(1,'A',PALETTE[0],True,'f',0,'A'),mesh,original)
    snapshot = attach_models(original,(model,),(FileReference('f','optional.xml'),),2)
    assert snapshot.options.width == 'range'
    assert decode_snapshot(encode_snapshot(snapshot)) == snapshot
