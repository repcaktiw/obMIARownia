"""Plot engine-returned t,H geometry, looking along increasing chainage.

Engine t (domiar) is negative left, positive right. Screen coordinates grow
left to right in the same convention. No geometry is mirrored or negated.
"""
from matplotlib.collections import LineCollection, PolyCollection, PathCollection
from matplotlib.colors import to_hex

from .cross_section_ui import section_status,format_chainage
from .earthworks_snapshot import ProfileSection
from .additional_models import model_label
from .optional_profile import conflict_gaps


def draw_section(ax, section, dark=False, *, show_title=True, additional=()):
    bg, fg = ('#1B2732','#EDF3F5') if dark else ('#FFFFFF','#172832')
    ax.clear()
    ax.set_facecolor(bg)
    ax.figure.set_facecolor(bg)
    ax.tick_params(colors=fg)
    for spine in ax.spines.values(): spine.set_color(fg)
    ax.set_xlabel('Domiar [m]', color=fg,fontsize=9)
    ax.set_ylabel('Rzędna H [m]', color=fg)
    ax.grid(alpha=.22, color=fg)
    if section is None:
        ax.text(.5,.5,'Wykonaj obliczenia i wybierz przekrój w tabeli.',ha='center',va='center',
                transform=ax.transAxes,color=fg)
        return
    profiles_only = isinstance(section,ProfileSection)
    comp = None if profiles_only else section.comparison
    colors = {'measurement':'#ED9853' if dark else '#A54B12',
              'reference':'#75C9FF' if dark else '#1764A0'}
    points = []
    if comp:
        for kind, label, color, hatch in [('cut','Wykop','#C37762','///'),('fill','Nasyp','#3CA99B','\\\\')]:
            polygons = [r.vertices for r in comp.regions if r.kind == kind]
            if polygons:
                ax.add_collection(PolyCollection(polygons,facecolor=color,edgecolor=color,
                                                alpha=.35,hatch=hatch,label=label))
                points.extend(p for polygon in polygons for p in polygon)
    for role, profile in (() if profiles_only else [('measurement',section.measurement_profile),('reference',section.reference_profile)]):
        if profile is None: continue
        spans = (comp.measurement_spans if role == 'measurement' else comp.reference_spans) if comp else tuple(
            s for f in profile.fragments for s in f.spans)
        name = 'Pomiar' if role == 'measurement' else 'Odniesienie'
        for origin, style, suffix in [('tin','-',''),('gap_bridge',':',' — luka połączona'),
                                      ('reference_extrapolation','--',' — ekstrapolacja')]:
            segments = [[(s.start.t,s.start.h),(s.end.t,s.end.h)] for s in spans if s.origin == origin]
            if segments:
                ax.add_collection(LineCollection(segments, colors=colors[role],linestyles=style,
                                                linewidths=2,label=name+suffix))
                points.extend(p for segment in segments for p in segment)
        if profile.isolated_points:
            ax.scatter([p.t for p in profile.isolated_points],[p.h for p in profile.isolated_points],
                       color=colors[role],marker='o',label=name+' — kontakt punktowy')
    for model,profile in additional:
        segments = [[(s.start.t,s.start.h),(s.end.t,s.end.h)] for f in profile.fragments for s in f.spans]
        conflicts = conflict_gaps(profile)
        label = model_label(model)
        if conflicts:
            label += ' — niepełny: konflikt wysokości' if segments or profile.isolated_points else ' — cały profil: konflikt wysokości'
        if segments or conflicts and not profile.isolated_points:
            # An empty collection supplies only a legend entry for an entirely
            # ambiguous model; no made-up profile or bounding heights.
            ax.add_collection(LineCollection(segments,colors=model.color,linewidths=2,label=label))
            points.extend(p for segment in segments for p in segment)
        if profile.isolated_points:
            ax.scatter([p.t for p in profile.isolated_points],[p.h for p in profile.isolated_points],
                       color=model.color,label=label if not segments else None)
            points.extend((p.t,p.h) for p in profile.isolated_points)
    ax.autoscale_view()
    domain = comp.measurement_ranges if comp else ()
    if domain:
        lo,hi = domain[0][0],domain[-1][1]
        margin = max((hi-lo)*.03,1e-6)
        ax.set_xlim(lo-margin,hi+margin)
        heights = [h for t,h in points if lo <= t <= hi]
        if heights:
            a,b = min(heights),max(heights)
            padding = max((b-a)*.1,.1)
            ax.set_ylim(a-padding,b+padding)
    ax.axvline(0,color=fg,linestyle='-.',linewidth=.8,label='Oś (domiar 0)')
    # Public geometry and display both use increasing offset: left negative.
    ax.text(0, 1.01, 'LEWA (−)', transform=ax.transAxes, ha='left', color=fg, fontsize=9)
    ax.text(1, 1.01, 'PRAWA (+)', transform=ax.transAxes, ha='right', color=fg, fontsize=9)
    title = f'Przekrój {format_chainage(section.station)}'
    if not profiles_only: title += ' | '+section_status(section).split(';')[0]
    sampling=getattr(section,'sampling',None)
    if sampling and sampling.shifted:
        title+=f'\nPobranie {format_chainage(sampling.selected.frame.station)} (dokładnie {sampling.selected.frame.station!r} m)'
    if comp:
        title += f'\nWykop {comp.cut_area:.3f} m² · Nasyp {comp.fill_area:.3f} m²'
        if not comp.complete: title += ' (pola częściowe)'
    elif getattr(section,'areas',None) is not None:
        title+=f'\nWykop {section.areas.cut_area:.3f} m² · Nasyp {section.areas.fill_area:.3f} m²'
    if show_title:ax.set_title(title,color=fg,fontsize=11)


