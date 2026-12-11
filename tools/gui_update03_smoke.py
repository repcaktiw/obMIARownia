"""GUI03: real controls, exact/ambiguous search and bounded large-list rendering."""
from pathlib import Path
import sys,time
from types import SimpleNamespace
from unittest.mock import patch
import customtkinter as ctk
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from obmiarownia.gui import App,AUX
from obmiarownia.station_picker import StationPicker
from tools.gui_cross_sections_smoke import sources,compute,capture
from tools.gui_smoke import capture as capture_window,wait
from tools.gui_layout_smoke import settle,assert_layout

OUT=Path('output/qa_gui03');DATA=Path('tests/data/cross_sections')


def query(picker,text):
    picker.entry.focus_set();picker.entry.delete(0,'end');picker.entry.insert(0,text)
    picker.filter();picker.update()


def key(app,picker,name):
    picker.entry.focus_set();app.update();picker.entry.event_generate(name);app.update()


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    app=App();errors=[];app.report_callback_exception=lambda *e:errors.append(str(e[1]))
    try:
        app.update();app.geometry('860x680+0+0');settle(app)
        assert app.header_title.winfo_rootx()<app.project_menu.winfo_rootx()<app.module_menu.winfo_rootx()
        assert app.analyze_button.cget('state')=='disabled' and app.analyze_button.cget('fg_color')==AUX
        app.report_title.insert(0,'Stan formularza — Łódź')
        app.left_panel.toggle.invoke();app.update()
        assert not app.left_panel.winfo_ismapped() and app.left_reopen.winfo_ismapped()
        app.left_reopen.invoke();app.update();assert app.report_title.get()=='Stan formularza — Łódź'
        capture_window(app,OUT/'haldy-empty.png')
        empty=OUT/'empty.xml';empty.write_text('<LandXML><Units><Metric linearUnit="meter"/></Units></LandXML>',encoding='utf-8')
        previous=dict(app.paths)
        with patch('obmiarownia.gui.filedialog.askopenfilename',return_value=str(empty)),patch('obmiarownia.gui.messagebox.showerror') as error:
            app.choose_file('top');wait(app)
            assert error.called and app.paths==previous
        app.switch_module('Przekroje poprzeczne');p=app.cross_panel
        assert p.export_menu.cget('state')=='normal' and all(p.export_menu.entry_state(i)=='disabled' for i in range(3))
        malformed=OUT/'malformed.xml';malformed.write_text('<LandXML>',encoding='utf-8')
        for role,path in (('axis',empty),('measurement',malformed),('reference',OUT/'missing.xml')):
            p.open_source(role,path);wait(app)
            assert p.paths[role] is None and p.menus[role].cget('state')=='disabled'
            assert p.labels[role].winfo_ismapped() and 'Nie wczytano' in p.labels[role].cget('text')
            assert 'Nie można wykonać operacji' in p.summary.cget('text')
        sources(app,DATA/'alignments/droga_Synt1.xml',DATA/'tin_profiles/synt1_102.xml',DATA/'tin_profiles/synt1_odniesienie.xml')
        for k,v in [('start','0'),('end','750'),('step','250'),('left','20'),('right','20')]:p.variables[k].set(v)
        run=compute(app);picker=p.station_choice
        assert all(p.export_menu.entry_state(i)=='normal' for i in range(3))
        assert [v.cget('text') for v in p.total_values]==['0,000 m³','90 000,000 m³','+90 000,000 m³']
        assert p.total_groups[0].cget('border_color')=='#C37762' and p.total_groups[1].cget('border_color')=='#3CA99B'
        app.geometry('860x560');settle(app);assert_layout(app)
        capture(app,OUT/'minimum-window.png')
        app.geometry('860x680');settle(app)
        query(picker,'250');assert p.ui_state.selected==0
        picker.entry.delete(0,'end');picker.entry.insert(0,'500')
        assert picker.pending and picker.listbox.size()==0
        picker.click(SimpleNamespace(y=2));assert p.ui_state.selected==0
        query(picker,'250')
        key(app,picker,'<Return>')
        assert p.ui_state.selected==1 and p.tree.selection()==p.warning_tree.selection()==('1',)
        query(picker,'75');key(app,picker,'<Return>')
        assert p.ui_state.selected==1 and picker.get()=='0+250.00'
        key(app,picker,'<Down>');key(app,picker,'<Return>');assert p.ui_state.selected==3
        query(picker,'999.99');key(app,picker,'<Return>')
        assert 'Brak wyników' in picker.message.cget('text') and p.ui_state.selected==3
        assert picker.get()=='0+750.00'
        key(app,picker,'<Escape>');assert picker.window is None
        query(picker,'0+');key(app,picker,'<Escape>')
        assert picker.current()==3 and p.ui_state.selected==3
        p.previous.invoke();assert p.ui_state.selected==2 and picker.get()=='0+500.00'
        p.tree.selection_set('0');p.tree.event_generate('<<TreeviewSelect>>');app.update()
        assert picker.current()==0 and picker.get()=='0+000.00'
        saved=(dict(p.paths),{k:v.get() for k,v in p.variables.items()},p.ui_state.run,p.ui_state.selected)
        app.focus_force()
        for _ in range(3):
            p.toggle_button.invoke();app.update();assert p.data_reopen.winfo_ismapped()
            assert str(app.focus_get()).startswith(str(p.data_reopen))
            p.data_reopen.invoke();app.update()
            assert str(app.focus_get()).startswith(str(p.toggle_button))
        assert saved==(dict(p.paths),{k:v.get() for k,v in p.variables.items()},p.ui_state.run,p.ui_state.selected)
        for scale in (1,1.25,1.5):
            ctk.set_widget_scaling(scale);ctk.set_window_scaling(scale);settle(app,1.2)
            for dark in (True,False):
                app.theme.set(dark);app.change_theme();settle(app);assert_layout(app)
                query(picker,'0+')
                assert picker.listbox.cget('background')==('#253541' if dark else '#FFFFFF')
                from obmiarownia.popup_position import monitor_work_area
                left,top,right,bottom=monitor_work_area(picker)
                assert left<=picker.window.winfo_rootx() and top<=picker.window.winfo_rooty()
                assert picker.window.winfo_rootx()+picker.window.winfo_width()<=right
                assert picker.window.winfo_rooty()+picker.window.winfo_height()<=bottom
                capture_window(picker.window,OUT/f'popup-{scale}-{dark}.png')
                key(app,picker,'<Escape>');capture(app,OUT/f'cross-{scale}-{dark}.png')
            app.switch_module('Różnica modeli')
            app.left_panel.toggle.invoke();app.update();assert app.left_reopen.winfo_ismapped()
            ctk.set_widget_scaling(scale);settle(app,1.2);assert not app.left_panel.winfo_ismapped()
            app.left_reopen.invoke();app.update();assert app.report_title.get()=='Stan formularza — Łódź'
            app.switch_module('Przekroje poprzeczne')
        ctk.set_widget_scaling(1);ctk.set_window_scaling(1);settle(app,1.2)
        # Isolated real control: near-identical nominal stations remain distinct.
        chosen=[]
        probe=StationPicker(p.navigation,chosen.append);probe.grid(row=2,column=0,columnspan=2,sticky='w')
        app.update()
        probe.set_stations([240,240.001,240.004]);probe.configure(state='normal');probe.select(2)
        query(probe,'0+240,00');key(app,probe,'<Return>')
        assert not chosen and probe.current()==2 and len(probe.results.indices)==3
        key(app,probe,'<Down>');key(app,probe,'<Down>');key(app,probe,'<Return>')
        assert chosen==[1] and probe.current()==1,(chosen,probe.current(),probe.active,probe.results)
        started=time.perf_counter();probe.set_stations(range(50_000));elapsed=time.perf_counter()-started
        probe.select(0);probe.open();app.update()
        assert len(probe.results.indices)==50_000 and probe.listbox.size()<=probe.VISIBLE_ROWS
        probe.scroll('moveto',1);probe.move(-1);probe.accept();assert chosen[-1]==49_999
        probe.destroy()
        p.variables['step'].set('100');app.update()
        assert p.ui_state.run is None and picker.current() is None and picker.cget('state')=='disabled'
        assert all(p.export_menu.entry_state(i)=='disabled' for i in range(3))
        assert 'brak aktualnych' in p.export_menu.menu.entrycget(0,'label')
        assert not errors,errors
        print(f'GUI03 OK: search/keyboard/precision, synchronization, collapse both modules, themes, exports; 50k index {elapsed:.3f}s')
    finally:app.pool.shutdown(wait=True);app.destroy()


if __name__=='__main__':main()
