"""Nominal station identity, decimal parsing and safe presentation aliases."""
from decimal import Decimal, localcontext
import sys
import pytest
from obmiarownia.station_search import StationIndex,parse_station_query


@pytest.mark.parametrize('text,value', [('240','240'),('0+240','240'),('0+240,00','240.00'),
    ('1+025.12345678901234567890123456789','1025.12345678901234567890123456789'),
    ('−1+025,125','-1025.125'),('-0+000.0049','-.0049'),('+240.5','240.5'),('1e-8','0.00000001')])
def test_decimal_parser_never_uses_float_or_context_rounding(text,value):
    with localcontext() as context:
        context.prec=5
        assert parse_station_query(text).value==Decimal(value)


@pytest.mark.parametrize('text',['NaN','inf','0+-20','0+1000','240abc','1e999999999','1e-999999',' '*3+'1 240'])
def test_malformed_and_unsupported_queries_are_explicit(text):
    result=StationIndex([0,240]).search(text)
    assert result.error and not result.indices and result.automatic is None


@pytest.mark.parametrize('query',['240','0+240','0+240,00','000240.000'])
def test_common_spellings_accept_unique_exact_station(query):
    result=StationIndex([0,20,240,300]).search(query)
    assert result.indices==(2,) and result.automatic==2


def test_prefix_is_not_nearest_station_or_automatic_selection():
    index=StationIndex([24,240,2400,2410])
    assert index.search('240').indices==(1,2)
    assert index.search('240').automatic is None
    assert index.search('0+240').indices==(1,)
    assert index.search('0+240').automatic==1
    assert not index.search('239.999').indices
    assert StationIndex([240]).search('24').automatic is None
    assert StationIndex([240]).search('24').indices==(0,)


@pytest.mark.parametrize('query',['240','0+240','0+240,00','240.00'])
def test_equal_display_chainages_require_explicit_row_even_with_one_exact_value(query):
    index=StationIndex([240,240.001,240.004])
    assert index.search(query).indices==(0,1,2)
    assert index.search(query).automatic is None
    assert index.search('240.001').automatic==1
    assert '240.001 m' in index.labels[1]


def test_unique_rounded_alias_never_accepts_as_exact():
    index=StationIndex([240.001])
    assert index.search('0+240,00').indices==(0,)
    assert index.search('0+240,00').automatic is None
    assert index.search('240.001').automatic==0


def test_sign_zero_carry_and_duplicate_station_ids():
    index=StationIndex([-.0049,0,999.9999,1000,-1025.125,0])
    assert index.search('0.00').indices==(0,1,5)
    assert index.search('0.00').automatic is None
    assert index.search('-0+000.0049').automatic==0
    assert index.search('1+000.00').indices==(2,3)
    assert index.search('1+000.00').automatic is None
    assert index.search('−1+025,125').automatic==4
    assert index.search('0+').indices==(0,1,2,5)  # includes the zero display alias


def test_full_float_repr_and_extreme_ranges_preserve_identity():
    stations=[1e-300,240.00000000000003,sys.float_info.max]
    index=StationIndex(stations)
    for i,station in enumerate(stations):
        assert index.search(repr(station)).automatic==i
    assert not index.search('240.00000000000002').indices


def test_empty_and_large_prefix_results_are_complete_and_in_original_order():
    index=StationIndex(range(50_000))
    assert len(index.search('').indices)==50_000
    result=index.search('240')
    assert result.indices==(240,2400,2401,2402,2403,2404,2405,2406,2407,2408,2409,
                            *range(24000,24100))
    assert result.automatic is None
    assert index.search('24+000.00').automatic==24000
