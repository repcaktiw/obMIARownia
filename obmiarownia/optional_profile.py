"""Display-only linear height consensus; never choose a surface in a conflict.

Within each source endpoint interval the height difference of every pair is
affine. Intersect their closed |dH| <= tolerance intervals to retain consensus;
the complement is a conflict, not a coverage gap. No triangle union is needed.
"""
from collections import defaultdict
from math import isfinite, nextafter

from .terrain_profile import (HEIGHT_TOLERANCE_M, ProfileGeometryError, ProfilePoint,
    ProfileSpan, ProfileFragment, ProfileGap, ProfileNotice, TerrainProfile, TinProvenance)
from .stationing import SectionFrame


def conflict_gaps(profile):
    return tuple(g for g in profile.gaps if g.kind == 'height_conflict')


def _heights(hits,t):
    values = [h.height(t) for h in hits]
    if not all(map(isfinite,values)):
        raise ProfileGeometryError('Interpolacja wysokości przekracza zakres float64.')
    spread = max(values)-min(values)
    if not isfinite(spread):
        raise ProfileGeometryError('Różnica wysokości przekracza zakres float64.')
    return values,spread


def _accepted_boundary(outside,inside,agrees):
    """Nearest accepted representable t, without increasing the height tolerance."""
    for _ in range(1075):
        middle = outside+(inside-outside)/2
        if middle in (outside,inside):
            return inside
        if agrees(middle):inside = middle
        else:outside = middle
    raise ProfileGeometryError('Nie można rozróżnić granicy konfliktu w float64.')


def _consensus_interval(hits,lo,hi):
    left,_ = _heights(hits,lo)
    right,_ = _heights(hits,hi)
    a,b = 0.,1.
    differences = []
    for i in range(len(hits)):
        for j in range(i):
            d0,d1 = left[i]-left[j],right[i]-right[j]
            change = d1-d0
            differences.append((d0,change))
            if not isfinite(change):
                raise ProfileGeometryError('Różnica wysokości przekracza zakres float64.')
            if change == 0:
                if abs(d0)>HEIGHT_TOLERANCE_M:return None
            else:
                roots = ((-HEIGHT_TOLERANCE_M-d0)/change,(HEIGHT_TOLERANCE_M-d0)/change)
                a,b = max(a,min(roots)),min(b,max(roots))
                if a>b:return None
    fraction = a+(b-a)/2
    seed = lo if fraction==0 else hi if fraction==1 else lo+(hi-lo)*fraction
    def agrees(t):
        # Compare affine differences, not subtraction of independently rounded
        # large absolute elevations at each bisection point. The constraints
        # and root refinement must use the SAME geometric height functions.
        u = (t-lo)/(hi-lo)
        return all(abs(d0+u*change)<=HEIGHT_TOLERANCE_M for d0,change in differences)
    _heights(hits,seed)  # still reject nonfinite source interpolation
    if not agrees(seed):
        # A collapsed mathematical interval need not contain an accepted
        # representable sample. Never turn rounding into a larger tolerance.
        return None
    start = lo if agrees(lo) else _accepted_boundary(lo,seed,agrees)
    end = hi if agrees(hi) else _accepted_boundary(hi,seed,agrees)
    _heights(hits,start)
    _heights(hits,end)
    return start,end


