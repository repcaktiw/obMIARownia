# Build: python -m PyInstaller --noconfirm obMIARownia.spec
# OBMIAROWNIA_ONEDIR=1 selects an unpacked diagnostic distribution.
import os
import runpy
from pathlib import Path
from importlib.metadata import distribution
from PyInstaller.utils.hooks import collect_data_files, copy_metadata, collect_dynamic_libs
from PyInstaller.utils.hooks.tcl_tk import tcltk_info

root=Path(SPECPATH)
version=runpy.run_path(str(root/'obmiarownia/_version.py'))['__version__']
version_info=runpy.run_path(str(root/'tools/windows_version.py'))['windows_version_info'](version)
icon=str(root/'obmiarownia/assets/app.ico')

if not tcltk_info.available:
    raise RuntimeError('Tcl/Tk niedostępne dla procesu budowania. Sprawdź instalację Pythona i uprawnienia; nie wolno budować EXE bez Tk.')

datas = collect_data_files('customtkinter')
datas += collect_data_files('pyproj')  # includes the offline proj.db database
binaries = collect_dynamic_libs('pyproj')
datas += [('README.md', '.'), ('docs', 'docs')]
datas += [(str(root/'obmiarownia/assets'),'obmiarownia/assets')]
for package in ['numpy', 'shapely', 'customtkinter', 'matplotlib', 'reportlab',
                'Pillow', 'defusedxml', 'darkdetect', 'packaging', 'contourpy',
                'cycler', 'fonttools', 'kiwisolver', 'pyparsing', 'python-dateutil',
                'charset-normalizer', 'tzdata', 'pyproj', 'certifi', 'ezdxf', 'typing_extensions',
                'openpyxl', 'et-xmlfile']:
    datas += copy_metadata(package)
    dist = distribution(package)
    for file in dist.files or []:
        if any(token in str(file).lower() for token in ['license', 'licence', 'copying', 'notice']):
            path = Path(dist.locate_file(file))
            if path.is_file():
                datas.append((str(path), 'third_party/' + package + '/' + str(file.parent)))

a = Analysis(['main.py'], pathex=[], binaries=binaries, datas=datas,
             hiddenimports=['PIL._tkinter_finder'],
             hookspath=[], hooksconfig={'matplotlib': {'backends': ['Agg']}},
             runtime_hooks=[], excludes=['pytest', 'pypdf', 'scipy', 'IPython', 'notebook'],
             noarchive=False)
pyz = PYZ(a.pure)
if os.environ.get('OBMIAROWNIA_ONEDIR') == '1':
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='obMIARownia',
              debug=False, strip=False, upx=False, console=False,icon=icon,version=version_info)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='obMIARownia')
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='obMIARownia',
              debug=False, strip=False, upx=False, console=False,icon=icon,version=version_info)
