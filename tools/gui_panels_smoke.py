"""Own-app panel edges, corner clearance, scroll access and scaling regression.

--visible: 1280x700 at 100%, for full-window screenshots on the QA monitor.
"""
from pathlib import Path
import sys

import customtkinter as ctk

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from obmiarownia.gui import App,BG
from obmiarownia.landxml import metadata
from obmiarownia.gui_style import OUTER_MARGIN,PANEL_GAP,PANEL_INSET,PANEL_RADIUS
from tools.gui_cross_sections_smoke import sources,compute,capture
from tools.gui_layout_smoke import settle,assert_layout
from tools.gui_smoke import wait,capture as capture_window

OUT=Path('output/qa_panels')
DATA=Path('tests/data/cross_sections')


def bounds(widget):
    x,y=widget.winfo_rootx(),widget.winfo_rooty()
    return x,y,x+widget.winfo_width(),y+widget.winfo_height()


def inside(parent,child,inset):
    a,b,c,d=bounds(parent);x,y,z,t=bounds(child)
    assert x >= a+inset-2 and y >= b+inset-2,(parent,child,'top/left',bounds(parent),bounds(child))
    assert z <= c-inset+2 and t <= d-inset+2,(parent,child,'bottom/right',bounds(parent),bounds(child))


def assert_text_fits(label, viewport=None, expected=None):
    """Check the rendered Tk text, not just its public CTk container.

    Vertical clipping by a scroll viewport is intentional; horizontal clipping
    is not. Native request dimensions include actual font, wrap and padding.
    """
    native=label._label
    text=label.cget('text') if expected is None else expected
    assert str(native.cget('text')) == text == label.cget('text')
    assert native.winfo_reqwidth() <= native.winfo_width()+1, (text,
        native.winfo_reqwidth(),native.winfo_width(),bounds(label))
    assert native.winfo_reqheight() <= native.winfo_height()+1, (text,
        native.winfo_reqheight(),native.winfo_height())
    inside(label,native,0)
    if viewport:
        x,_,z,_=bounds(native);a,_,c,_=bounds(viewport)
        assert x>=a-1 and z<=c+1,(text,bounds(native),bounds(viewport))


def assert_scroll_text(scroll):
    def visit(widget):
        if isinstance(widget,ctk.CTkLabel) and widget.cget('text'):
            assert_text_fits(widget,scroll._parent_canvas)
        for child in widget.winfo_children():visit(child)
    visit(scroll)


def check(app,cross=False):
    scale=app.body._get_widget_scaling()
    container=app.cross_panel if cross else app.body
    x,y,z,t=bounds(container)
    assert abs(x-bounds(app)[0]-OUTER_MARGIN*scale)<=2
    assert abs(bounds(app)[2]-z-OUTER_MARGIN*scale)<=2
    assert abs(y-bounds(app.header)[3]-OUTER_MARGIN*scale)<=2
    assert abs(bounds(app.footer)[1]-t-OUTER_MARGIN*scale)<=2
    p=app.cross_panel
    data=p.data_panel if cross else app.left_panel
    center=p.workspace if cross else app.center
    visible=p.form_visible if cross else app.left_visible
    panels=[center] if cross else [center,app.analysis_panel]
    if visible:
        panels.append(data)
        assert abs(bounds(data)[1]-bounds(center)[1])<=1
        assert abs(bounds(data)[3]-bounds(center)[3])<=1
        assert abs(bounds(center)[0]-bounds(data)[2]-PANEL_GAP*scale)<=2
        inside(data,data.header,PANEL_INSET*scale)
        inside(data,data.content._parent_frame,PANEL_INSET*scale)
    for panel in panels:
        assert panel.cget('corner_radius')==PANEL_RADIUS
        assert panel.cget('bg_color')==BG
    if cross:
        inside(center,p.result_bar,PANEL_INSET*scale-1)
        inside(center,p.tabs,PANEL_INSET*scale)
        assert_layout(app)
        assert_text_fits(app.project_label)
    else:
        right=app.analysis_panel
        if app.narrow:
            assert abs(bounds(right)[1]-bounds(center)[3]-PANEL_GAP*scale)<=2
            assert abs(bounds(right)[0]-x)<=2 and abs(bounds(right)[2]-z)<=2
        else:
            assert abs(bounds(right)[1]-bounds(center)[1])<=1
            assert abs(bounds(right)[3]-bounds(center)[3])<=1
            assert abs(bounds(right)[0]-bounds(center)[2]-PANEL_GAP*scale)<=2
        inside(right,app.analysis_toolbar,PANEL_INSET*scale)
        inside(right,app.right,PANEL_INSET*scale)
        inside(center,app.preview,PANEL_INSET*scale)
        if app.right.get() == 'Układy i osie':assert_scroll_text(app.spatial_controls)
        if app.right.get() == 'Wyniki':assert_scroll_text(app.results)
        if app.preview_data:
            assert app.preview_theme==app.theme.get()
            width,height=app.ctk_image.cget('size')
            assert width*scale <= app.preview.winfo_width()+2,(width,scale,app.preview.winfo_width())
            assert height*scale <= app.preview.winfo_height()+2,(height,scale,app.preview.winfo_height())


