"""Versioned .obmiar container, independent of GUI and LandXML parsing.

Single original cross-section snapshot; no CAD importer or revision manager.
All archive access is bounded and in memory; no member is extracted to disk.
"""
from dataclasses import dataclass, replace
from hashlib import sha256
import os
from pathlib import Path, PureWindowsPath
import stat
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile
from zlib import error as DecompressionError

from .earthworks_snapshot import EarthworksSnapshot, ProfilesSnapshot
from ._snapshot_codec import (
    ProjectError, UnsupportedProjectVersion, encode_snapshot, decode_snapshot,
    parse_json, json_bytes, digest_ok,
)


FORMAT = 'obMIARownia.obmiar'
FORMAT_VERSION = 1
SNAPSHOT_PATH = 'snapshots/result.json'
MAX_MEMBERS = 512
MAX_MANIFEST_BYTES = 1_048_576
MAX_SNAPSHOT_BYTES = 134_217_728
MAX_ATTACHMENT_BYTES = 536_870_912
MAX_TOTAL_BYTES = 2_147_483_648


@dataclass(frozen=True)
class EmbeddedFile:
    file_id: str
    member: str
    sha256: str
    size_bytes: int
    available: bool
    error: str | None = None


@dataclass(frozen=True)
class SourceState:
    file_id: str | None
    roles: tuple[str, ...]
    external_path: Path | None
    external_status: str  # matching / changed / missing / unverified / not_checked / unrecorded / unreadable
    embedded_status: str  # available / damaged / not_included
    usable_copy: str | None  # external / embedded / None


@dataclass(frozen=True)
class LoadedProject:
    path: Path
    snapshot: EarthworksSnapshot | ProfilesSnapshot
    attachments: tuple[EmbeddedFile, ...]
    sources: tuple[SourceState, ...]
    warnings: tuple[str, ...]

    def read_attachment(self, file_id):
        """Return verified bytes, never extract or run an XML/DXF attachment."""
        item = next((a for a in self.attachments if a.file_id == file_id), None)
        if item is None or not item.available:
            raise ProjectError(f'Załącznik {file_id} jest niedostępny.')
        try:
            with ZipFile(self.path) as archive:
                _inventory(archive)
                return _verified(archive, item.member, item.sha256, item.size_bytes, MAX_ATTACHMENT_BYTES)
        except (OSError, BadZipFile, RuntimeError) as exc:
            raise ProjectError(f'Nie można odczytać załącznika {file_id}: {exc}') from exc


def _safe_member(name):
    return (bool(name) and '\\' not in name and '\x00' not in name and ':' not in name
            and not PureWindowsPath(name).drive and not name.startswith('/')
            and all(part not in ('', '.', '..') for part in name.split('/')))


def _inventory(archive):
    infos = archive.infolist()
    if len(infos) > MAX_MEMBERS:
        raise ProjectError('Zbyt wiele elementów archiwum.')
    names = set()
    total = 0
    for info in infos:
        if not _safe_member(info.filename) or info.filename in names:
            raise ProjectError(f'Niebezpieczna lub powtórzona ścieżka archiwum: {info.filename!r}.')
        if stat.S_ISLNK(info.external_attr >> 16) or info.flag_bits & 1:
            raise ProjectError('Dowiązania i szyfrowane elementy archiwum są niedozwolone.')
        if info.compress_type not in (0, ZIP_DEFLATED):
            raise ProjectError('Nieobsługiwana kompresja archiwum.')
        names.add(info.filename)
        total += info.file_size
        if info.file_size > MAX_ATTACHMENT_BYTES or total > MAX_TOTAL_BYTES:
            raise ProjectError('Przekroczony limit wielkości archiwum.')
    return names


def _read(archive, name, limit):
    try:
        info = archive.getinfo(name)
        if info.file_size > limit:
            raise ProjectError(f'Element {name} przekracza limit rozmiaru.')
        with archive.open(info) as stream:
            raw = stream.read(limit+1)
        if len(raw) > limit or len(raw) != info.file_size:
            raise ProjectError(f'Nieprawidłowy rozmiar elementu {name}.')
        return raw
    except (KeyError, BadZipFile, RuntimeError, EOFError, OSError, DecompressionError) as exc:
        raise ProjectError(f'Brak lub uszkodzenie elementu {name}: {exc}') from exc


def _verified(archive, name, digest, size, limit):
    raw = _read(archive, name, limit)
    if len(raw) != size or sha256(raw).hexdigest() != digest:
        raise ProjectError(f'Niezgodny hash lub rozmiar elementu {name}.')
    return raw


