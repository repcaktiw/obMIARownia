import numpy as np
import pytest
import shapely
from obmiarownia.model import Mesh, GeometryError, holes, validate
from obmiarownia.engine import Options, analyze, calculate, fill_holes, boundary_reference
from obmiarownia.landxml import load, save, metadata


def square(z=0, x=0, width=1, alternate=False):
    xy = np.array([[x, 0], [x + width, 0], [x + width, 1], [x, 1]], dtype=float)
    heights = np.array([z(a, b) for a, b in xy]) if callable(z) else np.full(4, z)
    return Mesh("kwadrat", np.column_stack((xy, heights)),
                [[0, 1, 3], [1, 2, 3]] if alternate else [[0, 1, 2], [0, 2, 3]], "meter", "EPSG:2180")


def ring(z=2):
    xy = [[0, 0], [3, 0], [3, 3], [0, 3], [1, 1], [2, 1], [2, 2], [1, 2]]
    f = [[0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]]
    return Mesh("pierścień", np.column_stack((xy, np.full(8, z))), f, "meter", "EPSG:2180")


def test_flat_and_sloped():
    r = calculate(analyze(square(5), square(2)))
    assert (r.above, r.below, r.balance, r.area) == pytest.approx((3, 0, 3, 1))
    r = calculate(analyze(square(lambda x, y: 2*x + y), square(0, alternate=True)))
    assert r.above == pytest.approx(1.5)


def test_crossing_plane():
    top = square(lambda x, y: x - .5)
    for mode in ("A", "B"):
        r = calculate(analyze(top, square(0, alternate=True), Options(mode)))
        assert (r.above, r.below, r.balance) == pytest.approx((.125, .125, 0))


def test_different_nonplanar_triangulations():
    # Same vertex elevations, different diagonals: vertex-only comparison gives zero!
    top = square(lambda x, y: float(x == y))
    bottom = Mesh("inny przekątny", top.points, [[0, 1, 3], [1, 2, 3]], "meter", "EPSG:2180")
    r = calculate(analyze(top, bottom))
    assert r.above == pytest.approx(1/3)
    assert r.below == pytest.approx(0)
    reverse = calculate(analyze(bottom, top))
    assert reverse.below == pytest.approx(1/3)


def test_partial_and_zero():
    a = analyze(square(3), square(1, x=.5))
    assert a.overlap_area == pytest.approx(.5)
    assert a.extrapolation_area == pytest.approx(.5)
    with pytest.raises(GeometryError, match="zgoda"):
        calculate(a)
    r = calculate(a, True)
    assert (r.above, r.area, r.extrapolated_percent) == pytest.approx((2, 1, 50))
    a = analyze(square(3), square(1, x=2))
    assert not a.can_calculate and a.extrapolation is None
    with pytest.raises(GeometryError):
        calculate(a, True)


def test_holes_optional_both():
    m = ring()
    assert len(holes(m)) == 1
    assert m.stats['area2d'] == pytest.approx(8)
    filled = fill_holes(m)
    assert not holes(filled)
    assert filled.stats['area2d'] == pytest.approx(9)
    r = calculate(analyze(m, options=Options("B")))
    assert (r.above, r.top_holes_omitted) == pytest.approx((16, 1))
    r = calculate(analyze(m, options=Options("B", fill_top=True)))
    assert r.above == pytest.approx(18) and r.modified_top
    top = fill_holes(ring(3))
    a = analyze(top, ring(1))
    assert a.extrapolation_area == 0
    r = calculate(a)
    assert (r.above, r.omitted) == pytest.approx((16, 1))
    r = calculate(analyze(top, ring(1), Options("A", fill_bottom=True)))
    assert (r.above, r.omitted) == pytest.approx((18, 0))


def test_concave_boundary():
    xy = [[0,0], [2,0], [2,1], [1,1], [1,2], [0,2], [.5,.5]]
    p = np.array([[x, y, x+y + (2 if i == 6 else 0)] for i,(x,y) in enumerate(xy)])
    m = Mesh("L", p, [[0,1,6], [1,2,6], [2,3,6], [3,4,6], [4,5,6], [5,0,6]], "meter")
    a = analyze(m, options=Options("C"))
    assert a.bottom.footprint.area == pytest.approx(3)
    assert not a.bottom.footprint.covers(shapely.Point(1.5, 1.5))
    r = calculate(a)
    assert (r.above, r.below) == pytest.approx((2, 0))


def test_large_crs_offset():
    m = square(lambda x,y: x - .5)
    points = m.points.copy()
    points[:, :2] += [7500000, 5800000]
    m = Mesh("duże XY", points, m.faces, "meter")
    r = calculate(analyze(m, options=Options("B")))
    assert (r.above, r.below) == pytest.approx((.125,.125))


def test_degenerate_overlapping_nonfinite():
    with pytest.raises(GeometryError):
        Mesh("zły", [[0,0,0], [1,1,1], [2,2,2]], [[0,1,2]])
    m = square()
    with pytest.raises(GeometryError, match="nakładają"):
        validate(Mesh("duplikat", m.points, np.vstack((m.faces,m.faces))))
    with pytest.raises(GeometryError):
        Mesh("zły", [[0,0,0], [1,0,float('nan')], [0,1,0]], [[0,1,2]])


