"""First working cross-section UI, hosted by the existing application worker."""
from pathlib import Path
import tkinter as tk
import gc
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from . import alignment, landxml
from .cross_section_ui import (
    SectionRequest, SectionUIState, table_values, section_status, diagnostic_summary,
    diagnostic_groups, source_summary, format_volume,
    BoundaryInput, MODE_LABELS, mode_value, format_chainage, user_message, axis_side_limits,
)
from .cross_section_view import draw_section,legend_items,scale_description
from .gui import PANEL, AUX, TEXT, ACCENT, WARNING
from .project_gui import ProjectPanelMixin
from .additional_models_gui import AdditionalModelsMixin, CHAINAGE_LABELS, WIDTH_LABELS
from .additional_models import visible_profiles, regenerate_models, profile_status
from .project_session import prepare_project, calculate_project
from .earthworks_snapshot import EarthworksSnapshot, ProfilesSnapshot
from .gui_components import FullTextHint, ResultTabs, DataPanel, source_header, ActionMenu
from .station_picker import StationPicker
from .volume_cards import VolumeCards
from .gui_style import PANEL_GAP, PANEL_INSET, PANEL_RADIUS


class SectionCanvas(FigureCanvasTkAgg):
    """Avoid constrained layout on hidden or intermediate one-pixel Tk sizes."""
    def draw(self):
        widget = self.get_tk_widget()
        if widget.winfo_ismapped() and widget.winfo_width()>80 and widget.winfo_height()>80:
            super().draw()


