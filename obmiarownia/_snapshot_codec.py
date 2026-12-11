"""Closed version-1/2 JSON schemas. No class discovery or executable payloads."""
from dataclasses import fields
from functools import lru_cache
import json
from math import isfinite, fsum, hypot
from pathlib import PureWindowsPath, PurePosixPath
import re
from types import UnionType
from typing import get_args, get_origin, get_type_hints, Literal, Union
from uuid import UUID

from . import earthworks_snapshot as S
from . import alignment as A, terrain_profile as P, profile_comparison as C
from . import profile_sampling as R, stationing as G, earthworks_table as T
from .crs import Declaration
from .landxml import SurfaceInfo
from .earthworks_process import EarthworksIssue


class ProjectError(ValueError):
    """Invalid, damaged or unavailable project; no partially valid result."""


class UnsupportedProjectVersion(ProjectError):
    pass


# These tags are fixed schema names, not imports or arbitrary Python names.
TYPES = {
    'profiles_snapshot': S.ProfilesSnapshot, 'profile_section': S.ProfileSection,
    'additional_model': S.AdditionalModel, 'section_options': S.SectionOptions,
    'snapshot': S.EarthworksSnapshot, 'settings': S.SavedSettings, 'rules': S.SavedRules,
    'axis': S.SavedAxis, 'axis_segment': S.SavedAxisSegment, 'model': S.SavedModelInfo,
    'section': S.SavedSection, 'table': S.SavedTable, 'binding': S.GeometryBinding,
    'context': S.SnapshotContext, 'boundary': S.BoundaryProvenance,
    'file': S.FileReference, 'selection': S.SourceSelection, 'attachment': S.AttachmentReference,
    'metadata': A.MetadataElement, 'units': A.UnitsInfo, 'profile_info': A.ProfileInfo,
    'axis_info': A.AlignmentInfo, 'point_en': A.PointEN, 'read_notice': A.ReadNotice,
    'station_reason': G.StationReason, 'frame': G.SectionFrame, 'layout': G.SectionLayout,
    'section_line': P.SectionLine, 'profile_notice': P.ProfileNotice, 'profile_point': P.ProfilePoint,
    'profile_span': P.ProfileSpan, 'profile_fragment': P.ProfileFragment, 'profile_gap': P.ProfileGap,
    'tin_provenance': P.TinProvenance, 'terrain_profile': P.TerrainProfile,
    'gap_treatment': C.GapTreatment, 'uncompared_range': C.UncomparedRange,
    'compared_span': C.ComparedSpan, 'region': C.EarthworksRegion,
    'reference_extension': C.ReferenceExtension, 'comparison': C.ProfileComparison,
    'sampling_policy': R.SamplingPolicy, 'candidate': R.SamplingCandidate, 'sampling': R.ProfileSampling,
    'diagnostic': T.SectionDiagnostic, 'areas': T.SectionAreas, 'diagnostic_ref': T.SectionDiagnosticRef,
    'interval': T.EarthworksInterval, 'row': T.EarthworksRow, 'issue': EarthworksIssue,
    'crs_declaration': Declaration, 'surface_info': SurfaceInfo,
}
TAGS = {cls: tag for tag, cls in TYPES.items()}


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ProjectError(f'Powtórzony klucz JSON: {key}.')
        result[key] = value
    return result


def parse_json(raw):
    def constant(value):
        raise ProjectError(f'Niedozwolona stała JSON: {value}.')
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs, parse_constant=constant)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ProjectError(f'Nieprawidłowy JSON: {exc}') from exc


def json_bytes(value):
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    except (ValueError, TypeError, RecursionError) as exc:
        raise ProjectError(f'Nie można zapisać JSON: {exc}') from exc


def _encode(value, depth=0):
    if depth > 128:
        raise ProjectError('Zbyt głęboka struktura snapshotu.')
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float:
        if not isfinite(value):
            raise ProjectError('Niedozwolone NaN lub nieskończoność.')
        return value
    if type(value) is tuple:
        return [_encode(v, depth+1) for v in value]
    tag = TAGS.get(type(value))
    if tag is None:
        raise ProjectError(f'Nieobsługiwany typ danych: {type(value).__name__}.')
    names = [f.name for f in fields(value)]
    if type(value) is S.EarthworksSnapshot and value.schema_version == 1:
        _require(not value.additional_models and value.next_model_number == 1 and value.options is None,
                 'Dodatkowe modele wymagają wersji 2 snapshotu.')
        names = [name for name in names if name not in ('additional_models','next_model_number','options')]
    return {'kind': tag, 'data': {name: _encode(getattr(value,name),depth+1) for name in names}}


