"""In-memory saved cross-section results, independent of Mesh and source files.

No archive, file I/O, revision manager or wire-format decoder. Frozen engine
value records are deliberately reused for geometry and diagnostics. The adapter
copies them through an explicit allowlist; it never retains an EarthworksRun.
"""
from dataclasses import dataclass, fields
from math import isfinite, isinf
from typing import Literal
from uuid import uuid4

from . import __version__
from . import alignment as axis_data
from . import earthworks_table as table_data
from . import profile_comparison as comparison_data
from . import profile_sampling as sampling_data
from . import stationing as station_data
from . import terrain_profile as profile_data
from .crs import Declaration
from .earthworks_process import EarthworksIssue, EarthworksRun
from .landxml import SurfaceInfo


class SnapshotError(ValueError):
    """An input cannot be represented faithfully; no silent data repair."""


@dataclass(frozen=True)
class FileReference:
    """Fingerprint supplied by the caller, NEVER inferred by reading a file.

    A digest must describe the bytes used at calculation/export time. A path is
    only a hint, not proof of identity. None means information was not recorded.
    """
    file_id: str
    original_name: str
    relative_path: str | None = None
    sha256: str | None = None
    size_bytes: int | None = None


@dataclass(frozen=True)
class SourceSelection:
    role: Literal['axis', 'measurement', 'reference']
    file_id: str | None
    element_index: int | None
    element_name: str
    surface_info: SurfaceInfo | None = None


@dataclass(frozen=True)
class AttachmentReference:
    """Independent XML/CAD attachment roles; no embedded bytes in stage 1a."""
    file_id: str
    role: Literal['source_landxml', 'cad_export_2d', 'cad_export_3d', 'cad_edited']
    snapshot_id: str | None = None
    section_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class BoundaryProvenance:
    value: float
    origin: Literal['axis', 'user', 'api', 'unknown']
    axis_value: float | None = None
    entered_text: str | None = None
    displayed_text: str | None = None


@dataclass(frozen=True)
class SnapshotContext:
    """Calculation-time facts absent from EarthworksRun, provided explicitly."""
    start: BoundaryProvenance
    end: BoundaryProvenance
    files: tuple[FileReference, ...] = ()
    selections: tuple[SourceSelection, ...] = ()
    attachments: tuple[AttachmentReference, ...] = ()


@dataclass(frozen=True)
class SavedModelInfo:
    name: str
    source: str
    unit: str | None
    crs: str | None
    user_crs: str | None
    crs_metadata: Declaration | None
    input_axis_order: str
    axis_basis: str
    modified: bool
    notes: tuple[str, ...]
    point_count: int
    face_count: int


@dataclass(frozen=True)
class SavedAxisSegment:
    """Pure source parameters, not a discretized/recomputed plan.

    None at a clothoid radius denotes an infinite radius (straight end).
    Raw XML attributes retain the original spelling, e.g. INF.
    """
    kind: Literal['line', 'arc', 'clothoid']
    index: int
    start: axis_data.PointEN
    end: axis_data.PointEN
    station_start: float
    length: float
    attributes: tuple[tuple[str, str], ...]
    station_source: str
    length_source: str
    center: axis_data.PointEN | None = None
    pi: axis_data.PointEN | None = None
    rotation: str | None = None
    radius: float | None = None
    radius_start: float | None = None
    radius_end: float | None = None
    elements: tuple[axis_data.MetadataElement, ...] = ()


@dataclass(frozen=True)
class SavedAxis:
    info: axis_data.AlignmentInfo
    segments: tuple[SavedAxisSegment, ...]
    notices: tuple[axis_data.ReadNotice, ...]
    station_end: float


@dataclass(frozen=True)
class SavedSettings:
    start: float
    end: float
    step: float
    mode: str
    include_vertices: bool
    t_range: tuple[float, float] | None
    sampling_policy: sampling_data.SamplingPolicy | None


