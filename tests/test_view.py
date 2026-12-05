"""Image regressions: missing faces must not be hidden behind a face-count test."""
from io import BytesIO
import numpy as np
import pytest
from PIL import Image
from matplotlib import colormaps
from obmiarownia.model import Mesh
from obmiarownia.view import project, render
from obmiarownia.engine import Options, analyze, calculate
from obmiarownia.report import export_pdf
from pypdf import PdfReader


def grid(n=105, missing=None):
    x,y = np.meshgrid(np.arange(n,dtype=float),np.arange(n,dtype=float))
    p = np.column_stack((x.ravel(),y.ravel(),np.full(n*n,3.)))
    a = np.arange(n*n).reshape(n,n)[:-1,:-1].ravel()
    if missing is not None:
        a = a[~missing(p[a,0],p[a,1])]
    f = np.vstack((np.column_stack((a,a+1,a+n+1)),np.column_stack((a,a+n+1,a+n))))
    return Mesh('grid',p,f,'meter')


def model_pixels(mesh, dark=False, angle=0, report=False):
    rgb = np.asarray(Image.open(BytesIO(render(mesh,angle,dark,report=report))).convert('RGB'))
    # Flat height uses the centre of viridis. Exclude the legend on the right.
    expected = np.round(np.array(colormaps['viridis'](.5)[:3])*255).astype(int)
    drawing = rgb[:,:int(rgb.shape[1]*.82)]
    mask = np.max(np.abs(drawing.astype(int)-expected),axis=2) <= 1
    y,x = np.where(mask)
    assert len(x) > 10000, 'Brak widocznej powierzchni'
    return drawing[y.min()+3:y.max()-2,x.min()+3:x.max()-2],expected


@pytest.mark.parametrize('angle,dark,report',[(0,False,False),(180,True,False),(0,False,True)])
def test_large_tin_has_solid_coverage(angle,dark,report):
    mesh = grid()
    assert len(mesh.faces) > 20000
    points,faces = mesh.points.copy(),mesh.faces.copy()
    picture,color = model_pixels(mesh,dark,angle,report)
    covered = np.max(np.abs(picture.astype(int)-color),axis=2) <= 1
    assert covered.mean() > .999, 'Pełny TIN nie może mieć przerw po pominiętych trójkątach'
    np.testing.assert_array_equal(mesh.points,points)
    np.testing.assert_array_equal(mesh.faces,faces)


@pytest.mark.parametrize('missing',[
    lambda x,y: (x>=40)&(x<64)&(y>=40)&(y<64),
    lambda x,y: (x>=55)&(y>=55),
])
def test_real_hole_and_concavity_remain_empty(missing):
    picture,color = model_pixels(grid(missing=missing))
    h,w,_ = picture.shape
    # At azimuth 0 screen columns follow N, rows follow E.
    assert np.max(np.abs(picture[h//4,w//4].astype(int)-color)) <= 1
    target = .5 if missing(np.array([50]),np.array([50]))[0] else .8
    np.testing.assert_array_equal(picture[int(h*target),int(w*target)], [255,255,255])


def test_projection_has_no_vertical_exaggeration_and_is_translation_invariant():
    axes = np.vstack((np.zeros(3),np.eye(3)))
    screen = project(axes,45)
    np.testing.assert_allclose(np.linalg.norm(screen[1:],axis=1),1)
    np.testing.assert_allclose(np.linalg.norm(screen[1:,:2],axis=1),np.sqrt(2/3))
    np.testing.assert_allclose(project(axes+[7500000,5800000,100],405),screen,atol=1e-10)


def test_large_tin_pdf_embeds_the_full_preview(tmp_path):
    mesh = grid()
    png = render(mesh,0)
    result = calculate(analyze(mesh,options=Options('B',level=1)))
    assert result.above == pytest.approx(2*104**2)
    path = tmp_path/'full_tin.pdf'
    export_pdf(path,'Pełny TIN','2026-12-04',result,png,0)
    pdf = PdfReader(path)
    assert '21 632,00' in pdf.pages[0].extract_text()
    embedded = pdf.pages[0].images[0].image.convert('RGB')
    np.testing.assert_array_equal(np.asarray(embedded),np.asarray(Image.open(BytesIO(png)).convert('RGB')))
