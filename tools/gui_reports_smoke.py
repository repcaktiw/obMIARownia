"""Own-app report acceptance: real worker, archive-only export, compact layout."""
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from openpyxl import load_workbook
from pypdf import PdfReader
from obmiarownia.gui import App
from obmiarownia.project_session import SaveOptions
from tools.gui_cross_sections_smoke import sources,compute,capture
from tools.gui_layout_smoke import assert_layout,settle
from tools.gui_smoke import wait
import customtkinter as ctk

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'tests/data/cross_sections'
OUT = ROOT/'output/qa_reports'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    app = App()
    try:
        app.update();app.switch_module('Przekroje poprzeczne')
        p = app.cross_panel
        assert all(b.cget('state') == 'disabled' for b in p.report_buttons)
        sources(app,DATA/'alignments/droga_Synt1.xml',DATA/'tin_profiles/synt1_102.xml',
                DATA/'tin_profiles/synt1_odniesienie.xml')
        for key,value in [('start','0'),('end','750'),('step','25'),('t_min','-20'),('t_max','20')]:
            p.variables[key].set(value)
        run = compute(app)
        assert all(b.cget('state') == 'normal' for b in p.report_buttons)
        with patch('obmiarownia.cross_section_gui.filedialog.asksaveasfilename',return_value=''):
            p.report_buttons[0].invoke();assert not app.busy
        for kind in ('PDF','XLSX'):
            path = OUT/('live.'+kind.lower())
            with patch('obmiarownia.cross_section_gui.filedialog.asksaveasfilename',return_value=str(path)):
                p.report_buttons[0 if kind == 'PDF' else 1].invoke();wait(app)
            assert path.is_file() and 'Zapisano raport' in app.status.cget('text')
        project = OUT/'report.obmiar'
        with patch('obmiarownia.project_gui.messagebox.askyesno',return_value=True):
            p.save_project(path=project,options=SaveOptions());wait(app)
        # No source reads allowed, including source state probes while loading.
        with (patch('obmiarownia.landxml.load',side_effect=AssertionError('XML read')),
              patch('obmiarownia.alignment.load_alignment',side_effect=AssertionError('axis read'))):
            p.open_project(project);wait(app)
            for kind in ('PDF','XLSX'):
                path = OUT/('saved.'+kind.lower())
                p.export_report(kind,path,overwrite=True);wait(app)
                assert path.is_file()
        ws = load_workbook(OUT/'saved.xlsx').active
        assert ws.cell(13+len(run.sections),8).value == run.table.total_fill_volume
        assert 'synt1_102.xml' in ws['A9'].value
        pdf = PdfReader(OUT/'saved.pdf')
        assert len(pdf.pages)>1 and 'SUMA' in pdf.pages[-1].extract_text()
        for scale in (1,1.25,1.5):
            ctk.set_widget_scaling(scale);ctk.set_window_scaling(scale);settle(app,1.2)
            app.geometry('860x680');settle(app)
            for dark in (True,False):
                app.theme.set(dark);app.change_theme();settle(app)
                assert_layout(app)
                buttons = [p.toggle_button,*p.report_buttons,p.export_button]
                boxes = [(b.winfo_rootx(),b.winfo_rootx()+b.winfo_width()) for b in buttons]
                assert all(a.winfo_rooty()+a.winfo_height()<=b.winfo_rooty() or a.winfo_rootx()+a.winfo_width()<=b.winfo_rootx()
                    for a,b in zip(buttons,buttons[1:])), boxes
                assert boxes[-1][1] <= p.workspace.winfo_rootx()+p.workspace.winfo_width()
                capture(app,OUT/f'gui-{scale}-{dark}.png')
        # A writer failure reaches the application's existing error presentation.
        p.export_report('PDF',OUT/'missing-directory'/'failed.pdf');wait(app)
        assert 'Nie można wykonać operacji' in p.summary.cget('text')
        app.switch_module('Różnica modeli');wait(app)
        assert not p.winfo_ismapped()
        print('GUI reports OK: live/archive, cancel/error, PDF/XLSX, 100/125/150%, both themes')
    finally:
        app.pool.shutdown(wait=True);app.destroy()


if __name__ == '__main__':main()