@dataclass(frozen=True)
class SavedRules:
    """Version of this policy record, not a claim about a historical engine."""
    record_version: int
    offset_convention: str
    fill_convention: str
    balance_convention: str
    volume_method: str
    boundary_offset_m: float
    boundary_width_gain_m: float
    joint_tolerance_m: float
    side_tolerance_m: float
    height_tolerance_m: float


@dataclass(frozen=True)
class GeometryBinding:
    """Future CAD revisions need their OWN binding; fields cannot be swapped.

    This stage only represents original engine geometry and effective areas
    together. It does not implement a revision or a mutable 'active result'.
    """
    geometry_origin: Literal['engine'] = 'engine'
    areas_origin: Literal['engine'] = 'engine'
    local_geometry_status: Literal['source_result'] = 'source_result'


@dataclass(frozen=True)
class SavedSection:
    section_id: str
    station_text: str  # repr(float), NOT a formatted/rounded GUI kilometre
    frame: station_data.SectionFrame
    geometry_frame: station_data.SectionFrame
    measurement_profile: profile_data.TerrainProfile | None
    reference_profile: profile_data.TerrainProfile | None
    comparison: comparison_data.ProfileComparison | None
    areas: table_data.SectionAreas | None
    sampling: sampling_data.ProfileSampling | None
    status: str
    diagnostics: tuple[table_data.SectionDiagnostic, ...]
    issues: tuple[EarthworksIssue, ...]
    binding: GeometryBinding = GeometryBinding()

    @property
    def station(self):
        return self.frame.station

    def profile_spans_3d(self, role):
        """Geometry access only; no TIN lookup or comparison recalculation."""
        if role not in ('measurement', 'reference'):
            raise SnapshotError('Nieznana rola profilu.')
        profile = getattr(self, role + '_profile')
        if profile is None:
            return ()
        spans = (getattr(self.comparison, role + '_spans') if self.comparison else
                 tuple(s for fragment in profile.fragments for s in fragment.spans))
        c, n = profile.line.center_en, profile.line.normal_en
        def world(p):
            return c[0] + p.t*n[0], c[1] + p.t*n[1], p.h
        return tuple((s.origin, world(s.start), world(s.end), s.face_indices) for s in spans)


@dataclass(frozen=True)
class SavedTable:
    rows: tuple[table_data.EarthworksRow, ...]
    total_cut_volume: float
    total_fill_volume: float
    balance: float


@dataclass(frozen=True)
class SectionOptions:
    chainage: Literal['range', 'whole_axis'] = 'range'
    width: Literal['range', 'models'] = 'models'


@dataclass(frozen=True)
class AdditionalModel:
    number: int
    name: str
    color: str
    visible: bool
    file_id: str
    surface_index: int
    surface_name: str
    profiles: tuple[profile_data.TerrainProfile | None, ...] = ()
    messages: tuple[str, ...] = ()


@dataclass(frozen=True)
class ProfileSection:
    frame: station_data.SectionFrame

    @property
    def station(self):
        return self.frame.station

    @property
    def geometry_frame(self):
        return self.frame


@dataclass(frozen=True)
class ProfilesSnapshot:
    """Geometry-only result. Deliberately has no earthworks table or areas."""
    schema_version: int
    module: Literal['cross_sections']
    snapshot_id: str
    application_version: str
    settings: SavedSettings
    inputs: SnapshotContext
    axis: SavedAxis
    sections: tuple[ProfileSection, ...]
    layout: station_data.SectionLayout
    additional_models: tuple[AdditionalModel, ...]
    next_model_number: int
    options: SectionOptions
    elapsed_seconds: float


@dataclass(frozen=True)
class EarthworksSnapshot:
    schema_version: int
    module: Literal['cross_sections']
    snapshot_id: str
    application_version: str
    settings: SavedSettings
    rules: SavedRules
    inputs: SnapshotContext
    axis: SavedAxis
    measurement: SavedModelInfo
    reference: SavedModelInfo
    sections: tuple[SavedSection, ...]
    table: SavedTable | None
    layout: station_data.SectionLayout
    diagnostics: tuple[table_data.SectionDiagnosticRef, ...]
    issues: tuple[EarthworksIssue, ...]
    elapsed_seconds: float
    provenance_limitations: tuple[str, ...]

    additional_models: tuple[AdditionalModel, ...] = ()
    next_model_number: int = 1
    options: SectionOptions | None = None

    @property
    def complete(self):
        return self.table is not None


