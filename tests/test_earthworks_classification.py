"""Physical category oracles, independent of production-generated expectations."""
import hashlib
import json
import os
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import PolyCollection
from matplotlib.colors import to_hex
from shapely.geometry import Polygon

from obmiarownia.terrain_profile import SectionLine,intersect_tin
from obmiarownia.model import Mesh
from obmiarownia.profile_comparison import compare_profiles
from obmiarownia.earthworks_table import build_earthworks_table
from obmiarownia.cross_section_ui import table_values,format_volume
from obmiarownia.cross_section_view import draw_section,legend_items
from reference_categories import stage2_categories


ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'tests/data/cross_sections'
LINE=SectionLine((0,0),(0,-1))  # right normal of an eastbound route


def profile(heights,lo=-3,hi=2):
    # N=-3..2 -> domiar -2..3. Heights are explicit source E/N values.
    mesh=Mesh('physical',[(-1,lo,heights[0]),(1,lo,heights[0]),
                          (1,hi,heights[1]),(-1,hi,heights[1])],[(0,1,2),(0,2,3)],unit='meter')
    return intersect_tin(mesh,LINE)


@pytest.mark.parametrize('height,cut,fill',[(2,0,10),(-2,10,0),(0,0,0)])
def test_height_relation_controls_region_category_area_and_balance(height,cut,fill):
    m,r=profile((height,height)),profile((0,0))
    result=compare_profiles(m,r)
    assert result.complete and not result.measurement_missing
    assert (result.cut_area,result.fill_area)==(cut,fill)
    assert {region.kind for region in result.regions} == ({'fill'} if height>0 else {'cut'} if height<0 else set())
    for region in result.regions:
        assert Polygon(region.vertices).area==10
    table=build_earthworks_table([result.to_section_areas(0),result.to_section_areas(25)])
    assert (table.total_cut_volume,table.total_fill_volume)==(cut*25,fill*25)
    assert table.balance==(fill-cut)*25
    assert result.measurement is m and result.reference is r


@pytest.mark.parametrize('swap',[False,True])
def test_crossing_and_role_swap_keep_geometry_and_absolute_areas(swap):
    m,r=profile((3,-2)),profile((0,0))  # H=domiar, intersection at 0
    if swap:m,r=r,m
    result=compare_profiles(m,r)
    assert result.intersection_points==((0,0),)
    assert (result.cut_area,result.fill_area)==((4.5,2) if swap else (2,4.5))
    # Geometry is the same two independent triangles after swapping roles.
    expected=[Polygon([(-2,-2),(0,0),(-2,0)]),Polygon([(0,0),(3,3),(3,0)])]
    assert sorted(region.area for region in result.regions)==[2,4.5]
    for region in result.regions:
        assert min(Polygon(region.vertices).symmetric_difference(p).area for p in expected)<1e-12
    table=build_earthworks_table([result.to_section_areas(0),result.to_section_areas(25)])
    assert table.balance==(-62.5 if swap else 62.5)


@pytest.mark.parametrize('height,kind',[(2,'fill'),(-2,'cut')])
def test_reference_extrapolation_participates_in_the_correct_category(height,kind):
    result=compare_profiles(profile((height,height)),profile((0,0),lo=-1,hi=1))
    assert {e.side for e in result.reference_extensions}=={'left','right'}
    assert result.complete and all(region.kind==kind for region in result.regions)
    assert sum(region.area for region in result.regions)==10
    assert any(edge.origin=='reference_extrapolation' for region in result.regions for edge in region.reference_spans)


