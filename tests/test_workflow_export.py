from datetime import date
import pytest
from pypdf import PdfReader
from obmiarownia.engine import analyze, calculate, Options
from obmiarownia.workflow import Workflow
from obmiarownia.report import export_pdf
from obmiarownia.view import render
from test_engine import square


def test_invalidation_and_stale_worker():
    state = Workflow()
    a = analyze(square(3),options=Options('B'))
    assert not state.ready
    assert state.set_analysis(a,0) and state.ready
    state.result = calculate(a)
    state.invalidate()
    assert not state.ready and state.result is None
    assert not state.set_analysis(a,0)
    assert state.set_analysis(a,1)


def test_report_text_and_polish_font(tmp_path):
    a = analyze(square(2),options=Options('B'))
    r = calculate(a)
    r.messages += ['⚠ Test ostrzeżenia: pominięto obszar.']
    png = render(a.top,75,False)
    pdf = tmp_path/'raport.pdf'
    export_pdf(pdf,'Hałda ćwiczeniowa - Łódź','2026-12-03',r,png,75)
    text = '\n'.join(page.extract_text() for page in PdfReader(pdf).pages)
    assert 'Hałda ćwiczeniowa' in text and 'Łódź' in text
    assert 'Bilans objętości' in text and 'Wykop' in text
    assert '03.12.2026' in text and '2,00' in text
    assert len(PdfReader(pdf).pages) == 1
    with pytest.raises(ValueError):
        export_pdf(pdf,'x','bad',r,png,75)