def test_multiple_and_roundtrip(tmp_path):
    path = tmp_path / 'models.xml'
    save(path, [square(4), square(1, alternate=True)])
    info, unit, crs = metadata(path)
    assert len(info) == 2 and unit == 'meter' and crs == 'EPSG:2180'
    assert calculate(analyze(load(path, 0), load(path, 1))).above == pytest.approx(3)
    for mesh in [fill_holes(ring()), boundary_reference(ring()),
                 analyze(square(3), square(1,x=.5)).exports['Dół z ekstrapolacją']]:
        save(path, [mesh])
        restored = load(path)
        np.testing.assert_array_equal(restored.points, mesh.points)
        np.testing.assert_array_equal(restored.faces, mesh.faces)
        assert restored.footprint.equals(mesh.footprint)


def test_ids_namespace_units_and_hidden(tmp_path):
    path = tmp_path / 'ids.xml'
    path.write_text('''<LandXML xmlns="http://www.landxml.org/schema/LandXML-1.2"><Units><Imperial linearUnit="foot"/></Units><CoordinateSystem name="EPSG:2177"/><Surfaces><Surface name="X"><Definition surfType="TIN"><Faces><F>91 a 800</F><F i="1">missing a 800</F></Faces><Pnts><P id="a">0 1 4</P><P id="800">1 0 4</P><P id="91">0 0 4</P></Pnts></Definition></Surface></Surfaces></LandXML>''', encoding='utf-8')
    m = load(path)
    assert m.unit == 'foot' and m.crs == 'EPSG:2177'
    assert m.stats['area2d'] == .5 and len(m.faces) == 1
    assert any('Jednostka' in s for s in validate(m))


def test_bad_xml_and_missing_id(tmp_path):
    p = tmp_path / 'bad.xml'
    p.write_text('<LandXML><Surfaces>')
    with pytest.raises(Exception):
        metadata(p)
    p.write_text('''<!DOCTYPE foo [<!ENTITY x "bad">]><LandXML>&x;</LandXML>''')
    with pytest.raises(Exception):
        metadata(p)


def test_unknown_different_crs_does_not_block():
    b = square(0)
    b.crs = None
    a = analyze(square(1), b)
    assert a.can_calculate
    assert any('Układy' in m for m in a.messages)


def test_all_negative_and_level_validation():
    r = calculate(analyze(square(2), options=Options("B", level=5)))
    assert (r.above, r.below, r.balance) == pytest.approx((0,3,-3))
    with pytest.raises(GeometryError):
        analyze(square(), options=Options("B", level=float('inf')))


def test_boundary_reference_ignores_inner_hole_heights():
    m = ring(0)
    p = m.points.copy()
    p[4:,2] = 10
    m = Mesh('Wysoki brzeg dziury',p,m.faces,'meter')
    ref = boundary_reference(m)
    assert ref.stats['zmax'] == pytest.approx(0)
    assert ref.stats['area2d'] == pytest.approx(8)


def test_exported_extension_t_junction_roundtrip(tmp_path):
    a = analyze(square(3,x=.5), square(1,x=0))
    mesh = a.exports['Dół z ekstrapolacją']
    path = tmp_path/'extension.xml'
    save(path,[mesh])
    restored = load(path)
    validate(restored)
    r = calculate(analyze(square(3,x=.5),restored))
    assert (r.above,r.area) == pytest.approx((2,1))


def test_units_roundtrip_and_unknown_assumption(tmp_path):
    m = square(2)
    path = tmp_path/'units.xml'
    for unit in ('meter','foot','millimeter','meter; wysokości: feet'):
        m.unit = unit
        save(path,[m])
        restored = load(path)
        assert restored.unit == unit
        np.testing.assert_array_equal(restored.points,m.points)
    m.unit = None
    save(path,[m])
    restored = load(path)
    assert restored.unit == 'meter'
    assert any('przyjmuje metry bez przeliczenia' in n for n in restored.notes)


def test_unknown_crs_not_guessed_from_numbers(tmp_path):
    path = tmp_path/'unknown.xml'
    save(path,[square()])
    text = path.read_text(encoding='utf-8')
    path.write_text(text.replace('name="EPSG:2180" epsgCode="2180"','name="Opis 2180 nie oznacza kodu"'),encoding='utf-8')
    assert metadata(path)[2] is None


@pytest.mark.parametrize('format',['URN','WKT1_GDAL','WKT2_2019'])
def test_explicit_crs_urn_and_wkt(tmp_path,format):
    from pyproj import CRS
    from xml.sax.saxutils import escape
    description='urn:ogc:def:crs:EPSG::2180' if format=='URN' else escape(CRS.from_epsg(2180).to_wkt(format),{'"':'&quot;'})
    path = tmp_path/'crs.xml'
    save(path,[square()])
    text = path.read_text(encoding='utf-8')
    path.write_text(text.replace('name="EPSG:2180" epsgCode="2180"',f'ogcWktCode="{description}"'),encoding='utf-8')
    assert metadata(path)[2] == 'EPSG:2180'


def test_pyramid_analytic():
    p = np.array([[0,0,0],[20,0,0],[20,20,0],[0,20,0],[10,10,10]],dtype=float)
    top = Mesh('piramida',p,[[0,1,4],[1,2,4],[2,3,4],[3,0,4]],'meter')
    for mode in ('B','C'):
        r = calculate(analyze(top,options=Options(mode)))
        assert (r.above,r.below,r.stats['area2d']) == pytest.approx((4000/3,0,400))


def test_inconsistent_t_junction_rejected():
    p = [[0,0,0],[1,0,0],[1,1,0],[0,1,0],[1,.5,2],[2,0,0],[2,1,0]]
    m = Mesh('nieciągła',p,[[0,1,2],[0,2,3],[1,5,4],[5,6,4],[6,2,4]],'meter')
    with pytest.raises(GeometryError,match='Niezgodne wysokości'):
        validate(m)
