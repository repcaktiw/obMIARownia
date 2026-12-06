"""Alignment -> TIN profiles -> closed regions -> earthworks volume table.

No GUI, reports, DXF, vertical-profile selection or new missing-data policy.
Every generated section is retained. Any unresolved section blocks the whole
table; valid sections are never silently joined across an omitted section.
"""
from dataclasses import dataclass, replace
from math import isfinite
from time import perf_counter

from .alignment import Alignment
from .earthworks_table import (
    EarthworksTable, EarthworksTableError, SectionAreas, SectionDiagnostic,
    SectionDiagnosticRef, build_earthworks_table,
)
from .model import GeometryError, Mesh
from .profile_comparison import ProfileComparison, compare_profiles
from .stationing import SectionFrame, SectionLayout, StationMode, StationingError, generate_sections
from .terrain_profile import TerrainProfile, intersect_tin


class EarthworksProcessError(ValueError):
    """Invalid run settings or an explicitly requested unavailable table."""


@dataclass(frozen=True)
class EarthworksSettings:
    start: float
    end: float
    step: float
    mode: StationMode
    include_vertices: bool
    t_range: tuple[float, float] | None


@dataclass(frozen=True)
class EarthworksIssue:
    station: float | None  # None only for a table-wide failure
    stage: str
    code: str
    message: str


@dataclass(frozen=True)
class EarthworksSection:
    frame: SectionFrame
    measurement_profile: TerrainProfile | None
    reference_profile: TerrainProfile | None
    comparison: ProfileComparison | None
    areas: SectionAreas | None
    diagnostics: tuple[SectionDiagnostic, ...]
    issues: tuple[EarthworksIssue, ...]

    @property
    def station(self):
        return self.frame.station

    @property
    def status(self):
        if self.comparison is None or any(i.code != 'comparison_incomplete' for i in self.issues):
            return 'error'
        if not self.comparison.complete:
            return 'incomplete'
        if self.comparison.measurement_missing:
            return 'measurement_missing'
        if any(g.role == 'measurement' and g.action == 'excluded'
               for g in self.comparison.gap_treatments):
            return 'measurement_disconnected'
        return 'valid'  # includes a genuine measured zero


@dataclass(frozen=True)
class EarthworksRun:
    axis: Alignment
    measurement_model: Mesh
    reference_model: Mesh
    settings: EarthworksSettings
    layout: SectionLayout
    sections: tuple[EarthworksSection, ...]
    table: EarthworksTable | None
    issues: tuple[EarthworksIssue, ...]
    diagnostics: tuple[SectionDiagnosticRef, ...]
    elapsed_seconds: float

    @property
    def complete(self):
        return self.table is not None

    def require_table(self) -> EarthworksTable:
        """Explicit alternative to inspecting table=None; keep details on run."""
        if self.table is None:
            first = self.issues[0]
            raise EarthworksProcessError(
                f'Brak kompletnej tabeli; liczba problemów: {len(self.issues)}. {first.message}')
        return self.table


def _range(value):
    if value is None:
        return None
    try:
        raw = tuple(value)
        if any(isinstance(v, bool) for v in raw):
            raise ValueError
        lo, hi = map(float, raw)
    except (ValueError, TypeError, OverflowError) as exc:
        raise EarthworksProcessError('Zakres t wymaga dwóch skończonych liczb [m].') from exc
    if not isfinite(lo) or not isfinite(hi) or hi <= lo:
        raise EarthworksProcessError('Zakres t musi być skończony i rosnący [m].')
    return lo, hi