@lru_cache(maxsize=None)
def _hints(cls):
    # Evaluates annotations from OUR trusted modules, never text from the file.
    return get_type_hints(cls)


def _decode(value, hint, depth=0):
    if depth > 128:
        raise ProjectError('Zbyt głęboka struktura snapshotu.')
    origin, args = get_origin(hint), get_args(hint)
    if origin in (Union, UnionType):
        if len(args) == 2 and type(None) in args:
            if value is None:
                return None
            return _decode(value,next(t for t in args if t is not type(None)),depth+1)
        for variant in args:
            try:
                return _decode(value, variant, depth+1)
            except ProjectError:
                pass
        raise ProjectError('Wartość nie pasuje do dopuszczalnych wariantów pola.')
    if origin is Literal:
        if any(type(value) is type(v) and value == v for v in args):
            return value
    elif origin is tuple:
        if type(value) is not list:
            raise ProjectError('Wymagana tablica JSON.')
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(_decode(v, args[0], depth+1) for v in value)
        if len(args) == len(value):
            return tuple(_decode(v, t, depth+1) for v, t in zip(value, args, strict=True))
    elif hint is type(None):
        if value is None:
            return None
    elif hint is float:
        if type(value) in (float, int):
            try:
                number = float(value)
                if isfinite(number):
                    return number
            except OverflowError:
                pass
    elif hint in (str, bool, int):
        if type(value) is hint:
            return value
    elif hint in TAGS:
        if (type(value) is not dict or set(value) != {'kind', 'data'}
                or value['kind'] != TAGS[hint] or type(value['data']) is not dict):
            raise ProjectError(f'Nieprawidłowy rekord {TAGS[hint]}.')
        if hint in (S.EarthworksSnapshot,S.ProfilesSnapshot):
            version = value['data'].get('schema_version')
            if type(version) is not int or version not in ((1,2) if hint is S.EarthworksSnapshot else (2,)):
                raise UnsupportedProjectVersion('Nieobsługiwana wersja modelu snapshotu.')
            if hint is S.EarthworksSnapshot and version == 1:
                value = dict(value,data=dict(value['data']))
                value['data'].setdefault('additional_models',[])
                value['data'].setdefault('next_model_number',1)
                value['data'].setdefault('options',None)
        if set(value['data']) != {f.name for f in fields(hint)}:
            raise ProjectError(f'Nieprawidłowe pola rekordu {TAGS[hint]}.')
        data = {}
        for f in fields(hint):
            try:
                data[f.name] = _decode(value['data'][f.name], _hints(hint)[f.name], depth+1)
            except ProjectError as exc:
                raise ProjectError(f'{TAGS[hint]}.{f.name}: {exc}') from exc
        record = hint(**{f.name: data[f.name] for f in fields(hint) if f.init})
        # Preserve historical policy values instead of replacing them with new
        # init=False defaults. Field names and types were checked above.
        for f in fields(hint):
            if not f.init:
                object.__setattr__(record, f.name, data[f.name])
        return record
    raise ProjectError('Nieprawidłowy typ lub wartość pola snapshotu.')


def relative_hint(path):
    """External relative hint may use '..'; it is NEVER an archive member."""
    return (path is None or bool(path) and not PureWindowsPath(path).drive
            and not PureWindowsPath(path).root and not PurePosixPath(path).is_absolute()
            and '\x00' not in path)


def digest_ok(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}', value) is not None


def _require(condition, message):
    if not condition:
        raise ProjectError(message)


