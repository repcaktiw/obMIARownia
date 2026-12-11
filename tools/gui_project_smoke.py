"""Own-app project acceptance with real Tk widgets and background workers.

No local _DATA/_INFO needed. Uses copies of portable fixtures in ignored output.
Dialogs are supplied answers by the test; screenshots show actual application.
"""
from pathlib import Path
import sys
import shutil
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from obmiarownia.gui import App
from obmiarownia.project_session import SaveOptions
from obmiarownia.earthworks_snapshot import EarthworksSnapshot
from tools.gui_cross_sections_smoke import sources,compute,capture
from tools.gui_smoke import wait
from tools.gui_layout_smoke import assert_layout

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'output/qa_project'
DATA = ROOT/'tests/data/cross_sections'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    copied = []
    for role,original in [('axis',DATA/'alignments/droga_Synt1.xml'),
                          ('measurement',DATA/'tin_profiles/synt1_102.xml'),
                          ('reference',DATA/'tin_profiles/synt1_odniesienie.xml')]:
        path = OUT/(role+'.xml');shutil.copyfile(original,path);copied.append(path)
    cad = OUT/'extra.dxf';cad.write_bytes(b'0\nEOF\n')
    destination = OUT/'synt1.obmiar'
    # Explicit cleanup of only this QA's previously generated destinations.
    for name in ('synt1.obmiar','synt1_as.obmiar','incomplete.obmiar'):
        (OUT/name).unlink(missing_ok=True)
    app = App()
    try:
        app.update();app.switch_module('Przekroje poprzeczne')
        p = app.cross_panel;sources(app,*copied)
        for key,value in [('start','0'),('end','750'),('step','250'),('left','20'),('right','20')]:
            p.variables[key].set(value)
        run = compute(app)
        assert_layout(app)
        assert run.table.total_fill_volume == 90000
        p.select(2)
        before = p.ui_state.section
        rows = [p.tree.item(i,'values') for i in p.tree.get_children()]
        p.save_project(path=destination,options=SaveOptions(True,True,(str(cad),)));wait(app)
        assert not p.project.dirty and p.project.path == destination.resolve()
        assert len(p.project.loaded.attachments) == 4
        capture(app,OUT/'saved.png')
        app.close()
    except BaseException:
        app.pool.shutdown(wait=True);app.destroy();raise
    # Delete ONLY the QA copies. Opening must use stored geometry, no XML/TIN.
    for path in copied:path.unlink()
    cad.unlink()
    app = App()
    try:
        app.update();app.switch_module('Przekroje poprzeczne');p = app.cross_panel
        with (patch('obmiarownia.landxml.load',side_effect=AssertionError('XML parsed')),
                patch('obmiarownia.alignment.load_alignment',side_effect=AssertionError('axis parsed')),
                patch('obmiarownia.model.Mesh.__post_init__',side_effect=AssertionError('Mesh created'))):
            p.open_project(destination);wait(app)
        assert isinstance(p.ui_state.run,EarthworksSnapshot)
        assert (p.variables['left'].get(),p.variables['right'].get()) == ('20.0','20.0')
        assert (p.request().t_min,p.request().t_max) == ('-20.0','20.0')
        assert_layout(app)
        assert p.ui_state.selected == 0
        assert [p.tree.item(i,'values') for i in p.tree.get_children()] == rows
        assert all(s.external_status == 'missing' and s.embedded_status == 'available' for s in p.project.loaded.sources)
        assert all(label.cget('text')=='brak XML' and label.winfo_ismapped() for label in p.labels.values())
        assert p.check_button.cget('state') == 'disabled'
        assert p.export_menu.entry_state(2) == 'disabled'
        p.select(2);p.tabs.set('Przekrój')
        assert p.ui_state.section.comparison == before.comparison
        assert p.ui_state.section.diagnostics == before.diagnostics
        assert '500.00' in p.station_choice.get() and not p.axes.get_title()
        # A changed XML is not adopted as the provenance of the stored result.
        source_id = next(s.file_id for s in p.project.snapshot.inputs.selections if s.role == 'measurement')
        original_xml = p.project.loaded.read_attachment(source_id)
        changed_copy = OUT/'measurement.xml';changed_copy.write_bytes(original_xml+b'\n')
        p.open_project(destination);wait(app)
        assert any('measurement' in s.roles and s.external_status == 'changed' for s in p.project.loaded.sources)
        assert p.paths['measurement'] is None and 'ZMIENIONE' in p.labels['measurement'].cget('text')
        assert p.labels['measurement'].winfo_ismapped()
        assert '\n' not in p.labels['measurement'].cget('text')
        assert p.ui_state.run.table.total_fill_volume == 90000
        p.select(2)
        app.geometry('860x680');app.update();p.toggle_form()
        capture(app,OUT/'opened_without_xml_compact.png')
        app.theme.set(False);app.change_theme();wait(app)
        capture(app,OUT/'opened_without_xml_light.png')
        p.project_options(lambda options:None);app.update()
        dialog = next(c for c in app.winfo_children() if c.__class__.__name__ == 'CTkToplevel')
        checkboxes = [c for c in dialog.winfo_children() if c.__class__.__name__ == 'CTkCheckBox']
        assert len(checkboxes) == 2 and all(c.get() == 1 for c in checkboxes)
        dialog.destroy()
        p.save_project();wait(app)
        p.save_project(as_new=True,path=OUT/'synt1_as.obmiar',options=p.project.options);wait(app)
        assert len(p.project.loaded.attachments) == 4 and not p.project.dirty
        assert p.project.loaded.read_attachment(source_id) == original_xml
        changed_copy.unlink()
        original = p.ui_state.run
        with patch('obmiarownia.project_gui.messagebox.showerror') as error:
            p.open_project(OUT/'missing.obmiar');wait(app)
            assert error.called and p.ui_state.run is original
        original_path = p.project.path
        original_install = p.install_project
        def partial_install(document):
            original_install(document)
            raise ValueError('simulated presentation failure')
        with patch.object(p,'install_project',side_effect=partial_install),patch('obmiarownia.project_gui.messagebox.showerror') as error:
            p.open_project(destination);wait(app)
            assert error.called and p.ui_state.run is original and p.project.path == original_path
        p.variables['step'].set('100')
        assert p.project.draft and p.project.dirty and p.project_actions.entry_state(2) == 'disabled'
        with patch('obmiarownia.project_gui.messagebox.askyesnocancel',return_value=None):
            p.new_project();app.close();assert app.winfo_exists() and p.project.dirty
        old_workflow = app.workflow
        app.switch_module('Różnica modeli');app.switch_module('Przekroje poprzeczne')
        assert app.workflow is old_workflow and p.project.dirty
        with patch('obmiarownia.project_gui.messagebox.askyesnocancel',return_value=False):
            p.new_project()
        assert p.ui_state.run is None and not p.project.dirty
        p.open_project(OUT/'synt1_as.obmiar');wait(app)
        assert p.ui_state.run.table.total_fill_volume == 90000
        from obmiarownia.alignment import load_alignment
        from obmiarownia.landxml import load
        from obmiarownia.model import Mesh
        from obmiarownia.earthworks_process import run_earthworks
        from obmiarownia.earthworks_snapshot import snapshot_from_run
        from obmiarownia.project_file import save_project
        a = load_alignment(DATA/'alignments/droga_Synt1.xml')
        m = load(DATA/'tin_profiles/synt1_102.xml')
        r = load(DATA/'tin_profiles/synt1_odniesienie.xml')
        bad = Mesh('brak odniesienia',r.points+[1e9,1e9,0],r.faces,unit='meter')
        incomplete = snapshot_from_run(run_earthworks(a,m,bad,0,750,250,t_range=(-20,20)))
        save_project(OUT/'incomplete.obmiar',incomplete)
        p.open_project(OUT/'incomplete.obmiar');wait(app)
        assert p.ui_state.run.table is None and 'BRAK KOMPLETNEJ TABELI' in p.summary.cget('text')
        assert p.project_actions.entry_state(2) == 'normal'
        capture(app,OUT/'incomplete_project.png')
        print('GUI project acceptance OK: calculate/save/close/open without XML, exact table/geometry/diagnostics, '
              'attachments/save-as, dialogs, cancellation/errors, modules, compact/themes')
    finally:
        app.pool.shutdown(wait=True);app.destroy()


if __name__ == '__main__':main()
