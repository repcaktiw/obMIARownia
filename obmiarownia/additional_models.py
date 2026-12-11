"""Independent LandXML visualization profiles; never inputs to earthworks math."""
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from . import __version__, landxml
from .alignment import load_alignment
from .cross_section_ui import number
from .earthworks_snapshot import (AdditionalModel, FileReference, AttachmentReference,
    ProfilesSnapshot, ProfileSection, SavedAxis, SavedSettings, SnapshotContext,
    SourceSelection, BoundaryProvenance, SectionOptions, _axis_segment)
from .stationing import generate_sections
from .terrain_profile import intersect_optional_tin
from .optional_profile import conflict_gaps

PALETTE = ('#9B59B6', '#D14D8B', '#4B9B50', '#D64545', '#6D72D8',
           '#8A8F32', '#B8860B', '#248B85', '#A66A3F', '#995A87')


def model_label(model):
    return f'{model.number:02d}. {model.name}'


def import_messages(messages):
    """Persistent import diagnostics use the existing v2 messages field."""
    return tuple(m for m in messages if m.startswith(landxml.OPTIONAL_IMPORT_PREFIX))


def section_window(snapshot, section):
    if isinstance(snapshot, ProfilesSnapshot):
        return snapshot.settings.t_range
    comp = section.comparison
    ranges = comp.measurement_ranges if comp else tuple(
        (f.t_start,f.t_end) for f in section.measurement_profile.fragments
    ) if section.measurement_profile else ()
    return (ranges[0][0],ranges[-1][1]) if ranges else ()


def sample_model(model, mesh, snapshot):
    profiles, messages = [], list(import_messages(mesh.notes))
    for section in snapshot.sections:
        try:
            window = section_window(snapshot,section)
            if window == ():
                profiles.append(None)
                messages.append(f'{section.station!r} m: brak zakresu gotowego przekroju pomiaru')
                continue
            profile = intersect_optional_tin(mesh,section.geometry_frame,t_range=window)
            profiles.append(profile)
            if not profile.fragments and not profile.isolated_points and not conflict_gaps(profile):
                messages.append(f'{section.station!r} m: brak pokrycia')
            messages.extend(f'{model_label(model)}, {section.station!r} m: {n.message}' for n in profile.notices)
        except Exception as error:
            profiles.append(None)
            messages.append(f'{section.station!r} m: {error}')
    return replace(model,profiles=tuple(profiles),messages=tuple(messages))


def read_mesh(path, index, expected=None):
    from .project_session import fingerprint
    before = fingerprint(path)
    if expected is not None and before != (expected.sha256,expected.size_bytes):
        raise ValueError('XML zmieniony; ponownie dodaj model z aktualnego pliku.')
    mesh = landxml.load_optional(path,index)
    if mesh.unit not in ('meter','metre','m'):
        raise ValueError('Dodatkowy model musi mieć jawne jednostki w metrach.')
    if fingerprint(path) != before:
        raise ValueError('XML zmienił się podczas odczytu. Wczytaj ponownie.')
    return mesh,before


def load_additional(path, index, number_value, snapshot=None):
    path = Path(path).resolve()
    mesh, digest = read_mesh(path,index)
    file = FileReference(str(uuid4()),path.name,None,*digest)
    model = AdditionalModel(number_value,mesh.name,PALETTE[(number_value-1)%len(PALETTE)],
                            True,file.file_id,index,mesh.name,messages=import_messages(mesh.notes))
    if snapshot is not None:
        model = sample_model(model,mesh,snapshot)
    return model,file,str(path)


def attach_models(snapshot, models, files, next_number, options=None):
    """Retain base records exactly; only add source metadata and optional lines."""
    old_ids = {m.file_id for m in getattr(snapshot,'additional_models',())}
    base_ids = {s.file_id for s in snapshot.inputs.selections}
    keep = old_ids-base_ids
    inputs = replace(snapshot.inputs,
        files=tuple(f for f in snapshot.inputs.files if f.file_id not in keep),
        attachments=tuple(a for a in snapshot.inputs.attachments if a.file_id not in keep))
    by_id = {f.file_id:f for f in inputs.files}
    by_id.update((f.file_id,f) for f in files if f.file_id in {m.file_id for m in models})
    attachments = list(inputs.attachments)
    existing = {a.file_id for a in attachments if a.role == 'source_landxml'}
    attachments.extend(AttachmentReference(file_id,'source_landxml')
                       for file_id in dict.fromkeys(m.file_id for m in models) if file_id not in existing)
    inputs = replace(inputs,files=tuple(by_id.values()),attachments=tuple(attachments))
    return replace(snapshot,schema_version=2,inputs=inputs,additional_models=tuple(models),
                   next_model_number=next_number,options=options or snapshot.options or SectionOptions('range','range' if snapshot.settings.t_range is not None else 'models'))


