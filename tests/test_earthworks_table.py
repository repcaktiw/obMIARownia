"""Supplied-area oracles; no TIN, local data or production-derived expectations."""
from dataclasses import FrozenInstanceError
import hashlib
import json
from math import inf, nan, nextafter
from pathlib import Path

import pytest

from obmiarownia.earthworks_table import (
    EarthworksTableError, MISSING_MEASUREMENT, SectionAreas, SectionDiagnostic,
    build_earthworks_table,
)


REFERENCE = Path(__file__).parent / 'data/cross_sections/reference-values.json'
REFERENCE_HASH = '4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455'


@pytest.fixture(scope='module')
def reference():
    data = REFERENCE.read_bytes()
    assert hashlib.sha256(data).hexdigest() == REFERENCE_HASH
    return json.loads(data)


def workbook_sections(workbook):
    return [SectionAreas(float(s), float(c), float(f)) for s, c, f in zip(
        workbook['stations'], workbook['cut_areas'], workbook['fill_areas'], strict=True)]


def test_workbook_rows_means_intervals_and_totals(reference):
    workbook = reference['workbook']
    result = build_earthworks_table(workbook_sections(workbook))
    assert len(result.rows) == 11
    assert result.rows[0].interval is None
    assert (result.rows[0].cut_area, result.rows[0].fill_area) == (1, 7)
    for row, expected in zip(result.rows[1:], workbook['intervals'], strict=True):
        interval = row.interval
        assert row.station == interval.station_end == float(expected['station'])
        assert interval.distance == float(expected['distance'])
        assert interval.mean_cut_area == float(expected['mean_cut'])
        assert interval.mean_fill_area == float(expected['mean_fill'])
        assert interval.cut_volume == float(expected['cut'])
        assert interval.fill_volume == float(expected['fill'])
        assert not row.measurement_missing and row.diagnostics == interval.diagnostics == ()
    assert result.total_cut_volume == float(workbook['totals']['cut']) == 10800
    assert result.total_fill_volume == float(workbook['totals']['fill']) == 7150
    assert result.balance == -3650
    assert result.balance_decision_required is None


def test_unequal_spacing(reference):
    expected = reference['workbook']['uneven_three_rows']
    result = build_earthworks_table(workbook_sections(expected))
    assert [row.interval.distance for row in result.rows[1:]] == [10, 30]
    assert [row.interval.cut_volume for row in result.rows[1:]] == [360, 1530]
    assert [row.interval.fill_volume for row in result.rows[1:]] == [80, 405]
    assert result.total_cut_volume == float(expected['total_cut']) == 1890
    assert result.total_fill_volume == float(expected['total_fill']) == 485


@pytest.mark.parametrize('case', [
    'synt1_flat', 'synt1_A', 'synt1_V',
    'synt2_fixed_with_bend', 'synt2_fixed_without_bend',
    'synt2_full_with_bend', 'synt2_full_without_bend',
])
@pytest.mark.parametrize('swap_roles', [False, True])
def test_stage2_supplied_areas_and_volumes(reference, case, swap_roles):
    # Areas and expected volumes are independently saved stage-2 numbers.
    expected = reference['volumes'][case]
    stations = [expected['intervals'][0]['from_station']] + [
        interval['to_station'] for interval in expected['intervals']]
    prefix = case.removesuffix('_with_bend').removesuffix('_without_bend')
    sections = []
    cut_key, fill_key = ('fill', 'cut') if swap_roles else ('cut', 'fill')
    for station in stations:
        saved = reference['sections'][f'{prefix}_{station}']
        assert saved['station'] == station
        areas = saved['areas']
        sections.append(SectionAreas(float(station), float(areas[cut_key]), float(areas[fill_key])))
    result = build_earthworks_table(sections)
    # Float64 arithmetic, much tighter than the golden acceptance 0.01 m³.
    for row, saved in zip(result.rows[1:], expected['intervals'], strict=True):
        assert row.interval.station_start == float(saved['from_station'])
        assert row.interval.station_end == float(saved['to_station'])
        assert row.interval.distance == pytest.approx(float(saved['distance']), abs=1e-12, rel=0)
        assert row.interval.cut_volume == pytest.approx(float(saved[cut_key]), abs=1e-7, rel=0)
        assert row.interval.fill_volume == pytest.approx(float(saved[fill_key]), abs=1e-7, rel=0)
    assert result.total_cut_volume == pytest.approx(float(expected['total'][cut_key]), abs=1e-7, rel=0)
    assert result.total_fill_volume == pytest.approx(float(expected['total'][fill_key]), abs=1e-7, rel=0)


def test_singleton_has_areas_but_no_interval_or_volume():
    source = SectionAreas(-23, 12.345, 67.89)
    result = build_earthworks_table([source])
    row, = result.rows
    assert row.source is source and row.station == -23
    assert (row.cut_area, row.fill_area) == (12.345, 67.89)
    assert row.interval is None
    assert result.total_cut_volume == result.total_fill_volume == 0
    assert result.balance == 0