def resolve_optional_hits(mesh,section,line,requested,window,hits,notices,candidate_count):
    starts,ends,contacts = defaultdict(list),defaultdict(list),defaultdict(list)
    for hit in hits:
        if hit.lo==hit.hi:contacts[hit.lo].append(hit)
        else:
            starts[hit.lo].append(hit)
            ends[hit.hi].append(hit)
    marks = sorted({*window,*starts,*ends,*contacts})
    active,points,cells,conflicts,coverage_gaps = {},{},[],[],[]
    for pos,value in enumerate(marks):
        incident = {**active,**{h.face:h for h in starts[value]},**{h.face:h for h in contacts[value]}}
        point_ok = True
        if incident:
            ordered = [incident[k] for k in sorted(incident)]
            values,spread = _heights(ordered,value)
            point_ok = spread<=HEIGHT_TOLERANCE_M
            if point_ok:
                points[value] = ProfilePoint(value,values[0],tuple(sorted(incident)),ordered[0].face)
            else:conflicts.append((value,value,tuple(sorted(incident)),spread))
        for hit in ends[value]:active.pop(hit.face,None)
        for hit in starts[value]:active[hit.face] = hit
        if pos+1==len(marks):continue
        end = marks[pos+1]
        if not active:
            coverage_gaps.append(ProfileGap(value,end,'no_coverage'))
            continue
        ordered = [active[k] for k in sorted(active)]
        ids = tuple(sorted(active))
        _,lspread = _heights(ordered,value)
        _,rspread = _heights(ordered,end)
        spread = max(lspread,rspread)
        interval = _consensus_interval(ordered,value,end)
        if interval is None:
            conflicts.append((value,end,ids,spread))
            continue
        lo,hi = interval
        # An ending/starting face or point contact can make only a shared
        # endpoint ambiguous. Clip to the first interior float in that case.
        if lo==value and not point_ok:lo = nextafter(lo,end)
        future = {**active,**{h.face:h for h in starts[end]},**{h.face:h for h in contacts[end]}}
        if hi==end and future and _heights(list(future.values()),end)[1]>HEIGHT_TOLERANCE_M:
            hi = nextafter(hi,value)
        if lo>hi:
            conflicts.append((value,end,ids,spread))
            continue
        if lo>value:conflicts.append((value,lo,ids,spread))
        if hi<end:conflicts.append((hi,end,ids,spread))
        selected = ordered[0]  # only after ALL active heights agree
        for t in (lo,hi):
            points.setdefault(t,ProfilePoint(t,selected.height(t),ids,selected.face))
        if lo<hi:
            cells.append(ProfileSpan(ProfilePoint(lo,selected.height(lo),ids,selected.face),
                                     ProfilePoint(hi,selected.height(hi),ids,selected.face),ids))

    fragments = []
    for span in cells:
        if fragments and fragments[-1][-1].end.t==span.start.t:
            fragments[-1].append(span)
        else:fragments.append([span])
    fragments = tuple(ProfileFragment(tuple(s)) for s in fragments)
    isolated = tuple(points[t] for t in sorted(points)
                     if not any(f.t_start<=t<=f.t_end for f in fragments))
    # Merge only touching conflict pieces with no retained consensus point
    # between them. Zero-width conflicting contacts are retained explicitly.
    merged = []
    for lo,hi,ids,spread in sorted(conflicts):
        if merged and (lo<merged[-1][1] or lo==merged[-1][1] and lo not in points):
            a,b,old,delta = merged[-1]
            merged[-1] = (a,max(b,hi),tuple(sorted(set(old)|set(ids))),max(delta,spread))
        else:merged.append((lo,hi,ids,spread))
    gaps = [*coverage_gaps,*(ProfileGap(lo,hi,'height_conflict') for lo,hi,_,_ in merged)]
    notices = list(notices)
    for lo,hi,ids,spread in merged:
        notices.append(ProfileNotice('height_conflict',
            f'Konflikt wysokości: domiary [{lo:.17g}, {hi:.17g}] m; '
            f'pominięto niejednoznaczny zakres bez wyboru powierzchni; '
            f'trójkąty {list(ids)}, rozrzut na granicach komórek do {spread:.12g} m; '
            f'tolerancja {HEIGHT_TOLERANCE_M:.17g} m.',ids,spread))
    if coverage_gaps:
        notices.append(ProfileNotice('no_coverage',
            f'Brak pokrycia TIN: {len(coverage_gaps)} przedziałów; bez łączenia ani ekstrapolacji.'))
    if merged:
        status = 'partial_conflict' if fragments or isolated else 'height_conflict'
    else:status = 'profile' if fragments else 'point_contact' if isolated else 'no_intersection'
    if not fragments and not isolated:
        notices.append(ProfileNotice(status,'Cały dostępny profil jest niejednoznaczny.' if merged else 'Brak przecięcia przekroju z TIN.'))
    return TerrainProfile(line,section if isinstance(section,SectionFrame) else None,
        TinProvenance(mesh.name,mesh.source,mesh.modified,tuple(mesh.notes),len(mesh.faces),len(mesh.points),
                      mesh.unit,mesh.crs,mesh.user_crs,mesh.axis_order),
        requested,window,fragments,isolated,tuple(sorted(gaps,key=lambda g:(g.t_start,g.t_end,g.kind))),
        status,tuple(notices),candidate_count)