def regenerate_models(snapshot, models, files, paths, next_number, options, *, require_source=False):
    sampled, loaded = [], 0
    by_id = {f.file_id:f for f in files}
    for model in models:
        try:
            path = paths.get(model.file_id)
            if path is None:
                raise ValueError('Brak zgodnego XML. Wskaż źródło ponownie, dodając model.')
            mesh,_ = read_mesh(path,model.surface_index,by_id[model.file_id])
            sampled_model = sample_model(model,mesh,snapshot)
            sampled.append(sampled_model)
            loaded += any(p is not None for p in sampled_model.profiles)
        except Exception as error:
            sampled.append(replace(model,profiles=(),messages=(*import_messages(model.messages),str(error))))
    if require_source and not loaded:
        raise ValueError('Generowanie wymaga co najmniej jednej poprawnej powierzchni dodatkowej.\n'+
                         '\n'.join(model_label(m)+': '+'; '.join(m.messages) for m in sampled))
    return attach_models(snapshot,sampled,files,next_number,options)


def generate_profiles(request, models, files, paths, next_number, options):
    """Axis + TIN intersections only: no comparison, sampling search or volumes."""
    from .project_session import fingerprint
    started = perf_counter()
    path = Path(request.axis_path).resolve()
    before = fingerprint(path)
    axis = load_alignment(path,index=request.axis_index)
    if fingerprint(path) != before:
        raise ValueError('Plik osi zmienił się podczas odczytu.')
    start = number(request.start,'Początek kilometrażu') if options.chainage == 'range' and request.start.strip() else axis.info.station_start
    end = number(request.end,'Koniec kilometrażu') if options.chainage == 'range' and request.end.strip() else axis.station_end
    step = number(request.step,'Krok przekrojów')
    window = None
    if options.width == 'range':
        window = (number(request.t_min,'Lewy domiar'),number(request.t_max,'Prawy domiar'))
        if window[0] >= window[1]: raise ValueError('Prawy domiar musi być większy od lewego.')
    layout = generate_sections(axis,start,end,step,mode=request.mode,include_vertices=request.include_vertices)
    file = FileReference(str(uuid4()),path.name,None,*before)
    boundaries = tuple(BoundaryProvenance(value,'user' if text.strip() else 'axis',source,text or None)
        for value,text,source in ((start,request.start,axis.info.station_start),(end,request.end,axis.station_end)))
    context = SnapshotContext(*boundaries,(file,),
        (SourceSelection('axis',file.file_id,request.axis_index,axis.info.name),),
        (AttachmentReference(file.file_id,'source_landxml'),))
    saved_axis = SavedAxis(axis.info,tuple(_axis_segment(s,{}) for s in axis.segments),axis.notices,axis.station_end)
    snapshot = ProfilesSnapshot(2,'cross_sections',str(uuid4()),__version__,
        SavedSettings(start,end,step,request.mode,request.include_vertices,window,None),context,saved_axis,
        tuple(ProfileSection(f) for f in layout.sections),layout,(),next_number,options,0.0)
    snapshot = regenerate_models(snapshot,models,files,paths,next_number,options,require_source=True)
    return replace(snapshot,elapsed_seconds=perf_counter()-started),{file.file_id:str(path)}


def visible_profiles(models, index):
    for model in models:
        if model.visible and index is not None and 0 <= index < len(model.profiles):
            profile = model.profiles[index]
            if profile is not None:
                yield model,profile


def profile_status(snapshot, index):
    count = sum(bool(m.profiles[index] and (m.profiles[index].fragments or m.profiles[index].isolated_points))
                for m in snapshot.additional_models if index < len(m.profiles))
    conflicts = sum(bool(conflict_gaps(m.profiles[index])) for m in snapshot.additional_models
                    if index<len(m.profiles) and m.profiles[index] is not None)
    return f'Profile dostępne: {count}/{len(snapshot.additional_models)}'+(
        f'; konflikt wysokości: {conflicts}' if conflicts else '')
