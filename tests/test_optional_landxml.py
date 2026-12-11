"""Variant A affects display imports only, with durable v2 import diagnostics."""
from dataclasses import replace

import numpy as np
import pytest

from obmiarownia import landxml
from obmiarownia.additional_models import load_additional, regenerate_models, attach_models, import_messages
from obmiarownia.earthworks_snapshot import SectionOptions
from obmiarownia.model import Mesh, GeometryError
from obmiarownia.project_file import load_project
from obmiarownia.project_session import save_session, SaveOptions
from test_project_file import with_sources


POINTS = ('<P id="a">0 0 5</P><P id="b">0 10 5</P>'
          '<P id="c">10 10 5</P><P id="d">10 0 5</P>'
          '<P id="v1">20 20 1</P><P id="v2">20 20 2</P><P id="v3">20 21 1</P>')
GOOD = '<F>a b c</F><F>a c d</F>'
VERTICAL = '<F id="wall">v1 v2 v3</F>'


def xml(tmp_path, points=POINTS, faces=GOOD+VERTICAL, before=False):
    p = tmp_path/'optional.xml'
    pts, fs = '<Pnts>'+points+'</Pnts>', '<Faces>'+faces+'</Faces>'
    p.write_text('<LandXML><Units><Metric linearUnit="meter"/></Units><Surfaces>'
        '<Surface name="optional"><Definition surfType="TIN">'+
        (fs+pts if before else pts+fs)+'</Definition></Surface></Surfaces></LandXML>',encoding='utf-8')
    return p


@pytest.mark.parametrize('before',[False,True])
def test_vertical_face_omitted_in_one_xml_pass_without_moving_points(tmp_path,monkeypatch,before):
    p = xml(tmp_path,before=before)
    calls = []
    events = landxml.events
    def observed(path):
        calls.append(path)
        yield from events(path)
    monkeypatch.setattr(landxml,'events',observed)
    mesh = landxml.load_optional(p)
    assert calls == [p]
    assert mesh.modified and len(mesh.points) == 7
    assert mesh.faces.tolist() == [[0,1,2],[0,2,3]]
    assert mesh.points.tolist() == [[0,0,5],[10,0,5],[10,10,5],[0,10,5],
                                    [20,20,1],[20,20,2],[21,20,1]]
    message, = import_messages(mesh.notes)
    assert all(text in message for text in ('Pominięto 1 trójkąt o','pionowe ściany','F nr 3','wall','v1, v2, v3'))
    # The same source still fails strict import, including Faces-before-Pnts.
    with pytest.raises(GeometryError,match='Zdegenerowany'):
        landxml.load(p)


def test_valid_optional_matches_strict_geometry_and_metadata(tmp_path):
    p = xml(tmp_path,faces=GOOD)
    optional, strict = landxml.load_optional(p), landxml.load(p)
    assert np.array_equal(optional.points,strict.points)
    assert np.array_equal(optional.faces,strict.faces)
    assert optional.notes == strict.notes and not optional.modified
    assert optional.crs_metadata == strict.crs_metadata
    assert (optional.unit,optional.axis_order) == (strict.unit,strict.axis_order)


@pytest.mark.parametrize('points,faces,message',[
    (POINTS,VERTICAL,'Brak użytecznych'),
    (POINTS,GOOD+'<F>a b missing</F>','Brak punktu'),
    (POINTS.replace('20 20 2','nan 20 2'),GOOD,'NaN'),
    (POINTS.replace('20 20 2','20 inf 2'),GOOD,'NaN'),
    (POINTS+'<P id="a">1 2 3</P>',GOOD,'powielony'),
    (POINTS,GOOD+'<F>a b c d</F>','nie jest trójkątem'),
    (POINTS,GOOD+'<F/>','nie jest trójkątem'),
    (POINTS,GOOD+'<F>a missing v1</F>'+VERTICAL,'Brak punktu'),
])
def test_invalid_input_is_not_disguised_as_a_zero_triangle(tmp_path,points,faces,message):
    with pytest.raises(GeometryError,match=message):
        landxml.load_optional(xml(tmp_path,points,faces))


def test_positive_area_below_strict_threshold_is_not_silently_removed(tmp_path):
    p = xml(tmp_path,'<P id="a">0 0 1</P><P id="b">0 1 1</P><P id="c">1e-13 0 1</P>',
            '<F>a b c</F>')
    with pytest.raises(GeometryError,match='Zdegenerowany'):
        landxml.load_optional(p)


@pytest.mark.parametrize('content',[
    '<Other/>', '<LandXML><Surfaces>',
    '<LandXML><Surfaces><Surface><Definition surfType="GRID"/></Surface></Surfaces></LandXML>',
])
def test_invalid_xml_structure_stays_invalid(tmp_path,content):
    p = tmp_path/'bad.xml'
    p.write_text(content,encoding='utf-8')
    with pytest.raises(Exception):
        landxml.load_optional(p)