class CrossSectionPanel(AdditionalModelsMixin,ProjectPanelMixin,ctk.CTkFrame):
    def __init__(self, app):
        super().__init__(app, fg_color='transparent')
        self.app = app
        self.ui_state = SectionUIState()
        self.paths = dict(axis=None, measurement=None, reference=None)
        self.choices = {}
        self.controls = []
        self.updating = False
        self.form_visible = True
        self.reading_role = None
        self.boundaries = {key:BoundaryInput() for key in ('start','end')}
        self.boundary_labels,self.entries = {},{}
        self.variables = {key:tk.StringVar(value=value) for key,value in
            [('start',''),('end',''),('step','25'),('mode',MODE_LABELS['full_chainage']),('left',''),('right','')]}
        self.vertices = tk.BooleanVar(value=False)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.data_panel=DataPanel(self,app,'DANE PRZEKROJÓW',self.toggle_form)
        self.data_panel.grid(row=1,column=0,sticky='nsew',padx=(0,PANEL_GAP))
        self.form=self.data_panel.content
        self.toggle_button=self.data_panel.toggle
        self.data_reopen=app.button(self,'▶\nPokaż\ndane',self.toggle_form,width=46,height=68)
        FullTextHint(self.data_reopen,lambda:'Pokaż dane przekrojów')
        self.form.grid_columnconfigure(0,weight=1)
        self.labels, self.menus, self.source_descriptions = {}, {}, {}
        self.source_label_grid = {}
        row = 0
        for role,title in [('axis','Oś LandXML'),('measurement','Model pomiaru'),('reference','Teren odniesienia')]:
            section,button=source_header(self.form,app,title,lambda r=role:self.open_source(r))
            section.grid(row=row,column=0,sticky='ew',padx=8,pady=(6,2))
            label = app.label(self.form,'Nie wybrano pliku',wraplength=230,justify='left',anchor='w',font=ctk.CTkFont(size=11))
            self.source_label_grid[role] = dict(row=row+2,column=0,sticky='ew',padx=8,pady=2)
            label.grid(**self.source_label_grid[role])
            menu = ctk.CTkOptionMenu(self.form,values=['Brak danych'],command=lambda _,r=role:self.source_selected(r),
                fg_color=AUX,button_color=ACCENT,text_color=TEXT,dynamic_resizing=False)
            menu.grid(row=row+3,column=0,sticky='ew',padx=8)
            self.controls.extend((button,menu))
            self.labels[role],self.menus[role] = label,menu
            FullTextHint(label,lambda w=label:w.cget('text'))
            FullTextHint(menu,lambda r=role:self.source_descriptions.get(r,self.menus[r].get()))
            row += 4
        row = self.init_additional(row)
        self.chainage_mode = tk.StringVar(value=CHAINAGE_LABELS['range'])
        self.width_mode = tk.StringVar(value=WIDTH_LABELS['models'])
        for title,var,values in [('Zakres kilometrażu',self.chainage_mode,CHAINAGE_LABELS),
                                 ('Szerokość przekroju',self.width_mode,WIDTH_LABELS)]:
            app.label(self.form,title,anchor='w').grid(row=row,column=0,sticky='ew',padx=8,pady=(5,2))
            choice = ctk.CTkOptionMenu(self.form,variable=var,values=list(values.values()),
                fg_color=AUX,button_color=ACCENT,text_color=TEXT,dynamic_resizing=False)
            choice.grid(row=row+1,column=0,sticky='ew',padx=8)
            self.controls.append(choice)
            row += 2
        for key,title in [('start','Początek kilometrażu [m]'),('end','Koniec kilometrażu [m]'),('step','Krok przekrojów [m]')]:
            app.label(self.form,title,anchor='w').grid(row=row,column=0,sticky='ew',padx=8,pady=(5,2))
            entry = ctk.CTkEntry(self.form,textvariable=self.variables[key],fg_color=AUX,text_color=TEXT)
            entry.grid(row=row+1,column=0,sticky='ew',padx=8)
            self.controls.append(entry)
            self.entries[key] = entry
            row += 2
            if key in self.boundaries:
                info = app.label(self.form,self.boundaries[key].description(),wraplength=230,
                                 justify='left',anchor='w',font=ctk.CTkFont(size=10))
                info.grid(row=row,column=0,sticky='ew',padx=8,pady=(2,4))
                self.boundary_labels[key] = info
                row += 1
        menu = ctk.CTkOptionMenu(self.form,variable=self.variables['mode'],
            values=list(MODE_LABELS.values()),fg_color=AUX,button_color=ACCENT,text_color=TEXT,
            dynamic_resizing=False,font=ctk.CTkFont(size=11))
        menu.grid(row=row,column=0,sticky='ew',padx=8,pady=6)
        self.controls.append(menu)
        cb = ctk.CTkCheckBox(self.form,text='Punkty charakterystyczne trasy',variable=self.vertices,
                           text_color=TEXT,fg_color=ACCENT,font=ctk.CTkFont(size=11))
        cb.grid(row=row+1,column=0,sticky='w',padx=8,pady=6)
        self.controls.append(cb)
        app.label(self.form,'Granice prostych, łuków i klotoid.\nBez punktów niwelety i PI poza osią.',
                  wraplength=230,justify='left',font=ctk.CTkFont(size=11)).grid(row=row+2,column=0,padx=8,pady=5)
        row += 3
        for key,title in [('left','Lewa granica od osi [m]'),('right','Prawa granica od osi [m]')]:
            app.label(self.form,title,anchor='w').grid(row=row,column=0,sticky='ew',padx=8,pady=(8,2))
            entry = ctk.CTkEntry(self.form,textvariable=self.variables[key],fg_color=AUX,text_color=TEXT)
            entry.grid(row=row+1,column=0,sticky='ew',padx=8)
            self.controls.append(entry)
            self.entries[key] = entry
            row += 2
        app.label(self.form,'Podaj obie odległości bez minusa, np. 15 i 15.\nStrony zgodnie ze wzrostem kilometrażu.\nWpisanie granic włącza ograniczenie szerokości. Oba pola puste: pełny zasięg modeli.\nModele i oś muszą mieć zgodny układ i jednostki w metrach.',
                  wraplength=230,justify='left',font=ctk.CTkFont(size=11)).grid(row=row,column=0,padx=8,pady=12)
        self.workspace = ctk.CTkFrame(self,fg_color=PANEL,corner_radius=PANEL_RADIUS)
        self.workspace.grid(row=1,column=1,sticky='nsew')
        self.workspace.grid_columnconfigure(0,weight=1)
        self.workspace.grid_rowconfigure(3,weight=1)
        self.result_bar = ctk.CTkFrame(self.workspace,fg_color='transparent')
        self.result_bar.grid(row=0,column=0,sticky='ew',padx=PANEL_INSET,pady=(PANEL_INSET,3))
        self.result_bar.grid_columnconfigure(0,weight=1)
        self.view_actions = ctk.CTkFrame(self.result_bar,fg_color='transparent')
        self.view_actions.grid(row=0,column=0,sticky='w')
        self.export_bar = ctk.CTkFrame(self.result_bar,fg_color='transparent')
        self.export_bar.grid(row=0,column=1,sticky='e')
        self.export_menu=ActionMenu(self.export_bar,'Eksportuj',width=115,height=30,fg_color=AUX,text_color=TEXT)
        self.export_menu.grid(row=0,column=0,padx=3)
        self.export_menu.set_actions((('Raport PDF…',lambda:self.export_report('PDF')),
            ('Raport XLSX…',lambda:self.export_report('XLSX')),('DXF 2D i 3D…',self.export_dxf)))
        self.summary = app.label(self.workspace,'Wybierz oś i modele, następnie sprawdź dane.',
                                 wraplength=720,justify='left',anchor='w',height=20)
        self.summary.grid(row=2,column=0,sticky='ew',padx=10,pady=(0,2))
        self.totals = VolumeCards(self.workspace,app,background=AUX)
        self.totals.grid(row=1,column=0,sticky='ew',padx=8,pady=0)
        self.total_values = self.totals.values
        self.total_groups = self.totals.cards
        self.tabs = ResultTabs(self.workspace,self.view_actions,fg_color=PANEL,text_color=TEXT,
            selected_color=('#BDE6DF','#006B63'),aux=AUX)
        self.tabs.selector.grid(row=0,column=0)
        self.tabs.grid(row=3,column=0,sticky='nsew',padx=PANEL_INSET,pady=(0,PANEL_INSET))
        table_tab,plot_tab,diagnostic_tab = [self.tabs.add(n) for n in ('Tabela','Przekrój','Diagnostyka')]
        self.tree = self.make_tree(table_tab, [
            ('station','Kilometraż',110),('cut','Wykop [m²]',105),('fill','Nasyp [m²]',105),
            ('distance','Odległość [m]',110),('mean_cut','Śr. wykop [m²]',115),('mean_fill','Śr. nasyp [m²]',115),
            ('volume_cut','Wykop [m³]',110),('volume_fill','Nasyp [m³]',110),
            ('status','Status przekroju',250),('interval','Alerty odcinka',250)])
        self.tree.bind('<<TreeviewSelect>>',lambda _:self.select_from(self.tree))
        self.tree.bind('<Double-1>',lambda _:self.tabs.set('Przekrój'))
        self.warning_tree = self.make_tree(diagnostic_tab,[('station','Kilometraż',110),
            ('status','Status i alerty',300),('notices','Informacje źródłowe (osobno)',240)], row=0)
        self.warning_tree.bind('<<TreeviewSelect>>',lambda _:self.select_from(self.warning_tree))
        self.warning_tree.bind('<Double-1>',lambda _:self.tabs.set('Przekrój'))
        self.warning_tree.configure(height=4)
        diagnostic_tab.grid_rowconfigure(0,weight=1,minsize=70)
        self.details = ctk.CTkTextbox(diagnostic_tab,fg_color=PANEL,text_color=TEXT,wrap='word',height=100)
        self.details.grid(row=2,column=0,sticky='nsew',pady=8)
        diagnostic_tab.grid_rowconfigure(1,weight=0)
        diagnostic_tab.grid_rowconfigure(2,weight=1,minsize=90)
        self.technical = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(diagnostic_tab,text='Szczegóły techniczne i informacje źródłowe',
            variable=self.technical,command=self.update_details,text_color=TEXT,fg_color=ACCENT,
            font=ctk.CTkFont(size=11)).grid(row=1,column=0,sticky='w',pady=(6,0))
        plot_tab.grid_columnconfigure(0,weight=1)
        plot_tab.grid_rowconfigure(0,weight=1)
        plot_view = self.plot_view = ctk.CTkFrame(plot_tab,fg_color=PANEL,corner_radius=0)
        plot_view.grid(row=0,column=0,sticky='nsew')
        plot_view.grid_columnconfigure(0,weight=1)
        plot_view.grid_rowconfigure(2,weight=1)
        self.figure = Figure(figsize=(7,4),dpi=100,layout='constrained')
        self.axes = self.figure.add_subplot(111)
        self.canvas = SectionCanvas(self.figure,master=plot_view)
        canvas_widget = self.canvas.get_tk_widget()
        canvas_widget.configure(width=1,height=1,takefocus=True,highlightthickness=1)
        canvas_widget.grid(row=2,column=0,sticky='nsew')
        canvas_widget.bind('<Left>',lambda e:self.navigate(-1))
        canvas_widget.bind('<Right>',lambda e:self.navigate(1))
        canvas_widget.bind('<Map>',lambda e:self.canvas.draw_idle(),add='+')
        self.navigation = ctk.CTkFrame(plot_view,fg_color='transparent')
        self.navigation.grid(row=0,column=0,pady=2,sticky='ew')
        self.navigation.grid_columnconfigure(1,weight=1)
        navigation = self.station_controls = ctk.CTkFrame(self.navigation,fg_color='transparent')
        navigation.grid(row=0,column=0,sticky='w')
        self.previous = app.button(navigation,'‹',lambda:self.navigate(-1),width=30,height=30)
        self.previous.grid(row=0,column=0,padx=3)
        self.station_choice = StationPicker(navigation,self.select)
        self.station_choice.grid(row=0,column=1,padx=3,sticky='ew')
        self.next = app.button(navigation,'›',lambda:self.navigate(1),width=30,height=30)
        self.next.grid(row=0,column=2,padx=3)
        self.section_meta = ctk.CTkFrame(self.navigation,fg_color='transparent')
        self.section_meta.grid(row=0,column=1,sticky='ew',padx=6)
        self.section_meta.grid_columnconfigure(0,weight=1)
        self.section_meta.grid_columnconfigure(1,weight=1)
        self.section_status_label = app.label(self.section_meta,'Brak przekroju',font=ctk.CTkFont(size=11),anchor='w',justify='left')
        self.section_status_label.grid(row=0,column=0,sticky='ew',padx=3)
        self.section_areas_label = app.label(self.section_meta,'Wykop — m² · Nasyp — m²',font=ctk.CTkFont(size=11),anchor='e',justify='right')
        self.section_areas_label.grid(row=0,column=1,sticky='ew',padx=3)
        self.sampling_label = app.label(plot_view,'',font=ctk.CTkFont(size=10),anchor='w',justify='left')
        self.sampling_label.configure(text_color=WARNING)
        self.full_section_status = ''
        FullTextHint(self.section_status_label,lambda:self.full_section_status)
        self.legend_frame = ctk.CTkScrollableFrame(plot_view,fg_color='transparent',height=60)
        self.legend_frame._scrollbar.configure(height=20)
        self.legend_frame.grid(row=3,column=0,sticky='ew',padx=4,pady=(2,0))
        self.legend_font = ctk.CTkFont(size=11)
        self.legend_signature = None
        self.scale_label = app.label(plot_view,'',font=ctk.CTkFont(size=11),wraplength=650,height=18)
        self.scale_label.grid(row=4,column=0,pady=(0,2),sticky='ew')
        self.canvas.mpl_connect('draw_event',self.update_scale)
        self.workspace.bind('<Configure>',self.resize_summary)
        self.check_button = app.button(app.footer,'Sprawdź dane',self.prepare,width=135)
        self.calculate_button = app.button(app.footer,'Oblicz roboty ziemne',self.calculate,primary=True,width=160)
        self.generate_button = app.button(app.footer,'Generuj same przekroje',self.generate_only,width=165)
        self.chainage_mode.trace_add('write',lambda *_:self.invalidate())
        self.width_mode.trace_add('write',lambda *_:self.invalidate())
        for key,var in self.variables.items():
            var.trace_add('write',lambda *_,k=key:self.setting_changed(k))
        self.vertices.trace_add('write',lambda *_:self.invalidate())
        self.init_project_controls()
        self.tabs.set('Przekrój')
        self.apply_theme()
        self.clear_results()

    def make_tree(self,parent,columns,row=0):
        parent.grid_columnconfigure(0,weight=1)
        parent.grid_rowconfigure(row,weight=1)
        frame = ctk.CTkFrame(parent,fg_color=PANEL,corner_radius=0)
        frame.grid(row=row,column=0,sticky='nsew')
        frame.grid_columnconfigure(0,weight=1)
        frame.grid_rowconfigure(0,weight=1)
        tree = ttk.Treeview(frame,columns=[c[0] for c in columns],show='headings',selectmode='browse',style='Cross.Treeview')
        for key,title,width in columns:
            tree.heading(key,text=title)
            tree.column(key,width=width,minwidth=70,stretch=False,anchor='w' if key in ('status','interval','notices') else 'e')
        vertical = ttk.Scrollbar(frame,orient='vertical',command=tree.yview)
        horizontal = ttk.Scrollbar(frame,orient='horizontal',command=tree.xview)
        tree.configure(yscrollcommand=vertical.set,xscrollcommand=horizontal.set)
        tree.grid(row=0,column=0,sticky='nsew')
        vertical.grid(row=0,column=1,sticky='ns')
        horizontal.grid(row=1,column=0,sticky='ew')
        return tree

    def toggle_form(self):
        self.form_visible = not self.form_visible
        if self.form_visible:
            self.data_reopen.grid_forget()
            self.data_panel.grid(row=1,column=0,sticky='nsew',padx=(0,PANEL_GAP))
            self.after_idle(self.toggle_button.focus_set)
        else:
            self.data_panel.grid_forget()
            self.data_reopen.grid(row=1,column=0,sticky='nw',padx=(0,4))
            self.after_idle(self.data_reopen.focus_set)

    def resize_summary(self,event):
        # CTkFrame.bind routes Configure through its internal canvas, so the
        # event.widget is not the public frame. Convert physical to CTk units.
        width = max(200,int(self.workspace.winfo_width()/self.workspace._get_widget_scaling())-44)
        self.summary.configure(wraplength=width)
        self.scale_label.configure(wraplength=width)
        self.sampling_label.configure(wraplength=width)
        self.section_status_label.configure(wraplength=max(120,(width-30)//2 if width<620 else (width-250)//2))
        self.section_areas_label.configure(wraplength=max(180,(width-30)//2 if width<620 else (width-250)//2))
        scale = self.workspace._get_widget_scaling()
        actions_width = (self.view_actions.winfo_reqwidth()+self.export_bar.winfo_reqwidth())/scale+12
        key = width<actions_width,width<620
        if getattr(self,'layout_key',None) != key:
            self.layout_key = key
            self.export_bar.grid_forget()
            self.export_bar.grid(row=1 if key[0] else 0,column=0 if key[0] else 1,
                columnspan=2 if key[0] else 1,sticky='e',pady=(2,0) if key[0] else 0)
            self.section_meta.grid_forget()
            self.section_meta.grid(row=1 if key[1] else 0,column=0 if key[1] else 1,
                columnspan=2 if key[1] else 1,sticky='ew',padx=3)
        self.layout_legend(width)

    def invalidate(self):
        if self.updating: return
        self.project.changed()
        self.ui_state.invalidate()
        self.prepared_context = None
        self.clear_results()
        self.project_caption()
        self.app.refresh()

    def setting_changed(self,key):
        if self.updating: return
        if key in ('left','right'):
            self.updating = True
            has_limit = any(self.variables[k].get().strip() for k in ('left','right'))
            self.width_mode.set(WIDTH_LABELS['range' if has_limit else 'models'])
            self.updating = False
        if key in self.boundaries:
            field = self.boundaries[key]
            if not field.edit(self.variables[key].get()): return
            self.boundary_labels[key].configure(text=field.description())
        self.invalidate()

    def clear_results(self):
        for tree in (self.tree,self.warning_tree):
            tree.delete(*tree.get_children())
        self.summary.configure(text='Brak aktualnych wyników. Sprawdź dane i wykonaj obliczenia.',text_color=TEXT)
        self.set_totals(None)
        self.station_choice.set_stations(())
        self.app.set_text(self.details,'Po zmianie pliku, powierzchni lub ustawień poprzednie wyniki są unieważniane.')
        self.redraw()

    def open_source(self,role,path=None):
        if self.app.busy: return
        if path is None:
            title = {'axis':'oś','measurement':'model pomiaru','reference':'teren odniesienia'}[role]
            path = filedialog.askopenfilename(parent=self.app,title='Wybierz '+title,
                filetypes=[('LandXML','*.xml *.landxml'),('Wszystkie pliki','*.*')])
        if not path: return
        self.paths[role] = None
        self.reading_role = role
        self.choices.pop(role,None)
        self.set_source_status(role,'Odczyt pliku…',str(path))
        self.invalidate()
        def loaded(values):
            self.reading_role = None
            entries = values if role == 'axis' else values[0]
            self.paths[role] = str(path)
            self.choices[role] = [(f'{item.index+1}. {item.name}',item) for item in entries]
            self.menus[role].configure(values=[name for name,_ in self.choices[role]])
            self.menus[role].set(self.choices[role][0][0])
            self.source_selected(role)
        def read_catalogue():
            values = alignment.list_alignments(path) if role == 'axis' else landxml.metadata(path)
            if not (values if role == 'axis' else values[0]):
                raise ValueError('Plik nie zawiera osi.' if role == 'axis' else 'Plik nie zawiera powierzchni.')
            return values
        self.app.start_job('Odczyt katalogu LandXML…',read_catalogue,loaded,on_error=self.failed)

    def selected_source(self,role):
        return next(item for name,item in self.choices[role] if name == self.menus[role].get())

    def set_source_status(self,role,text,description=None):
        label = self.labels[role]
        label.configure(text=text)
        if text:
            label.grid(**self.source_label_grid[role])
        else:
            label.grid_forget()
        if description is not None:
            self.source_descriptions[role] = description

    def source_selected(self,role):
        item = self.selected_source(role)
        self.set_source_status(role,'',f'{self.paths[role]}\n{item.name}')
        if role == 'axis':
            self.updating = True
            for key,value in [('start',item.station_start),('end',None if item.declared_length is None else item.station_start+item.declared_length)]:
                self.boundaries[key].set_axis(value)
                self.variables[key].set(self.boundaries[key].text)
                self.boundary_labels[key].configure(text=self.boundaries[key].description())
            self.updating = False
        self.invalidate()

    def request(self,profiles_only=False):
        options = self.section_options()
        limits = axis_side_limits(self.variables['left'].get(), self.variables['right'].get()) if options.width == 'range' else ('', '')
        selected = lambda role:self.selected_source(role).index if self.paths[role] and role in self.choices else 0
        return SectionRequest(self.paths['axis'],selected('axis'),
            self.paths['measurement'],selected('measurement'),self.paths['reference'],selected('reference'),
            '' if options.chainage == 'whole_axis' else self.boundaries['start'].request_text('Początek kilometrażu'),
            '' if options.chainage == 'whole_axis' else self.boundaries['end'].request_text('Koniec kilometrażu'),
            self.variables['step'].get(),mode_value(self.variables['mode'].get()),self.vertices.get(),
            *limits)

    def prepare(self):
        if self.app.busy or not all(self.paths.values()): return
        try:
            request = self.request()
        except ValueError as exc:
            self.failed(exc)
            return
        revision = self.ui_state.revision
        self.project.changed()
        self.project_caption()
        self.ui_state.prepared = None
        self.ui_state.run = self.ui_state.selected = None
        self.clear_results()
        token = self.project.token
        def done(payload):
            if token != self.project.token:return
            value,context,paths = payload
            if not self.ui_state.set_prepared(value,revision):
                self.app.status.configure(text='Odrzucono nieaktualne sprawdzenie danych — ustawienia zmienione')
                return
            self.prepared_context,self.prepared_paths = context,paths
            self.updating = True
            for key,source in [('start',value.axis.info.station_start),('end',value.axis.station_end)]:
                self.boundaries[key].accept(source,value.settings[key])
                self.variables[key].set(self.boundaries[key].text)
                self.boundary_labels[key].configure(text=self.boundaries[key].description())
            self.updating = False
            name = value.axis.info.name
            self.summary.configure(text=f'Dane sprawdzone: {name[:70]}'+('…' if len(name)>70 else '')+'. Gotowe do obliczeń.')
            self.app.set_text(self.details,f'Oś: {value.axis.info.name}\nPomiar: {value.measurement.name}\n'
                f'Odniesienie: {value.reference.name}\nJednostki: metry. Upewnij się, że dane mają zgodny CRS i datum wysokościowe.\n'
                'Początek/koniec włączone. Brak automatycznego wyboru niwelety.')
            self.app.status.configure(text='Dane sprawdzone — można obliczać przekroje')
        self.app.start_job('Sprawdzanie osi, ustawień i obu TIN…',lambda:prepare_project(request),done,on_error=self.failed)

    def calculate(self):
        if self.app.busy or self.ui_state.prepared is None: return
        if self.project.loaded is not None:
            if not messagebox.askyesno('Nowy wynik przekrojów',
                'Nowe obliczenie utworzy osobny, niezapisany projekt. Dotychczasowy plik i jego załączniki pozostaną bez zmian. Kontynuować?',parent=self.app):return
        prepared,revision = self.ui_state.prepared,self.ui_state.revision
        token = self.project.token
        self.ui_state.run = self.ui_state.selected = None
        self.clear_results()
        self.summary.configure(text='Obliczenia w toku — wyniki pojawią się po zakończeniu.')
        def done(payload):
            value,snapshot = payload
            if token != self.project.token:return
            if self.ui_state.set_result(value,revision):
                self.project.calculated(snapshot,{**paths,**self.prepared_paths},token)
                self.show_result();self.project_caption()
            else: self.app.status.configure(text='Odrzucono nieaktualny wynik — ustawienia zmienione')
        context = self.prepared_context
        models,files,paths = self.project.models,self.project.model_files,self.project.physical_paths()
        next_number,options = self.project.next_model_number,self.section_options()
        def work():
            value,snapshot = calculate_project(prepared,context)
            if models or next_number != 1:
                snapshot = regenerate_models(snapshot,models,files,paths,next_number,options)
            else:
                from dataclasses import replace
                snapshot = replace(snapshot,schema_version=2,options=options)
            return value,snapshot
        self.app.start_job('Obliczanie przekrojów… trwa praca w tle.',work,done,on_error=self.failed)

    def export_report(self,kind,path=None,*,overwrite=False):
        from .earthworks_report import build_report
        from .earthworks_report_export import export_pdf,export_xlsx
        if self.app.busy: return
        if isinstance(self.ui_state.run,ProfilesSnapshot):
            messagebox.showinfo('Raport robót ziemnych','Same przekroje nie zawierają wyników robót ziemnych.',parent=self.app)
            return
        try:
            report = build_report(self.ui_state.run)
            exporter = {'PDF':export_pdf,'XLSX':export_xlsx}[kind]
        except (ValueError,KeyError) as error:
            self.failed(error)
            return
        if path is None:
            extension = '.'+kind.lower()
            path = filedialog.asksaveasfilename(parent=self.app,title=f'Zapisz raport {kind}',
                initialfile='roboty_ziemne'+extension,defaultextension=extension,
                filetypes=[(kind,'*'+extension)])
            if not path: return
            overwrite = True  # native save dialog confirms replacement
        def done(saved):
            self.app.status.configure(text=f'Zapisano raport {kind}: {saved}')
        self.app.start_job(f'Zapisywanie raportu {kind}…',
            lambda:exporter(report,path,overwrite=overwrite),done,on_error=self.failed)

    def export_dxf(self,path=None,*,overwrite=False):
        from .dxf_export import export_paths,export_sections_dxf
        run = self.ui_state.run
        if self.app.busy or run is None or (not isinstance(run,ProfilesSnapshot) and not run.complete): return
        if path is None:
            source=(run.axis.info.source if isinstance(run,ProfilesSnapshot) else
                run.measurement.source if isinstance(run,EarthworksSnapshot) else run.measurement_model.source) or 'przekroje'
            initial=Path(source).stem+'_przekroje_2D.dxf'
            path = filedialog.asksaveasfilename(parent=self.app,title='Eksport: przekroje 2D i profile 3D',
                initialfile=initial,
                defaultextension='.dxf',filetypes=[('DXF','*.dxf')])
            if not path: return
            existing = [str(p) for p in export_paths(path) if p.exists()]
            if existing:
                if not messagebox.askyesno('Zastąpić pliki DXF?', '\n'.join(existing),parent=self.app): return
                overwrite = True
        def done(result):
            self.app.status.configure(text=f'Zapisano {len(result.section_indices)} przekrojów — DXF 2D i 3D')
            self.app.set_text(self.details,f'Zapisano DXF 2007 w metrach:\n{result.path_2d}\n{result.path_3d}\n'
                '2D: wspólne ramki 1:1, domiar / rzędna, kolejność od góry. '
                '3D: rzeczywiste E/N/H pobrania; stan z chwili eksportu.\n'+'\n'.join(result.warnings))
        models = self.project.models
        self.app.start_job('Zapisywanie plików DXF 2D i 3D…',
            lambda:export_sections_dxf(run,path,overwrite=overwrite,additional_models=models),done,on_error=self.failed)

    def show_result(self):
        if isinstance(self.ui_state.run,ProfilesSnapshot):
            self.show_profiles_result();return
        self.tree.configure(displaycolumns='#all')
        self.totals.grid()
        run = self.ui_state.run
        self.station_choice.set_stations(s.station for s in run.sections)
        for tree in (self.tree,self.warning_tree): tree.delete(*tree.get_children())
        for index,section in enumerate(run.sections):
            self.tree.insert('', 'end',iid=str(index),values=table_values(run,index))
            self.warning_tree.insert('', 'end',iid=str(index),values=(format_chainage(section.station),
                section_status(section),source_summary(section.diagnostics)))
        if run.table:
            text = (f'{len(run.sections)} przekrojów · Tabela aktualna. '
                'Odcinek w wierszu końca.')
        else:
            first = next((s for s in run.sections if s.issues),None)
            reason = (f'Przekrój {format_chainage(first.station)}: {diagnostic_summary(first.diagnostics)}' if first
                      else user_message(run.issues[0].message) if run.issues else 'Brak kompletnej tabeli w zapisanym wyniku')
            text = 'BRAK KOMPLETNEJ TABELI — pola częściowe. '+reason+'. Szczegóły: Diagnostyka.'
        self.set_totals(run.table)
        self.summary.configure(text=text,text_color=TEXT if run.complete else WARNING)
        self.app.status.configure(text=f'Obliczenia zakończone w {run.elapsed_seconds:.2f} s; '
                                  + ('tabela gotowa' if run.complete else 'wynik niepełny — zobacz diagnostykę'))
        if run.sections:
            self.select(next((i for i,s in enumerate(run.sections) if s.issues),0))

    def select_from(self,tree):
        selected = tree.selection()
        if selected and self.ui_state.run: self.select(int(selected[0]))

    def select(self,index):
        self.ui_state.select(index)
        for tree in (self.tree,self.warning_tree):
            if tree.selection() != (str(index),): tree.selection_set(str(index))
            tree.focus(str(index))
            tree.see(str(index))
        self.update_details()
        self.redraw()
        self.refresh(self.app.busy)

    def update_details(self):
        if isinstance(self.ui_state.run,ProfilesSnapshot):
            self.profile_details();return
        section = self.ui_state.section
        if section is None: return
        index = self.ui_state.selected
        frame = section.geometry_frame
        lines = [f'Przekrój {format_chainage(section.station)} — {section_status(section)}',
                 f'Kilometraż dokładny: {section.station!r} m; wiersz {index+1}.','\nALERTY PRZEKROJU',
                 diagnostic_summary(section.diagnostics)]
        if section.sampling:
            sample=section.sampling
            lines.extend([f'Kilometraż pobrania: {frame.station!r} m; zmiana {frame.station-section.station:+.17g} m.',
                f'Szerokość pomiaru: pierwotna {sample.original.width!r} m; wybrana {sample.selected.width!r} m; '
                f'zmiana {sample.width_gain:+.17g} m.'])
        for _,code,message,count in diagnostic_groups(section.diagnostics,'alert'):
            if code == 'comparison_incomplete': continue
            if user_message(message) not in lines: lines.append(user_message(message))
        run = self.ui_state.run
        for issue in run.issues:
            if issue.station is None:
                lines.append('\nPROBLEM TABELI: '+user_message(issue.message))
        if run.table:
            for row_index,label in [(index,'Odcinek dochodzący'),(index+1,'Odcinek wychodzący')]:
                if row_index < len(run.table.rows) and run.table.rows[row_index].interval:
                    interval = run.table.rows[row_index].interval
                    lines.append(f'\n{label}: {format_chainage(interval.station_start)}–{format_chainage(interval.station_end)}')
                    lines.append(diagnostic_summary(interval.diagnostics,include_stations=True))
        source_text = source_summary(section.diagnostics)
        lines.append('\n'+(source_text+'. Szczegóły są dostępne po zaznaczeniu opcji powyżej.'
                           if source_text != '—' else 'Brak informacji źródłowych.'))
        if self.technical.get():
            lines.extend(['\nPEŁNE SZCZEGÓŁY TECHNICZNE',f'E/N: {frame.center_en}; normalna: {frame.normal_en}',
                f'Oś: {run.axis.info.name}\nPlik osi: {run.axis.info.source}',
                f'Kilometraż geometryczny: {frame.geometry_station!r} m; styczna: {frame.tangent_en!r}',
                'Powody wyznaczenia przekroju: '+repr(section.frame.reasons),
                f'Pierwotna ramka tabeli E/N: {section.frame.center_en!r}; normalna: {section.frame.normal_en!r}',
                '\nKomunikaty przekroju (kod, treść, liczba powtórzeń):'])
            lines.extend(f'{code} [×{count}]: {user_message(message)}' for _,code,message,count in diagnostic_groups(section.diagnostics))
            lines.append('\nOryginalna diagnostyka ramki (w tym segmenty i różnice numeryczne):')
            lines.extend(user_message(repr(n)) for n in dict.fromkeys(frame.notices))
            if section.sampling:
                lines.append('\nSprawdzone warianty rzeczywistego pobrania (bez przenoszenia geometrii):')
                lines.extend(f'Kilometraż {c.frame.station!r} m; szerokość {c.width!r} m; '
                    f'użyteczny={c.usable}; problem={c.failure!r}; E/N={c.frame.center_en!r}'
                    for c in section.sampling.candidates)
                lines.append('Przesunięcia poza osią, pominięte: '+repr(section.sampling.skipped_offsets))
            for role,profile in [('POMIAR',section.measurement_profile),('ODNIESIENIE',section.reference_profile)]:
                if profile:
                    lines.extend(['\n'+role,repr(profile.source)])
                    lines.extend(f'Przerwa: domiar [{g.t_start!r}, {g.t_end!r}] m; rodzaj={g.kind}; komponenty={g.component_indices}; dziura={g.hole_index}' for g in profile.gaps)
                    lines.extend(user_message(repr(n)) for n in dict.fromkeys(profile.notices))
            if run.table:
                for ri in (index,index+1):
                    if ri < len(run.table.rows) and run.table.rows[ri].interval:
                        lines.append(f'\nWszystkie komunikaty odcinka kończącego się przy kilometrażu {format_chainage(run.table.rows[ri].station)}:')
                        lines.extend(f'Kilometraż dokładny: {s!r} m | {code} [×{count}]: {user_message(msg)}' for s,code,msg,count in
                                     diagnostic_groups(run.table.rows[ri].interval.diagnostics))
        if self.project.loaded:
            from .project_session import source_description
            lines[:0] = ['PROJEKT PRZEKROJÓW: '+str(self.project.path),source_description(self.project.loaded),'']
        if self.project.models:
            lines.append('\nDODATKOWE MODELE (poza obliczeniami robót ziemnych)')
            for model in self.project.models:
                from .additional_models import model_label
                lines.extend([model_label(model),*model.messages])
        self.app.set_text(self.details,'\n'.join(lines))

    def navigate(self,delta):
        if self.ui_state.selected is not None:
            index = self.ui_state.selected+delta
            if 0 <= index < len(self.ui_state.run.sections): self.select(index)

    def redraw(self):
        section = self.ui_state.section
        draw_section(self.axes,section,self.app.theme.get(),show_title=False,
            additional=visible_profiles(self.project.models,self.ui_state.selected))
        profiles_only = isinstance(self.ui_state.run,ProfilesSnapshot)
        if section:
            self.station_choice.select(self.ui_state.selected)
            if profiles_only:
                self.full_section_status = profile_status(self.ui_state.run,self.ui_state.selected)
                self.section_status_label.configure(text=self.full_section_status,text_color=TEXT)
                self.section_areas_label.grid_remove()
            else:
                self.section_areas_label.grid()
                self.full_section_status = section_status(section)
                self.section_status_label.configure(text=self.full_section_status.split(';')[0],
                    text_color=TEXT if section.status=='valid' else WARNING)
                values = table_values(self.ui_state.run,self.ui_state.selected)
                partial = ' (pola częściowe)' if section.comparison and not section.comparison.complete else ''
                self.section_areas_label.configure(text=f'Wykop {values[1]} m² · Nasyp {values[2]} m²'+partial)
        else:
            self.full_section_status = 'Brak przekroju'
            self.section_status_label.configure(text='Brak przekroju',text_color=TEXT)
            self.section_areas_label.configure(text='Wykop — m² · Nasyp — m²')
        sample = getattr(section,'sampling',None)
        if sample and sample.shifted:
            self.sampling_label.configure(text=f'Pobranie {format_chainage(sample.selected.frame.station)} '
                f'(dokładnie {sample.selected.frame.station!r} m); nominalny kilometraż w wyborze przekroju.')
            self.sampling_label.grid(row=1,column=0,sticky='ew',padx=6)
        else:
            self.sampling_label.grid_forget()
        self.layout_legend()
        self.canvas.draw_idle()

    def layout_legend(self,width=None):
        width = width or max(200,int(self.workspace.winfo_width()/self.workspace._get_widget_scaling())-44)
        width = max(160,int(width))
        items = legend_items(self.axes,complete=not isinstance(self.ui_state.run,ProfilesSnapshot),dark=self.app.theme.get())
        scale = self.workspace._get_widget_scaling()
        cells=[]
        x,row=0,0
        for symbol,label,color in items:
            short = {'Pomiar — luka połączona':'Luka pomiaru',
                     'Odniesienie — luka połączona':'Luka odniesienia',
                     'Odniesienie — ekstrapolacja':'Ekstrapolacja odniesienia'}.get(label,label)
            while len(short)>5 and self.legend_font.measure(short)>width-46:
                short = short[:-2].rstrip('…')+'…'
            required = (32 if label in ('Wykop','Nasyp') else 26)+6+self.legend_font.measure(short)
            if x and x+required>width:row+=1;x=0
            cells.append((row,symbol,label,short,color))
            x+=required
        signature = items,tuple(cell[0] for cell in cells),self.app.theme.get(),scale
        if signature != self.legend_signature:
            self.legend_signature = signature
            self.legend_frame.configure(height=min(100,max(20,(row+1)*20)))
            for child in self.legend_frame.winfo_children(): child.destroy()
            gc.collect()
            x,row = 0,0
            legend_row = ctk.CTkFrame(self.legend_frame,fg_color='transparent')
            legend_row.grid(row=0,column=0,sticky='w')
            for target_row,symbol,label,short,color in cells:
                if target_row != row:
                    row=target_row
                    legend_row = ctk.CTkFrame(self.legend_frame,fg_color='transparent')
                    legend_row.grid(row=row,column=0,sticky='w')
                cell = ctk.CTkFrame(legend_row,fg_color='transparent')
                cell.pack(side='left',padx=3)
                if label in ('Wykop','Nasyp'):
                    bg = '#1B2732' if self.app.theme.get() else '#FFFFFF'
                    swatch = tk.Canvas(cell,width=round(28*scale),height=round(14*scale),highlightthickness=0,background=bg)
                    swatch.pack(side='left',padx=round(2*scale))
                    swatch.create_rectangle(scale,scale,27*scale,13*scale,outline=color)
                    for start in range(-10,30,6):
                        swatch.create_line(start*scale,(13 if label=='Wykop' else 1)*scale,
                            (start+12)*scale,(1 if label=='Wykop' else 13)*scale,fill=color)
                else:
                    ctk.CTkLabel(cell,text=symbol,text_color=color,width=26,height=20,font=ctk.CTkFont(size=12)).pack(side='left')
                text = self.app.label(cell,short,font=self.legend_font,height=20)
                text.pack(side='left')
                if short != label:FullTextHint(text,lambda value=label:value)

    def update_scale(self,event):
        text = scale_description(self.axes) if self.ui_state.section else 'Widok zgodnie ze wzrostem kilometrażu: lewa strona (−), oś (0), prawa strona (+).'
        if self.scale_label.cget('text') != text: self.scale_label.configure(text=text)

    def set_totals(self,table):
        values = (table.total_cut_volume,table.total_fill_volume,table.balance) if table else (None,None,None)
        for i,(widget,value) in enumerate(zip(self.total_values,values)):
            widget.configure(text=format_volume(value,signed=i==2)+' m³')
        self.totals.reflow()

    def apply_theme(self):
        dark = self.app.theme.get()
        bg,fg,selected = ('#1B2732','#EDF3F5','#007F75') if dark else ('#FFFFFF','#172832','#007F75')
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('Cross.Treeview',background=bg,fieldbackground=bg,foreground=fg,rowheight=29,font=('Segoe UI',10))
        style.configure('Cross.Treeview.Heading',background='#253541' if dark else '#E5ECEF',foreground=fg,font=('Segoe UI',10,'bold'))
        style.map('Cross.Treeview',background=[('selected',selected)],foreground=[('selected','#FFFFFF')])
        style.map('Cross.Treeview.Heading',background=[('active',selected)],foreground=[('active','#FFFFFF')])
        self.station_choice.apply_theme()
        self.canvas.get_tk_widget().configure(highlightbackground=bg,highlightcolor=selected)
        self.redraw()

    def failed(self,error):
        if self.reading_role:
            self.set_source_status(self.reading_role,'Nie wczytano pliku — wybierz ponownie.')
            self.reading_role = None
        # A long path/exception must not consume the unscrollable plot viewport.
        # The complete error stays in the existing scrollable diagnostics view.
        self.summary.configure(text='Nie można wykonać operacji. Szczegóły błędu: Diagnostyka.',text_color=WARNING)
        self.app.set_text(self.details,user_message(error))
        self.app.status.configure(text='Błąd danych lub obliczeń — zobacz komunikat')

    def refresh(self,busy):
        run = self.ui_state.run
        self.export_menu.configure(state='normal')
        profiles_only = isinstance(run,ProfilesSnapshot)
        reports=not busy and run is not None and bool(run.sections) and not profiles_only
        dxf=not busy and run is not None and (profiles_only or run.complete)
        for i,label in enumerate(('Raport PDF…','Raport XLSX…','DXF 2D i 3D…')):
            enabled=reports if i<2 else dxf
            reason=('same przekroje — brak robót ziemnych' if profiles_only and i<2 else 'trwa operacja' if busy else 'brak aktualnych wyników' if run is None or not run.sections else
                'wymaga kompletnej tabeli')
            self.export_menu.menu.entryconfigure(i,state='normal' if enabled else 'disabled',
                label=label if enabled else label+' — '+reason)
        self.project_actions.configure(state='normal' if not busy and self.app.active_module=='Przekroje poprzeczne' else 'disabled')
        for i in range(4):
            self.project_actions.menu.entryconfigure(i,state='normal' if not busy and (i<2 or self.project.can_save) else 'disabled')
        self.render_additional()
        for widget in self.controls: widget.configure(state='disabled' if busy else 'normal')
        for role,menu in self.menus.items(): menu.configure(state='normal' if not busy and role in self.choices and self.paths[role] else 'disabled')
        self.check_button.configure(state='normal' if not busy and all(self.paths.values()) else 'disabled')
        can_calculate=not busy and self.ui_state.prepared
        self.calculate_button.configure(state='normal' if can_calculate else 'disabled',fg_color=ACCENT if can_calculate else AUX)
        options = self.section_options()
        for key in ('start','end'):
            self.entries[key].configure(state='disabled' if busy or options.chainage == 'whole_axis' else 'normal')
        for key in ('left','right'):
            self.entries[key].configure(state='disabled' if busy else 'normal')
        self.generate_button.configure(state='normal' if not busy and self.paths['axis'] and self.project.models else 'disabled')
        index = self.ui_state.selected
        self.station_choice.configure(state='readonly' if not busy and run is not None and run.sections else 'disabled')
        self.previous.configure(state='normal' if not busy and index is not None and index > 0 else 'disabled')
        self.next.configure(state='normal' if not busy and index is not None and index+1 < len(self.ui_state.run.sections) else 'disabled')