def validate(snapshot):
    """References and stored-result consistency, never a new TIN calculation."""
    if isinstance(snapshot,S.ProfilesSnapshot):
        validate_profiles(snapshot)
        return
    if snapshot.schema_version not in (1,2) or snapshot.rules.record_version != 1:
        raise UnsupportedProjectVersion('Nieobsługiwana wersja modelu snapshotu lub rekordu reguł.')
    _require((snapshot.rules.offset_convention,snapshot.rules.fill_convention,
              snapshot.rules.balance_convention,snapshot.rules.volume_method) ==
             ('negative_left_positive_right','measurement_above_reference','fill_minus_cut','average_end_areas'),
             'Nieobsługiwana interpretacja zapisanych wyników.')
    try:
        UUID(snapshot.snapshot_id)
        for section in snapshot.sections:
            UUID(section.section_id)
    except ValueError as exc:
        raise ProjectError('Nieprawidłowy UUID snapshotu lub przekroju.') from exc
    sections = snapshot.sections
    _require(bool(sections), 'Brak przekrojów w snapshocie.')
    ids = {s.section_id for s in sections}
    _require(len(ids) == len(sections), 'Powtórzony identyfikator przekroju.')
    _require(tuple(s.frame for s in sections) == snapshot.layout.sections, 'Niezgodny rejestr ramek przekrojów.')
    settings = snapshot.settings
    _require(settings.step > 0 and settings.start < settings.end
             and settings.mode in ('from_start', 'full_chainage'), 'Nieprawidłowe ustawienia zakresu.')
    _require(sections[0].station == settings.start and sections[-1].station == settings.end,
             'Zakres snapshotu nie zgadza się z przekrojami.')
    for index, s in enumerate(sections):
        _require(s.station_text == repr(s.station), 'Niezgodny dokładny kilometraż.')
        _require(index == 0 or sections[index-1].station < s.station, 'Kilometraże nie są ściśle rosnące.')
        expected = s.sampling.selected.frame if s.sampling else s.frame
        _require(s.geometry_frame == expected, 'Niezgodna faktyczna ramka pobrania.')
        if s.sampling:
            _require(s.sampling.original.frame == s.frame and s.sampling.original in s.sampling.candidates
                     and s.sampling.selected in s.sampling.candidates, 'Niezgodni kandydaci profilu zastępczego.')
        for p in (s.measurement_profile, s.reference_profile):
            if p is not None:
                _require(p.frame == s.geometry_frame, 'Profil należy do innej ramki pobrania.')
                _require(all(span.start.t < span.end.t for f in p.fragments for span in f.spans),
                         'Nieprawidłowy odcinek profilu.')
        if s.comparison:
            _require(s.comparison.measurement == s.measurement_profile
                     and s.comparison.reference == s.reference_profile, 'Niezgodne profile porównania.')
            for r in s.comparison.regions:
                _require(r.kind in ('cut', 'fill') and r.area > 0 and len(r.vertices) >= 4
                         and r.vertices[0] == r.vertices[-1], 'Nieprawidłowy zamknięty obszar.')
            for kind in ('cut','fill'):
                _require(getattr(s.comparison,kind+'_area') == fsum(
                    r.area for r in s.comparison.regions if r.kind == kind), 'Niezgodna suma pól obszarów.')
        if s.areas:
            _require(s.areas.station == s.station and s.areas.cut_area >= 0 and s.areas.fill_area >= 0,
                     'Niezgodne pola przekroju.')
            if s.comparison:
                _require((s.areas.cut_area,s.areas.fill_area,s.areas.measurement_missing) ==
                         (s.comparison.cut_area,s.comparison.fill_area,s.comparison.measurement_missing),
                         'Pola nie odpowiadają zapisanej geometrii porównania.')
        _require(s.status in ('valid','measurement_missing','measurement_disconnected','incomplete','error'),
                 'Nieznany status przekroju.')
    files = {f.file_id: f for f in snapshot.inputs.files}
    _require(len(files) == len(snapshot.inputs.files) and all(files), 'Powtórzony lub pusty identyfikator pliku.')
    for f in files.values():
        _require(relative_hint(f.relative_path), 'Nieprawidłowa względna lokalizacja źródła.')
        _require(f.sha256 is None or digest_ok(f.sha256), 'Nieprawidłowy fingerprint źródła.')
        _require(f.size_bytes is None or f.size_bytes >= 0, 'Nieprawidłowy rozmiar źródła.')
    validate_models(snapshot,files)
    selections = snapshot.inputs.selections
    _require(len(selections) == 3 and {s.role for s in selections} == {'axis','measurement','reference'},
             'Niekompletny zestaw ról źródeł.')
    for s in selections:
        _require(s.file_id is None or s.file_id in files, 'Źródło odwołuje się do nieznanego pliku.')
        _require(s.element_index is None or s.element_index >= 0, 'Nieprawidłowy selektor źródła.')
        if s.role == 'axis':
            _require(s.element_index == snapshot.axis.info.index and s.element_name == snapshot.axis.info.name,
                     'Niezgodny selektor osi.')
        else:
            _require(s.element_name == getattr(snapshot, s.role).name, 'Niezgodna nazwa wybranej powierzchni.')
        if s.surface_info:
            _require(s.role != 'axis' and s.element_index == s.surface_info.index
                     and s.element_name == s.surface_info.name, 'Niezgodne metadane selektora.')
    for b, value, axis_value in ((snapshot.inputs.start,settings.start,snapshot.axis.info.station_start),
                                 (snapshot.inputs.end,settings.end,snapshot.axis.station_end)):
        _require(b.value == value and (b.axis_value is None or b.axis_value == axis_value), 'Niezgodna granica zakresu.')
        _require(b.origin != 'axis' or value == axis_value, 'Granica nie odpowiada źródłowej granicy osi.')
    for a in snapshot.inputs.attachments:
        _require(a.file_id in files and (a.snapshot_id is None or a.snapshot_id == snapshot.snapshot_id)
                 and set(a.section_ids) <= ids, 'Załącznik ma nieznane odwołanie.')
    refs = list(snapshot.diagnostics)
    if snapshot.table is not None:
        table = snapshot.table
        _require(len(table.rows) == len(sections), 'Niekompletna tabela wyników.')
        for i, (row, s) in enumerate(zip(table.rows, sections, strict=True)):
            _require(s.areas is not None and not s.issues and (s.comparison is None or s.comparison.complete),
                     'Tabela przedstawia niepełny przekrój jako kompletny.')
            _require(row.source == s.areas and row.station == s.station and row.measurement_missing == s.areas.measurement_missing,
                     'Tabela nie odpowiada polom przekroju.')
            expected = (0,0) if row.measurement_missing else (s.areas.cut_area,s.areas.fill_area)
            _require((row.cut_area,row.fill_area) == expected, 'Niezgodne efektywne pola tabeli.')
            if i == 0:
                _require(row.interval is None, 'Pierwszy wiersz ma fikcyjny odcinek.')
            else:
                interval = row.interval
                _require(interval is not None and interval.station_start == sections[i-1].station
                         and interval.station_end == s.station and interval.distance == s.station-sections[i-1].station,
                         'Niezgodny odcinek tabeli.')
                for kind in ('cut','fill'):
                    first,second = getattr(table.rows[i-1],kind+'_area'),getattr(row,kind+'_area')
                    total = first+second
                    mean = total/2 if isfinite(total) else first/2+second/2
                    _require(getattr(interval,'mean_'+kind+'_area') == mean
                             and getattr(interval,kind+'_volume') == mean*interval.distance,
                             'Niezgodne zapisane pole średnie lub objętość odcinka.')
                refs.extend(interval.diagnostics)
        _require(table.balance == table.total_fill_volume-table.total_cut_volume, 'Niezgodny bilans tabeli.')
        for kind in ('cut','fill'):
            _require(getattr(table,'total_'+kind+'_volume') == fsum(getattr(r.interval,kind+'_volume') for r in table.rows[1:]),
                     'Niezgodna suma objętości.')
    for r in refs:
        _require(0 <= r.section_index < len(sections) and r.station == sections[r.section_index].station,
                 'Diagnostyka odwołuje się do nieznanego przekroju.')


