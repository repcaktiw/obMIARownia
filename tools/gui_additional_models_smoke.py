"""Own-app widget and worker QA for both optional-profile workflows.

Writes local QA artifacts under output/qa_additional_models. --inspect keeps
this application's window open for three minutes after successful assertions.
"""
from pathlib import Path
import sys
import json
import traceback
from dataclasses import replace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from obmiarownia.gui import App
from obmiarownia.landxml import load, save, metadata
import customtkinter as ctk
from obmiarownia.model import Mesh
from obmiarownia.project_session import SaveOptions
from obmiarownia.earthworks_snapshot import ProfilesSnapshot
from obmiarownia.additional_models_gui import CHAINAGE_LABELS, WIDTH_LABELS
from tools.gui_smoke import wait as gui_wait


def wait(app):
    gui_wait(app)
    assert not app.qa_errors, app.qa_errors

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'tests/data/cross_sections'
OUT = ROOT/'output/qa_additional_models'


def exercise(app):
    OUT.mkdir(parents=True,exist_ok=True)
    from tkinter import messagebox
    messagebox.askyesno = lambda *a,**kw:True  # intentional overwrites of this QA directory
    messagebox.showerror = lambda *a,**kw:(_ for _ in ()).throw(AssertionError(str(a)))
    errors = [];app.qa_errors = errors
    def callback_error(kind,error,tb):
        errors.append(str(error));traceback.print_exception(kind,error,tb)
    app.report_callback_exception = callback_error
    app.update()
    demo = str(ROOT/'examples/demo.xml')
    surfaces,_,_ = metadata(demo)
    for key,index in [('top',0),('bottom',1)]:
        names = [f'{s.index+1}. {s.name}' for s in surfaces]
        app.paths[key],app.catalogs[key] = demo,surfaces
        app.surface_menus[key].configure(values=names);app.surface_menus[key].set(names[index])
    print('QA: difference models',flush=True)
    app.invalidate();app.run_analysis();wait(app);app.run_calculation();wait(app)
    difference_result = app.workflow.result
    assert difference_result.above > 0
    app.switch_module('Przekroje poprzeczne')
    panel = app.cross_panel
    assert not panel.additional_expanded
    panel.open_source('axis',str(DATA/'alignments/droga_Synt1.xml'));wait(app)
    base = load(DATA/'tin_profiles/synt1_102.xml')
    meshes = []
    for i in range(12):
        points = base.points.copy();points[:,2] += (i+1)*.5
        meshes.append(Mesh(f'Powierzchnia {i+1}',points,base.faces,unit='meter'))
    path = OUT/'models.xml';save(path,meshes)
    print('QA: catalogue and pending models',flush=True)
    panel.toggle_additional()
    panel.add_additional(str(path));wait(app)
    picker = next(w for w in app.winfo_children() if isinstance(w,ctk.CTkToplevel) and w.title()=='Wybierz powierzchnię TIN')
    menu = next(w for w in picker.winfo_children() if isinstance(w,ctk.CTkOptionMenu))
    menu.set(menu.cget('values')[1])
    next(w for w in picker.winfo_children() if isinstance(w,ctk.CTkButton)).invoke();wait(app)
    assert panel.project.models[0].surface_index == 1
    for i in (0,*range(2,12)):
        panel.add_additional(str(path),i);wait(app)
    assert len(panel.project.models)==12 and not panel.project.can_save
    panel.edit_additional(2,name='Projektowana warstwa o bardzo długiej nazwie do sprawdzenia podpowiedzi')
    panel.edit_additional(2,color='#D14D8B')
    panel.edit_additional(3,visible=False)
    panel.remove_additional(4)
    panel.add_additional(str(path),3);wait(app)
    assert panel.project.models[-1].number==13
    panel.chainage_mode.set(CHAINAGE_LABELS['range'])
    for key,value in [('start','0'),('end','750'),('step','250')]:panel.variables[key].set(value)
    print('QA: profiles only',flush=True)
    panel.generate_only();wait(app)
    assert isinstance(panel.ui_state.run,ProfilesSnapshot)
    assert panel.paths['measurement'] is panel.paths['reference'] is None
    assert panel.export_menu.entry_state(0)==panel.export_menu.entry_state(1)=='disabled'
    assert panel.export_menu.entry_state(2)=='normal'
    assert not panel.totals.winfo_ismapped()
    assert not panel.section_areas_label.winfo_ismapped()
    assert panel.tree.cget('displaycolumns')==('station','status')
    panel.select(1);panel.tabs.set('Przekrój');app.update()
    assert 'Wykop' not in panel.axes.get_legend_handles_labels()[1]
    for dark in (True,False):
        app.theme.set(dark);app.change_theme();app.update();panel.canvas.draw()
        panel.figure.savefig(OUT/('profiles_dark.png' if dark else 'profiles_light.png'))
        assert panel.legend_frame._parent_canvas.winfo_height()<=100*panel._get_widget_scaling()+4, (panel.legend_frame._parent_canvas.winfo_height(),panel._get_widget_scaling())
        assert panel.canvas.get_tk_widget().winfo_height()>=150
        assert panel.additional_list._parent_canvas.winfo_height()<=180*panel._get_widget_scaling()+4
    panel.export_dxf(OUT/'profiles',overwrite=True);wait(app)
    panel.save_project(path=OUT/'profiles.obmiar',options=SaveOptions(True));wait(app)
    assert not panel.project.dirty
    panel.open_project(OUT/'profiles.obmiar');wait(app)
    assert isinstance(panel.ui_state.run,ProfilesSnapshot) and panel.project.next_model_number==14
    panel.export_dxf(OUT/'profiles_reopened',overwrite=True);wait(app)
    panel.variables['step'].set('125')
    assert panel.ui_state.run is None and not panel.project.can_save
    panel.generate_only();wait(app)
    assert len(panel.ui_state.run.sections)==7
    # Both base XMLs join the existing axis and pre-added optional models.
    for role,source in [('measurement','synt1_102.xml'),('reference','synt1_odniesienie.xml')]:
        panel.open_source(role,str(DATA/'tin_profiles'/source));wait(app)
    panel.width_mode.set(WIDTH_LABELS['range'])
    panel.variables['t_min'].set('-20');panel.variables['t_max'].set('20')
    print('QA: earthworks and reports',flush=True)
    panel.prepare();wait(app);panel.calculate();wait(app)
    run = panel.ui_state.run
    assert not isinstance(run,ProfilesSnapshot) and run.complete
    assert run.table.total_fill_volume==90000
    assert panel.totals.winfo_ismapped()
    assert len(panel.project.models)==12
    base_snapshot = panel.project.snapshot
    panel.add_additional(str(path),0);wait(app)
    assert panel.ui_state.run is run and panel.project.snapshot.table is base_snapshot.table
    assert panel.project.snapshot.sections is base_snapshot.sections
    app.switch_module('Różnica modeli');app.update()
    assert not panel.generate_button.winfo_ismapped()
    assert app.workflow.result is difference_result
    app.switch_module('Przekroje poprzeczne');app.update()
    assert panel.ui_state.run is run and panel.generate_button.winfo_ismapped()
    panel.select(1);panel.tabs.set('Przekrój')
    for dark in (True,False):
        app.theme.set(dark);app.change_theme();app.update();panel.canvas.draw()
        panel.figure.savefig(OUT/('earthworks_dark.png' if dark else 'earthworks_light.png'))
    panel.export_dxf(OUT/'earthworks',overwrite=True);wait(app)
    panel.export_report('XLSX',OUT/'report.xlsx',overwrite=True);wait(app)
    panel.export_report('PDF',OUT/'report.pdf',overwrite=True);wait(app)
    panel.save_project(path=OUT/'earthworks.obmiar',options=SaveOptions(True));wait(app)
    assert not panel.project.dirty
    panel.open_project(OUT/'earthworks.obmiar');wait(app)
    panel.export_dxf(OUT/'earthworks_reopened',overwrite=True);wait(app)
    assert not errors,errors
    print('QA: OK',flush=True)
    (OUT/'result.json').write_text(json.dumps({'profiles_only':True,'models_before_and_after':True,
        'both_themes':True,'reports':True,'reopened_dxf':True,'surface_picker':True,'difference_models':True,'callback_errors':errors}),encoding='utf-8')


def main():
    app = App()
    failures = []
    def run():
        try:exercise(app)
        except BaseException as error:
            failures.append(error);traceback.print_exc()
        finally:
            if '--inspect' in sys.argv and not failures:app.after(180000,app.destroy)
            else:app.destroy()
    # Exercise real workers inside Tk's normal dispatching main loop.
    app.after(100,run)
    app.mainloop()
    if failures:raise AssertionError('GUI acceptance failed') from failures[0]


if __name__ == '__main__':main()
