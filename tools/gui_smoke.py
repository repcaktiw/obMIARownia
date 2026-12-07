"""Own-app integration QA, including both themes and compact layout."""
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import ImageGrab
from obmiarownia.gui import App
from obmiarownia.engine import MODES
from obmiarownia.landxml import metadata


def wait(app,timeout=60):
    deadline = time.monotonic()+timeout
    while app.busy and time.monotonic() < deadline:
        app.update()
        time.sleep(.02)
    app.update()
    assert not app.busy,'UI worker timeout'


def capture(app,path):
    # Keep Tk alive while CTkTabview's delayed tab/layout callbacks settle.
    deadline = time.monotonic()+.25
    while time.monotonic() < deadline:
        app.update()
        time.sleep(.02)
    # Capture this application's native frame even when another window covers
    # it. Never capture unrelated desktop contents in the application's QA.
    hwnd = int(str(app.tk.call('wm','frame',app._w)),0)
    ImageGrab.grab(window=hwnd).save(path)


if __name__ == '__main__':
    Path('output/qa').mkdir(parents=True,exist_ok=True)
    app = App()
    app.update()
    path = str(Path('examples/demo.xml').resolve())
    info,_,_ = metadata(path)
    for key,index in [('top',0),('bottom',1)]:
        app.paths[key] = path
        app.catalogs[key] = info
        names = [f'{s.index+1}. {s.name} ({s.faces:,} tr.)' for s in info]
        app.surface_menus[key].configure(values=names)
        app.surface_menus[key].set(names[index])
        app.file_labels[key].configure(text=Path(path).name)
    app.invalidate()
    app.run_analysis()
    wait(app)
    assert app.workflow.ready
    app.run_calculation()
    wait(app)
    assert app.workflow.result.above > 0
    capture(app,'output/qa/gui_dark.png')
    app.theme.set(False)
    app.change_theme()
    wait(app)
    capture(app,'output/qa/gui_light.png')
    app.geometry('980x780')
    for _ in range(10):
        app.update()
        time.sleep(.04)
    capture(app,'output/qa/gui_compact.png')
    app.fill_top.set(True)
    app.invalidate()
    assert not app.workflow.ready and app.workflow.result is None
    assert app.calc_button.cget('state') == 'disabled'
    app.mode.set(MODES['B'])
    app.level.set('114')
    app.run_analysis()
    wait(app)
    app.run_calculation()
    wait(app)
    assert app.workflow.result.mode == 'B'
    app.mode.set(MODES['C'])
    app.invalidate()
    app.run_analysis()
    wait(app)
    app.run_calculation()
    wait(app)
    assert app.workflow.result.mode == 'C'
    app.rotate(30)
    wait(app)
    assert app.angle == 75
    app.pool.shutdown(wait=True)
    app.destroy()
    print('GUI smoke OK: A/B/C, themes, compact layout, invalidation, rotation')