def _entry(entry, *, snapshot=False):
    expected = {'path','sha256','size_bytes'} if snapshot else {'file_id','path','sha256','size_bytes'}
    if type(entry) is not dict or set(entry) != expected:
        raise ProjectError('Nieprawidłowy indeks elementu archiwum.')
    if (type(entry['path']) is not str or not _safe_member(entry['path'])
            or not digest_ok(entry['sha256']) or type(entry['size_bytes']) is not int
            or entry['size_bytes'] < 0):
        raise ProjectError('Nieprawidłowa ścieżka, hash lub rozmiar w manifeście.')
    if snapshot and entry['path'] != SNAPSHOT_PATH:
        raise ProjectError('Nieznana lokalizacja wymaganego snapshotu.')
    if not snapshot and entry['path'] != 'attachments/'+entry['sha256']:
        raise ProjectError('Nieprawidłowa lokalizacja załącznika.')


def _manifest(archive):
    names = _inventory(archive)
    manifest = parse_json(_read(archive, 'manifest.json', MAX_MANIFEST_BYTES))
    if type(manifest) is not dict or manifest.get('format') != FORMAT:
        raise ProjectError('To nie jest projekt obMIARowni.')
    if type(manifest.get('version')) is not int or manifest['version'] != FORMAT_VERSION:
        raise UnsupportedProjectVersion(f'Nieobsługiwana wersja projektu: {manifest.get("version")!r}.')
    if set(manifest) != {'format','version','module','snapshot_id','snapshot','attachments'}:
        raise ProjectError('Nieprawidłowe pola manifestu.')
    if manifest['module'] != 'cross_sections' or type(manifest['snapshot_id']) is not str:
        raise ProjectError('Nieobsługiwany moduł projektu.')
    _entry(manifest['snapshot'], snapshot=True)
    if type(manifest['attachments']) is not list:
        raise ProjectError('Nieprawidłowa lista załączników.')
    ids = set()
    allowed = {'manifest.json', SNAPSHOT_PATH}
    for item in manifest['attachments']:
        _entry(item)
        if type(item['file_id']) is not str or item['file_id'] in ids:
            raise ProjectError('Powtórzony lub nieprawidłowy identyfikator załącznika.')
        ids.add(item['file_id']); allowed.add(item['path'])
    if names - allowed:
        raise ProjectError('Archiwum zawiera elementy spoza manifestu.')
    return manifest


def _external_path(base, hint):
    if hint is None:
        return None
    # Windows hints are also readable on POSIX. Absolute paths are rejected
    # by the snapshot schema. '..' is allowed ONLY for external source hints.
    # Lexical normalization avoids following external symlinks when source
    # checking is disabled. A broken external location must not break results.
    return Path(os.path.abspath(base/Path(hint.replace('\\','/'))))


def _file_fingerprint(path):
    digest, size = sha256(), 0
    with path.open('rb') as stream:
        while chunk := stream.read(1024*1024):
            digest.update(chunk); size += len(chunk)
    return digest.hexdigest(), size


def _sources(snapshot, base, attachments, check):
    files = {f.file_id:f for f in snapshot.inputs.files}
    embedded = {a.file_id:a for a in attachments}
    roles = {}
    for s in snapshot.inputs.selections:
        roles.setdefault(s.file_id, []).append(s.role)
    for model in snapshot.additional_models:
        roles.setdefault(model.file_id,[]).append(f'additional_{model.number:02d}')
    states = []
    for file_id, selected_roles in roles.items():
        f = files.get(file_id)
        path = _external_path(base, f.relative_path) if f else None
        status = 'not_checked'
        if f is None:
            status = 'unrecorded'
        elif check:
            try:
                if path is None or not path.is_file():
                    status = 'missing'
                elif f.sha256 is None:
                    status = 'unverified'
                else:
                    digest, size = _file_fingerprint(path)
                    status = 'matching' if digest == f.sha256 and (f.size_bytes is None or size == f.size_bytes) else 'changed'
            except OSError:
                status = 'unreadable'
        a = embedded.get(file_id)
        stored = 'not_included' if a is None else 'available' if a.available else 'damaged'
        usable = 'external' if status == 'matching' else 'embedded' if stored == 'available' else None
        states.append(SourceState(file_id, tuple(selected_roles), path, status, stored, usable))
    return tuple(states)