def _calculate_section(frame, measurement, reference, window):
    issues = []
    diagnostics = [SectionDiagnostic(f'stationing:{n.code}', n.message) for n in frame.notices]
    profiles = []
    for role, mesh in (('measurement', measurement), ('reference', reference)):
        try:
            profiles.append(intersect_tin(mesh, frame, t_range=window))
        except GeometryError as exc:
            profiles.append(None)
            issues.append(EarthworksIssue(frame.station, f'{role}_profile', 'profile_failed',
                f'Pikieta {frame.station:.17g} m, profil {role}: {exc}'))
    comparison, areas = None, None
    if all(p is not None for p in profiles):
        try:
            comparison = compare_profiles(*profiles, t_range=window)
            diagnostics.extend(comparison.diagnostics)
            if comparison.complete:
                areas = comparison.to_section_areas()
            else:
                reasons = [n.message for n in comparison.diagnostics
                           if n.code in ('reference_missing', 'empty_measurement_range',
                                         'reference:extrapolation_unavailable')
                           or n.code.endswith(':unresolved_gap')]
                issues.append(EarthworksIssue(frame.station, 'comparison', 'comparison_incomplete',
                    f'Pikieta {frame.station:.17g} m: niepełne porównanie. '
                    + ' '.join(reasons)))
        except GeometryError as exc:
            diagnostics.extend(SectionDiagnostic(f'{role}:{n.code}', n.message)
                               for role, p in zip(('measurement', 'reference'), profiles)
                               for n in p.notices)
            issues.append(EarthworksIssue(frame.station, 'comparison', 'comparison_failed',
                f'Pikieta {frame.station:.17g} m, porównanie: {exc}'))
    else:
        # Even if the other model failed, preserve notices from a usable profile.
        diagnostics.extend(SectionDiagnostic(f'{role}:{n.code}', n.message)
                           for role, p in zip(('measurement', 'reference'), profiles)
                           if p is not None for n in p.notices)
    diagnostics.extend(SectionDiagnostic(issue.code, issue.message) for issue in issues)
    if areas is not None:
        areas = replace(areas, diagnostics=tuple(diagnostics))
    return EarthworksSection(frame, *profiles, comparison, areas, tuple(diagnostics), tuple(issues))


def run_earthworks(axis: Alignment, measurement: Mesh, reference: Mesh,
                   start: float, end: float, step: float, *,
                   mode: StationMode | str = StationMode.FULL_CHAINAGE,
                   include_vertices: bool = False,
                   t_range: tuple[float, float] | None = None) -> EarthworksRun:
    """Run existing calculation stages without changing their rules/tolerances.

    Units: station/offset/distance m, area m², volume/balance m³. E/N and
    positive offset left along increasing chainage follow SectionFrame.
    t_range is an optional explicit clip; None uses actual measured extent.
    include_vertices adds supported route segment boundaries, not off-axis PI
    stations or vertical-profile points. No profile is selected automatically.
    Expected geometry failures are attached to their section, and processing
    continues for diagnosis. Any failed/incomplete section means table=None.
    Unexpected programming errors are not disguised as missing measurements.
    """
    started = perf_counter()
    for role, mesh in (('pomiar', measurement), ('odniesienie', reference)):
        if not isinstance(mesh, Mesh) or mesh.unit not in ('meter', 'metre', 'm'):
            raise EarthworksProcessError(f'Model {role}: wymagany Mesh w metrach.')
    window = _range(t_range)
    try:
        layout = generate_sections(axis, start, end, step, mode=mode, include_vertices=include_vertices)
    except StationingError as exc:
        raise EarthworksProcessError(f'Nie można przygotować pikietowania: {exc}') from exc
    settings = EarthworksSettings(float(start), float(end), float(step), StationMode(mode),
                                 include_vertices, window)
    sections = tuple(_calculate_section(frame, measurement, reference, window) for frame in layout.sections)
    issues = [issue for section in sections for issue in section.issues]
    table = None
    if not issues:
        try:
            table = build_earthworks_table(section.areas for section in sections)
        except EarthworksTableError as exc:
            issues.append(EarthworksIssue(None, 'table', 'table_failed', f'Nie można obliczyć tabeli: {exc}'))
    diagnostics = tuple(SectionDiagnosticRef(index, section.station, notice)
                        for index, section in enumerate(sections) for notice in section.diagnostics)
    return EarthworksRun(axis, measurement, reference, settings, layout, sections, table,
                         tuple(issues), diagnostics, perf_counter()-started)
