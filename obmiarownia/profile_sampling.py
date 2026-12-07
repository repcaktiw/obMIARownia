"""Audit and select real section planes without moving source geometry.

The recorded policy is the explicit user decision, never inferred from areas.
Only DegenerateProfileError is recoverable; other geometry errors propagate.
"""
from dataclasses import dataclass,field
from decimal import Decimal
from math import fsum

from .stationing import SectionFrame,locate_section
from .terrain_profile import TerrainProfile,DegenerateProfileError,ProfileGeometryError,intersect_tin


BOUNDARY_OFFSET_M = .01
BOUNDARY_WIDTH_GAIN_M = .05


@dataclass(frozen=True)
class SamplingPolicy:
    """Immutable record of approved rules, not additional user-facing options."""
    width_mode: str = field(default='covered',init=False)
    tie_break: str = field(default='before',init=False)
    recovery_offsets: tuple[float,...] = field(default=tuple(i/1000 for i in range(1,11)),init=False)


# Explicit user decisions: covered lengths only; earlier on equal widths;
# nearest usable millimetre sample, then widest at the same distance.
DEFAULT_SAMPLING_POLICY = SamplingPolicy()


@dataclass(frozen=True)
class SamplingCandidate:
    offset: float
    frame: SectionFrame
    profile: TerrainProfile | None
    width: float
    failure: str | None = None

    @property
    def usable(self):
        return self.profile is not None and any(
            s.end.t>s.start.t for f in self.profile.fragments for s in f.spans)


@dataclass(frozen=True)
class ProfileSampling:
    original: SamplingCandidate
    selected: SamplingCandidate
    candidates: tuple[SamplingCandidate,...]
    skipped_offsets: tuple[float,...]
    reason: str  # original / boundary_width / empty_recovery / not_found
    policy: SamplingPolicy

    @property
    def shifted(self):
        return self.selected.frame.station != self.original.frame.station

    @property
    def width_gain(self):
        return self.selected.width-self.original.width


def profile_width(profile):
    """Width of raw measurement coverage, before comparison or hole bridges."""
    fragments=profile.fragments
    if not fragments:return 0.0
    return fsum(s.end.t-s.start.t for f in fragments for s in f.spans)


def exceeds_width_gain(original,widest):
    # Compare decimal representations of computed widths, not a rounded GUI
    # difference. In particular 2.05-2 must not spuriously exceed 0.05.
    return Decimal(str(widest))-Decimal(str(original)) > Decimal(str(BOUNDARY_WIDTH_GAIN_M))


def sample_measurement(axis,frame,measurement,window,*,boundary,policy):
    candidates,skipped={},[]
    def probe(offset):
        if offset in candidates:return candidates[offset]
        station=float(Decimal(str(frame.station))+Decimal(str(offset)))
        if not axis.info.station_start<=station<=axis.station_end:
            if offset not in skipped:skipped.append(offset)
            return None
        if offset and station==frame.station:
            raise ProfileGeometryError('Przesunięcie profilu nie jest rozróżnialne w kilometrażu float64.')
        geometry=frame if not offset else locate_section(axis,station)
        try:
            profile=intersect_tin(measurement,geometry,t_range=window)
            candidate=SamplingCandidate(offset,geometry,profile,profile_width(profile))
        except DegenerateProfileError as exc:
            candidate=SamplingCandidate(offset,geometry,None,0.0,str(exc))
        candidates[offset]=candidate
        return candidate
    def choose(items):
        widest=max(c.width for c in items)
        tied=[c for c in items if c.width==widest]
        return min(tied,key=lambda c:c.frame.station)
    def result(selected,reason):
        return ProfileSampling(original,selected,tuple(candidates.values()),tuple(skipped),reason,policy)
    original=probe(0.0)
    if boundary:
        for offset in (-BOUNDARY_OFFSET_M,BOUNDARY_OFFSET_M):probe(offset)
        useful=[c for c in candidates.values() if c.usable]
        if useful and exceeds_width_gain(original.width,max(c.width for c in useful)):
            selected=choose(useful)
            return result(selected,'boundary_width')
    if original.usable:return result(original,'original')
    for distance in policy.recovery_offsets:
        useful=[c for c in (probe(-distance),probe(distance)) if c is not None and c.usable]
        if useful:
            selected=choose(useful)
            return result(selected,'empty_recovery')
    return result(original,'not_found')
