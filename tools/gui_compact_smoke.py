"""Compact-shell acceptance with real Tk events, menus and physical cut/fill."""
from pathlib import Path
import json,sys,threading
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from matplotlib.collections import PolyCollection
from obmiarownia.gui import App
from obmiarownia.model import Mesh
from obmiarownia.landxml import save
from tools.gui_cross_sections_smoke import sources,compute,capture
from tools.gui_layout_smoke import settle,assert_layout
from tools.gui_smoke import wait

OUT=Path(__file__).resolve().parents[1]/'output/qa_gui02'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    axis=OUT/'axis.xml'
    axis.write_text('<LandXML><Units><Metric linearUnit="meter"/></Units><Alignments>'
        '<Alignment name="Kontrola przekroju" staStart="0" length="10"><CoordGeom>'
        '<Line length="10"><Start>0 0</Start><End>0 10</End></Line>'
        '</CoordGeom></Alignment></Alignments></LandXML>',encoding='utf-8')
    points=[(-1,-10,99),(11,-10,99),(11,10,101),(-1,10,101)]
    faces=[(0,1,2),(0,2,3)]
    save(OUT/'measurement.xml',[Mesh('Pomiar — wykop i nasyp',points,faces,unit='meter')])
    save(OUT/'reference.xml',[Mesh('Odniesienie',[(e,n,100) for e,n,h in points],faces,unit='meter')])
    app=App();errors=[]
    app.report_callback_exception=lambda *e:errors.append(str(e[1]))
    try:
        app.update();app.switch_module('Przekroje poprzeczne');p=app.cross_panel
        app.geometry('860x680+0+0');settle(app)
        assert p.tabs.get()=='Przekrój' and not app.progress.winfo_ismapped()
        assert str(p.station_choice.cget('state'))=='disabled'
        assert all(p.export_menu.entry_state(i)=='disabled' for i in range(3))
        capture(app,OUT/'empty.png')
        sources(app,axis,OUT/'measurement.xml',OUT/'reference.xml')
        for k,v in [('start','0'),('end','10'),('step','5'),('t_min','-8'),('t_max','8')]:p.variables[k].set(v)
        run=compute(app)
        assert abs(run.table.total_cut_volume-32)<1e-10 and abs(run.table.total_fill_volume-32)<1e-10
        assert abs(run.table.balance)<1e-10
        assert {c.get_label() for c in p.axes.collections if isinstance(c,PolyCollection)}=={'Wykop','Nasyp'}
        p.station_choice.choose_index(1);settle(app)
        assert p.ui_state.selected==1 and p.tree.selection()==p.warning_tree.selection()==('1',)
        p.next.invoke();assert p.ui_state.selected==2
        p.previous.focus_force();app.update();p.previous.event_generate('<Return>');app.update()
        assert p.ui_state.selected==1
        p.warning_tree.selection_set('0');p.warning_tree.event_generate('<<TreeviewSelect>>');app.update()
        assert p.ui_state.selected==0 and p.station_choice.current()==0
        p.tabs.selector.focus_force();app.update();p.tabs.selector.event_generate('<Right>');app.update()
        assert p.tabs.get()=='Diagnostyka'
        p.tabs.set('Przekrój')
        # Windows native menus run a modal OS loop. Verify the real key binding
        # reaches tk_popup without blocking this unattended test on a selection.
        with patch.object(p.project_actions.menu,'tk_popup') as posted:
            p.project_actions.focus_force();app.update();p.project_actions.event_generate('<Return>');app.update()
            assert posted.call_count==1
        with patch('obmiarownia.project_gui.messagebox.askyesnocancel',return_value=None):
            p.project_actions.menu.invoke(0)
            assert p.ui_state.run is run and p.project.dirty
        text='Bardzo długa nazwa projektu pomiarowego Łódź – '+('sektor północny '*25)+' * · niezapisany wynik'
        p.project_label.configure(text=text);settle(app)
        assert p.project_label.full_text==text and '…' in p.project_label.cget('text')
        p.project_label.hint.show();app.update()
        assert p.project_label.hint.window is not None
        p.project_label.hint.hide()
        with patch('obmiarownia.gui_components.messagebox.showinfo') as shown:
            p.project_label.focus_force();app.update();p.project_label.event_generate('<Return>');app.update()
            assert shown.call_args.args[1]==text
        p.project_caption()
        for dark in (True,False):
            app.theme.set(dark);app.change_theme();settle(app);assert_layout(app)
            capture(app,OUT/f'both-areas-{dark}.png')
        gate=threading.Event()
        app.start_job('Kontrola pracy w tle',lambda:gate.wait(2),lambda result:None)
        app.update();assert app.progress.winfo_ismapped()
        assert p.project_actions.cget('state')=='disabled' and str(p.station_choice.cget('state'))=='disabled'
        gate.set();wait(app);assert not app.progress.winfo_ismapped()
        # Record comparable dimensions. Baseline is created before modifying GUI.
        measurements={}
        for size in ('1500x900','860x680'):
            app.geometry(size);settle(app,.5);p.canvas.draw();app.update()
            widget=p.canvas.get_tk_widget();box=p.axes.get_window_extent();tab=p.tabs.tab('Przekrój')
            top=widget.winfo_rooty()+widget.winfo_height()-box.y1
            bottom=widget.winfo_rooty()+widget.winfo_height()-box.y0
            measurements[size]=dict(window=[app.winfo_width(),app.winfo_height()],
                content_top=p.workspace.winfo_rooty()-app.winfo_rooty(),canvas_height=widget.winfo_height(),
                visible_axes_height=max(0,min(bottom,tab.winfo_rooty()+tab.winfo_height())-max(top,tab.winfo_rooty())))
        (OUT/'after.json').write_text(json.dumps(measurements,indent=2),encoding='utf-8')
        if (OUT/'before.json').exists():
            before=json.loads((OUT/'before.json').read_text(encoding='utf-8'))
            for size,metric in measurements.items():
                if metric['window']==before[size]['window']:
                    assert metric['visible_axes_height']>before[size]['visible_axes_height']*1.5
                else:
                    print('SKIP historical axes comparison: different physical screen/window',size,metric['window'])
        p.variables['step'].set('2')
        assert p.ui_state.run is None and not p.tree.get_children() and not p.warning_tree.get_children()
        assert str(p.station_choice.cget('state'))=='disabled' and '—' in p.section_areas_label.cget('text')
        assert all(p.export_menu.entry_state(i)=='disabled' for i in range(3))
        assert p.project.draft and p.project.dirty
        assert not errors,errors
        print('Compact GUI OK: keyboard/menu/focus, navigation sync, long names, invalidation, progress, both areas; axes:',measurements)
    finally:app.pool.shutdown(wait=True);app.destroy()


if __name__=='__main__':main()