def scroll_end(app,scroll,child=None):
    scroll._parent_canvas.yview_moveto(1);settle(app,.1)
    assert scroll._parent_canvas.yview()[1]>=.99
    if child:
        inside(scroll._parent_canvas,child,0)
    scroll._parent_canvas.yview_moveto(0)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    app=App();errors=[];app.report_callback_exception=lambda *e:errors.append(str(e[1]))
    try:
        app.update();path=str(Path('examples/demo.xml').resolve());info,_,_=metadata(path)
        for role,index in (('top',0),('bottom',1)):
            app.paths[role]=path;app.catalogs[role]=info
            values=[f'{s.index+1}. {s.name} ({s.faces:,} tr.)' for s in info]
            app.surface_menus[role].configure(values=values);app.surface_menus[role].set(values[index])
            app.file_labels[role].configure(text=Path(path).name+'\nmeter | deklaracja: brak jednoznacznej')
        app.invalidate();app.run_analysis();wait(app);app.run_calculation();wait(app)
        stock_result=app.workflow.result
        app.geometry('860x560+0+0');settle(app)
        assert_text_fits(app.status,expected='Obliczenia zakończone. Wyniki gotowe.')
        for button in (app.calc_button,app.pdf_button,app.xml_button):inside(app.footer,button,0)
        assert app.footer.winfo_height() <= 50*app.body._get_widget_scaling()
        app.switch_module('Przekroje poprzeczne');p=app.cross_panel
        sources(app,DATA/'alignments/droga_Synt1.xml',DATA/'tin_profiles/synt1_102.xml',
                DATA/'tin_profiles/synt1_odniesienie.xml')
        for key,value in [('start','0'),('end','750'),('step','250'),('t_min','-20'),('t_max','20')]:
            p.variables[key].set(value)
        run=compute(app)
        for scale in ((1,) if '--visible' in sys.argv else (1,1.25,1.5)):
            ctk.set_widget_scaling(scale);ctk.set_window_scaling(scale);settle(app,1.2)
            for size in (('1280x700',) if '--visible' in sys.argv else ('860x560','1100x760','1500x900')):
                app.geometry(size+'+0+0');settle(app)
                for dark in (True,False):
                    app.theme.set(dark);app.change_theme();wait(app);settle(app)
                    for cross in (False,True):
                        app.switch_module('Przekroje poprzeczne' if cross else 'Różnica modeli')
                        wait(app);settle(app,.5);check(app,cross)
                        if cross:
                            for tab in ('Tabela','Diagnostyka','Przekrój'):
                                p.tabs.set(tab);settle(app);check(app,True)
                            scroll_end(app,p.form)
                            p.toggle_form();settle(app);check(app,True)
                            p.toggle_form();settle(app);check(app,True)
                            capture(app,OUT/f'cross-{scale}-{size}-{dark}.png')
                        else:
                            for tab in ('Analiza','Wyniki','Układy i osie'):
                                app.right.set(tab);settle(app);check(app)
                                scroll={'Analiza':app.analysis_controls,'Wyniki':app.results,
                                        'Układy i osie':app.spatial_controls}[tab]
                                scroll_end(app,scroll,app.switch_c if tab=='Analiza' else None)
                                capture_window(app,OUT/f'stock-{scale}-{size}-{dark}-{tab}.png')
                            app.toggle_left_panel();settle(app);check(app)
                            app.toggle_left_panel();settle(app);check(app)
                        assert app.workflow.result is stock_result and p.ui_state.run is run
        assert not errors,errors
        print('GUI panels OK: aligned edges, equal gaps/margins, corner clearance, all tabs, '
              'scroll/collapse/state, fitted image; '+
              ('1280x700, 2 themes, CTk 100%' if '--visible' in sys.argv else
               'small/medium/large, text visibility, 2 themes, CTk 100/125/150%'))
    except BaseException:
        capture(app,OUT/'failure.png')
        raise
    finally:
        app.pool.shutdown(wait=True);app.destroy()


if __name__=='__main__':main()
