"""Reproducible measurements; each run uses a new Python process."""
import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import platform
import sys
from time import perf_counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from obmiarownia.model import Mesh
from obmiarownia.engine import analyze, calculate


def grid(n,z):
    x,y = np.meshgrid(np.arange(n,dtype=float),np.arange(n,dtype=float))
    p = np.column_stack((x.ravel(),y.ravel(),np.full(n*n,z)))
    a = np.arange(n*n).reshape(n,n)[:-1,:-1].ravel()
    f = np.vstack((np.column_stack((a,a+1,a+n+1)),np.column_stack((a,a+n+1,a+n))))
    return Mesh('grid',p,f,'meter','EPSG:2180')


def peak_memory():
    if sys.platform != 'win32':
        return None
    class Counters(ctypes.Structure):
        _fields_ = [('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)] + [(n,ctypes.c_size_t) for n in
            ['PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage',
             'QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage']]
    c = Counters()
    c.cb = ctypes.sizeof(c)
    kernel = ctypes.WinDLL('kernel32')
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    psapi = ctypes.WinDLL('psapi')
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD]
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(),ctypes.byref(c),c.cb):
        return None
    return round(c.PeakWorkingSetSize/1024**2,2)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--size',type=int,default=101)
    parser.add_argument('--output')
    args = parser.parse_args()
    top,bottom = grid(args.size,3),grid(args.size,1)
    start = perf_counter()
    a = analyze(top,bottom)
    analyzed = perf_counter()
    r = calculate(a)
    end = perf_counter()
    expected = 2*(args.size-1)**2
    assert abs(r.above-expected) < 1e-7*expected and r.below == 0
    data = dict(python=platform.python_version(),platform=platform.platform(),cpu=platform.processor(),
                triangles_per_model=len(top.faces),analysis_seconds=round(analyzed-start,3),
                calculation_seconds=round(end-analyzed,3),peak_process_working_set_mb=peak_memory(),
                above=r.above,expected=expected)
    text = json.dumps(data,indent=2,ensure_ascii=False)
    print(text)
    if args.output:
        Path(args.output).write_text(text,encoding='utf-8')
