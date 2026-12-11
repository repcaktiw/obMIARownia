"""Sequential real-data variant-A trial and a measured strict/optional reader comparison.

No input writes. Outputs timing/diagnostics and two reviewable saved DXF pairs.
Run from the repository root with the project's Python environment.
"""
import gc
import json
from pathlib import Path
from time import perf_counter

from obmiarownia import landxml
from obmiarownia.additional_models import (read_mesh, sample_model, attach_models,
    import_messages, generate_profiles)
from obmiarownia.earthworks_snapshot import AdditionalModel, FileReference, SectionOptions
from obmiarownia.cross_section_ui import SectionRequest
from obmiarownia.project_session import prepare_project, calculate_project, save_session, SaveOptions, fingerprint
from obmiarownia.dxf_export import export_sections_dxf


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'output/optional_models_variant_a'


def real_profiles(mesh, path, digest):
    sources = ROOT/'_DATA/real_test'
    request = SectionRequest(str(sources/'2023.017_DK29_osie.xml'),23,
        str(sources/'P0515-GEP-I-D-443-1.xml'),0,str(sources/'D-odhumusowanie-W.xml'),0,
        step='25',t_min='-15',t_max='15')
    prepared,context,physical = prepare_project(request)
    run,snapshot = calculate_project(prepared,context)
    assert run.complete
    file = FileReference('real-optional',path.name,None,*digest)
    model = AdditionalModel(1,mesh.name,'#9B59B6',True,file.file_id,0,mesh.name,
                            messages=import_messages(mesh.notes))
    started = perf_counter()
    sampled = sample_model(model,mesh,snapshot)
    sample_seconds = perf_counter()-started
    earth = attach_models(snapshot,(sampled,),(file,),2)
    physical[file.file_id] = str(path)
    save_session(OUT/'JD3_earthworks.obmiar',earth,None,physical,SaveOptions(),overwrite=True)
    export_sections_dxf(earth,OUT/'JD3_earthworks',overwrite=True)
    profiles_request = SectionRequest(request.axis_path,23,None,0,None,0,end='50',step='25',t_min='-15',t_max='15')
    profiles,axis_paths = generate_profiles(profiles_request,(model,),(file,),physical,2,SectionOptions('range','range'))
    save_session(OUT/'JD3_profiles.obmiar',profiles,None,{**physical,**axis_paths},SaveOptions(),overwrite=True)
    export_sections_dxf(profiles,OUT/'JD3_profiles',overwrite=True)
    result = dict(earthworks_sections=len(earth.sections),sample_seconds=sample_seconds,
        profiles_present=sum(p is not None for p in sampled.profiles),
        profile_statuses=[p.status if p is not None else 'unavailable' for p in sampled.profiles],
        messages=sampled.messages,cut_m3=earth.table.total_cut_volume,fill_m3=earth.table.total_fill_volume,
        profiles_only_sections=len(profiles.sections))
    (OUT/'real_profiles.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Real JD3 profiles:',result['earthworks_sections'],result['profiles_present'],
          'sample seconds:',sample_seconds,flush=True)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    inputs = ROOT/'_DATA/real_test/2026.07'
    with (OUT/'imports.jsonl').open('w',encoding='utf-8') as output:
        for i,path in enumerate(sorted(inputs.glob('*.xml'))):
            print('Reading variant A:',path.name,flush=True)
            started = perf_counter()
            mesh,digest = read_mesh(path,0)
            seconds = perf_counter()-started
            data = dict(file=path.name,bytes=path.stat().st_size,seconds=seconds,
                        points=len(mesh.points),faces=len(mesh.faces),
                        import_messages=import_messages(mesh.notes),sha256=digest[0])
            output.write(json.dumps(data,ensure_ascii=False)+'\n');output.flush()
            print('Imported:',path.name,len(mesh.faces),'faces;',round(seconds,3),'s',flush=True)
            if i == 0:
                real_profiles(mesh,path,digest)
            del mesh
            gc.collect()
    # Compare identical valid geometry, both with the same before/after hashes.
    # One run each, warm OS caches; this is not a general throughput guarantee.
    path = inputs/'Mesh_2026_07_06-15_40_11_edit.xml'
    timings = []
    for mode in ('strict','optional'):
        gc.collect()
        started = perf_counter()
        before = fingerprint(path)
        mesh = landxml.load(path) if mode == 'strict' else landxml.load_optional(path)
        assert fingerprint(path) == before
        timings.append(dict(mode=mode,seconds=perf_counter()-started,points=len(mesh.points),faces=len(mesh.faces)))
        del mesh
    (OUT/'reader_timings.json').write_text(json.dumps(dict(file=path.name,runs=timings,
        scope='n=1 each, warm caches, includes two SHA-256 reads; excludes GUI catalogue and profile sampling'),indent=2),encoding='utf-8')
    print('Reader comparison:',timings,flush=True)


if __name__ == '__main__':
    main()