def test_zero_areas_are_valid_and_do_not_imply_missing_measurement():
    result = build_earthworks_table([SectionAreas(0, 0, 0), SectionAreas(25, 0, 0)])
    assert all(not row.measurement_missing and not row.diagnostics for row in result.rows)
    assert result.rows[1].interval.diagnostics == ()
    assert result.total_cut_volume == result.total_fill_volume == 0


@pytest.mark.parametrize('missing_first', [False, True])
def test_missing_endpoint_still_contributes_125_cubic_metres(missing_first):
    flags = (True, False) if missing_first else (False, True)
    result = build_earthworks_table([
        SectionAreas(s, 0 if missing else 10, 0, measurement_missing=missing)
        for s, missing in zip((0, 25), flags, strict=True)])
    assert result.total_cut_volume == 125 and result.total_fill_volume == 0
    interval = result.rows[1].interval
    ref, = interval.diagnostics
    assert ref.section_index == (0 if missing_first else 1)
    assert ref.station == (0 if missing_first else 25)
    assert ref.diagnostic.code == MISSING_MEASUREMENT


def test_missing_middle_links_alert_and_existing_diagnostics_to_both_intervals():
    notice = SectionDiagnostic('survey_failure', 'Nie udało się odczytać pomiaru.')
    result = build_earthworks_table([
        SectionAreas(0, 10, 4),
        SectionAreas(25, 0, 0, (notice,), measurement_missing=True),
        SectionAreas(50, 20, 8),
    ])
    middle = result.rows[1]
    assert middle.measurement_missing
    assert middle.diagnostics[0] is notice
    assert [item.code for item in middle.diagnostics] == ['survey_failure', MISSING_MEASUREMENT]
    for row in result.rows[1:]:
        assert tuple(ref.diagnostic for ref in row.interval.diagnostics) == middle.diagnostics
        assert all(ref.section_index == 1 and ref.station == 25 for ref in row.interval.diagnostics)
    assert [row.interval.cut_volume for row in result.rows[1:]] == [125, 250]
    assert [row.interval.fill_volume for row in result.rows[1:]] == [50, 100]
    assert (result.total_cut_volume, result.total_fill_volume) == (375, 150)


def test_explicit_missing_status_zeroes_areas_and_keeps_supplied_values():
    source = SectionAreas(25, 123, 456, measurement_missing=True)
    result = build_earthworks_table([SectionAreas(0, 10, 0), source])
    row = result.rows[1]
    assert row.source is source
    assert (source.cut_area, source.fill_area) == (123, 456)
    assert (row.cut_area, row.fill_area) == (0, 0)
    assert row.interval.cut_volume == 125
    assert row.interval.fill_volume == 0
    assert row.diagnostics[0].code == MISSING_MEASUREMENT


def test_missing_singleton_retains_alert_without_inventing_an_interval():
    result = build_earthworks_table([SectionAreas(10, 0, 0, measurement_missing=True)])
    row, = result.rows
    assert row.interval is None and row.measurement_missing
    assert row.diagnostics[0].code == MISSING_MEASUREMENT
    assert result.total_cut_volume == result.total_fill_volume == 0


def test_existing_missing_alert_is_retained_without_duplication():
    alert = SectionDiagnostic(MISSING_MEASUREMENT, 'Brak pomiaru z pliku X.')
    result = build_earthworks_table([SectionAreas(0, 0, 0, (alert,), measurement_missing=True)])
    assert result.rows[0].diagnostics == (alert,)


def test_diagnostics_do_not_implicitly_change_measurement_status():
    notice = SectionDiagnostic('partial_coverage', 'Ograniczone pokrycie.')
    source = SectionAreas(0, 12, 3, (notice,))
    row = build_earthworks_table([source]).rows[0]
    assert row.diagnostics == (notice,) and not row.measurement_missing
    assert (row.cut_area, row.fill_area) == (12, 3)


def test_interval_keeps_both_diagnostic_origins_even_when_messages_are_identical():
    notice = SectionDiagnostic('check', 'Sprawdź dane.')
    result = build_earthworks_table([SectionAreas(0, 2, 0, (notice,)), SectionAreas(10, 3, 0, (notice,))])
    assert [ref.section_index for ref in result.rows[1].interval.diagnostics] == [0, 1]
    assert [ref.station for ref in result.rows[1].interval.diagnostics] == [0, 10]


@pytest.mark.parametrize('value', [nan, inf, -inf, None, 'invalid', True])
@pytest.mark.parametrize('field', ['station', 'cut_area', 'fill_area'])
def test_invalid_or_nonfinite_input(field, value):
    values = dict(station=0, cut_area=1, fill_area=2)
    values[field] = value
    with pytest.raises(EarthworksTableError, match='liczb'):
        build_earthworks_table([SectionAreas(**values)])


