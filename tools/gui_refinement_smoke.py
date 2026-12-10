"""Real source-status and volume-card regression after manual GUI review."""
from pathlib import Path
import sys
from types import SimpleNamespace

import customtkinter as ctk

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from obmiarownia.gui import App
from obmiarownia.cross_section_ui import format_volume
from tools.gui_cross_sections_smoke import sources,compute,capture
from tools.gui_layout_smoke import settle,assert_layout
from tools.gui_smoke import wait,capture as capture_window
from tools.gui_panels_smoke import assert_text_fits,assert_scroll_text,scroll_end,inside

DATA=Path('tests/data/cross_sections')
OUT=Path('output/qa_refinement')


def stock_text_regression(app):
    """Presentation stress without replacing the workflow result or exports."""
    class DisplayResult:
        modified_top=False
        messages=['CRS: Rzeczywiste pokrycie XY jest sprawdzane osobno. '
                  'Nakładające się XY nie dowodzą zgodności układu wysokościowego.']
        def __init__(self,large):self.large=large
        def rows(self):
            return [('Objętość powyżej',1e24 if self.large else 24735.95,'m³'),
                    ('Objętość poniżej',1.5,'m³'),
                    ('Bilans (powyżej - poniżej)',-1e24 if self.large else -12.34,'m³')]
    original=app.workflow.result
    for scale in (1,1.25,1.5):
        ctk.set_widget_scaling(scale);ctk.set_window_scaling(scale);settle(app,1.2)
        for size in ('1500x900','860x560','1100x760'):
            app.geometry(size+'+0+0');settle(app)
            for dark in (True,False):
                app.theme.set(dark);app.change_theme();settle(app)
                # The actual calculation callback is checked in panels_smoke;
                # here exercise the same state against every available width.
                app.status.configure(text='Obliczenia zakończone. Wyniki gotowe.');settle(app)
                assert_text_fits(app.status)
                for button in (app.calc_button,app.pdf_button,app.xml_button):inside(app.footer,button,0)
                assert app.footer.winfo_height() <= 50*app.body._get_widget_scaling()
                app.right.set('Układy i osie');settle(app)
                assert_scroll_text(app.spatial_controls)
                scroll_end(app,app.spatial_controls)
                for large in (False,True):
                    result=DisplayResult(large)
                    app.show_results(result);app.right.set('Wyniki');settle(app)
                    assert_scroll_text(app.results)
                    cards=[w for w in app.results.winfo_children() if isinstance(w,ctk.CTkFrame)]
                    for card,(_,value,unit) in zip(cards,result.rows()):
                        label=card.winfo_children()[-1]
                        expected=f'{value:,.2f}'.replace(',',' ').replace('.',',')+f' {unit}'
                        assert_text_fits(label,app.results._parent_canvas,expected)
                    scroll_end(app,app.results)
                    capture_window(app,OUT/f'stock-{scale}-{size}-{dark}-{large}.png')
                assert app.workflow.result is original
    ctk.set_widget_scaling(1);ctk.set_window_scaling(1);settle(app,1.2)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    app=App();errors=[]
    app.report_callback_exception=lambda *e:errors.append(str(e[1]))
    try:
        app.update();stock_text_regression(app)
        app.switch_module('Przekroje poprzeczne');p=app.cross_panel
        sources(app,DATA/'alignments/droga_Synt1.xml',DATA/'tin_profiles/synt1_102.xml',
                DATA/'tin_profiles/synt1_odniesienie.xml')
        assert all(not label.cget('text') and not label.winfo_ismapped() for label in p.labels.values())
        old=p.capture_project_ui()
        p.open_source('measurement',OUT/'missing.xml');wait(app)
        assert 'Nie można wykonać operacji' in p.summary.cget('text')
        assert p.labels['measurement'].winfo_ismapped()
        assert 'Nie wczytano' in p.labels['measurement'].cget('text')
        long_error='Nie można odczytać pliku: '+('bardzo_długi_katalog_źródeł/'*80)+'pomiar.xml'
        p.failed(ValueError(long_error));app.geometry('860x560+0+0');settle(app)
        assert long_error in p.details.get('1.0','end')
        assert 'Diagnostyka' in p.summary.cget('text')
        assert_layout(app)
        assert_text_fits(p.summary)
        p.tabs.set('Diagnostyka');settle(app)
        assert p.details.winfo_ismapped()
        p.tabs.set('Przekrój');settle(app)
        capture(app,OUT/'long-source-error.png')
        p.restore_project_ui(old);settle(app)
        assert p.capture_project_ui()['source_descriptions']==old['source_descriptions']
        assert not p.labels['measurement'].winfo_ismapped()
        for key,value in [('start','0'),('end','750'),('step','250'),('t_min','-20'),('t_max','20')]:
            p.variables[key].set(value)
        run=compute(app)
        # Presentation stress only; the calculated run and exports remain untouched.
        stress=SimpleNamespace(total_cut_volume=123456789012345.125,
            total_fill_volume=1.5,balance=-123456789012343.625)
        wrapped=SimpleNamespace(total_cut_volume=1e24,total_fill_volume=2e24,balance=1e24)
        for scale in (1,1.25,1.5):
            ctk.set_widget_scaling(scale);ctk.set_window_scaling(scale);settle(app,1.2)
            for size in ('860x680','1100x760','1500x900'):
                app.geometry(size+'+0+0');settle(app)
                for dark in (True,False):
                    app.theme.set(dark);app.change_theme();settle(app)
                    caption=('Projekt_przebudowy_drogi_Łódź_'*30)+ ' * · ustawienia zmienione — wymagane obliczenie'
                    app.project_label.configure(text=caption);settle(app)
                    assert app.project_label.full_text==caption
                    assert '…' in app.project_label.cget('text')
                    assert app.project_label.cget('text').endswith(' * · ustawienia zmienione — wymagane obliczenie')
                    assert_text_fits(app.project_label)
                    inside(app.header,app.project_label,0)
                    for sibling in (app.module_menu,app.theme_switch,app.help_button):inside(app.header,sibling,0)
                    if size=='1100x760' and dark:
                        label=app.project_label
                        original_font,original_radius=label.cget('font'),label.cget('corner_radius')
                        label.configure(font=('Arial',15,'bold'),padx=7,corner_radius=4);settle(app)
                        assert_text_fits(label)
                        assert label.cget('text').endswith(' * · ustawienia zmienione — wymagane obliczenie')
                        label.configure(font=original_font,padx=0,corner_radius=original_radius);settle(app)
                        assert_text_fits(label)
                    if scale==1 and size=='860x680' and dark:
                        app.project_label.hint.show();app.update()
                        hint=app.project_label.hint.window
                        assert hint.winfo_children()[0].cget('text')==caption
                        app.project_label.hint.hide()
                    for table,name in ((run.table,'normal'),(stress,'large-negative'),(wrapped,'wrapped')):
                        p.set_totals(table);settle(app)
                        assert_layout(app)
                        expected=[format_volume(v,signed=i==2)+' m³' for i,v in enumerate(
                            (table.total_cut_volume,table.total_fill_volume,table.balance))]
                        assert [v.cget('text') for v in p.total_values]==expected
                        assert 'm²' in p.section_areas_label.cget('text')
                        capture(app,OUT/f'{scale}-{size}-{dark}-{name}.png')
                    p.set_totals(run.table)
        p.variables['step'].set('100');wait(app)
        assert p.ui_state.run is None
        assert all(v.cget('text')=='— m³' for v in p.total_values)
        assert all(p.export_menu.entry_state(i)=='disabled' for i in range(3))
        assert not errors,errors
        print('GUI refinement OK: source error/rollback, equal centered capped cards, '
              'long/negative/wrapped values, m3/m2, 3 widths, 2 themes, CTk 100/125/150%, invalidation')
    finally:
        app.pool.shutdown(wait=True);app.destroy()


if __name__=='__main__':main()
