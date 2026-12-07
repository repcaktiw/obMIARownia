"""Alignment -> TIN profiles -> closed regions -> earthworks volume table.

No GUI, reports, DXF or vertical-profile selection. User-approved profile
sampling precedes comparison; source geometry and gap rules are unchanged.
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
from .profile_sampling import ProfileSampling,SamplingPolicy,sample_measurement,DEFAULT_SAMPLING_POLICY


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
    sampling_policy: SamplingPolicy | None = None


@dataclass(frozen=True)
class EarthworksIssue:
    station: float | None  # None only for a table-wide failure
    stage: str
    code: str
    message: str


@dataclass(frozen=True)
class EarthworksSection:
    """Nominal table frame plus the actual sampling result, if enabled."""
    frame: SectionFrame
    measurement_profile: TerrainProfile | None
    reference_profile: TerrainProfile | None
    comparison: ProfileComparison | None
    areas: SectionAreas | None
    diagnostics: tuple[SectionDiagnostic, ...]
    issues: tuple[EarthworksIssue, ...]
    sampling: ProfileSampling | None = None

    @property
    def station(self):
        return self.frame.station

    @property
    def geometry_frame(self):
        """Actual profile plane; frame/station retain the requested table mark."""
        return self.sampling.selected.frame if self.sampling else self.frame

    def profile_spans_3d(self,role):
        """Separate source/bridge/extension lines in their real sampling plane.

        Return (origin, start E/N/H, end E/N/H, source face indices) per span.
        Gaps remain gaps; this is geometry access, not an export implementation.
        """
        if role not in ('measurement','reference'):raise ValueError('Nieznana rola profilu.')
        profile=getattr(self,role+'_profile')
        if profile is None:return ()
        spans=getattr(self.comparison,role+'_spans') if self.comparison else tuple(
            s for f in profile.fragments for s in f.spans)
        c,n=profile.line.center_en,profile.line.normal_en
        def point(p):return (c[0]+p.t*n[0],c[1]+p.t*n[1],p.h)
        return tuple((s.origin,point(s.start),point(s.end),s.face_indices) for s in spans)

    @property
    def status(self):
        if self.areas is not None and self.areas.measurement_missing and not self.issues:
            return 'measurement_missing'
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
        raise EarthworksProcessError('Zakres domiarów wymaga dwóch skończonych liczb [m].') from exc
    if not isfinite(lo) or not isfinite(hi) or hi <= lo:
        raise EarthworksProcessError('Zakres domiarów musi być skończony i rosnący [m].')
    return lo, hi


def _calculate_section(frame, measurement, reference, window, sampling=None):
    issues = []
    diagnostics = [SectionDiagnostic(f'stationing:{n.code}', n.message) for n in frame.notices]
    geometry=sampling.selected.frame if sampling else frame
    if sampling:
        diagnostics.append(SectionDiagnostic('profile_sampling_checked',
            f'Sprawdzono {len(sampling.candidates)} wariantów profilu; reguła szerokości: {sampling.policy.width_mode}.'))
        if sampling.shifted:
            diagnostics.append(SectionDiagnostic('profile_replaced',
                f'Profil pobrano przy kilometrażu {geometry.station!r} m zamiast {frame.station!r} m; '
                f'szerokość {sampling.original.width!r} → {sampling.selected.width!r} m; '
                f'zmiana {sampling.width_gain:+.17g} m ({sampling.reason}).'))
            diagnostics.extend(SectionDiagnostic(f'stationing:{n.code}',n.message)
                               for n in geometry.notices if n not in frame.notices)
        if sampling.reason=='not_found':
            diagnostics.append(SectionDiagnostic('measurement:replacement_not_found',
                'Nie znaleziono użytecznego profilu pomiaru w odległości do 0,01 m; pola 0 i alert braku pomiaru.'))
        if sampling.original.failure:
            diagnostics.append(SectionDiagnostic('measurement:degenerate_profile',sampling.original.failure))
        elif sampling.original.profile is not None and sampling.original.profile.status=='point_contact':
            diagnostics.append(SectionDiagnostic('measurement:degenerate_profile',
                'Pierwotny profil pomiaru jest kontaktem punktowym, bez odcinka o dodatniej długości.'))
    profiles = []
    for role, mesh in (('measurement', measurement), ('reference', reference)):
        try:
            profiles.append(sampling.selected.profile if sampling and role=='measurement'
                            else intersect_tin(mesh, geometry, t_range=window))
        except GeometryError as exc:
            profiles.append(None)
            issues.append(EarthworksIssue(frame.station, f'{role}_profile', 'profile_failed',
                f'Pikieta {frame.station:.17g} m, profil {role}: {exc}'))
    comparison, areas = None, None
    if all(p is not None for p in profiles):
        try:
            comparison = compare_profiles(*profiles, t_range=window)
            if sampling and not sampling.selected.usable and sampling.reason=='not_found':
                # Point-only contact has no usable longitudinal area. Preserve
                # its original geometry, but apply the user's missing-zero rule.
                comparison=replace(comparison,complete=True,measurement_missing=True,
                    diagnostics=(*comparison.diagnostics,SectionDiagnostic('missing_measurement',
                        'Brak użytecznego profilu pomiaru po poszukiwaniu: pola 0 m².')))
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
        if (sampling and sampling.reason=='not_found' and sampling.selected.failure
                and profiles[1] is not None and not issues):
            areas=SectionAreas(frame.station,0.0,0.0,(),True)
            diagnostics.append(SectionDiagnostic('missing_measurement',
                'Zdegenerowany profil pomiaru bez użytecznego zastępstwa: pola 0 m².'))
    diagnostics.extend(SectionDiagnostic(issue.code, issue.message) for issue in issues)
    if areas is not None:
        areas = replace(areas, station=frame.station, diagnostics=tuple(diagnostics))
    if any(i.stage=='sampling' for i in issues):areas=None
    return EarthworksSection(frame, *profiles, comparison, areas, tuple(diagnostics), tuple(issues),sampling)


def _sample_section(axis,frame,measurement,reference,window,boundary,policy):
    if policy is None:return _calculate_section(frame,measurement,reference,window)
    try:
        sampling=sample_measurement(axis,frame,measurement,window,boundary=boundary,policy=policy)
    except (GeometryError,StationingError) as exc:
        base=_calculate_section(frame,measurement,reference,window)
        if base.issues:return base  # original invalid TIN remains an error
        issue=EarthworksIssue(frame.station,'sampling','profile_sampling_failed',
            f'Kilometraż {frame.station!r} m: nie można sprawdzić sąsiedniego profilu: {exc}')
        return replace(base,areas=None,issues=(issue,),diagnostics=(*base.diagnostics,
            SectionDiagnostic(issue.code,issue.message)))
    return _calculate_section(frame,measurement,reference,window,sampling)


def run_earthworks(axis: Alignment, measurement: Mesh, reference: Mesh,
                   start: float, end: float, step: float, *,
                   mode: StationMode | str = StationMode.FULL_CHAINAGE,
                   include_vertices: bool = False,
                   t_range: tuple[float, float] | None = None,
                   sampling_policy: SamplingPolicy | None = DEFAULT_SAMPLING_POLICY) -> EarthworksRun:
    """Run existing calculation stages without changing their rules/tolerances.

    Units: station/offset/distance m, area m², volume/balance m³. E/N and
    positive offset right along increasing chainage follow SectionFrame.
    t_range is an optional explicit clip; None uses actual measured extent.
    include_vertices adds supported route segment boundaries, not off-axis PI
    stations or vertical-profile points. No profile is selected automatically.
    Expected geometry failures are attached to their section, and processing
    continues for diagnosis. Any failed/incomplete section means table=None.
    Unexpected programming errors are not disguised as missing measurements.
    Default sampling checks boundary planes +/-1 cm and recovers unusable
    measurement profiles on the user-approved 1 mm grid. Pass None explicitly
    only for a raw, unadjusted diagnostic run. Table chainages stay nominal.
    """
    started = perf_counter()
    for role, mesh in (('pomiar', measurement), ('odniesienie', reference)):
        if not isinstance(mesh, Mesh) or mesh.unit not in ('meter', 'metre', 'm'):
            raise EarthworksProcessError(f'Model {role}: wymagany Mesh w metrach.')
    window = _range(t_range)
    if sampling_policy is not None and not isinstance(sampling_policy,SamplingPolicy):
        raise EarthworksProcessError('Wymagana jawna SamplingPolicy albo None.')
    try:
        layout = generate_sections(axis, start, end, step, mode=mode, include_vertices=include_vertices)
    except StationingError as exc:
        raise EarthworksProcessError(f'Nie można przygotować pikietowania: {exc}') from exc
    settings = EarthworksSettings(float(start), float(end), float(step), StationMode(mode),
                                 include_vertices, window,sampling_policy)
    sections = tuple(_sample_section(axis,frame,measurement,reference,window,
                        index in (0,len(layout.sections)-1),sampling_policy)
                     for index,frame in enumerate(layout.sections))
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
