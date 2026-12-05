"""Render local LandXMLs in fresh processes; measurements include PNG encoding.

python tools/benchmark_view.py --input _haldy --output output/render_review/all
python tools/benchmark_view.py --input _haldy/H3G.xml --angles 45 75 225 --dark
Files remain local, no known-volume accuracy claim is made by this benchmark.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def run_one(path, folder, angles, dark):
    from obmiarownia.landxml import load
    from obmiarownia.view import render
    from tools.benchmark import peak_memory
    def fingerprint(mesh):
        digest = hashlib.sha256()
        digest.update(memoryview(mesh.points))
        digest.update(memoryview(mesh.faces))
        return digest.hexdigest()
    start = perf_counter()
    mesh = load(path)
    loaded = perf_counter()-start
    before = fingerprint(mesh)
    images,times = [],[]
    for angle in angles:
        start = perf_counter()
        image = render(mesh,angle,dark)
        times.append(round(perf_counter()-start,3))
        target = folder/f'{path.stem}_{angle}_{"dark" if dark else "light"}.png'
        target.write_bytes(image)
        images.append(str(target))
    assert fingerprint(mesh) == before, 'Renderer zmienił geometrię'
    return dict(file=path.name,points=len(mesh.points),triangles=len(mesh.faces),
                load_seconds=round(loaded,3),angles=angles,dark=dark,render_seconds=times,
                peak_process_working_set_mb=peak_memory(),geometry_unchanged=True,images=images)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,default=Path('_haldy'))
    parser.add_argument('--output',type=Path,default=Path('output/render_review/all'))
    parser.add_argument('--angles',type=int,nargs='+',default=[45])
    parser.add_argument('--dark',action='store_true')
    parser.add_argument('--single',action='store_true',help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    if args.single:
        print(json.dumps(run_one(args.input,args.output,args.angles,args.dark)))
    else:
        files = sorted(args.input.glob('*.xml')) if args.input.is_dir() else [args.input]
        if not files:
            parser.error('Brak plików LandXML w podanym katalogu')
        records = []
        for path in files:
            cmd = [sys.executable,__file__,'--single','--input',str(path),'--output',str(args.output),
                   '--angles',*[str(a) for a in args.angles]]
            if args.dark:
                cmd.append('--dark')
            result = subprocess.run(cmd,check=True,capture_output=True,text=True)
            record = json.loads(result.stdout)
            records.append(record)
            print(f'{record["file"]}: {record["triangles"]} tr., {record["render_seconds"]} s, '
                  f'{record["peak_process_working_set_mb"]} MB',flush=True)
        report = dict(python=platform.python_version(),platform=platform.platform(),records=records)
        (args.output/'measurements.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