def load_project(path, *, check_sources=True):
    """Load stored results; optional binary fingerprint checks NEVER parse XML."""
    path = Path(path).resolve()
    try:
        with ZipFile(path) as archive:
            manifest = _manifest(archive)
            item = manifest['snapshot']
            snapshot = decode_snapshot(_verified(archive,item['path'],item['sha256'],item['size_bytes'],MAX_SNAPSHOT_BYTES))
            if snapshot.snapshot_id != manifest['snapshot_id']:
                raise ProjectError('Snapshot nie zgadza się z manifestem.')
            files = {f.file_id:f for f in snapshot.inputs.files}
            attachments, warnings = [], []
            role_ids = {s.file_id for s in snapshot.inputs.selections} | {a.file_id for a in snapshot.inputs.attachments} | {m.file_id for m in snapshot.additional_models}
            for item in manifest['attachments']:
                f = files.get(item['file_id'])
                if (f is None or f.file_id not in role_ids or f.sha256 != item['sha256']
                        or (f.size_bytes is not None and f.size_bytes != item['size_bytes'])):
                    raise ProjectError('Załącznik nie odpowiada odwołaniu źródłowemu.')
                available, error = True, None
                try:
                    _verified(archive,item['path'],item['sha256'],item['size_bytes'],MAX_ATTACHMENT_BYTES)
                except ProjectError as exc:
                    available, error = False, str(exc)
                    warnings.append(f'Załącznik {f.original_name} niedostępny: {exc}')
                attachments.append(EmbeddedFile(f.file_id,item['path'],item['sha256'],item['size_bytes'],available,error))
        states = _sources(snapshot,path.parent,attachments,check_sources)
        for f in files.values():
            if f.relative_path is None:
                warnings.append(f'Brak zewnętrznej lokalizacji {f.original_name}; do użycia pliku zewnętrznego wskaż go ponownie.')
        return LoadedProject(path,snapshot,tuple(attachments),states,tuple(warnings))
    except ProjectError:
        raise
    except (OSError, BadZipFile, RuntimeError, EOFError, ValueError) as exc:
        raise ProjectError(f'Nie można odczytać projektu {path.name}: {exc}') from exc


def _relative(path, base):
    try:
        return Path(os.path.relpath(path,base)).as_posix()
    except ValueError:
        # E.g. D: source and C: project. Never store a new absolute fallback.
        return None


def _payload(file, external, previous, prefer_embedded=False):
    if file.sha256 is None:
        raise ProjectError(f'Nie zapisano fingerprintu pliku {file.original_name}; nie można go dołączyć.')
    if prefer_embedded and previous is not None:
        item = next((a for a in previous.attachments if a.file_id == file.file_id and a.available), None)
        if item is not None:
            raw = previous.read_attachment(file.file_id)
            if sha256(raw).hexdigest() != file.sha256 or (file.size_bytes is not None and len(raw) != file.size_bytes):
                raise ProjectError('Kopia archiwalna nie odpowiada snapshotowi.')
            return raw
    if external is not None and external.is_file():
        try:
            if external.stat().st_size > MAX_ATTACHMENT_BYTES:
                raise ProjectError('Załącznik przekracza limit rozmiaru.')
            with external.open('rb') as stream:
                raw = stream.read(MAX_ATTACHMENT_BYTES+1)
        except OSError as exc:
            raise ProjectError(f'Nie można dołączyć {file.original_name}: {exc}') from exc
        if len(raw) > MAX_ATTACHMENT_BYTES or sha256(raw).hexdigest() != file.sha256 or (
                file.size_bytes is not None and len(raw) != file.size_bytes):
            raise ProjectError(f'Źródło zmienione: {file.original_name}; nie dołączono go do dawnego wyniku.')
        return raw
    if previous is not None:
        # Save As can retain an embedded copy when external sources are gone.
        raw = previous.read_attachment(file.file_id)
        if sha256(raw).hexdigest() == file.sha256 and (file.size_bytes is None or len(raw) == file.size_bytes):
            return raw
    raise ProjectError(f'Brak pliku do dołączenia: {file.original_name}.')


def _guard_existing(path, overwrite):
    if not path.exists():
        return None
    if not overwrite:
        raise FileExistsError(f'Projekt już istnieje: {path}')
    try:
        with ZipFile(path) as archive:
            manifest = _manifest(archive)
            item = manifest['snapshot']
            # A known container version may still hold a newer model schema.
            # Never replace an unsupported or damaged required snapshot.
            decode_snapshot(_verified(archive,item['path'],item['sha256'],item['size_bytes'],MAX_SNAPSHOT_BYTES))
    except (BadZipFile, OSError) as exc:
        raise ProjectError('Nie zastąpiono nierozpoznanego lub uszkodzonego pliku docelowego.') from exc
    info = path.stat()
    return info.st_size, info.st_mtime_ns


