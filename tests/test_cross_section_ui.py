"""Headless tests of actual GUI state, engine adapters and rendered geometry."""
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from matplotlib.figure import Figure
from matplotlib.collections import LineCollection

from obmiarownia.cross_section_ui import (
    SectionRequest, SectionUIState, prepare_sections, table_values, section_status, diagnostic_summary,
    axis_side_limits,
)
from obmiarownia.cross_section_view import draw_section
from obmiarownia.model import Mesh
from obmiarownia.terrain_profile import intersect_tin,SectionLine
from obmiarownia.profile_comparison import compare_profiles


DATA = Path(__file__).parent/'data/cross_sections'


def request():
    return SectionRequest(str(DATA/'alignments/droga_Synt1.xml'),0,
        str(DATA/'tin_profiles/synt1_102.xml'),0,str(DATA/'tin_profiles/synt1_odniesienie.xml'),0,
        '0','750','250','from_start',False,'-20','20')


@pytest.fixture(scope='module')
def run():
    return prepare_sections(request()).calculate()


def test_real_ui_request_passes_through_existing_engine_and_table(run):
    assert run.table.total_fill_volume == pytest.approx(90000,abs=.01)
    assert run.table.balance == pytest.approx(90000,abs=.01)
    first,second = table_values(run,0),table_values(run,1)
    assert first[0:3] == ('0+000.00','0.000','120.000')
    assert first[3:8] == ('—',)*5
    assert second[3:8] == ('250.000','0.000','120.000','0.000','30000.000')


@pytest.mark.parametrize('changes', [dict(step='0'),dict(step='-1'),dict(step='nan'),
    dict(start='500',end='250'),dict(start='bad'),dict(t_min='1',t_max=''),
    dict(t_min='2',t_max='1'),dict(axis_path=''),dict(mode='wrong'),dict(end='999999')])
def test_invalid_form_settings_are_rejected(changes):
    with pytest.raises(ValueError): prepare_sections(replace(request(),**changes))


def test_decimal_comma_and_blank_range_defaults_are_supported():
    prepared = prepare_sections(replace(request(),start='',end='',step='25,5',t_min='',t_max=''))
    assert prepared.settings['start'] == prepared.axis.info.station_start
    assert prepared.settings['end'] == prepared.axis.station_end
    assert prepared.settings['step'] == 25.5 and prepared.settings['t_range'] is None


@pytest.mark.parametrize('left,right,expected', [
    ('15', '15', (-15, 15)), ('12,5', '7.25', (-12.5, 7.25)),
    ('0', '8', (0, 8)), ('8', '0', (-8, 0)),
])
def test_distances_from_axis_reach_engine_with_correct_sides(left, right, expected):
    limits = axis_side_limits(left, right)
    prepared = prepare_sections(replace(request(), t_min=limits[0], t_max=limits[1]))
    assert prepared.settings['t_range'] == expected


def test_blank_axis_distances_keep_full_model_extent():
    assert axis_side_limits(' ', '') == ('', '')


@pytest.mark.parametrize('left,right', [
    ('15', ''), ('', '15'), ('-15', '15'), ('15', '-15'),
    ('0', '0'), ('nan', '15'), ('15', 'inf'), ('x', '15'),
])
def test_invalid_axis_distances_are_rejected(left, right):
    with pytest.raises(ValueError):
        axis_side_limits(left, right)


def test_revision_invalidation_rejects_stale_jobs_and_clears_selection(run):
    state = SectionUIState()
    prepared = object()
    assert state.set_prepared(prepared,0)
    assert state.set_result(run,0)
    state.select(2)
    assert state.section is run.sections[2]
    state.invalidate()
    assert state.section is state.prepared is state.run is None
    assert not state.set_prepared(prepared,0)
    assert not state.set_result(run,0)
    assert not state.set_result(run,1)  # requires a current preparation
    with pytest.raises(ValueError): state.select(0)


def test_selected_index_is_not_parsed_from_rounded_station_text(run):
    state = SectionUIState()
    state.set_prepared(object(),0)
    state.set_result(run,0)
    state.select(3)
    assert state.section.station == 750
    with pytest.raises(ValueError): state.select(4)


