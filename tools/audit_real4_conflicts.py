"""Read-only real4 verification: all 37 measured sections plus saved 6+760 geometry."""
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
from time import perf_counter

from obmiarownia.additional_models import (read_mesh, sample_model, attach_models, import_messages,
                                          section_window, generate_profiles)
from obmiarownia.cross_section_ui import SectionRequest
from obmiarownia.earthworks_snapshot import AdditionalModel, FileReference, SectionOptions
from obmiarownia.project_session import prepare_project, calculate_project, save_session, SaveOptions
from obmiarownia.project_file import load_project
from obmiarownia.terrain_profile import intersect_tin
from obmiarownia.optional_profile import conflict_gaps
from obmiarownia.dxf_export import export_sections_dxf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'output/real4_partial_conflicts'


def geometry(profile):
    return tuple((s.start.t,s.start.h,s.end.t,s.end.h) for f in profile.fragments for s in f.spans)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    base = ROOT/'_DATA/real4'
    request = SectionRequest(str(base/'DK_29_Model_osie.xml'),3,str(base/'P0515-GEP-I-D-308-1.xml'),0,
                             str(base/'D-odhumusowanie-W.xml'),0,step='20')
    prepared,context,paths = prepare_project(request)
    run,snapshot = calculate_project(prepared,context)
    assert run.complete
    target = next(i for i,s in enumerate(snapshot.sections) if s.station==6760)
    summaries = {}
    models,files,meshes = [],[],{}
    for number,name in enumerate(('DK29_TOP.xml','2023-017-MNPT-20260703-05.xml'),1):
        started = perf_counter()
        print('Reading:',name,flush=True)
        mesh,digest = read_mesh(base/name,0)
        meshes[number] = mesh
        file = FileReference('real4-'+str(number),name,None,*digest)
        model = AdditionalModel(number,mesh.name,('#248B85','#9B59B6')[number-1],True,file.file_id,0,mesh.name,
                                messages=import_messages(mesh.notes))
        sampled = sample_model(model,mesh,snapshot)
        records,unchanged = [],0
        for section,p in zip(snapshot.sections,sampled.profiles):
            if p is None:continue
            data = dict(station=section.station,status=p.status,
                        fragments=[(f.t_start,f.t_end) for f in p.fragments],
                        conflicts=[(g.t_start,g.t_end) for g in conflict_gaps(p)],
                        no_coverage=[(g.t_start,g.t_end) for g in p.gaps if g.kind=='no_coverage'])
            if not conflict_gaps(p):
                strict = intersect_tin(mesh,section.geometry_frame,t_range=section_window(snapshot,section),classify_gaps=False)
                assert geometry(p)==geometry(strict), (name,section.station)
                unchanged += 1
            records.append(data)
        summary = dict(seconds=perf_counter()-started,
                       statuses=dict(Counter(p.status if p is not None else 'no_measurement_window' for p in sampled.profiles)),
                       identical_to_strict_without_conflicts=unchanged,records=records,import_messages=import_messages(sampled.messages))
        summaries[name] = summary
        print('Result:',name,summary['statuses'],'unchanged:',unchanged,flush=True)
        if number==2:
            p = sampled.profiles[target]
            assert p.status=='partial_conflict' and p.fragments and conflict_gaps(p)
            print('6+760:',next(r for r in records if r['station']==6760),flush=True)
        models.append(sampled);files.append(file);paths[file.file_id] = str(base/name)
    (OUT/'verification.json').write_text(json.dumps(summaries,ensure_ascii=False,indent=2),encoding='utf-8')
    result = attach_models(snapshot,models,files,3)
    assert result.sections==snapshot.sections and result.table==snapshot.table
    # Keep the existing 128 MiB snapshot cap. A full-axis 571-section project
    # includes large reference profiles even where measurement is absent.
    review_request = replace(request,start='6740',end='6780')
    review_prepared,review_context,review_paths = prepare_project(review_request)
    _,review = calculate_project(review_prepared,review_context)
    by_station = {s.station:i for i,s in enumerate(snapshot.sections)}
    review_models = []
    for model in models:
        profiles = tuple(model.profiles[by_station[s.station]] for s in review.sections)
        if not all(p is not None and p.frame==s.geometry_frame and p.requested_range==section_window(review,s)
                   for p,s in zip(profiles,review.sections)):
            # Changing the requested endpoints can trigger the approved ±1 cm
            # sampling search there. Reuse the loaded TIN, not stale planes.
            review_models.append(sample_model(model,meshes[model.number],review))
            continue
        messages = (*import_messages(model.messages),*(f'{model.number:02d}. {model.name}, {s.station} m: {n.message}'
            for s,p in zip(review.sections,profiles) for n in p.notices))
        review_models.append(replace(model,profiles=profiles,messages=messages))
    review = attach_models(review,review_models,files,3)
    review_paths.update({m.file_id:paths[m.file_id] for m in models})
    saved = save_session(OUT/'real4_earthworks.obmiar',review,None,review_paths,SaveOptions(),overwrite=True)
    restored = load_project(saved.path,check_sources=False).snapshot
    assert restored.additional_models==review.additional_models
    export_sections_dxf(restored,OUT/'6_760_earthworks',overwrite=True)
    # Real same-profiles scenario at the failing station and its two neighbors.
    profile_request = SectionRequest(request.axis_path,3,None,0,None,0,start='6740',end='6780',step='20',t_min='-15',t_max='15')
    profiles,axis_paths = generate_profiles(profile_request,models,files,paths,3,SectionOptions('range','range'))
    saved_profiles = save_session(OUT/'real4_profiles.obmiar',profiles,None,{**paths,**axis_paths},SaveOptions(),overwrite=True)
    export_sections_dxf(load_project(saved_profiles.path,check_sources=False).snapshot,OUT/'6_760_profiles',overwrite=True)
    summaries['base'] = dict(sections=len(snapshot.sections),cut_m3=snapshot.table.total_cut_volume,
                             fill_m3=snapshot.table.total_fill_volume,base_geometry_and_table_unchanged=True)
    summaries['saved_review_stations'] = [s.station for s in review.sections]
    summaries['save_scope_note'] = 'Three-section review; full 571-section snapshot exceeds the existing 128 MiB cap, which is unchanged.'
    summaries['profiles_only'] = [dict(station=s.station,status=profiles.additional_models[1].profiles[i].status,
        conflicts=[(g.t_start,g.t_end) for g in conflict_gaps(profiles.additional_models[1].profiles[i])])
        for i,s in enumerate(profiles.sections)]
    (OUT/'verification.json').write_text(json.dumps(summaries,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Real4 verification complete:',OUT,flush=True)


if __name__ == '__main__':
    main()