def validate_models(snapshot, files):
    from .additional_models import section_window
    models = snapshot.additional_models
    _require(snapshot.schema_version == 2 or (not models and snapshot.next_model_number == 1 and snapshot.options is None),
             'Dodatkowe modele wymagają wersji 2 snapshotu.')
    _require(snapshot.next_model_number > max((m.number for m in models),default=0), 'Nieprawidłowy licznik modeli.')
    _require(len({m.number for m in models}) == len(models), 'Powtórzony numer modelu.')
    if snapshot.options is not None:
        _require((snapshot.options.width == 'models') == (snapshot.settings.t_range is None), 'Niezgodne ustawienie szerokości.')
        if snapshot.options.chainage == 'whole_axis':
            _require((snapshot.settings.start,snapshot.settings.end) ==
                     (snapshot.axis.info.station_start,snapshot.axis.station_end), 'Niezgodny zakres całej osi.')
    for m in models:
        _require(m.number > 0 and bool(m.name.strip()) and re.fullmatch(r'#[0-9a-fA-F]{6}',m.color), 'Nieprawidłowy opis modelu.')
        _require(m.file_id in files and m.surface_index >= 0, 'Nieprawidłowe źródło dodatkowego modelu.')
        _require(len(m.profiles) in (0,len(snapshot.sections)), 'Niekompletny zestaw dodatkowych profili.')
        for section,profile in zip(snapshot.sections,m.profiles):
            if profile is None: continue
            frame = section.geometry_frame
            # intersect_tin removes the representational residue of a unit
            # normal. Its line can differ from the raw frame by one ULP.
            length = hypot(*frame.normal_en)
            _require(abs(length-1) <= P.UNIT_VECTOR_TOLERANCE, 'Nieprawidłowa normalna przekroju.')
            normal = tuple(v/length for v in frame.normal_en)
            _require(profile.frame == frame and profile.line.center_en == frame.center_en
                     and profile.line.normal_en == normal
                     and profile.requested_range == section_window(snapshot,section), 'Nieaktualna geometria dodatkowego modelu.')
            _require(all(span.origin == 'tin' and span.start.t < span.end.t
                         for fragment in profile.fragments for span in fragment.spans), 'Nieprawidłowy dodatkowy profil.')
            conflicts = [g for g in profile.gaps if g.kind == 'height_conflict']
            _require(bool(conflicts) == (profile.status in ('partial_conflict','height_conflict')),
                     'Nieprawidłowy stan konfliktu dodatkowego profilu.')
            if conflicts:
                lo,hi = profile.evaluated_range
                _require(all(lo<=g.t_start<=g.t_end<=hi for g in conflicts), 'Nieprawidłowy zakres konfliktu wysokości.')
                _require(profile.status == ('partial_conflict' if profile.fragments or profile.isolated_points else 'height_conflict'),
                         'Nieprawidłowy stan konfliktu dodatkowego profilu.')
                _require(all(not (s.start.t<g.t_end and g.t_start<s.end.t)
                             for f in profile.fragments for s in f.spans for g in conflicts),
                         'Geometria dodatkowego profilu przecina konflikt wysokości.')
                _require(all(not (g.t_start<p.t<g.t_end or g.t_start==g.t_end==p.t)
                             for p in profile.isolated_points for g in conflicts),
                         'Kontakt punktowy leży w konflikcie wysokości.')


