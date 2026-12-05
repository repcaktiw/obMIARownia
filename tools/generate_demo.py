"""Run from repo root: python tools/generate_demo.py."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from obmiarownia.model import Mesh
from obmiarownia.landxml import save


def demo():
    n = 41
    x,y = np.meshgrid(np.linspace(0,100,n),np.linspace(0,80,n))
    height = 114 + 14*np.exp(-((x-48)/25)**2 - ((y-44)/23)**2)
    points = np.column_stack((x.ravel()+7500000,y.ravel()+5800000,height.ravel()))
    a = np.arange(n*n).reshape(n,n)[:-1,:-1].ravel()
    faces = np.vstack((np.column_stack((a,a+1,a+n+1)),np.column_stack((a,a+n+1,a+n))))
    top = Mesh('Hałda demonstracyjna',points,faces,'meter','EPSG:2178')
    bp = points.copy()
    bp[:,2] = 114
    bottom = Mesh('Podłoże 114 m',bp,faces,'meter','EPSG:2178')
    return top,bottom


if __name__ == '__main__':
    folder = Path('examples')
    folder.mkdir(exist_ok=True)
    save(folder/'demo.xml',demo())
    p = np.array([[0,0,0],[20,0,0],[20,20,0],[0,20,0],[10,10,10]],dtype=float)
    top = Mesh('Piramida - 1333.333333 m3',p,[[0,1,4],[1,2,4],[2,3,4],[3,0,4]],'meter','EPSG:2180')
    bottom = Mesh('Poziom zero',p[:4],[[0,1,2],[0,2,3]],'meter','EPSG:2180')
    save(folder/'piramida.xml',[top,bottom])
    print('Utworzono examples/demo.xml i examples/piramida.xml')
