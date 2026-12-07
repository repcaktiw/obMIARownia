"""Presentation conventions and an independent raw-XML endpoint diagnosis."""
from decimal import Decimal as D, localcontext
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
import xml.etree.ElementTree as ET

import pytest
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from shapely.geometry import LineString,Point

from obmiarownia.cross_section_ui import (
    diagnostic_groups,diagnostic_level,diagnostic_summary,source_summary,format_volume,section_status,
)
from obmiarownia.cross_section_view import draw_section,legend_items,scale_description
from obmiarownia.earthworks_table import SectionDiagnostic,SectionDiagnosticRef
from obmiarownia.model import Mesh
from obmiarownia.terrain_profile import intersect_tin,SectionLine
from obmiarownia.profile_comparison import compare_profiles
from obmiarownia.alignment import load_alignment
from obmiarownia.stationing import locate_section


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = json.loads((ROOT/'tests/data/cross_sections/gui/jd3a-endpoint.json').read_bytes())


def test_asymmetric_section_uses_increasing_offset_without_screen_mirroring():
    line = SectionLine((0,0),(0,1))
    def profile(h0,h1):
        return intersect_tin(Mesh('asymmetric',[(-1,-2,h0),(1,-2,h0),(1,5,h1),(-1,5,h1)],
                                  [[0,1,2],[0,2,3]],unit='meter'),line)
    m,r = profile(1,8),profile(0,0)
    comparison = compare_profiles(m,r)
    original = comparison.regions[0].vertices
    section = SimpleNamespace(station=0,status='valid',comparison=comparison,
        areas=comparison.to_section_areas(0),diagnostics=comparison.diagnostics,
        measurement_profile=m,reference_profile=r)
    fig = Figure(figsize=(7,4));FigureCanvasAgg(fig)
    ax = fig.add_subplot();draw_section(ax,section);fig.canvas.draw()
    assert not ax.xaxis_inverted()
    assert ax.transData.transform((-2,1))[0] < ax.transData.transform((5,8))[0]
    assert ax.get_xlabel() == 'Domiar [m]'
    assert {'LEWA (−)', 'PRAWA (+)'} <= {text.get_text() for text in ax.texts}
    measurement = next(c for c in ax.collections if c.get_label() == 'Pomiar')
    assert measurement.get_segments()[0][0].tolist() == [-2,1]
    assert measurement.get_segments()[-1][-1].tolist() == [5,8]
    assert comparison.regions[0].vertices is original  # source data not mirrored
    assert comparison.fill_area == 31.5  # trapezoid 7*(1+8)/2
    assert ax.get_legend() is None  # legend is outside the data canvas in GUI
    assert {'Pomiar','Odniesienie','Nasyp'} <= {label for _,label,_ in legend_items(ax)}


def test_source_information_is_not_an_interval_alert_and_duplicates_are_grouped():
    info = SectionDiagnostic('stationing:line_length_rounding','Zaakceptowane zaokrąglenie.')
    coverage = SectionDiagnostic('reference:uncovered_ranges','Zakres roboczy bez danych.')
    source = (SectionDiagnosticRef(0,0,info),SectionDiagnosticRef(0,0,info),SectionDiagnosticRef(1,25,coverage))
    assert diagnostic_summary(source,include_stations=True) == '—'
    assert source_summary(source).startswith('Informacje źródłowe:')
    grouped = diagnostic_groups(source,'source')
    assert len(grouped) == 2 and grouped[0][-1] == 2
    assert len(source) == 3 and source[0].diagnostic is info


def test_alert_deduplication_preserves_distinct_endpoint_stations():
    a = SectionDiagnostic('reference:extrapolated_left','Lewa granica wykresu.')
    b = SectionDiagnostic('reference:extrapolated_right','Prawa granica wykresu.')
    notices = (SectionDiagnosticRef(0,0,a),SectionDiagnosticRef(0,0,b),SectionDiagnosticRef(1,25,a))
    summary = diagnostic_summary(notices,include_stations=True)
    assert summary == 'Ekstrapolacja odniesienia (przekrój 0+000.00); Ekstrapolacja odniesienia (przekrój 0+025.00)'
    assert len(diagnostic_groups(notices)) == 3  # full technical data remain


