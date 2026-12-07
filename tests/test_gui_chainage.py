"""Presentation precision must never become calculation precision."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from obmiarownia.cross_section_ui import (
    BoundaryInput,MODE_LABELS,mode_value,format_chainage,format_boundary,number,
    SectionRequest,prepare_sections,SectionUIState,table_values,diagnostic_summary,user_message,
)
from obmiarownia.earthworks_table import SectionDiagnostic,SectionDiagnosticRef


DATA=Path(__file__).parent/'data/cross_sections'


@pytest.mark.parametrize('value,text',[(0,'0+000.00'),(20,'0+020.00'),
    (112.0830532,'0+112.08'),(1025,'1+025.00'),(-20,'−0+020.00'),
    (-1025,'−1+025.00'),(-112.0830532,'−0+112.08'),(999.999,'1+000.00'),
    (-999.999,'−1+000.00'),(-.004,'0+000.00'),(-.005,'−0+000.01'),(1025.125,'1+025.13')])
def test_chainage_format_sign_carry_and_rounding(value,text):
    assert format_chainage(value)==text


@pytest.mark.parametrize('value',[float('inf'),float('-inf'),float('nan')])
def test_nonfinite_chainage_is_not_formatted(value):
    with pytest.raises(ValueError):format_chainage(value)


@pytest.mark.parametrize('value,expected',[('112,08',112.08),('112.0830532',112.0830532),
    (' -20,25 ',-20.25),('+1e3',1000),('-.5',-.5)])
def test_supported_metre_input(value,expected):
    assert number(value,'Kilometraż')==expected


@pytest.mark.parametrize('text',['0+080.00','1 025','1_025','1,025.00','NaN','inf',''])
def test_ambiguous_or_nonfinite_input_has_clear_error(text):
    with pytest.raises(ValueError,match='wpisz liczbę w metrach'):number(text,'Kilometraż')


def test_source_endpoint_survives_equal_text_writes_and_focus_without_edits():
    f=BoundaryInput();f.set_axis(112.0830532)
    assert f.text=='112,08' and f.request_text('Koniec kilometrażu')==''
    for _ in range(3):
        assert not f.edit(f.text)  # same StringVar value / no actual text edit
        f.accept(112.0830532,112.0830532)
    assert f.from_axis and f.source_value==112.0830532
    assert '112.0830532' in f.description() and 'zaokrąglony' in f.description()


@pytest.mark.parametrize('source,typed,value',[(112.0830532,'112,07',112.07),
    (-13.123456,'-13.25',-13.25),(0,'13,00125',13.00125)])
def test_actual_edit_uses_user_value_even_after_display_normalization(source,typed,value):
    f=BoundaryInput();f.set_axis(source);assert f.edit(typed)
    assert not f.from_axis and float(f.request_text('Kilometraż'))==value
    f.accept(source,value)
    assert f.text==format_boundary(value)
    assert float(f.request_text('Kilometraż'))==value
    assert not f.edit(f.text)
    assert 'wpis użytkownika' in f.description() and repr(source) in f.description()


def test_edit_then_restore_rounded_default_remains_a_user_value():
    f=BoundaryInput();f.set_axis(112.0830532)
    f.edit('112,07');f.edit('112,08')
    assert float(f.request_text('Koniec kilometrażu'))==112.08
    f.accept(112.0830532,112.08)
    assert not f.from_axis and f.user_value==112.08


def test_user_cleared_field_is_invalid_instead_of_silently_restoring_source():
    f=BoundaryInput();f.set_axis(112.0830532);f.edit('')
    with pytest.raises(ValueError):f.request_text('Koniec kilometrażu')
    assert not f.from_axis


def request():
    return SectionRequest(str(DATA/'alignments/droga_Synt1.xml'),0,
        str(DATA/'tin_profiles/synt1_102.xml'),0,str(DATA/'tin_profiles/synt1_odniesienie.xml'),0,
        '13','88','25','full_chainage',False,'-20','20')


@pytest.mark.parametrize('mode,stations',[('full_chainage',[13,25,50,75,88]),
    ('from_start',[13,38,63,88])])
def test_new_labels_keep_grid_and_engine_values(mode,stations):
    prepared=prepare_sections(replace(request(),mode=mode_value(MODE_LABELS[mode])))
    run=prepared.calculate()
    assert [s.station for s in run.sections]==stations
    assert run.table.total_fill_volume==9000 and run.table.total_cut_volume==0
    assert run.table.balance==9000


def test_unknown_mode_is_not_silently_mapped_to_a_different_grid():
    with pytest.raises(ValueError):mode_value('other')


def test_portable_jd3a_defaults_use_full_reader_endpoint_not_form_text():
    f=BoundaryInput();f.set_axis(112.0830532)
    prepared=prepare_sections(replace(request(),axis_path=str(DATA/'arcs/JD3a.xml'),
        start='',end=f.request_text('Koniec kilometrażu'),t_min='',t_max=''))
    assert f.text=='112,08'
    assert prepared.settings['end']==prepared.axis.station_end==112.0830532
    f.edit('112,07')
    edited=prepare_sections(replace(request(),axis_path=str(DATA/'arcs/JD3a.xml'),
        start='',end=f.request_text('Koniec kilometrażu'),t_min='',t_max=''))
    assert edited.settings['end']==112.07


def test_duplicate_display_stations_keep_both_rows_and_full_selection_identity():
    values=[-20.001,-20,20.001,20.004,1025.0]
    sections=tuple(SimpleNamespace(station=s,comparison=SimpleNamespace(cut_area=0,fill_area=0),
        status='valid',areas=SimpleNamespace(cut_area=0,fill_area=0),diagnostics=()) for s in values)
    run=SimpleNamespace(sections=sections,table=None)
    state=SectionUIState();state.set_prepared(object(),0);state.set_result(run,0)
    labels=[table_values(run,i)[0] for i in range(len(values))]
    assert labels[0]==labels[1]=='−0+020.00' and labels[2]==labels[3]=='0+020.00'
    for i,value in enumerate(values):
        state.select(i);assert state.section.station==value
    assert [s.station for s in run.sections]==values  # not sorted lexicographically by labels


def test_colliding_alert_sources_keep_exact_values_and_engine_records():
    notice=SectionDiagnostic('missing_measurement','Brak pomiaru.')
    refs=tuple(SectionDiagnosticRef(i,s,notice) for i,s in enumerate([20.001,20.004]))
    text=diagnostic_summary(refs,include_stations=True)
    assert '20.001' in text and '20.004' in text and text.count('0+020.00')==2
    assert refs[0].station!=refs[1].station


def test_diagnostic_terms_are_adapted_without_mutating_engine_text():
    message='Pikieta poza zakresem pikietażu. Tryb pikietowania. Zachowano oba pikietaże.'
    converted=user_message(message)
    assert 'pikiet' not in converted.lower() and 'kilometraż' in converted
    assert message=='Pikieta poza zakresem pikietażu. Tryb pikietowania. Zachowano oba pikietaże.'
