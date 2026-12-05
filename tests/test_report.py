"""Client report contract: real calculation values, bounded layout, no mutation."""
from copy import deepcopy
import numpy as np
import pytest
from pypdf import PdfReader
from obmiarownia.engine import Options, analyze, calculate
from obmiarownia.model import Mesh
from obmiarownia.report import export_pdf, number, ReportLayoutError, source_name
from obmiarownia.view import render
from obmiarownia import __version__
from test_engine import square, ring


def read_report(tmp_path, analysis, name='Hałda ćwiczeniowa — Łódź', **kwargs):
    result = calculate(analysis, True)
    before = deepcopy(result)
    points, faces = analysis.top.points.copy(), analysis.top.faces.copy()
    path = tmp_path / 'raport.pdf'
    export_pdf(path, name, '2026-12-04', result,
               lambda w,h: render(analysis.top,75,report=True,height=8*h/w),75,
               reference_level=analysis.options.level, **kwargs)
    pdf = PdfReader(path)
    assert len(pdf.pages) == 1
    assert tuple(map(float,pdf.pages[0].mediabox[2:])) == pytest.approx((210/25.4*72,297/25.4*72))
    text = pdf.pages[0].extract_text()
    for label in ('Objętość', 'Wykop', 'Bilans objętości', 'Powierzchnia 2D', 'Powierzchnia 3D',
                  'Najniższa rzędna', 'Najwyższa rzędna', 'Powierzchnia objęta obliczeniami'):
        assert label in text
    for value in (result.above,result.below,result.balance,result.area,*[result.stats[k] for k in ('area2d','area3d','zmin','zmax')]):
        assert number(value) in text
    assert result == before
    np.testing.assert_array_equal(points,analysis.top.points)
    np.testing.assert_array_equal(faces,analysis.top.faces)
    assert not any(term in text for term in ('EPSG','Układy','LandXML','trójkątów.', 'Podpis','Pieczątka',__version__,'obMIARownia','SaiyanPile'))
    return text


@pytest.mark.parametrize('mode', ['A','B','C'])
def test_reference_modes_and_values(tmp_path,mode):
    a = analyze(square(lambda x,y: x-.5),square(0),Options(mode))
    a.top.source = r'C:\private\top.xml'
    if a.bottom:
        a.bottom.source = r'C:\private\bottom.xml'
    text = read_report(tmp_path,a)
    assert 'private' not in text
    if mode == 'C':
        assert 'interpolowana z obwiedni' in text
    elif mode == 'B':
        assert 'Rzędna odniesienia: 0,00 m' in text
    else:
        assert 'Model odniesienia: kwadrat' in text


def test_long_metadata_omission_extrapolation(tmp_path):
    # A ring in a wider top simultaneously omits its hole and extrapolates outside.
    top = square(3,x=-1,width=5)
    points = top.points.copy()
    points[:,1] *= 3
    a = analyze(Mesh('Góra',points,top.faces,'meter','EPSG:2180'),ring(1))
    text = read_report(tmp_path,a,name='Zakład składowania materiałów sypkich — hałda żwiru i piasku w Łodzi, sektor północno-wschodni nr 123',
                       location='Łódź, działka 123/45',contractor='Pracownia pomiarowa Żółć')
    r = calculate(a,True)
    assert r.extrapolated > 0
    assert number(r.extrapolated) + ' m²' in text
    assert number(r.extrapolated_percent) + '%' in text
    assert 'Wynik częściowy' in text


@pytest.mark.parametrize('fill_top,fill_bottom', [(False,False),(True,False),(False,True),(True,True)])
def test_holes_are_disclosed(tmp_path,fill_top,fill_bottom):
    a = analyze(ring(3),ring(1),Options('A',fill_top=fill_top,fill_bottom=fill_bottom))
    text = read_report(tmp_path,a,filled_bottom=fill_bottom)
    if fill_top:
        assert 'Wypełniono dziury modelu góry' in text
    else:
        assert 'Dziury góry poza modelem: 1,00 m²' in text
    if fill_bottom:
        assert 'Wypełniono dziury modelu odniesienia' in text


def test_overflow_does_not_replace_destination(tmp_path):
    a = analyze(square(2),options=Options('B'))
    path = tmp_path/'existing.pdf'
    path.write_bytes(b'original')
    with pytest.raises(ReportLayoutError,match='jednej stronie A4'):
        export_pdf(path,'Bardzo długa nazwa ' * 200,'2026-12-04',calculate(a),b'',45)
    assert path.read_bytes() == b'original'


def test_source_basename():
    assert source_name(r'C:\tajne\model.xml') == 'model.xml'
    assert source_name('/secret/model.xml | Powierzchnia H1D') == 'Powierzchnia H1D'


def test_negative_balance(tmp_path):
    text = read_report(tmp_path,analyze(square(2),options=Options('B',level=5)))
    assert '-3,00 m³' in text


def test_boundary_does_not_claim_bottom_filling_from_stale_checkbox(tmp_path):
    text = read_report(tmp_path,analyze(ring(2),options=Options('C',fill_bottom=True)),filled_bottom=True)
    assert 'Wypełniono dziury modelu odniesienia' not in text


def test_crs_diagnostics_never_enter_client_pdf(tmp_path):
    from obmiarownia.crs import with_interpretation
    top=with_interpretation(square(3),'EPSG:2176','NE')
    a=analyze(top,square(1))
    a.messages.append('CRS: Test jednostek i metry; niejednoznaczność EPSG:2176.')
    text=read_report(tmp_path,a)
    assert 'CRS:' not in text and 'niejednoznaczność' not in text