@pytest.mark.parametrize('sampled',[False,True])
def test_import_warning_survives_save_open_without_sources_and_regeneration_failure(tmp_path,sampled):
    original,axis,_ = with_sources(tmp_path)
    source = xml(tmp_path)
    model,file,path = load_additional(source,0,1,original if sampled else None)
    message, = import_messages(model.messages)
    assert bool(model.profiles) == sampled
    snap = attach_models(original,(model,),(file,),2)
    opened = save_session(tmp_path/'audit.obmiar',snap,None,{file.file_id:path},SaveOptions(),overwrite=False)
    source.unlink()
    axis.unlink()
    restored = load_project(opened.path).snapshot
    saved = restored.additional_models[0]
    assert import_messages(saved.messages) == (message,)
    assert saved.profiles == model.profiles
    assert restored.schema_version == 2
    assert (restored.table,restored.sections) == (original.table,original.sections)
    missing = regenerate_models(restored,restored.additional_models,restored.inputs.files,{},2,SectionOptions())
    assert import_messages(missing.additional_models[0].messages) == (message,)
    assert any('Brak zgodnego XML' in m for m in missing.additional_models[0].messages)


def test_resampling_keeps_single_import_warning_and_avoids_global_union(tmp_path,monkeypatch):
    original,axis,_ = with_sources(tmp_path)
    source = xml(tmp_path)
    model,file,path = load_additional(source,0,1)
    def forbid(self):
        pytest.fail('A display profile must not build the global footprint')
    monkeypatch.setattr(Mesh,'footprint',property(forbid))
    first = regenerate_models(original,(model,),(file,),{file.file_id:path},2,SectionOptions())
    second = regenerate_models(original,first.additional_models,(file,),{file.file_id:path},2,SectionOptions())
    assert len(import_messages(second.additional_models[0].messages)) == 1
    assert second.additional_models[0].profiles == first.additional_models[0].profiles


def test_overlapping_heights_are_reported_as_conflicts_after_variant_a(tmp_path):
    original,axis,_ = with_sources(tmp_path)
    doubled = POINTS+'<P id="e">0 0 8</P><P id="f">0 10 8</P><P id="g">10 10 8</P>'
    model,_,_ = load_additional(xml(tmp_path,doubled,GOOD+VERTICAL+'<F>e f g</F>'),0,1,original)
    assert any('Konflikt wysokości' in m for m in model.messages)
    assert any(p is not None and any(g.kind=='height_conflict' for g in p.gaps) for p in model.profiles)


def test_saved_profile_accepts_engine_unit_normal_normalization(tmp_path):
    from obmiarownia._snapshot_codec import encode_snapshot, decode_snapshot
    from obmiarownia.terrain_profile import intersect_tin
    from test_additional_models import generated
    snap,_,_,_ = generated(tmp_path)
    model = snap.additional_models[0]
    sections,profiles = [],[]
    mesh = landxml.load_optional(xml(tmp_path))
    for section in snap.sections:
        # A representational unit-vector residue within the engine's 1e-12 rule.
        frame = replace(section.frame,normal_en=(0.,-1.0000000000000002))
        sections.append(replace(section,frame=frame))
        profiles.append(intersect_tin(mesh,frame,classify_gaps=False))
        assert profiles[-1].line.normal_en != frame.normal_en
    snap = replace(snap,sections=tuple(sections),layout=replace(snap.layout,sections=tuple(s.frame for s in sections)),
                   additional_models=(replace(model,profiles=tuple(profiles)),))
    assert decode_snapshot(encode_snapshot(snap)) == snap


def test_optional_retains_selected_surface_crs_and_axis_order(tmp_path):
    p = xml(tmp_path,faces=GOOD)
    raw = p.read_text(encoding='utf-8')
    feature = ('<Feature code="obMIARownia.CRS"><Property label="axisOrder" value="EN"/>'
               '</Feature>')
    # Use the actual extension code; both readers must interpret it identically.
    from obmiarownia.crs import FEATURE_CODE
    feature = feature.replace('obMIARownia.CRS',FEATURE_CODE)
    raw = raw.replace('</Surface>',feature+'</Surface>')
    raw = raw.replace('<Surfaces>','<CoordinateSystem name="EPSG:2180" epsgCode="2180"/><Surfaces>')
    p.write_text(raw,encoding='utf-8')
    a,b = landxml.load_optional(p),landxml.load(p)
    assert a.axis_order == b.axis_order == 'EN'
    assert a.crs_metadata == b.crs_metadata
    assert np.array_equal(a.points,b.points)


def test_metric_requirement_and_missing_surface_stay_explicit(tmp_path):
    from obmiarownia.additional_models import read_mesh
    p = xml(tmp_path)
    with pytest.raises(GeometryError,match='wybrana powierzchnia'):
        landxml.load_optional(p,index=1)
    p.write_text(p.read_text(encoding='utf-8').replace('linearUnit="meter"','linearUnit="foot"'),encoding='utf-8')
    with pytest.raises(ValueError,match='metrach'):
        read_mesh(p,0)