@pytest.mark.parametrize('dark',[False,True])
def test_gui_table_plot_legend_and_colors_follow_engine_categories(dark):
    result=compare_profiles(profile((3,-2)),profile((0,0)))
    table=build_earthworks_table([result.to_section_areas(0),result.to_section_areas(25)])
    section=SimpleNamespace(station=0,status='valid',comparison=result,diagnostics=result.diagnostics,
        areas=result.to_section_areas(0),measurement_profile=result.measurement,reference_profile=result.reference)
    run=SimpleNamespace(table=table,sections=(section,))
    assert table_values(run,0)[:3]==('0+000.00','2.000','4.500')
    assert format_volume(table.total_cut_volume)=='50,000'
    assert format_volume(table.total_fill_volume)=='112,500'
    assert format_volume(table.balance,signed=True)=='+62,500'
    fig=Figure();FigureCanvasAgg(fig);ax=fig.add_subplot();draw_section(ax,section,dark);fig.canvas.draw()
    for label,kind,color,hatch in [('Wykop','cut','#c37762','///'),('Nasyp','fill','#3ca99b','\\\\')]:
        collection=next(c for c in ax.collections if isinstance(c,PolyCollection) and c.get_label()==label)
        assert to_hex(collection.get_facecolor()[0])==color and collection.get_hatch()==hatch
        expected=next(region for region in result.regions if region.kind==kind)
        assert Polygon(collection.get_paths()[0].vertices).symmetric_difference(Polygon(expected.vertices)).area<1e-12
        assert any(item[1:]==(label,color) for item in legend_items(ax))
    assert not ax.xaxis_inverted() and ax.get_xlabel()=='Domiar [m]'


def test_original_stage2_geometry_is_preserved_and_workbook_is_not_reclassified():
    raw=(DATA/'reference-values.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455'
    original=json.loads(raw);current=stage2_categories(original)
    assert current['workbook']==original['workbook']  # supplied named fields, not profile classification
    assert Decimal(original['sections']['synt1_flat_0']['areas']['cut'])==120
    assert current['sections']['synt1_flat_0']['areas']['fill']==original['sections']['synt1_flat_0']['areas']['cut']
    assert current['sections']['synt1_flat_0']['polygons']['fill']==original['sections']['synt1_flat_0']['polygons']['cut']


def test_local_jd3a_80_and_screenshot_grid_have_correct_physical_categories():
    from obmiarownia.alignment import load_alignment
    from obmiarownia.landxml import load
    from obmiarownia.earthworks_process import run_earthworks
    folder=Path(os.environ.get('OBMIAROWNIA_PROFILE_DATA_DIR',ROOT/'_DATA'))
    manifest=json.loads((DATA/'tin_profiles/sources.json').read_bytes())
    axis_hash=json.loads((DATA/'arcs/reference-values.json').read_bytes())['sources_sha256']['_DATA/real2/JD3a.xml']
    paths=[folder/'real2/JD3a.xml']+[folder/Path(manifest['local_cases'][i]['path']).relative_to('_DATA') for i in (1,2)]
    for path in paths:
        if not path.is_file():pytest.skip(f'Brak lokalnego źródła {path}')
    for path,digest in zip(paths,[axis_hash]+[manifest['local_cases'][i]['sha256'] for i in (1,2)],strict=True):
        assert hashlib.sha256(path.read_bytes()).hexdigest()==digest,f'Niezgodny hash {path}'
    a=load_alignment(paths[0]);run=run_earthworks(a,load(paths[1]),load(paths[2]),0,a.station_end,20,include_vertices=False)
    assert [s.station for s in run.sections]==[0,20,40,60,80,100,a.station_end]
    s=run.sections[4];comp=s.comparison
    assert comp.fill_area>comp.cut_area>0 and run.table.balance>0
    assert max(comp.regions,key=lambda r:r.area).kind=='fill'
    for region in comp.regions:
        for m,r in zip(region.measurement_spans,region.reference_spans,strict=True):
            differences=[m.start[1]-r.start[1],m.end[1]-r.end[1]]
            assert all(d>=0 for d in differences) if region.kind=='fill' else all(d<=0 for d in differences)
    assert sum(s.areas.measurement_missing for s in run.sections)==1
    assert run.sections[-1].geometry_frame.station==112.0730532
    raw=run_earthworks(a,load(paths[1]),load(paths[2]),0,a.station_end,20,include_vertices=False,sampling_policy=None)
    assert sum(s.areas.measurement_missing for s in raw.sections)==2
    # Observational categories, not an independent CAD volume validation.