# Only known frozen value records may cross this adapter boundary. This is NOT
# a generic deserializer: no arbitrary class names, mutable dicts or arrays.
_VALUES = frozenset((
    axis_data.MetadataElement, axis_data.UnitsInfo, axis_data.ProfileInfo,
    axis_data.AlignmentInfo, axis_data.PointEN, axis_data.ReadNotice,
    station_data.StationReason, station_data.SectionFrame, station_data.SectionLayout,
    profile_data.SectionLine, profile_data.ProfileNotice, profile_data.ProfilePoint,
    profile_data.ProfileSpan, profile_data.ProfileFragment, profile_data.ProfileGap,
    profile_data.TinProvenance, profile_data.TerrainProfile,
    comparison_data.GapTreatment, comparison_data.UncomparedRange, comparison_data.ComparedSpan,
    comparison_data.EarthworksRegion, comparison_data.ReferenceExtension, comparison_data.ProfileComparison,
    sampling_data.SamplingPolicy, sampling_data.SamplingCandidate, sampling_data.ProfileSampling,
    table_data.SectionDiagnostic, table_data.SectionAreas, table_data.SectionDiagnosticRef,
    table_data.EarthworksInterval, table_data.EarthworksRow,
    EarthworksIssue, Declaration, SurfaceInfo,
    FileReference, SourceSelection, AttachmentReference, BoundaryProvenance, SnapshotContext,
))


def _copy(value, memo):
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float:
        if not isfinite(value):
            raise SnapshotError('Snapshot wymaga skończonych wartości liczbowych.')
        return value
    if type(value) is tuple:
        return tuple(_copy(v, memo) for v in value)
    if type(value) not in _VALUES:
        raise SnapshotError(f'Nieobsługiwany rekord snapshotu: {type(value).__name__}.')
    if id(value) not in memo:
        content = {f.name: _copy(getattr(value, f.name), memo) for f in fields(value)}
        copied = type(value)(**{f.name: content[f.name] for f in fields(value) if f.init})
        if any(getattr(copied, f.name) != content[f.name] for f in fields(value) if not f.init):
            raise SnapshotError('Nieobsługiwany wariant stałych rekordu.')
        memo[id(value)] = copied
    return memo[id(value)]


def _axis_segment(segment, memo):
    kinds = {axis_data.LineSegment: 'line', axis_data.ArcSegment: 'arc', axis_data.ClothoidSegment: 'clothoid'}
    if type(segment) not in kinds:
        raise SnapshotError('Nieobsługiwany typ segmentu osi.')
    names = ('index', 'start', 'end', 'station_start', 'length', 'attributes',
             'station_source', 'length_source', 'center', 'pi', 'rotation', 'radius',
             'radius_start', 'radius_end', 'elements')
    data = {}
    for name in names:
        if hasattr(segment, name):
            value = getattr(segment, name)
            if name in ('radius_start', 'radius_end') and isinf(value) and value > 0:
                value = None
            data[name] = _copy(value, memo)
    return SavedAxisSegment(kinds[type(segment)], **data)


def _model(mesh, memo):
    # Do not keep Mesh, arrays, spatial indices, geometry caches or callbacks.
    return SavedModelInfo(mesh.name, mesh.source, mesh.unit, mesh.crs, mesh.user_crs,
        _copy(mesh.crs_metadata, memo), mesh.axis_order, mesh.axis_basis, mesh.modified,
        _copy(tuple(mesh.notes), memo), len(mesh.points), len(mesh.faces))


