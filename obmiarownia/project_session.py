"""Project session and worker operations; no widgets, engine changes or revisions."""
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from .cross_section_ui import prepare_sections
from .earthworks_snapshot import (
    snapshot_from_run, SnapshotContext, BoundaryProvenance, FileReference,
    SourceSelection, AttachmentReference,
)
from .project_file import LoadedProject, ProjectError, save_project, load_project


@dataclass(frozen=True)
class SaveOptions:
    sources: bool = False
    cad: bool = False
    cad_paths: tuple[str, ...] = ()


def fingerprint(path):
    digest, size = sha256(), 0
    with Path(path).open('rb') as stream:
        while chunk := stream.read(1024*1024):
            digest.update(chunk); size += len(chunk)
    return digest.hexdigest(), size


def prepare_project(request):
    """Capture hashes around actual XML reads, never invent them at save time."""
    paths = {role:Path(getattr(request,role+'_path')).resolve() for role in ('axis','measurement','reference')}
    before = {p:fingerprint(p) for p in set(paths.values())}
    prepared = prepare_sections(request)
    if any(fingerprint(p) != value for p,value in before.items()):
        raise ProjectError('Plik źródłowy zmienił się podczas odczytu. Wczytaj dane ponownie.')
    files = {p:FileReference(str(uuid4()),p.name,None,*value) for p,value in before.items()}
    selections = tuple(SourceSelection(role,files[p].file_id,getattr(request,role+'_index'),
        prepared.axis.info.name if role == 'axis' else getattr(prepared,role).name) for role,p in paths.items())
    boundaries = tuple(BoundaryProvenance(prepared.settings[key],
        'user' if getattr(request,key).strip() else 'axis', source,
        getattr(request,key) or None) for key,source in (
            ('start',prepared.axis.info.station_start),('end',prepared.axis.station_end)))
    context = SnapshotContext(*boundaries,tuple(files.values()),selections,
        tuple(AttachmentReference(f.file_id,'source_landxml') for f in files.values()))
    return prepared,context,{f.file_id:str(p) for p,f in files.items()}


def calculate_project(prepared, context):
    run = prepared.calculate()
    return run,snapshot_from_run(run,context=context)


def save_session(path, snapshot, previous, paths, options, *, overwrite):
    """Preserve archived bytes unless the user explicitly changes group options."""
    files, attachments = list(snapshot.inputs.files),list(snapshot.inputs.attachments)
    known = {f.file_id for f in files}
    physical = {key:value for key,value in paths.items() if key in known}
    for path_cad in dict.fromkeys(options.cad_paths if options.cad else ()):
        p = Path(path_cad).resolve()
        digest,size = fingerprint(p)
        f = FileReference(str(uuid4()),p.name,None,digest,size)
        files.append(f); attachments.append(AttachmentReference(f.file_id,'cad_edited',snapshot.snapshot_id))
        physical[f.file_id] = str(p)
    snapshot = replace(snapshot,inputs=replace(snapshot.inputs,files=tuple(files),attachments=tuple(attachments)))
    source = replace(previous,snapshot=snapshot) if previous is not None else snapshot
    saved = save_project(path,source,include_sources=options.sources,include_cad=options.cad,
        file_paths=physical,overwrite=overwrite,prefer_embedded=True)
    # Refresh the user-facing source state in this same worker, no XML parser.
    return load_project(saved.path)


