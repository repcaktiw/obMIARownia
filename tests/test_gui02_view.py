"""Compact view changes presentation only; geometry and complete key stay intact."""
from types import SimpleNamespace
import pytest
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import PolyCollection
from matplotlib.colors import to_hex
from obmiarownia.cross_section_view import draw_section,legend_items
from obmiarownia.profile_comparison import compare_profiles
from test_earthworks_classification import profile


@pytest.mark.parametrize('dark',[False,True])
def test_compact_plot_keeps_regions_offsets_and_diagnostic_line_styles(dark):
    comp = compare_profiles(profile((3,-2)),profile((0,0)))
    section = SimpleNamespace(station=123.456,status='valid',comparison=comp,
        areas=comp.to_section_areas(123.456),diagnostics=comp.diagnostics,
        measurement_profile=comp.measurement,reference_profile=comp.reference)
    figure = Figure(figsize=(7,4));FigureCanvasAgg(figure)
    ax = figure.add_subplot()
    draw_section(ax,section,dark,show_title=False);figure.canvas.draw()
    assert ax.get_title()=='' and not ax.xaxis_inverted()
    assert ax.get_xlabel()=='Domiar [m]' and ax.get_ylabel()=='Rzędna H [m]'
    for label,color,hatch in [('Wykop','#c37762','///'),('Nasyp','#3ca99b','\\\\')]:
        drawing = next(c for c in ax.collections if isinstance(c,PolyCollection) and c.get_label()==label)
        assert to_hex(drawing.get_facecolor()[0])==color and drawing.get_hatch()==hatch
    key = legend_items(ax,complete=True,dark=dark)
    assert len(key)==10 and {'Wykop','Nasyp','Pomiar','Odniesienie','Oś (domiar 0)'} <= {v[1] for v in key}
    assert {'Pomiar — luka połączona','Odniesienie — ekstrapolacja','Pomiar — kontakt punktowy'} <= {v[1] for v in key}
    assert comp.cut_area==2 and comp.fill_area==4.5


@pytest.mark.parametrize('dark',[False,True])
def test_empty_plot_has_full_key_even_without_work_categories(dark):
    figure=Figure();ax=figure.add_subplot();draw_section(ax,None,dark,show_title=False)
    key=legend_items(ax,complete=True,dark=dark)
    assert len(key)==10
    assert ('▧','Wykop','#c37762') in key and ('▨','Nasyp','#3ca99b') in key
    assert len(ax.texts)==1 and 'Wykonaj obliczenia' in ax.texts[0].get_text()