def _context(run, context, memo):
    defaults = (
        SourceSelection('axis', None, run.axis.info.index, run.axis.info.name),
        SourceSelection('measurement', None, None, run.measurement_model.name),
        SourceSelection('reference', None, None, run.reference_model.name),
    )
    if context is None:
        context = SnapshotContext(
            BoundaryProvenance(run.settings.start, 'unknown', run.axis.info.station_start),
            BoundaryProvenance(run.settings.end, 'unknown', run.axis.station_end))
    if type(context) is not SnapshotContext:
        raise SnapshotError('Wymagany SnapshotContext.')
    for boundary, value, axis_value in ((context.start, run.settings.start, run.axis.info.station_start),
                                       (context.end, run.settings.end, run.axis.station_end)):
        if (type(boundary.value) not in (int, float) or not isfinite(boundary.value)
                or boundary.origin not in ('axis', 'user', 'api', 'unknown') or boundary.value != value):
            raise SnapshotError('Pochodzenie granicy nie zgadza się z zakresem obliczenia.')
        if boundary.axis_value is not None and boundary.axis_value != axis_value:
            raise SnapshotError('Źródłowa granica osi nie zgadza się z obliczeniem.')
        if boundary.origin == 'axis' and value != axis_value:
            raise SnapshotError('Granica z osi musi zachowywać dokładną wartość źródłową.')
    files = {f.file_id: f for f in context.files}
    if len(files) != len(context.files) or any(not key for key in files):
        raise SnapshotError('Powtórzony lub pusty identyfikator pliku.')
    for f in context.files:
        if f.sha256 is not None and (len(f.sha256) != 64 or any(c not in '0123456789abcdef' for c in f.sha256)):
            raise SnapshotError('Nieprawidłowy SHA-256 źródła.')
        if f.size_bytes is not None and (type(f.size_bytes) is not int or f.size_bytes < 0):
            raise SnapshotError('Nieprawidłowy rozmiar źródła.')
    selections = {s.role: s for s in context.selections}
    if len(selections) != len(context.selections) or not set(selections) <= {s.role for s in defaults}:
        raise SnapshotError('Powtórzona lub nieznana rola źródła.')
    for default in defaults:
        s = selections.setdefault(default.role, default)
        if s.element_name != default.element_name or (s.file_id is not None and s.file_id not in files):
            raise SnapshotError('Nieprawidłowe powiązanie wybranego źródła.')
        if s.element_index is not None and (type(s.element_index) is not int or s.element_index < 0):
            raise SnapshotError('Nieprawidłowy indeks źródła.')
        if s.role == 'axis' and s.element_index != default.element_index:
            raise SnapshotError('Indeks osi nie zgadza się z obliczeniem.')
        if s.surface_info is not None and (s.role == 'axis' or s.surface_info.index != s.element_index
                                          or s.surface_info.name != s.element_name):
            raise SnapshotError('Metadane powierzchni nie zgadzają się z wyborem.')
    for attachment in context.attachments:
        if attachment.file_id not in files or attachment.role not in (
                'source_landxml', 'cad_export_2d', 'cad_export_3d', 'cad_edited'):
            raise SnapshotError('Nieprawidłowe odwołanie do załącznika.')
    return _copy(SnapshotContext(context.start, context.end, context.files,
        tuple(selections[s.role] for s in defaults), context.attachments), memo)


