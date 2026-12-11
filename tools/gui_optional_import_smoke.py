"""Own-app acceptance: visible import warning before calculation and after offline open."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ezdxf
from obmiarownia.gui import App
from obmiarownia.additional_models import import_messages
from obmiarownia.optional_profile import conflict_gaps
from obmiarownia.project_session import SaveOptions
from obmiarownia.alignment import load_alignment
from obmiarownia.stationing import locate_section
from tools.gui_cross_sections_smoke import sources, compute, capture
from tools.gui_smoke import wait

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'output/qa_optional_import'
DATA = ROOT/'tests/data/cross_sections'


def visible_warning(panel):
    return [w for w in panel.additional_list.winfo_children()
            if w.__class__.__name__ == 'CTkLabel' and 'Pominięto 1' in str(w.cget('text'))]


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/'display_with_wall.xml'
    frame = locate_section(load_alignment(DATA/'alignments/droga_Synt1.xml'),0)
    def point(s,t):
        return tuple(c+s*d+t*n for c,d,n in zip(frame.center_en,frame.tangent_en,frame.normal_en))
    positions = dict(zip(('a','b','c','d'),(point(-1,-25),point(751,-25),point(751,25),point(-1,25))))
    positions.update(dict(zip(('o1','o2','o3','o4'),(point(-1,-3),point(751,-3),point(751,3),point(-1,3)))))
    wall = point(800,0)
    positions.update(v1=wall,v2=wall,v3=(wall[0]+1,wall[1]))
    points = ''.join(f'<P id="{key}">{n:.17g} {e:.17g} {103 if key in "abcd" else 105 if key == "v2" else 104}</P>'
                     for key,(e,n) in positions.items())
    raw = ('<LandXML><Units><Metric linearUnit="meter"/></Units><Surfaces>'
           '<Surface name="Model dodatkowy — lipiec 2026"><Definition surfType="TIN"><Pnts>'+points+
           '</Pnts><Faces><F>a b c</F><F>a c d</F><F id="wall">v1 v2 v3</F>'
           '<F>o1 o2 o3</F><F>o1 o3 o4</F></Faces>'
           '</Definition></Surface></Surfaces></LandXML>')
    path.write_text(raw,encoding='utf-8')
    app = App()
    errors = []
    app.report_callback_exception = lambda *error: errors.append(str(error))
    try:
        app.update();app.switch_module('Przekroje poprzeczne');wait(app)
        panel = app.cross_panel
        panel.add_additional(str(path));wait(app)
        assert len(panel.project.models) == 1
        assert import_messages(panel.project.models[0].messages)
        panel.toggle_additional();app.update()
        assert visible_warning(panel)
        capture(app,OUT/'warning_before_calculation.png')
        sources(app,DATA/'alignments/droga_Synt1.xml',DATA/'tin_profiles/synt1_102.xml',
                DATA/'tin_profiles/synt1_odniesienie.xml')
        for key,value in [('start','0'),('end','750'),('step','250'),('left','20'),('right','20')]:
            panel.variables[key].set(value)
        run = compute(app)
        assert run.table.total_fill_volume == 90000
        assert all(profile.fragments for profile in panel.project.models[0].profiles)
        assert all(profile.status=='partial_conflict' and len(profile.fragments)==2
                   and conflict_gaps(profile) for profile in panel.project.models[0].profiles)
        panel.export_dxf(OUT/'earthworks',overwrite=True);wait(app)
        panel.save_project(path=OUT/'earthworks.obmiar',options=SaveOptions());wait(app)
        panel.generate_only();wait(app)
        assert len(panel.ui_state.run.sections) == 4
        panel.export_dxf(OUT/'profiles',overwrite=True);wait(app)
        panel.save_project(path=OUT/'profiles.obmiar',options=SaveOptions());wait(app)
        path.unlink()  # only this small QA-generated file; original data is untouched
        panel.open_project(OUT/'earthworks.obmiar');wait(app)
        assert import_messages(panel.project.models[0].messages)
        assert visible_warning(panel)
        assert panel.project.models[0].profiles
        assert all(conflict_gaps(p) for p in panel.project.models[0].profiles)
        assert any('konflikt wysokości' in label for label in panel.axes.get_legend_handles_labels()[1])
        assert any('01. Model dodatkowy' in label for label in panel.axes.get_legend_handles_labels()[1])
        capture(app,OUT/'warning_after_offline_open.png')
        for name in ('earthworks','profiles'):
            for suffix in ('przekroje_2D','profile_3D'):
                doc = ezdxf.readfile(OUT/f'{name}_{suffix}.dxf')
                assert not doc.audit().errors
        assert not errors,errors
        print('GUI optional import OK: pre-calculation warning, both result kinds/DXF pairs, offline .obmiar open')
    finally:
        app.pool.shutdown(wait=True);app.destroy()


if __name__ == '__main__':
    main()