def validate_profiles(snapshot):
    try: UUID(snapshot.snapshot_id)
    except ValueError as exc: raise ProjectError('Nieprawidłowy UUID snapshotu.') from exc
    settings = snapshot.settings
    sections = snapshot.sections
    _require(bool(sections) and tuple(s.frame for s in sections) == snapshot.layout.sections, 'Nieprawidłowy zestaw przekrojów.')
    _require(settings.step > 0 and settings.start < settings.end and settings.mode in ('from_start','full_chainage')
             and settings.sampling_policy is None, 'Nieprawidłowe ustawienia przekrojów.')
    _require((sections[0].station,sections[-1].station) == (settings.start,settings.end), 'Niezgodny zakres przekrojów.')
    _require(all(a.station < b.station for a,b in zip(sections,sections[1:])), 'Nieuporządkowane przekroje.')
    if settings.t_range:
        _require(settings.t_range[0] < settings.t_range[1], 'Nieprawidłowy zakres domiarów.')
    files = {f.file_id:f for f in snapshot.inputs.files}
    _require(len(files) == len(snapshot.inputs.files) and all(files), 'Nieprawidłowe odwołania plików.')
    for f in files.values():
        _require(relative_hint(f.relative_path) and (f.sha256 is None or digest_ok(f.sha256))
                 and (f.size_bytes is None or f.size_bytes >= 0), 'Nieprawidłowe źródło.')
    selections = snapshot.inputs.selections
    _require(len(selections) == 1 and selections[0].role == 'axis' and selections[0].file_id in files
             and selections[0].element_index == snapshot.axis.info.index
             and selections[0].element_name == snapshot.axis.info.name, 'Nieprawidłowy selektor osi.')
    for a in snapshot.inputs.attachments:
        _require(a.file_id in files and (a.snapshot_id is None or a.snapshot_id == snapshot.snapshot_id)
                 and not a.section_ids, 'Nieprawidłowy załącznik profili.')
    for boundary,value in ((snapshot.inputs.start,settings.start),(snapshot.inputs.end,settings.end)):
        _require(boundary.value == value, 'Niezgodna granica przekrojów.')
    validate_models(snapshot,files)


def snapshot_type(data):
    if type(data) is dict and data.get('kind') == 'profiles_snapshot': return S.ProfilesSnapshot
    return S.EarthworksSnapshot


def encode_snapshot(snapshot):
    data = _encode(snapshot)
    # Type-check all fields on write as well as read, without changing input.
    validate(_decode(data, snapshot_type(data)))
    return json_bytes(data)


def decode_snapshot(raw):
    try:
        data = parse_json(raw)
        snapshot = _decode(data, snapshot_type(data))
        validate(snapshot)
        return snapshot
    except (TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        raise ProjectError(f'Nieprawidłowa struktura snapshotu: {exc}') from exc