@pytest.mark.parametrize('cut,fill', [(-1, 0), (0, -1)])
@pytest.mark.parametrize('missing', [False, True])
def test_negative_areas_are_invalid_even_when_missing(cut, fill, missing):
    with pytest.raises(EarthworksTableError, match='nieujemne'):
        build_earthworks_table([SectionAreas(0, cut, fill, measurement_missing=missing)])


@pytest.mark.parametrize('stations', [(0, 0), (1, 0), (0, 2, 1), (-10, -20)])
def test_duplicate_or_decreasing_stations_are_not_sorted(stations):
    sections = [SectionAreas(s, 1, 1) for s in stations]
    before = tuple(sections)
    with pytest.raises(EarthworksTableError, match='ściśle rosnące'):
        build_earthworks_table(sections)
    assert tuple(sections) == before


def test_no_station_merge_tolerance_and_negative_nonzero_chainage():
    result = build_earthworks_table([SectionAreas(-5, 2, 1), SectionAreas(-2, 2, 1)])
    assert (result.total_cut_volume, result.total_fill_volume) == (6, 3)
    end = nextafter(1.0, inf)
    result = build_earthworks_table([SectionAreas(1, 2, 0), SectionAreas(end, 2, 0)])
    assert result.rows[1].interval.distance == end - 1
    assert result.total_cut_volume > 0


def test_full_values_are_used_without_presentation_rounding():
    # Decimal hand calculation: ((1.23456+2.34567)/2)*3.21098 = 5.7480234627.
    result = build_earthworks_table([SectionAreas(0, 1.23456, 0), SectionAreas(3.21098, 2.34567, 0)])
    assert result.rows[1].interval.mean_cut_area == pytest.approx(1.790115, abs=1e-15, rel=0)
    assert result.total_cut_volume == pytest.approx(5.7480234627, abs=1e-14, rel=0)
    assert result.total_cut_volume != 5.75


def test_iterable_input_and_immutable_result():
    result = build_earthworks_table(SectionAreas(s, 2, 1) for s in (0, 10))
    assert result.total_cut_volume == 20
    with pytest.raises(FrozenInstanceError):
        result.rows[0].cut_area = 5


@pytest.mark.parametrize('sections,match', [
    (None, 'uporządkowany zbiór'),
    ([], 'co najmniej jeden'),
    ([object()], 'SectionAreas'),
    ([SectionAreas(0, 0, 0, diagnostics=('text',))], 'diagnostyka'),
    ([SectionAreas(0, 0, 0, diagnostics=[])], 'diagnostyka'),
    ([SectionAreas(0, 0, 0, diagnostics=(SectionDiagnostic('', 'x'),))], 'diagnostyka'),
    ([SectionAreas(0, 0, 0, diagnostics=(SectionDiagnostic('x', ''),))], 'diagnostyka'),
    ([SectionAreas(0, 0, 0, measurement_missing=1)], 'measurement_missing'),
])
def test_invalid_structure(sections, match):
    with pytest.raises(EarthworksTableError, match=match):
        build_earthworks_table(sections)


@pytest.mark.parametrize('sections', [
    [SectionAreas(-1e308, 0, 0), SectionAreas(1e308, 0, 0)],
    [SectionAreas(0, 1e308, 0), SectionAreas(10, 1e308, 0)],
    [SectionAreas(0, 1e308, 0), SectionAreas(1, 1e308, 0), SectionAreas(2, 1e308, 0)],
])
def test_unrepresentable_distance_volume_or_total_is_rejected(sections):
    with pytest.raises(EarthworksTableError, match='skończona|zakres liczbowy'):
        build_earthworks_table(sections)


def test_finite_large_mean_does_not_overflow_unnecessarily():
    result = build_earthworks_table([SectionAreas(0, 1e308, 0), SectionAreas(1, 1e308, 0)])
    assert result.total_cut_volume == 1e308


@pytest.mark.parametrize('cut,fill,expected', [(2, 5, 30), (5, 2, -30), (2, 2, 0)])
def test_balance_is_fill_minus_cut(cut, fill, expected):
    result = build_earthworks_table([SectionAreas(0, cut, fill), SectionAreas(10, cut, fill)])
    assert result.balance == expected


def test_accurate_sum_of_many_unequal_intervals():
    # Two volumes 5e15, then ten 1 m³ volumes (alternating areas 0 and 2).
    # Naive accumulation of ten separate 1 m³ increments after 1e16 loses them.
    sections = [SectionAreas(0, 0, 0), SectionAreas(1, 1e16, 0),
                SectionAreas(2, 0, 0)]
    sections.extend(SectionAreas(s, 2 if s % 2 else 0, 0) for s in range(3, 13))
    result = build_earthworks_table(sections)
    assert result.total_cut_volume == 10000000000000010.0
