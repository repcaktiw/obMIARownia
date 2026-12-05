"""Reproducible, local real-data audit. Does not change inputs or the engine.

Run: .venv313/Scripts/python tools/audit_datasets.py --workers 3
Artifacts and incremental results are written under output/dataset_audit.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import shapely
from obmiarownia.engine import Options, analyze, calculate
from obmiarownia.landxml import load, save
from obmiarownia.model import GeometryError, holes, parts, validate
from tools.benchmark import peak_memory


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def fingerprint(mesh):
    h = hashlib.sha256()
    h.update(memoryview(mesh.points))
    h.update(memoryview(mesh.faces))
    return h.hexdigest()


def inventory(mesh):
    voids = holes(mesh)
    return dict(name=mesh.name, source=Path(mesh.source).name, unit=mesh.unit, crs=mesh.crs,
                stats=mesh.stats, bounds=mesh.footprint.bounds,
                components=len(parts(mesh.footprint)), holes=len(voids),
                hole_area=sum(p.area for p in voids), fingerprint=fingerprint(mesh))


def clipped_integral(mesh, domain, datum):
    """Independent signed-volume check: linear plane integral = area * centroid Z.

    No overlay between the two triangulations and no sign-clipping algorithm
    from calculate(). Full source triangles are integrated in vectorized NumPy.
    """
    clipped = shapely.intersection(mesh.polygons, domain)
    area = shapely.area(clipped)
    valid = area > 1e-14
    xy = shapely.get_coordinates(shapely.centroid(clipped[valid]))
    origins = mesh.points[mesh.faces[valid, 0]]
    z = ((xy - origins[:, :2]) * mesh.gradients[valid]).sum(axis=1) + origins[:, 2] - datum
    return float(np.sum(area[valid] * z)), float(area.sum())


def check_balance(analysis, result):
    top = analysis.top
    datum = float(top.points[0, 2])
    tri = top.points[top.faces]
    u,v=tri[:,1,:2]-tri[:,0,:2],tri[:,2,:2]-tri[:,0,:2]
    triangle_area = np.abs(u[:,0]*v[:,1]-u[:,1]*v[:,0]) / 2
    top_integral = float(np.sum(triangle_area * (tri[:,:,2]-datum).mean(axis=1)))
    if analysis.bottom is None:
        expected = top_integral + (datum-analysis.options.level)*top.stats['area2d']
        area = top.stats['area2d']
    else:
        refs = [analysis.bottom] + ([analysis.extrapolation] if analysis.extrapolation is not None else [])
        covered = shapely.union_all([ref.footprint for ref in refs])
        omitted = top.footprint.difference(covered)
        if omitted.area > 1e-9:
            missing_integral, _ = clipped_integral(top, omitted, datum)
            top_integral -= missing_integral
        integrals = [clipped_integral(ref,top.footprint,datum) for ref in refs]
        expected = top_integral - sum(v[0] for v in integrals)
        area = sum(v[1] for v in integrals)
    error = result.balance-expected
    assert abs(error) <= max(1e-5, abs(expected)*1e-9), (result.balance,expected,error)
    assert abs(result.area-area) <= max(1e-6,area*1e-9), (result.area,area)
    return dict(independent_balance=expected, balance_error=error, independent_area=area)


def coverage_plot(analysis, path, title):
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.patches import PathPatch, Patch
    from matplotlib.path import Path as PlotPath
    fig = Figure(figsize=(9,7),dpi=140,layout='constrained')
    FigureCanvasAgg(fig)
    ax=fig.subplots()
    def paint(region, color, label, alpha=1):
        # Transparent holes must not paint over an already drawn coverage layer.
        for polygon in parts(shapely.orient_polygons(region)):
            rings=[polygon.exterior,*polygon.interiors]
            outline=PlotPath.make_compound_path(*[PlotPath(np.array(ring.coords),closed=True) for ring in rings])
            ax.add_patch(PathPatch(outline,facecolor=color,edgecolor='#243749',lw=.5,alpha=alpha))
        return Patch(facecolor=color,label=label)
    handles=[paint(analysis.bottom.footprint,'#DDE5ED','Model odniesienia',.8)]
    covered=analysis.top.footprint.intersection(analysis.bottom.footprint)
    handles.append(paint(covered,'#008B82','Góra pokryta odniesieniem'))
    if analysis.extrapolation is not None:
        handles.append(paint(analysis.extrapolation.footprint,'#F5AD42','Ekstrapolacja odniesienia'))
    omitted=analysis.top.footprint.difference(shapely.union_all([analysis.bottom.footprint]+([analysis.extrapolation.footprint] if analysis.extrapolation is not None else [])))
    if omitted.area>1e-9:
        handles.append(paint(omitted,'#CF5261','Pominięte obszary góry'))
    # Fit to the top, retaining a small amount of surrounding reference context.
    x0,y0,x1,y1=analysis.top.footprint.bounds
    pad=max(x1-x0,y1-y0)*.10
    ax.set(xlim=(x0-pad,x1+pad),ylim=(y0-pad,y1+pad),aspect='equal',title=title,xlabel='E [m]',ylabel='N [m]')
    ax.ticklabel_format(useOffset=False,style='plain')
    ax.tick_params(axis='x',labelrotation=15)
    ax.legend(handles=handles,loc='best',fontsize=8)
    ax.grid(alpha=.15)
    fig.savefig(path)


def run_worker(top_path, reference_paths, folder, modes):
    folder.mkdir(parents=True,exist_ok=True)
    start=perf_counter()
    try:
        top=load(top_path)
    except Exception as exc:
        write_json(folder/'results.json',{'top_path':str(top_path),'load_error':str(exc),
                                         'traceback':traceback.format_exc(),'total_seconds':perf_counter()-start})
        return
    original=fingerprint(top)
    data={'top':inventory(top),'load_seconds':perf_counter()-start,'references':{},'cases':[]}
    write_json(folder/'results.json',data)
    def record(label, bottom, options, plot=False):
        case={'case':label,'options':asdict(options)}
        data['cases'].append(case)
        def checkpoint(stage):
            case['stage']=stage
            case['elapsed_seconds']=round(perf_counter()-t0,3)
            write_json(folder/'results.json',data)
        t0=perf_counter()
        try:
            checkpoint('analyzing')
            a=analyze(top,bottom,options)
            case.update(analysis_seconds=perf_counter()-t0,can_calculate=a.can_calculate,
                        overlap_area=a.overlap_area,extrapolation_area=a.extrapolation_area,
                        omitted_bottom_holes=a.omitted_bottom_holes,source_top_holes=a.source_top_holes,
                        analysis_messages=a.messages)
            checkpoint('analyzed')
            if not a.can_calculate:
                try:
                    calculate(a,True)
                except GeometryError:
                    case['blocked_as_expected']=True
                else:
                    raise AssertionError('Analysis blocked but calculate succeeded')
                checkpoint('blocked')
                return
            if a.extrapolation_area:
                try:
                    calculate(a)
                except GeometryError as exc:
                    assert 'zgoda' in str(exc)
                    case['consent_guard']=True
                else:
                    raise AssertionError('Extrapolation without consent was allowed')
            tcalc=perf_counter()
            last=[tcalc]
            def progress(fraction, message):
                if perf_counter()-last[0]>25:
                    case['progress']=round(fraction,3)
                    checkpoint('calculating')
                    last[0]=perf_counter()
            result=calculate(a,accept_extrapolation=bool(a.extrapolation_area),progress=progress)
            case.update(calculation_seconds=perf_counter()-tcalc,
                        result=asdict(result),balance=result.balance)
            checkpoint('checking')
            case['independent_check']=check_balance(a,result)
            assert abs(result.area+result.omitted-a.top.stats['area2d'])<max(1e-6,result.area*1e-9)
            assert result.above>=0 and result.below>=0
            assert fingerprint(top)==original
            if plot:
                coverage_plot(a,folder/(label+'-coverage.png'),top.name+' / '+Path(bottom.source).name)
            if a.extrapolation is not None:
                export=folder/(label+'-reference-extrapolated.xml')
                combined=a.exports['Dół z ekstrapolacją']
                save(export,[combined])
                restored=load(export)
                np.testing.assert_array_equal(combined.points,restored.points)
                np.testing.assert_array_equal(combined.faces,restored.faces)
                try:
                    case['export_validation_messages']=validate(restored)
                    case['export_valid']=True
                except GeometryError as exc:
                    case['export_valid']=False
                    case['export_validation_error']=str(exc)
            checkpoint('passed')
        except Exception as exc:
            case.update(error=str(exc),traceback=traceback.format_exc())
            checkpoint('failed')
    for reference_path in reference_paths:
        try:
            bottom=load(reference_path)
        except Exception as exc:
            data['references'][Path(reference_path).stem]={'load_error':str(exc)}
            write_json(folder/'results.json',data)
            continue
        label=Path(bottom.source).stem
        data['references'][label]=inventory(bottom)
        record(label,bottom,Options('A'),plot=True)
        top_voids=data['top']['holes']>0
        bottom_voids=data['references'][label]['holes']>0
        if top_voids:
            record(label+'-fill-top',bottom,Options('A',fill_top=True))
        if bottom_voids:
            record(label+'-fill-bottom',bottom,Options('A',fill_bottom=True))
        if top_voids and bottom_voids:
            record(label+'-fill-both',bottom,Options('A',fill_top=True,fill_bottom=True))
    if 'B' in modes:
        record('B-zmin-diagnostic',None,Options('B',level=top.stats['zmin']))
    if 'C' in modes:
        record('C-boundary',None,Options('C'))
    data['total_seconds']=round(perf_counter()-start,3)
    data['peak_memory_mb']=peak_memory()
    data['source_unchanged']=fingerprint(top)==original
    write_json(folder/'results.json',data)
    print(top_path,[(c['case'],c['stage']) for c in data['cases']],flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=3)
    parser.add_argument('--output',type=Path,default=Path('output/dataset_audit'))
    parser.add_argument('--datasets',nargs='+',type=Path,default=[Path('_haldy'),Path('_haldy2')])
    parser.add_argument('--worker',type=Path)
    parser.add_argument('--references',nargs='*',default=[])
    parser.add_argument('--modes',default='BC')
    args=parser.parse_args()
    if args.worker:
        run_worker(args.worker,args.references,args.output,args.modes)
        return
    jobs=[]
    for dataset in args.datasets:
        for top in sorted(dataset.glob('H*G.xml')):
            jobs.append((top,[top.with_name(top.stem[:-1]+'D.xml')]))
        for top in sorted(dataset.glob('Polupin_H*.xml')):
            jobs.append((top,sorted(dataset.glob('PLAC*.xml'))))
    if not jobs:
        parser.error('Nie znaleziono modeli w podanych katalogach.')
    args.output.mkdir(parents=True,exist_ok=True)
    def launch(job):
        top,refs=job
        output=args.output/top.parent.name/top.stem
        output.mkdir(parents=True,exist_ok=True)
        command=[sys.executable,__file__,'--worker',str(top),'--output',str(output),
                 '--modes',args.modes,'--references',*map(str,refs)]
        with (output/'worker.log').open('w',encoding='utf-8') as log:
            completed=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT)
        print(f'{top}: exit {completed.returncode}',flush=True)
        return {'top':str(top),'exit_code':completed.returncode,'results':str(output/'results.json')}
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures=[executor.submit(launch,job) for job in jobs]
        summary=[]
        for future in as_completed(futures):
            summary.append(future.result())
            write_json(args.output/'workers.json',summary)


if __name__=='__main__':
    main()