def test_missing_status_does_not_repeat_the_same_alert_label():
    section = SimpleNamespace(status='measurement_missing',diagnostics=(
        SectionDiagnostic('missing_measurement','Brak pomiaru.'),
        SectionDiagnostic('measurement:no_intersection','Brak przecięcia.')))
    assert section_status(section) == 'Brak pomiaru — pola 0'
    assert diagnostic_level(section.diagnostics[1]) == 'source'


@pytest.mark.parametrize('value,expected',[(90000,'+90 000,000'),(-3650,'−3 650,000'),(0,'0,000'),(None,'—')])
def test_readable_volume_formatting_is_only_presentation(value,expected):
    assert format_volume(value,signed=True) == expected


def test_rendered_scale_ratio_uses_display_units_only():
    fig = Figure(figsize=(4,2),dpi=100);FigureCanvasAgg(fig)
    ax = fig.add_axes((.1,.1,.8,.8));ax.set_xlim(10,-10);ax.set_ylim(0,10)
    fig.canvas.draw()
    assert '1.0×' in scale_description(ax)
    ax.set_ylim(0,5)
    assert '2.0×' in scale_description(ax)


def test_small_real_gap_is_not_a_contact_on_the_full_section_line():
    mesh = Mesh('behind endpoint',[(0,-1,0),(1,-1,0),(1,1,0),(0,1,0)],[[0,1,2],[0,2,3]],unit='meter')
    line = SectionLine((1+1e-7,0),(0,1))
    result = intersect_tin(mesh,line)
    assert result.status == 'no_intersection' and not result.isolated_points
    assert not LineString([(1+1e-7,-10),(1+1e-7,10)]).intersects(mesh.footprint)


def test_local_jd3a_endpoint_independent_half_plane_and_distance_diagnosis():
    folder = Path(os.environ.get('OBMIAROWNIA_PROFILE_DATA_DIR',ROOT/'_DATA'))
    paths = [folder/name for name in REFERENCE['sources_sha256']]
    for path in paths:
        if not path.is_file():pytest.skip(f'Brak lokalnego źródła {path}')
    for (name,digest),path in zip(REFERENCE['sources_sha256'].items(),paths):
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest,f'Niezgodny hash {name}'
    aroot,mroot = [ET.parse(p).getroot() for p in paths]
    ns = {'l':aroot.tag.split('}')[0][1:]};nm = {'l':mroot.tag.split('}')[0][1:]}
    last = aroot.find('.//l:CoordGeom',ns)[-1]
    with localcontext() as context:
        context.prec = 70
        start = list(map(D,last.find('l:Start',ns).text.split()))
        end = list(map(D,last.find('l:End',ns).text.split()))
        vector = end[1]-start[1],end[0]-start[0]
        length = (vector[0]**2+vector[1]**2).sqrt()
        unit = vector[0]/length,vector[1]/length
        distances = []
        for point in mroot.findall('.//l:Pnts/l:P',nm):
            n,e,h = map(D,point.text.split())
            distances.append((e-end[1])*unit[0]+(n-end[0])*unit[1])
        assert len(distances) == REFERENCE['raw_tin_point_count']
        assert max(distances) < -D('1e-9')  # ALL source triangles are behind the line
        assert abs(-max(distances)-D(REFERENCE['raw_infinite_line_gap_m'])) < D('1e-22')
        assert abs(D(last.get('length'))-length-D(REFERENCE['last_line_declared_minus_coordinate_length_m'])) < D('1e-22')
    from obmiarownia.landxml import load
    axis = load_alignment(paths[0]);mesh = load(paths[1]);frame = locate_section(axis,axis.station_end)
    assert axis.info.name == REFERENCE['alignment'] and frame.station == float(REFERENCE['station'])
    profile = intersect_tin(mesh,frame)
    assert profile.status == 'no_intersection' and profile.candidate_faces == 0
    assert not profile.fragments and not profile.isolated_points
    c,n = frame.center_en,frame.normal_en
    lo,hi = profile.evaluated_range
    full_line = LineString([(c[0]+t*n[0],c[1]+t*n[1]) for t in (lo-10,hi+10)])
    assert full_line.intersection(mesh.footprint).is_empty
    assert full_line.distance(mesh.footprint) > 1e-9
    assert Point(c).distance(mesh.footprint) == pytest.approx(float(REFERENCE['raw_endpoint_to_TIN_distance_m']),abs=2e-9,rel=0)