def legend_items(ax, *, complete=False, dark=False):
    """Separate legend widgets, outside data axes even in a small window."""
    items = []
    for handle,label in zip(*ax.get_legend_handles_labels()):
        if isinstance(handle,PolyCollection):
            color = to_hex(handle.get_facecolor()[0])
            symbol = '▧' if label == 'Wykop' else '▨'
        elif isinstance(handle,LineCollection):
            color = to_hex(handle.get_colors()[0])
            symbol = '– –' if label == 'Odniesienie — ekstrapolacja' else '···' if label in (
                'Pomiar — luka połączona','Odniesienie — luka połączona') else '━'
        else:
            color = to_hex(handle.get_color()) if hasattr(handle,'get_color') else to_hex(handle.get_facecolor()[0])
            symbol = '●' if isinstance(handle,PathCollection) else '┆'
        items.append((symbol,label,color))
    if complete:
        # A stable key for every drawing style, including absent categories.
        measurement = '#ed9853' if dark else '#a54b12'
        reference = '#75c9ff' if dark else '#1764a0'
        known = (('▧','Wykop','#c37762'),('▨','Nasyp','#3ca99b'),
            ('━','Pomiar',measurement),('━','Odniesienie',reference),
            ('┆','Oś (domiar 0)','#edf3f5' if dark else '#172832'),
            ('···','Pomiar — luka połączona',measurement),('···','Odniesienie — luka połączona',reference),
            ('– –','Odniesienie — ekstrapolacja',reference),
            ('●','Pomiar — kontakt punktowy',measurement),('●','Odniesienie — kontakt punktowy',reference))
        by_label = {label:(symbol,label,color) for symbol,label,color in items}
        known_labels = {item[1] for item in known}
        items = [by_label.get(item[1],item) for item in known]+[item for item in items if item[1] not in known_labels]
    return tuple(items)


def scale_description(ax):
    """Rendered scale ratio; has no effect on values or engineering results."""
    lo,hi = ax.get_xlim()
    a,b = ax.get_ylim()
    box = ax.get_window_extent()
    if box.width <= 0 or box.height <= 0 or lo == hi or a == b:
        return 'Skale domiaru i wysokości dopasowywane niezależnie.'
    ratio = (box.height/abs(b-a))/(box.width/abs(hi-lo))
    return f'Skale dopasowywane niezależnie. Skala wysokości względem domiaru: {ratio:.1f}× (tylko widok).'
