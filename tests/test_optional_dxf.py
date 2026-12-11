"""Read both saved DXFs: exact fragment boundaries, legends, and sheet spacing."""
from dataclasses import replace
from math import nextafter

import ezdxf
import pytest

from obmiarownia.additional_models import attach_models
from obmiarownia.dxf_export import export_sections_dxf, optional_geometry
from obmiarownia.terrain_profile import ProfileFragment, ProfilePoint, ProfileSpan
from test_additional_models import generated, pending, metadata
from obmiarownia.additional_models import regenerate_models
from obmiarownia.earthworks_snapshot import SectionOptions


def snapshot(tmp_path, profiles_only):
    if profiles_only:
        return generated(tmp_path)[0]
    original,_,_,models,files,paths = pending(tmp_path)
    return regenerate_models(original,models,files,paths,2,SectionOptions())


def source_lines(profile, kind):
    points = [ProfilePoint(-5+i/8,7-i/32,(0,),0) for i in range(39)]
    first = tuple(ProfileSpan(a,b,(0,)) for a,b in zip(points,points[1:]))
    if kind == 'continuous':
        fragments = (ProfileFragment(first),)
    elif kind == 'tiny_gap':
        end = points[19]
        right = replace(end,t=nextafter(end.t,float('inf')))
        fragments = (ProfileFragment(first[:19]),
                     ProfileFragment((replace(first[19],start=right),*first[20:])))
    else:  # Same t, but a real representable source-height disagreement.
        right = replace(points[19],h=nextafter(points[19].h,float('inf')))
        fragments = (ProfileFragment((*first[:19],replace(first[19],start=right),*first[20:])),)
    return replace(profile,fragments=fragments,isolated_points=(),gaps=())


@pytest.mark.parametrize('profiles_only',[False,True])
@pytest.mark.parametrize('kind,count', [('continuous',1),('tiny_gap',2),('height_disagreement',2)])
def test_38_segments_export_as_exact_continuous_polylines(tmp_path,profiles_only,kind,count):
    snap = snapshot(tmp_path,profiles_only)
    model = snap.additional_models[0]
    profile = source_lines(model.profiles[0],kind)
    model = replace(model,profiles=(profile,*model.profiles[1:]))
    snap = attach_models(snap,(model,),snap.inputs.files,2)
    expected = [line for _,line in optional_geometry((model,),0)]
    assert len(expected) == count
    assert sum(len(line.local)-1 for line in expected) == 38
    exported = export_sections_dxf(snap,tmp_path/'s',indices=(0,))
    for world,path in ((False,exported.path_2d),(True,exported.path_3d)):
        doc = ezdxf.readfile(path)
        lines = [e for e in doc.modelspace() if e.has_xdata('OBMIAROWNIA')
                 and metadata(e).get('role') == 'additional_1' and metadata(e).get('entity_kind') == 'profile']
        assert len(lines) == count
        for line,source in zip(lines,expected):
            assert line.dxftype() == ('POLYLINE' if world else 'LWPOLYLINE')
            assert line.dxf.layer.endswith('_dodatkowy_model_01')
            if world:
                coordinates = [tuple(v.dxf.location) for v in line.vertices]
                assert coordinates == list(source.world)
            else:
                dy = metadata(line)['sheet_translation_xy'][1]
                coordinates = list(line.get_points('xy'))
                assert len(coordinates) == len(source.local)
                for actual,(t,h) in zip(coordinates,source.local):
                    assert actual[0] == t
                    assert actual[1] == pytest.approx(h+dy,abs=1e-12)
        assert not doc.audit().errors


@pytest.mark.parametrize('profiles_only',[False,True])
def test_many_colored_wrapped_legends_obey_visibility_and_sheet_spacing(tmp_path,profiles_only):
    snap = snapshot(tmp_path,profiles_only)
    original = snap.additional_models[0]
    models = tuple(replace(original,number=i,name=f'Model {i:02d} — '+('bardzo długa nazwa ' * 14),
                           color=f'#{0x123400+i:06X}') for i in range(1,19))
    models = (replace(models[0],name=r'Dosłowna nazwa {modelu} z \P oraz \C1; '+models[0].name),*models[1:])
    hidden = replace(original,number=30,name='hidden',visible=False)
    empty = replace(original,number=31,name='no geometry',profiles=())
    snap = attach_models(snap,(*models,hidden,empty),snap.inputs.files,32)
    exported = export_sections_dxf(snap,tmp_path/'legend')
    frames = []
    for world,path in ((False,exported.path_2d),(True,exported.path_3d)):
        doc = ezdxf.readfile(path)
        assert not any('dodatkowy_model_30' in layer.dxf.name for layer in doc.layers)
        for index,prefix in zip(exported.section_indices,exported.section_ids):
            entities = [e for e in doc.modelspace() if e.has_xdata('OBMIAROWNIA')
                        and metadata(e).get('section_id') == prefix]
            samples = [e for e in entities if metadata(e).get('entity_kind') == 'legend_sample']
            labels = [e for e in entities if metadata(e).get('entity_kind') == 'legend_label']
            assert [metadata(e)['model_number'] for e in samples] == list(range(1,19))
            assert {metadata(e)['model_number'] for e in labels} == set(range(1,19))
            for model in models:
                own = [e for e in labels if metadata(e)['model_number'] == model.number]
                text = ' '.join(e.plain_text() if world else e.dxf.text for e in own)
                assert text == f'{model.number:02d}. {model.name}'.strip()
                assert len(own) > 1
                for e in (*own, samples[model.number-1]):
                    assert e.dxf.true_color == int(model.color[1:],16)
                    assert e.dxf.layer == prefix+'_opis'
                    assert metadata(e)['model_name'] == model.name
            if not world:
                outer = [e for e in entities if e.dxftype() == 'LWPOLYLINE'
                         and metadata(e).get('origin') in ('section_frame','frame')]
                frame = max(outer,key=lambda e:max(p[1] for p in e.get_points())-min(p[1] for p in e.get_points()))
                xs,ys = zip(*frame.get_points('xy'))
                frames.append((min(ys),max(ys)))
                baselines = []
                for e in labels:
                    assert min(xs)<e.dxf.insert.x<max(xs)
                    assert min(ys)<e.dxf.insert.y<max(ys)
                    baselines.append(e.dxf.insert.y)
                assert len(set(baselines)) == len(baselines)
                assert min(abs(a-b) for a,b in zip(baselines,baselines[1:])) > .59
            else:
                for e in labels:
                    n = snap.sections[index].geometry_frame.normal_en
                    assert tuple(e.dxf.text_direction) == (*n,0)
                    assert tuple(e.dxf.extrusion) == (n[1],-n[0],0)
        assert not doc.audit().errors
    for previous,current in zip(frames,frames[1:]):
        assert previous[0]-current[1] == pytest.approx(10)