class ProjectSession:
    def __init__(self):
        self.generation = 0
        self.revision = 0
        self.snapshot = None
        self.loaded = None
        self.paths = {}
        self.dirty = False
        self.draft = False
        self.options = SaveOptions()
        self.models = ()
        self.model_files = ()
        self.next_model_number = 1

    @property
    def token(self):
        return self.generation,self.revision

    @property
    def can_save(self):
        return self.snapshot is not None and not self.draft

    @property
    def path(self):
        return self.loaded.path if self.loaded else None

    def new(self):
        self.generation += 1; self.revision += 1
        self.snapshot = self.loaded = None
        self.paths = {}; self.dirty = self.draft = False
        self.options = SaveOptions()
        self.models = ()
        self.model_files = ()
        self.next_model_number = 1

    def changed(self):
        self.revision += 1
        self.dirty = self.draft = True

    def calculated(self, snapshot, paths, token):
        if token != self.token:return False
        self.new()
        known = {f.file_id for f in snapshot.inputs.files}
        self.snapshot,self.paths,self.dirty = snapshot,{k:v for k,v in paths.items() if k in known},True
        self.sync_models(snapshot)
        return True

    def sync_models(self, snapshot):
        self.models = snapshot.additional_models
        self.next_model_number = snapshot.next_model_number
        ids = {m.file_id for m in self.models}
        self.model_files = tuple(f for f in snapshot.inputs.files if f.file_id in ids)

    def models_changed(self, models, files, paths=None):
        from .additional_models import attach_models
        old_ids = {f.file_id for f in self.model_files}
        ids = {m.file_id for m in models}
        self.models,self.model_files = tuple(models),tuple(f for f in files if f.file_id in ids)
        base_ids = {s.file_id for s in self.snapshot.inputs.selections} if self.snapshot else set()
        for file_id in old_ids-ids-base_ids:self.paths.pop(file_id,None)
        if paths: self.paths.update(paths)
        if self.snapshot is not None and not self.draft:
            self.snapshot = attach_models(self.snapshot,self.models,self.model_files,self.next_model_number)
        self.revision += 1
        self.dirty = True

    def physical_paths(self):
        paths = dict(self.paths)
        if self.loaded is not None:
            for f in self.loaded.snapshot.inputs.files:
                if f.relative_path and f.file_id not in paths:
                    paths[f.file_id] = str(self.loaded.path.parent / f.relative_path)
        return paths

    def opened(self, document, token):
        if token != self.token:return False
        self.new()
        self.loaded,self.snapshot = document,document.snapshot
        self.sync_models(document.snapshot)
        xml = {s.file_id for s in document.snapshot.inputs.selections} | {m.file_id for m in self.models}
        cad = {a.file_id for a in document.snapshot.inputs.attachments if a.role.startswith('cad_')}
        ids = {a.file_id for a in document.attachments}  # include damaged too: never silently drop
        self.options = SaveOptions(bool(ids & xml),bool(ids & cad))
        return True

    def saved(self, document, options, token):
        if token != self.token:return False
        self.loaded,self.snapshot = document,document.snapshot
        self.sync_models(document.snapshot)
        self.options = SaveOptions(options.sources,options.cad)
        self.paths = {}  # saved relative hints now belong to document.path.parent
        self.dirty = False
        self.revision += 1
        return True

    def label(self):
        name = self.path.name if self.path else 'Nowy projekt przekrojów'
        state = 'ustawienia zmienione — wygeneruj lub oblicz ponownie' if self.draft else (
            ('niezapisane ustawienia' if self.dirty else 'brak wyniku') if self.snapshot is None else
            'niezapisany wynik' if self.dirty else 'zapisany wynik')
        return f'{name}{" *" if self.dirty else ""} · {state}'


def source_description(document):
    names = {'matching':'zgodne','changed':'ZMIENIONE — nie użyto do przeliczenia',
        'missing':'brakujące','unreadable':'niedostępne','unverified':'niesprawdzone — brak fingerprintu',
        'unrecorded':'niesprawdzone — brak odwołania','not_checked':'niesprawdzone'}
    roles = {'axis':'oś','measurement':'pomiar','reference':'odniesienie'}
    lines = []
    for s in document.sources:
        text = ', '.join(roles.get(r,r.replace('additional_', 'model dodatkowy ')) for r in s.roles)+': '+names[s.external_status]
        if s.embedded_status == 'available':text += '; zgodna kopia w projekcie'
        elif s.embedded_status == 'damaged':text += '; kopia w projekcie uszkodzona'
        lines.append(text)
    lines.extend(document.warnings)
    lines.append('Bez XML można przeglądać wynik. Przeliczenie wymaga zewnętrznych XML; '
                 'użycie kopii z projektu do przeliczenia nie jest jeszcze podłączone.')
    return '\n'.join(lines)
