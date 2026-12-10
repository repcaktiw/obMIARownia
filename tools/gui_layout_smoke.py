"""Real widget layout regression, including CTk scaling replay after calculation."""
from pathlib import Path
import sys
import time
import customtkinter as ctk

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from obmiarownia.gui import App
from tools.gui_cross_sections_smoke import sources,compute,capture
from tools.gui_smoke import wait

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'tests/data/cross_sections'
OUT = ROOT/'output/qa_layout'


def settle(app,seconds=.3):
    # CTk temporarily locks window dimensions for 1000 ms on scaling changes.
    deadline = time.monotonic()+seconds
    while time.monotonic() < deadline:
        app.update();time.sleep(.02)


def assert_layout(app):
    app.update_idletasks();app.update()
    p = app.cross_panel
    # ScrollableFrame's public grid delegates to its OUTER frame. Checking
    # just the inner content/canvas would miss an overlapping project bar.
    form = p.data_panel
    assert int(p.workspace.grid_info()['row']) == 1
    assert p.workspace._last_geometry_manager_call['kwargs']['row'] == 1
    bar_bottom = app.header.winfo_rooty()+app.header.winfo_height()
    assert bar_bottom <= p.workspace.winfo_rooty()
    if p.form_visible:
        assert int(form.grid_info()['row']) == 1
        assert form._last_geometry_manager_call['kwargs']['row'] == 1
        assert bar_bottom <= form.winfo_rooty()
        assert form.winfo_rootx()+form.winfo_width() <= p.workspace.winfo_rootx()
    else:
        assert not form.winfo_ismapped()
        assert p.data_reopen.winfo_ismapped()
    assert p.workspace.winfo_ismapped() and p.workspace.winfo_width() > 250, repr(dict(
        mapped=p.workspace.winfo_ismapped(),width=p.workspace.winfo_width(),
        panel=p.winfo_width(),root=app.winfo_width(),form_width=form.winfo_width(),
        form=form.grid_info(),workspace=p.workspace.grid_info()))
    assert p.workspace.winfo_height() > 200 and p.tabs.winfo_height() > 130
    assert p.workspace.winfo_rooty()+p.workspace.winfo_height() <= app.footer.winfo_rooty()+2
    if p.tabs.get() == 'Tabela':
        assert p.tree.winfo_ismapped() and p.tree.winfo_height() > 70
    assert p.tabs.winfo_rooty() >= bar_bottom
    cards = p.total_groups
    assert len({(c.winfo_width(),c.winfo_height()) for c in cards}) == 1, [
        (c.winfo_width(),c.winfo_height(),c.cget('width'),c.cget('height'),c.grid_propagate()) for c in cards]
    scale = p.totals._get_widget_scaling()
    assert cards[0].winfo_width() <= 260*scale+2
    group = p.totals.group
    assert abs((group.winfo_rootx()+group.winfo_width()/2)-
               (p.totals.winfo_rootx()+p.totals.winfo_width()/2)) <= 2
    for card,value in zip(cards,p.total_values):
        assert card.winfo_rootx() >= p.totals.winfo_rootx()
        assert card.winfo_rootx()+card.winfo_width() <= p.totals.winfo_rootx()+p.totals.winfo_width()+2
        assert value._label.winfo_reqwidth() <= card.winfo_width()-12*scale+2
        assert value._label.winfo_reqheight() <= value.winfo_height()+2
    for i,card in enumerate(cards):
        for other in cards[i+1:]:
            assert (card.winfo_rootx()+card.winfo_width() <= other.winfo_rootx() or
                    other.winfo_rootx()+other.winfo_width() <= card.winfo_rootx() or
                    card.winfo_rooty()+card.winfo_height() <= other.winfo_rooty() or
                    other.winfo_rooty()+other.winfo_height() <= card.winfo_rooty())
    for role,label in p.labels.items():
        if p.form_visible:
            assert bool(label.winfo_ismapped()) == bool(label.cget('text')), role
    # Every action remains inside the workspace, including wrapped toolbars.
    actions = [p.export_menu]
    for action in actions:
        assert action.winfo_ismapped()
        assert action.winfo_rootx() >= p.workspace.winfo_rootx()
        assert action.winfo_rootx()+action.winfo_width() <= p.workspace.winfo_rootx()+p.workspace.winfo_width()+2
    for a,b in zip(actions,actions[1:]):
        assert a.winfo_rooty()+a.winfo_height()<=b.winfo_rooty() or a.winfo_rootx()+a.winfo_width()<=b.winfo_rootx()
    for row in p.legend_frame.winfo_children():
        assert row.winfo_rootx()+row.winfo_width() <= p.workspace.winfo_rootx()+p.workspace.winfo_width()+2
    if p.tabs.get() == 'Przekrój':
        widget = p.canvas.get_tk_widget()
        assert widget.winfo_height()>120,dict(canvas=widget.winfo_height(),
            workspace=(p.workspace.winfo_width(),p.workspace.winfo_height()),
            toolbar=p.result_bar.winfo_height(),totals=p.totals.winfo_height(),
            summary=p.summary.winfo_height(),navigation=p.navigation.winfo_height(),
            legend=p.legend_frame.winfo_height(),scale=p.scale_label.winfo_height())
        assert not p.axes.get_title()
        assert p.scale_label.winfo_rooty()+p.scale_label.winfo_height()<=p.tabs.winfo_rooty()+p.tabs.winfo_height()+2
        assert not hasattr(p.plot_view,'_parent_canvas'), 'The plot must use its viewport without scrolling'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    app = App()
    try:
        app.update();app.switch_module('Przekroje poprzeczne')
        p = app.cross_panel
        sources(app,DATA/'alignments/droga_Synt1.xml',DATA/'tin_profiles/synt1_102.xml',
                DATA/'tin_profiles/synt1_odniesienie.xml')
        for key,value in [('start','0'),('end','750'),('step','250'),('t_min','-20'),('t_max','20')]:
            p.variables[key].set(value)
        run = compute(app)
        assert run.table.total_fill_volume == 90000
        for scale in (1,1.25,1.5):
            ctk.set_widget_scaling(scale);ctk.set_window_scaling(scale)
            settle(app,1.2)
            for size in ('1500x900','860x680'):
                app.geometry(size);settle(app)
                for dark in (True,False):
                    app.theme.set(dark);app.change_theme();settle(app)
                    for tab in ('Tabela','Przekrój'):
                        p.tabs.set(tab);wait(app)
                        assert_layout(app)
                        capture(app,OUT/f'{scale}_{size}_{dark}_{tab}.png')
                p.toggle_form();wait(app);assert_layout(app)
                ctk.set_widget_scaling(scale);settle(app,1.2);assert_layout(app)
                p.toggle_form();wait(app);assert_layout(app)
            app.switch_module('Różnica modeli')
            ctk.set_widget_scaling(scale);settle(app,1.2)
            assert not p.winfo_ismapped(), 'DPI replay revived the hidden cross-section module'
            app.switch_module('Przekroje poprzeczne')
            wait(app);assert_layout(app)
            app.state('zoomed');settle(app);assert_layout(app)
            capture(app,OUT/f'maximized-{scale}.png')
            app.state('normal');settle(app)
        ctk.set_widget_scaling(1);ctk.set_window_scaling(1);settle(app,1.2)
        app.state('zoomed');settle(app);assert_layout(app)
        capture(app,OUT/'maximized.png')
        print('GUI layout OK: computed table/plot, 100/125/150%, compact/large/maximized, both themes, form toggle, module switch')
    except BaseException:
        capture(app,OUT/'failure.png')
        raise
    finally:
        app.pool.shutdown(wait=True);app.destroy()


if __name__ == '__main__':main()