@pytest.mark.parametrize('dark',[False,True])
def test_plot_uses_engine_geometry_and_theme(run,dark):
    fig = Figure()
    ax = fig.add_subplot()
    draw_section(ax,run.sections[1],dark)
    labels = ax.get_legend_handles_labels()[1]
    assert {'Nasyp','Pomiar','Odniesienie','Oś (domiar 0)'} <= set(labels)
    collection = next(c for c in ax.collections if isinstance(c,LineCollection) and c.get_label() == 'Pomiar')
    span = run.sections[1].comparison.measurement_spans[0]
    assert collection.get_segments()[0].tolist() == [[span.start.t,span.start.h],[span.end.t,span.end.h]]
    assert 'Przekrój 0+250.00' in ax.get_title() and '120.000' in ax.get_title()


def test_incomplete_table_never_displays_interval_values_as_zero(run):
    # Use the same presentation contract with an explicitly incomplete engine
    # result, without running any duplicate geometry arithmetic in the adapter.
    section = run.sections[0]
    comparison = replace(section.comparison,complete=False)
    section = replace(section,comparison=comparison,areas=None)
    incomplete = replace(run,table=None,sections=(section,))
    assert table_values(incomplete,0)[3:8] == ('—',)*5
    assert 'Niepełny' in section_status(section)
    ax = Figure().add_subplot()
    draw_section(ax,section)
    assert 'pola częściowe' in ax.get_title()


def test_warning_labels_distinguish_zero_missing_and_extrapolation(run):
    section = run.sections[0]
    zero = replace(section,areas=replace(section.areas,fill_area=0,cut_area=0))
    assert section_status(zero) == 'Poprawny — pola 0'
    diagnostics = [SimpleNamespace(code='missing_measurement'),SimpleNamespace(code='reference:extrapolated_left')]
    assert diagnostic_summary(diagnostics) == 'Brak pomiaru; Ekstrapolacja odniesienia'


def rectangle(lo,hi,h0,h1):
    return Mesh('plane',[(-1,lo,h0),(1,lo,h0),(1,hi,h1),(-1,hi,h1)],[[0,1,2],[0,2,3]],unit='meter')


def display_section(comparison,status='valid'):
    return SimpleNamespace(station=0,comparison=comparison,measurement_profile=comparison.measurement,
        reference_profile=comparison.reference,areas=comparison.to_section_areas(0),
        status=status,diagnostics=comparison.diagnostics)


def test_extrapolated_reference_uses_engine_segments_and_dashed_style():
    line = SectionLine((0,0),(0,1))
    comp = compare_profiles(intersect_tin(rectangle(0,10,10,10),line),
                            intersect_tin(rectangle(2,8,5,11),line))
    ax = Figure().add_subplot()
    draw_section(ax,display_section(comp))
    collection = next(c for c in ax.collections if c.get_label() == 'Odniesienie — ekstrapolacja')
    assert [s.tolist() for s in collection.get_segments()] == [[[0,3],[2,5]],[[8,11],[10,13]]]
    assert collection.get_linestyles()[0][1] is not None
    assert 'Ekstrapolacja odniesienia' in section_status(display_section(comp))


def test_disconnected_measurement_plot_never_joins_the_gap():
    left,right = rectangle(0,2,10,10),rectangle(8,10,10,10)
    import numpy as np
    mesh = Mesh('two parts',np.vstack((left.points,right.points)),np.vstack((left.faces,right.faces+4)),unit='meter')
    line = SectionLine((0,0),(0,1))
    comp = compare_profiles(intersect_tin(mesh,line),intersect_tin(rectangle(0,10,0,0),line))
    ax = Figure().add_subplot()
    draw_section(ax,display_section(comp,'measurement_disconnected'))
    collection = next(c for c in ax.collections if c.get_label() == 'Pomiar')
    assert all(segment[-1,0] <= 2 or segment[0,0] >= 8 for segment in collection.get_segments())


def test_internal_hole_bridge_has_separate_dotted_plot_geometry():
    raw = json.loads((DATA/'tin_profiles/analytic-meshes.json').read_bytes())['meshes']['hole']
    line = SectionLine((0,0),(1,0))
    measurement = intersect_tin(Mesh('hole',raw['points'],raw['faces'],unit='meter'),line)
    comp = compare_profiles(measurement,intersect_tin(rectangle(-3,3,0,0),line))
    ax = Figure().add_subplot()
    draw_section(ax,display_section(comp))
    collection = next(c for c in ax.collections if c.get_label() == 'Pomiar — luka połączona')
    assert collection.get_segments()[0].tolist() == [[-1,100],[1,100]]
    assert collection.get_linestyles()[0][1] is not None