def snapshot_from_run(run: EarthworksRun, *, context: SnapshotContext | None = None) -> EarthworksSnapshot:
    """Copy a result without reading sources or recomputing a single section.

    The caller supplies facts unavailable in the run; absent provenance is
    explicitly unknown. Fingerprints must have been captured at calculation
    time, not reconstructed later from files that might have changed.
    """
    if type(run) is not EarthworksRun:
        raise SnapshotError('Wymagany EarthworksRun.')
    memo = {}
    inputs = _context(run, context, memo)
    settings = run.settings
    saved_settings = SavedSettings(_copy(settings.start, memo), _copy(settings.end, memo),
        _copy(settings.step, memo), settings.mode.value,
        settings.include_vertices, _copy(settings.t_range, memo), _copy(settings.sampling_policy, memo))
    axis = SavedAxis(_copy(run.axis.info, memo), tuple(_axis_segment(s, memo) for s in run.axis.segments),
                     _copy(run.axis.notices, memo), _copy(run.axis.station_end, memo))
    sections = tuple(SavedSection(str(uuid4()), repr(s.station), _copy(s.frame, memo),
        _copy(s.geometry_frame, memo), _copy(s.measurement_profile, memo), _copy(s.reference_profile, memo),
        _copy(s.comparison, memo), _copy(s.areas, memo), _copy(s.sampling, memo), s.status,
        _copy(s.diagnostics, memo), _copy(s.issues, memo)) for s in run.sections)
    table = None if run.table is None else SavedTable(_copy(run.table.rows, memo),
        _copy(run.table.total_cut_volume, memo), _copy(run.table.total_fill_volume, memo),
        _copy(run.table.balance, memo))
    limitations = []
    if any(b.origin == 'unknown' for b in (inputs.start, inputs.end)):
        limitations.append('Nie zapisano pochodzenia granic zakresu; nie wywnioskowano go z wartości.')
    if any(s.element_index is None for s in inputs.selections):
        limitations.append('Nie zapisano wszystkich indeksów wybranych powierzchni.')
    files = {f.file_id: f for f in inputs.files}
    if any(s.file_id is None or files[s.file_id].sha256 is None for s in inputs.selections):
        limitations.append('Brak pełnych fingerprintów źródeł z chwili obliczenia.')
    rules = SavedRules(1, 'negative_left_positive_right', 'measurement_above_reference',
        'fill_minus_cut', 'average_end_areas', sampling_data.BOUNDARY_OFFSET_M,
        sampling_data.BOUNDARY_WIDTH_GAIN_M, station_data.JOINT_TOLERANCE_M,
        profile_data.SIDE_TOLERANCE_M, profile_data.HEIGHT_TOLERANCE_M)
    return EarthworksSnapshot(1, 'cross_sections', str(uuid4()), __version__, saved_settings, rules, inputs,
        axis, _model(run.measurement_model, memo), _model(run.reference_model, memo), sections, table,
        _copy(run.layout, memo), _copy(run.diagnostics, memo), _copy(run.issues, memo),
        _copy(run.elapsed_seconds, memo), tuple(limitations))


@dataclass(frozen=True)
class SectionDetails:
    section: SavedSection
    axis: SavedAxis
    measurement: SavedModelInfo
    reference: SavedModelInfo
    inputs: SnapshotContext
    settings: SavedSettings
    layout_notices: tuple[axis_data.ReadNotice, ...]
    run_issues: tuple[EarthworksIssue, ...]
    run_diagnostics: tuple[table_data.SectionDiagnosticRef, ...]
    provenance_limitations: tuple[str, ...]
    incoming_interval: table_data.EarthworksInterval | None
    outgoing_interval: table_data.EarthworksInterval | None


@dataclass(frozen=True)
class SnapshotPresentation:
    """Read-only presentation access; never builds an EarthworksRun or Mesh."""
    snapshot: EarthworksSnapshot

    def section(self, index):
        if type(index) is not int or not 0 <= index < len(self.snapshot.sections):
            raise SnapshotError('Nieprawidłowy indeks przekroju.')
        return self.snapshot.sections[index]

    @property
    def table(self):
        """None for an incomplete run, never a table skipping failed rows."""
        return self.snapshot.table

    def table_values(self, index):
        # Existing pure formatter; no widgets, source reads or calculations.
        from .cross_section_ui import table_values
        self.section(index)
        return table_values(self.snapshot, index)

    def details(self, index):
        s = self.section(index)
        rows = self.table.rows if self.table else ()
        return SectionDetails(s, self.snapshot.axis, self.snapshot.measurement, self.snapshot.reference,
            self.snapshot.inputs, self.snapshot.settings, self.snapshot.layout.notices, self.snapshot.issues,
            self.snapshot.diagnostics, self.snapshot.provenance_limitations,
            rows[index].interval if rows else None,
            rows[index+1].interval if rows and index+1 < len(rows) else None)