def save_project(path, result, *, include_sources=False, include_cad=False,
                 file_paths=None, source_base_dir=None, overwrite=False, prefer_embedded=False):
    """Atomically save a snapshot or LoadedProject, rebasing external hints.

    For a new snapshot, relative source hints use source_base_dir (default:
    target directory). For LoadedProject, default base is its old directory.
    file_paths maps recorded file IDs to explicitly supplied physical paths.
    """
    path = Path(path).resolve()
    if path.suffix.lower() != '.obmiar':
        raise ProjectError('Plik projektu musi mieć rozszerzenie .obmiar.')
    previous = result if isinstance(result,LoadedProject) else None
    snapshot = previous.snapshot if previous else result
    if type(snapshot) not in (EarthworksSnapshot,ProfilesSnapshot):
        raise ProjectError('Wymagany wynik przekrojów lub LoadedProject.')
    encode_snapshot(snapshot)  # Validate even when no attachments are selected.
    initial = _guard_existing(path,overwrite)
    base = Path(source_base_dir).resolve() if source_base_dir is not None else previous.path.parent if previous else path.parent
    files = {f.file_id:f for f in snapshot.inputs.files}
    supplied = file_paths or {}
    if set(supplied)-set(files):
        raise ProjectError('Lokalizacja dotyczy nieznanego identyfikatora pliku.')
    physical = {f.file_id:Path(supplied[f.file_id]).resolve() if f.file_id in supplied
                else _external_path(base,f.relative_path) for f in files.values()}
    rebased = tuple(replace(f,relative_path=_relative(physical[f.file_id],path.parent)
                           if physical[f.file_id] is not None else None) for f in files.values())
    snapshot = replace(snapshot,inputs=replace(snapshot.inputs,files=rebased))
    chosen = set()
    if include_sources:
        if any(s.file_id is None for s in snapshot.inputs.selections):
            raise ProjectError('Nie zapisano plików wszystkich źródeł; uzupełnij SnapshotContext.')
        chosen.update(s.file_id for s in snapshot.inputs.selections)
        chosen.update(m.file_id for m in snapshot.additional_models)
        chosen.update(a.file_id for a in snapshot.inputs.attachments if a.role == 'source_landxml')
    if include_cad:
        chosen.update(a.file_id for a in snapshot.inputs.attachments if a.role.startswith('cad_'))
    if len(chosen)+2 > MAX_MEMBERS:
        raise ProjectError('Zbyt wiele załączników projektu.')
    payloads, entries = {}, []
    payload_size = 0
    for file_id in sorted(chosen):
        f = files[file_id]
        raw = _payload(f,physical[file_id],previous,prefer_embedded)
        member = 'attachments/'+f.sha256
        if member not in payloads:
            payload_size += len(raw)
            if payload_size > MAX_TOTAL_BYTES:
                raise ProjectError('Załączniki przekraczają limit rozmiaru projektu.')
        payloads[member] = raw
        entries.append(dict(file_id=file_id,path=member,sha256=f.sha256,size_bytes=len(raw)))
    raw_snapshot = encode_snapshot(snapshot)
    if len(raw_snapshot) > MAX_SNAPSHOT_BYTES:
        raise ProjectError('Snapshot przekracza limit rozmiaru.')
    manifest = dict(format=FORMAT,version=FORMAT_VERSION,module='cross_sections',snapshot_id=snapshot.snapshot_id,
        snapshot=dict(path=SNAPSHOT_PATH,sha256=sha256(raw_snapshot).hexdigest(),size_bytes=len(raw_snapshot)),attachments=entries)
    raw_manifest = json_bytes(manifest)
    if len(raw_manifest) > MAX_MANIFEST_BYTES or len(payloads)+2 > MAX_MEMBERS or (
            len(raw_snapshot)+len(raw_manifest)+sum(map(len,payloads.values())) > MAX_TOTAL_BYTES):
        raise ProjectError('Projekt przekracza limit rozmiaru lub liczby elementów.')
    temporary = None
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        fd, name = tempfile.mkstemp(prefix='.obmiar-',suffix='.tmp',dir=path.parent)
        temporary = Path(name)
        os.close(fd)
        with ZipFile(temporary,'w',compression=ZIP_DEFLATED) as archive:
            archive.writestr('manifest.json',raw_manifest)
            archive.writestr(SNAPSHOT_PATH,raw_snapshot)
            for member, raw in payloads.items():
                archive.writestr(member,raw)
        with temporary.open('r+b') as stream:
            stream.flush(); os.fsync(stream.fileno())
        verified = load_project(temporary,check_sources=False)
        if verified.snapshot != snapshot or any(not a.available for a in verified.attachments):
            raise ProjectError('Weryfikacja nowego projektu nie powiodła się.')
        ready = LoadedProject(path,verified.snapshot,verified.attachments,
            _sources(verified.snapshot,path.parent,verified.attachments,False),verified.warnings)
        current = _guard_existing(path,overwrite)
        if current != initial:
            raise ProjectError('Plik docelowy zmienił się podczas zapisu; nie zastąpiono go.')
        os.replace(temporary,path)
        temporary = None
        return ready
    except ProjectError:
        raise
    except (OSError, BadZipFile, RuntimeError) as exc:
        raise ProjectError(f'Nie można zapisać projektu {path.name}; poprzedni plik pozostawiono: {exc}') from exc
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
