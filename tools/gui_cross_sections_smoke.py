"""Own-app GUI acceptance. Run on Windows desktop; uses real widgets/worker.

No source data modifications; captures go to ignored output/qa_cross_sections.
Core scenarios use portable fixtures; optional real2 runs are hash-checked.
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.gui_smoke import capture as capture_window,wait
from PIL import Image
from obmiarownia.gui import App
from obmiarownia.landxml import metadata
from obmiarownia.landxml import save
from obmiarownia.model import Mesh
from obmiarownia.cross_section_ui import MODE_LABELS


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'tests/data/cross_sections'
OUT = Path(os.environ.get('OBMIAROWNIA_GUI_QA_DIR',ROOT/'output/qa_cross_sections'))


def capture(app,path):
    capture_window(app,path)
    panel = app.cross_panel
    if panel.tabs.get() == 'Przekrój':
        # PrintWindow may omit TkAgg's bitmap when the window is occluded.
        # Composite only this application's actual rendered canvas buffer.
        app.update()
        widget = panel.canvas.get_tk_widget()
        # A capture can race pending Configure events after switching tabs.
        # Synchronize this same figure to its actual allocated widget size.
        panel.figure.set_size_inches(widget.winfo_width()/panel.figure.dpi,
                                    widget.winfo_height()/panel.figure.dpi,forward=False)
        panel.canvas.draw()
        plot = Image.frombuffer('RGBA',panel.canvas.get_width_height(),panel.canvas.buffer_rgba()).convert('RGB')
        with Image.open(path) as raw:
            picture = raw.convert('RGB')
        viewport = getattr(widget.master,'_parent_canvas',widget.master)
        x,y = widget.winfo_rootx(),widget.winfo_rooty()
        left,top = max(x,viewport.winfo_rootx()),max(y,viewport.winfo_rooty())
        right = min(x+widget.winfo_width(),viewport.winfo_rootx()+viewport.winfo_width())
        bottom = min(y+widget.winfo_height(),viewport.winfo_rooty()+viewport.winfo_height())
        plot = plot.crop((left-x,top-y,right-x,bottom-y))
        picture.paste(plot,(left-app.winfo_rootx(),top-app.winfo_rooty()))
        picture.save(path)


def sources(app,axis,measurement,reference):
    panel = app.cross_panel
    for role,path in [('axis',axis),('measurement',measurement),('reference',reference)]:
        panel.open_source(role,str(path))
        wait(app)
        assert panel.paths[role]


def compute(app):
    panel = app.cross_panel
    panel.prepare()
    wait(app)
    assert panel.ui_state.prepared is not None, panel.summary.cget('text')
    panel.calculate()
    wait(app)
    assert panel.ui_state.run is not None, panel.summary.cget('text')
    return panel.ui_state.run


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    app = App()
    try:
        app.update()
        assert app.active_module == 'Różnica modeli'
        # Existing A calculation, kept intact across both module transitions.
        path = str(ROOT/'examples/demo.xml')
        surfaces,_,_ = metadata(path)
        for key,index in [('top',0),('bottom',1)]:
            names = [f'{s.index+1}. {s.name}' for s in surfaces]
            app.paths[key],app.catalogs[key] = path,surfaces
            app.surface_menus[key].configure(values=names)
            app.surface_menus[key].set(names[index])
        app.invalidate()
        app.run_analysis(); wait(app)
        app.run_calculation(); wait(app)
        old_result = app.workflow.result
        assert old_result.above > 0
        app.switch_module('Przekroje poprzeczne')
        panel = app.cross_panel
        # Users must be able to type limits directly in full-model mode.
        assert panel.section_options().width == 'models'
        for key in ('left','right'):
            assert panel.entries[key].cget('state') == 'normal'
            panel.entries[key].insert(0,'15')
        assert panel.section_options().width == 'range'
        assert (panel.request().t_min,panel.request().t_max) == ('-15.0','15.0')
        for key in ('left','right'):
            panel.entries[key].delete(0,'end')
        assert panel.section_options().width == 'models'
        sources(app,DATA/'alignments/droga_Synt1.xml',DATA/'tin_profiles/synt1_102.xml',
                DATA/'tin_profiles/synt1_odniesienie.xml')
        for key,value in [('start','0'),('end','750'),('step','250'),('left','20'),('right','20')]:
            panel.variables[key].set(value)
        run = compute(app)
        assert abs(run.table.total_fill_volume-90000) < .01
        assert panel.total_values[1].cget('text') == '90 000,000 m³'
        assert panel.total_values[2].cget('text') == '+90 000,000 m³'
        assert panel.export_menu.entry_state(2) == 'normal'
        panel.export_dxf(OUT/'synt1_export',overwrite=True);wait(app)
        import ezdxf
        assert ezdxf.readfile(OUT/'synt1_export_przekroje_2D.dxf').dxfversion=='AC1021'
        assert ezdxf.readfile(OUT/'synt1_export_profile_3D.dxf').units==6
        assert panel.ui_state.run is run
        assert all('Informacje źródłowe' not in panel.tree.item(str(i),'values')[-1] for i in range(len(run.sections)))
        panel.tabs.set('Tabela')
        capture(app,OUT/'synt1_table.png')
        panel.select(2)
        panel.tabs.set('Przekrój')
        app.update()
        assert panel.tree.selection() == ('2',) and panel.ui_state.section is run.sections[2]
        assert '0+500.00' in panel.station_choice.get() and not panel.axes.get_title()
        assert not panel.axes.xaxis_inverted() and panel.axes.get_legend() is None
        capture(app,OUT/'synt1_dark.png')
        app.theme.set(False); app.change_theme(); wait(app)
        capture(app,OUT/'synt1_light.png')
        app.geometry('860x680'); app.update()
        panel.toggle_form()
        capture(app,OUT/'synt1_compact.png')
        plot_widget = panel.canvas.get_tk_widget()
        assert plot_widget.winfo_height() >= 150
        viewport = panel.plot_view
        assert panel.scale_label.winfo_rooty()+panel.scale_label.winfo_height() <= viewport.winfo_rooty()+viewport.winfo_height()+2
        panel.toggle_form()
        app.switch_module('Różnica modeli')
        assert app.workflow.result is old_result
        app.switch_module('Przekroje poprzeczne')
        assert panel.ui_state.run is run and panel.ui_state.selected == 2
        wait(app)  # Switching modules may still be rendering the other module.
        panel.variables['step'].set('-1')
        assert panel.ui_state.run is None and not panel.tree.get_children()
        assert panel.calculate_button.cget('state') == 'disabled'
        assert panel.export_menu.entry_state(2) == 'disabled'
        panel.prepare(); wait(app)
        assert panel.ui_state.prepared is None and 'Krok' in panel.details.get('1.0','end')
        panel.variables['step'].set('250')
        run = compute(app)
        # Actual analytic source files -> GUI catalogue/prepare -> worker ->
        # engine -> incomplete UI. No invented result is displayed.
        inputs = OUT/'inputs'; inputs.mkdir(exist_ok=True)
        axis = inputs/'axis_with_a_long_name_for_GUI_display.xml'
        long_axis = 'QA — bardzo długa nazwa osi do sprawdzenia czytelności formularza i podsumowania ' * 2
        axis.write_text('<LandXML><Units><Metric linearUnit="meter"/></Units><Alignments>'
            '<Alignment name="Inna os" staStart="0" length="50"><CoordGeom>'
            '<Line staStart="0" length="50"><Start>0 1000</Start><End>0 1050</End></Line>'
            '</CoordGeom></Alignment>'
            '<Alignment name="QA" staStart="0" length="50"><CoordGeom>'
            '<Line staStart="0" length="50"><Start>0 0</Start><End>0 50</End></Line>'
            '</CoordGeom></Alignment></Alignments></LandXML>'.replace('name="QA"',f'name="{long_axis}"'),encoding='utf-8')
        measurement = inputs/'measurement_with_long_name_for_GUI_display.xml'
        reference = inputs/'reference.xml'
        save(measurement,[Mesh('QA pomiar',[(-1,0,100),(51,0,100),(51,10,100),(-1,10,100)],
                              [[0,1,2],[0,2,3]],unit='meter'),
                          Mesh('QA pomiar',[(-1,0,10),(51,0,10),(51,10,10),(-1,10,10)],
                              [[0,1,2],[0,2,3]],unit='meter')])
        save(reference,[Mesh('QA brak odniesienia przy s=25',
            [(-1,0,0),(1,0,0),(1,10,0),(-1,10,0),(49,0,0),(51,0,0),(51,10,0),(49,10,0)],
            [[0,1,2],[0,2,3],[4,5,6],[4,6,7]],unit='meter')])
        sources(app,axis,measurement,reference)
        for role in ('axis','measurement'):
            panel.menus[role].set(panel.choices[role][1][0])
            panel.source_selected(role)
        for key,value in [('step','25'),('left',''),('right','')]: panel.variables[key].set(value)
        incomplete = compute(app)
        assert incomplete.axis.info.name == long_axis
        assert long_axis in panel.menus['axis'].get()
        assert long_axis in panel.source_descriptions['axis']
        assert all(not label.cget('text') and not label.winfo_ismapped() for label in panel.labels.values())
        assert incomplete.sections[0].comparison.fill_area == 100
        assert incomplete.table is None and incomplete.issues[0].station == 25
        assert panel.export_menu.entry_state(2) == 'disabled'
        panel.export_dxf(OUT/'incomplete_export')
        assert not (OUT/'incomplete_export_przekroje_2D.dxf').exists()
        panel.select(1)
        assert 'BRAK KOMPLETNEJ TABELI' in panel.summary.cget('text')
        assert panel.tree.item('0','values')[3:8] == ('—',)*5
        capture(app,OUT/'incomplete.png')
        save(reference,[Mesh('QA spadek H=3+N',[(-1,2,5),(51,2,5),(51,8,11),(-1,8,11)],
                            [[0,1,2],[0,2,3]],unit='meter')])
        panel.open_source('reference',str(reference));wait(app)
        extrapolated = compute(app)
        assert abs(extrapolated.table.total_fill_volume-1225) < 1e-8
        assert abs(extrapolated.table.total_cut_volume-225) < 1e-8
        panel.technical.set(True);panel.update_details()
        assert 'reference:extrapolated_left' in panel.details.get('1.0','end')
        assert 'Odniesienie — ekstrapolacja' in panel.axes.get_legend_handles_labels()[1]
        app.geometry('1280x960');app.update()
        capture(app,OUT/'extrapolation.png')
        assert panel.axes.transData.transform((-10,13))[0] < panel.axes.transData.transform((0,3))[0]
        assert panel.axes.get_xlabel() == 'Domiar [m]'
        assert extrapolated.sections[0].frame.normal_en == (0,-1)
        assert extrapolated.sections[0].comparison.measurement_ranges == ((-10,0),)
        assert extrapolated.sections[0].comparison.intersection_points == ((-7,10),)
        plot_widget = panel.canvas.get_tk_widget()
        assert panel.legend_frame.winfo_rooty() >= plot_widget.winfo_rooty()+plot_widget.winfo_height()
        # Both physical sides, asymmetric E/N geometry, no mirrored display.
        save(measurement,[Mesh('QA niesymetryczny', [(-1,-3,1),(51,-3,1),(51,5,9),(-1,5,9)],
                               [[0,1,2],[0,2,3]],unit='meter')])
        save(reference,[Mesh('QA poziom 0', [(-1,-3,0),(51,-3,0),(51,5,0),(-1,5,0)],
                             [[0,1,2],[0,2,3]],unit='meter')])
        for role,path in [('measurement',measurement),('reference',reference)]:
            panel.open_source(role,str(path));wait(app)
        asymmetric=compute(app)
        assert asymmetric.table.total_fill_volume == 2000  # 8*(1+9)/2*50
        points=asymmetric.sections[0].measurement_profile.fragments[0].points
        assert (points[0].t,points[0].h,points[-1].t,points[-1].h)==(-5,9,3,1)
        assert not panel.axes.xaxis_inverted()
        capture(app,OUT/'asymmetric.png')
        # Two different exact sections share the centimetre display label.
        for key,value in [('start','0,001'),('end','0,004'),('step','0,003'),
                          ('mode',MODE_LABELS['from_start'])]:panel.variables[key].set(value)
        duplicated=compute(app)
        assert [s.station for s in duplicated.sections]==[.001,.004]
        assert all(panel.tree.item(str(i),'values')[0]=='0+000.00' for i in (0,1))
        assert abs(duplicated.table.total_fill_volume-.12)<1e-12
        assert panel.variables['start'].get()==panel.variables['end'].get()=='0,00'
        assert float(panel.request().start)==.001 and float(panel.request().end)==.004
        for index,value in [(0,.001),(1,.004)]:
            panel.select(index)
            assert panel.ui_state.section.station==value
            assert f'Kilometraż dokładny: {value!r} m' in panel.details.get('1.0','end')
        panel.tabs.set('Diagnostyka');capture(app,OUT/'duplicate_chainage.png');panel.tabs.set('Przekrój')
        panel.variables['mode'].set(MODE_LABELS['full_chainage'])
        app.geometry('860x680');app.update()
        manifest = json.loads((DATA/'tin_profiles/sources.json').read_bytes())
        for axis_name,model_index in [('DP1163F.xml',0),('JD3a.xml',1)]:
            folder = 'clothoids' if model_index == 0 else 'arcs'
            axis = ROOT/'_DATA/real2'/axis_name
            m,r = [ROOT/manifest['local_cases'][i]['path'] for i in (model_index,2)]
            if not all(p.is_file() for p in (axis,m,r)):
                print('SKIP local real2:',axis_name)
                continue
            hashes = json.loads((DATA/folder/'reference-values.json').read_bytes())['sources_sha256']
            assert hashlib.sha256(axis.read_bytes()).hexdigest() == hashes[f'_DATA/real2/{axis_name}']
            for path,i in [(m,model_index),(r,2)]:
                assert hashlib.sha256(path.read_bytes()).hexdigest() == manifest['local_cases'][i]['sha256']
            sources(app,axis,m,r)
            panel.variables['left'].set('');panel.variables['right'].set('')
            panel.variables['step'].set('25');panel.vertices.set(True)
            real = compute(app)
            assert real.complete
            missing = next(i for i,s in enumerate(real.sections) if s.status == 'measurement_missing')
            panel.select(missing)
            assert 'Brak pomiaru' in panel.section_status_label.cget('text')
            assert 'Pomiar' not in panel.axes.get_legend_handles_labels()[1]
            panel.technical.set(True);panel.update_details()
            assert 'missing_measurement' in panel.details.get('1.0','end')
            capture(app,OUT/(axis_name+'.png'))
            panel.tabs.set('Diagnostyka')
            capture(app,OUT/(axis_name+'_diagnostics.png'))
            assert panel.details.winfo_height() >= 70
            assert panel.warning_tree.winfo_height() >= 50
            panel.tabs.set('Przekrój')
            print(axis_name,len(real.sections),'sections, missing',sum(s.status=='measurement_missing' for s in real.sections))
            if axis_name=='JD3a.xml':
                assert panel.variables['end'].get()=='112,08'
                assert panel.boundaries['end'].from_axis
                assert panel.ui_state.prepared.settings['end']==112.0830532
                revision=panel.ui_state.revision
                for key in ('end','start','end'):
                    panel.entries[key].focus_set();app.update()
                assert panel.ui_state.revision==revision and panel.ui_state.run is real
                assert '112.0830532' in panel.boundary_labels['end'].cget('text')
                assert 'zaokrąglony' in panel.boundary_labels['end'].cget('text')
                # Actual edits own their value, even after normalization to 2 dp.
                panel.variables['start'].set('1,125');panel.variables['end'].set('112,0701')
                assert panel.ui_state.run is None
                panel.prepare();wait(app)
                assert panel.ui_state.prepared.settings['start']==1.125
                assert panel.ui_state.prepared.settings['end']==112.0701
                assert panel.variables['start'].get()=='1,13' and panel.variables['end'].get()=='112,07'
                assert float(panel.request().start)==1.125 and float(panel.request().end)==112.0701
                # Selecting the axis explicitly resets both fields to its source.
                panel.source_selected('axis')
                # User screenshot: 0..112.0830532, step 20, no route vertices.
                panel.variables['step'].set('20');panel.vertices.set(False)
                screenshot_run=compute(app)
                assert len(screenshot_run.sections)==7
                assert screenshot_run.sections[-1].station==112.0830532
                panel.export_dxf(OUT/'JD3a_export',overwrite=True);wait(app)
                assert ezdxf.readfile(OUT/'JD3a_export_profile_3D.dxf').audit().errors==[]
                assert panel.tree.item('6','values')[0]=='0+112.08'
                panel.select(4)
                assert panel.ui_state.section.station==80
                assert panel.tree.item('4','values')[1:3]==('0.218','10.369')
                assert [v.cget('text') for v in panel.total_values]==['11,709 m³','1 195,247 m³','+1 183,538 m³']
                app.geometry('1280x900');app.update()
                form_canvas=panel.form._parent_canvas
                form_canvas.yview_moveto(max(0,(panel.entries['start'].winfo_y()-20)/panel.form.winfo_reqheight()))
                app.theme.set(True);app.change_theme();wait(app)
                capture(app,OUT/'JD3a_80_dark.png')
                app.theme.set(False);app.change_theme();wait(app)
                capture(app,OUT/'JD3a_80_light.png')
                panel.tabs.set('Tabela')
                capture(app,OUT/'JD3a_step20_table.png')
                panel.select(6);panel.tabs.set('Przekrój')
                assert panel.ui_state.section.station==112.0830532
                assert panel.ui_state.section.geometry_frame.station==112.0730532
                assert 'Pobranie 0+112.07' in panel.sampling_label.cget('text')
                assert '112.0730532' in panel.details.get('1.0','end')
                assert '4.018128' in panel.details.get('1.0','end')
                assert 'Profil zastępczy' in panel.tree.item('6','values')[-1]
                capture(app,OUT/'JD3a_endpoint_sampling.png')
                panel.tabs.set('Diagnostyka');capture(app,OUT/'JD3a_endpoint_sampling_details.png')
                panel.tabs.set('Przekrój')
                print('JD3a screenshot grid:',screenshot_run.table.total_cut_volume,
                      screenshot_run.table.total_fill_volume,screenshot_run.table.balance)
        print('GUI cross-section smoke OK: modules, source selection, state, themes, compact, table/plot, alerts, incomplete, real2')
    finally:
        app.pool.shutdown(wait=True)
        app.destroy()


if __name__ == '__main__': main()
