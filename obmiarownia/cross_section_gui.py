"""First working cross-section UI, hosted by the existing application worker."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from . import alignment, landxml
from .cross_section_ui import (
    SectionRequest, SectionUIState, table_values, section_status, diagnostic_summary,
    diagnostic_groups, source_summary, format_volume,
    BoundaryInput, MODE_LABELS, mode_value, format_chainage, user_message,
)
from .cross_section_view import draw_section,legend_items,scale_description
from .gui import PANEL, AUX, TEXT, ACCENT, WARNING
from .project_gui import ProjectPanelMixin
from .project_session import prepare_project, calculate_project
from .earthworks_snapshot import EarthworksSnapshot


class CrossSectionPanel(ProjectPanelMixin,ctk.CTkFrame):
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
            [('start',''),('end',''),('step','25'),('mode',MODE_LABELS['full_chainage']),('t_min',''),('t_max','')]}
        self.vertices = tk.BooleanVar(value=False)
        self.grid_columnconfigure(1, weight=1)
        # Row 0 is reserved for project controls; only content expands.
        self.grid_rowconfigure(1, weight=1)
        self.form = ctk.CTkScrollableFrame(self,width=255,fg_color=PANEL,label_text='DANE PRZEKROJÓW')
        self.form.grid(row=1,column=0,sticky='nsew',padx=(0,10))
        self.form.grid_columnconfigure(0,weight=1)
        self.labels, self.menus = {}, {}
        row = 0
        for role,title in [('axis','Oś LandXML'),('measurement','Model pomiaru'),('reference','Teren odniesienia')]:
            app.label(self.form,title,font=ctk.CTkFont(weight='bold')).grid(row=row,column=0,sticky='w',padx=8,pady=(12,3))
            button = app.button(self.form,'Otwórz LandXML…',lambda r=role:self.open_source(r))
            button.grid(row=row+1,column=0,sticky='ew',padx=8)
            label = app.label(self.form,'Nie wybrano pliku',wraplength=230,justify='left',anchor='w',font=ctk.CTkFont(size=11))
            label.grid(row=row+2,column=0,sticky='ew',padx=8,pady=4)
            menu = ctk.CTkOptionMenu(self.form,values=['Brak danych'],command=lambda _,r=role:self.source_selected(r),
                fg_color=AUX,button_color=ACCENT,text_color=TEXT,dynamic_resizing=False)
            menu.grid(row=row+3,column=0,sticky='ew',padx=8)
            self.controls.extend((button,menu))
            self.labels[role],self.menus[role] = label,menu
            row += 4
        for key,title in [('start','Początek kilometrażu [m]'),('end','Koniec kilometrażu [m]'),('step','Krok przekrojów [m]')]:
            app.label(self.form,title,anchor='w').grid(row=row,column=0,sticky='ew',padx=8,pady=(10,2))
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
        menu.grid(row=row,column=0,sticky='ew',padx=8,pady=12)
        self.controls.append(menu)
        cb = ctk.CTkCheckBox(self.form,text='Punkty charakterystyczne trasy',variable=self.vertices,
                           text_color=TEXT,fg_color=ACCENT,font=ctk.CTkFont(size=11))
        cb.grid(row=row+1,column=0,sticky='w',padx=8,pady=6)
        self.controls.append(cb)
        app.label(self.form,'Granice prostych, łuków i klotoid.\nBez punktów niwelety i PI poza osią.',
                  wraplength=230,justify='left',font=ctk.CTkFont(size=11)).grid(row=row+2,column=0,padx=8,pady=5)
        row += 3
        for key,title in [('t_min','Minimalny domiar [m] — opcjonalnie'),('t_max','Maksymalny domiar [m] — opcjonalnie')]:
            app.label(self.form,title,anchor='w').grid(row=row,column=0,sticky='ew',padx=8,pady=(8,2))
            entry = ctk.CTkEntry(self.form,textvariable=self.variables[key],fg_color=AUX,text_color=TEXT)
            entry.grid(row=row+1,column=0,sticky='ew',padx=8)
            self.controls.append(entry)
            row += 2
        app.label(self.form,'Puste granice domiaru: rzeczywisty zasięg pomiaru.\nModele i oś muszą mieć zgodny układ\ni jednostki w metrach.',
                  wraplength=230,justify='left',font=ctk.CTkFont(size=11)).grid(row=row,column=0,padx=8,pady=12)
        self.workspace = ctk.CTkFrame(self,fg_color=PANEL)
        self.workspace.grid(row=1,column=1,sticky='nsew')
        self.workspace.grid_columnconfigure(0,weight=1)
        self.workspace.grid_rowconfigure(3,weight=1)
        self.toggle_button = app.button(self.workspace,'Ukryj dane',self.toggle_form,width=100)
        self.toggle_button.grid(row=0,column=0,sticky='w',padx=10,pady=6)
        self.export_bar = ctk.CTkFrame(self.workspace,fg_color='transparent')
        self.export_bar.grid(row=0,column=0,sticky='e',padx=10,pady=6)
        self.report_buttons = []
        for column,kind in enumerate(('PDF','XLSX')):
            button = app.button(self.export_bar,f'Raport {kind}…',lambda k=kind:self.export_report(k),width=112)
            button.grid(row=0,column=column,padx=3)
            self.report_buttons.append(button)
        self.export_button = app.button(self.export_bar,'Eksport DXF…',self.export_dxf,width=112)
        self.export_button.grid(row=0,column=2,padx=3)
        self.summary = app.label(self.workspace,'Wybierz oś i modele, następnie sprawdź dane.',
                                 wraplength=720,justify='left',anchor='w')
        self.summary.grid(row=1,column=0,sticky='ew',padx=10,pady=4)
        self.totals = ctk.CTkFrame(self.workspace,fg_color='transparent')
        self.totals.grid(row=2,column=0,sticky='ew',padx=8,pady=(0,3))
        self.total_font = ctk.CTkFont(size=18,weight='bold')
        self.total_values = []
        for i,title in enumerate(('Wykop [m³]','Nasyp [m³]','Bilans: nasyp − wykop [m³]')):
            self.totals.grid_columnconfigure(i,weight=1,uniform='totals')
            card = ctk.CTkFrame(self.totals,fg_color=AUX)
            card.grid(row=0,column=i,sticky='nsew',padx=3)
            app.label(card,title,font=ctk.CTkFont(size=11)).pack(padx=5,pady=(4,0))
            value = app.label(card,'—',font=self.total_font)
            value.pack(padx=5,pady=(0,4))
            self.total_values.append(value)
        self.tabs = ctk.CTkTabview(self.workspace,fg_color=PANEL,text_color=TEXT,
            segmented_button_selected_color=('#BDE6DF','#006B63'),segmented_button_unselected_color=AUX)
        self.tabs.grid(row=3,column=0,sticky='nsew',padx=6,pady=(0,6))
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
        # Keep a readable minimum plot height. Small windows scroll this view
        # instead of compressing the axes and their labels into a thin strip.
        plot_view = ctk.CTkScrollableFrame(plot_tab,fg_color=PANEL)
        plot_view.grid(row=0,column=0,sticky='nsew')
        plot_view.grid_columnconfigure(0,weight=1)
        self.figure = Figure(figsize=(7,4),dpi=100,layout='constrained')
        self.axes = self.figure.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.figure,master=plot_view)
        self.canvas.get_tk_widget().configure(height=340)
        self.canvas.get_tk_widget().grid(row=0,column=0,sticky='nsew')
        navigation = ctk.CTkFrame(plot_view,fg_color='transparent')
        navigation.grid(row=1,column=0,pady=5,sticky='ew')
        navigation.grid_columnconfigure(2,weight=1)
        self.previous = app.button(navigation,'‹',lambda:self.navigate(-1),width=35)
        self.previous.grid(row=0,column=0,padx=3)
        self.next = app.button(navigation,'›',lambda:self.navigate(1),width=35)
        self.next.grid(row=0,column=1,padx=3)
        self.legend_frame = ctk.CTkFrame(navigation,fg_color='transparent')
        self.legend_frame.grid(row=0,column=2,sticky='ew',padx=4)
        self.legend_signature = None
        self.scale_label = app.label(plot_view,'',font=ctk.CTkFont(size=11),wraplength=650)
        self.scale_label.grid(row=2,column=0,pady=3)
        plot_view._parent_canvas.bind('<Configure>',lambda event:
            self.canvas.get_tk_widget().configure(height=max(340,event.height-115)),add='+')
        self.canvas.mpl_connect('draw_event',self.update_scale)
        self.workspace.bind('<Configure>',self.resize_summary)
        self.check_button = app.button(app.footer,'Sprawdź dane',self.prepare,width=135)
        self.calculate_button = app.button(app.footer,'Oblicz przekroje',self.calculate,primary=True,width=150)
        for key,var in self.variables.items():
            var.trace_add('write',lambda *_,k=key:self.setting_changed(k))
        self.vertices.trace_add('write',lambda *_:self.invalidate())
        self.init_project_controls()
        self.apply_theme()
        self.clear_results()

    def make_tree(self,parent,columns,row=0):
        parent.grid_columnconfigure(0,weight=1)
        parent.grid_rowconfigure(row,weight=1)
        frame = ctk.CTkFrame(parent,fg_color=PANEL)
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
        if self.form_visible: self.form.grid(row=1,column=0,sticky='nsew',padx=(0,10))
        else: self.form.grid_forget()
        self.toggle_button.configure(text='Ukryj dane' if self.form_visible else 'Pokaż dane')

    def resize_summary(self,event):
        # CTkFrame.bind routes Configure through its internal canvas, so the
        # event.widget is not the public frame. Convert physical to CTk units.
        width = max(200,int(self.workspace.winfo_width()/self.workspace._get_widget_scaling())-24)
        if self.summary.cget('wraplength') != width:
            self.summary.configure(wraplength=width)
            self.scale_label.configure(wraplength=width)
            self.total_font.configure(size=18 if width > 800 else 16)
            for value in self.total_values: value.configure(wraplength=max(100,width//3-22))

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
        self.labels[role].configure(text='Odczyt: '+Path(path).name)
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

    def source_selected(self,role):
        item = self.selected_source(role)
        self.labels[role].configure(text=f'{Path(self.paths[role]).name}\n{item.name}')
        if role == 'axis':
            self.updating = True
            for key,value in [('start',item.station_start),('end',None if item.declared_length is None else item.station_start+item.declared_length)]:
                self.boundaries[key].set_axis(value)
                self.variables[key].set(self.boundaries[key].text)
                self.boundary_labels[key].configure(text=self.boundaries[key].description())
            self.updating = False
        self.invalidate()

    def request(self):
        return SectionRequest(self.paths['axis'],self.selected_source('axis').index,
            self.paths['measurement'],self.selected_source('measurement').index,
            self.paths['reference'],self.selected_source('reference').index,
            self.boundaries['start'].request_text('Początek kilometrażu'),
            self.boundaries['end'].request_text('Koniec kilometrażu'),self.variables['step'].get(),
            mode_value(self.variables['mode'].get()),
            self.vertices.get(),self.variables['t_min'].get(),self.variables['t_max'].get())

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
                self.project.calculated(snapshot,self.prepared_paths,token)
                self.show_result();self.project_caption()
            else: self.app.status.configure(text='Odrzucono nieaktualny wynik — ustawienia zmienione')
        context = self.prepared_context
        self.app.start_job('Obliczanie przekrojów… trwa praca w tle.',lambda:calculate_project(prepared,context),done,on_error=self.failed)

    def export_report(self,kind,path=None,*,overwrite=False):
        from .earthworks_report import build_report
        from .earthworks_report_export import export_pdf,export_xlsx
        if self.app.busy: return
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
        if self.app.busy or run is None or not run.complete or isinstance(run,EarthworksSnapshot): return
        if path is None:
            source=run.measurement_model.source or self.paths.get('measurement') or 'pomiar'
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
        self.app.start_job('Zapisywanie plików DXF 2D i 3D…',
            lambda:export_sections_dxf(run,path,overwrite=overwrite),done,on_error=self.failed)

    def show_result(self):
        run = self.ui_state.run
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
        self.app.set_text(self.details,'\n'.join(lines))

    def navigate(self,delta):
        if self.ui_state.selected is not None:
            index = self.ui_state.selected+delta
            if 0 <= index < len(self.ui_state.run.sections): self.select(index)

    def redraw(self):
        draw_section(self.axes,self.ui_state.section,self.app.theme.get())
        signature = legend_items(self.axes)
        if signature != self.legend_signature:
            self.legend_signature = signature
            for child in self.legend_frame.winfo_children(): child.destroy()
            for i,(symbol,label,color) in enumerate(signature):
                short = label.replace('Pomiar — luka połączona','Luka pomiaru').replace(
                    'Odniesienie — luka połączona','Luka odniesienia').replace('Odniesienie — ekstrapolacja','Ekstrapolacja odniesienia')
                cell = ctk.CTkFrame(self.legend_frame,fg_color='transparent')
                cell.grid(row=i//2,column=i%2,sticky='w',padx=3)
                ctk.CTkLabel(cell,text=symbol,text_color=color,width=25,font=ctk.CTkFont(size=11)).pack(side='left')
                self.app.label(cell,short,font=ctk.CTkFont(size=10)).pack(side='left')
        self.canvas.draw_idle()

    def update_scale(self,event):
        text = scale_description(self.axes) if self.ui_state.section else 'Widok zgodnie ze wzrostem kilometrażu: lewa strona (−), oś (0), prawa strona (+).'
        if self.scale_label.cget('text') != text: self.scale_label.configure(text=text)

    def set_totals(self,table):
        values = (table.total_cut_volume,table.total_fill_volume,table.balance) if table else (None,None,None)
        for i,(widget,value) in enumerate(zip(self.total_values,values)):
            widget.configure(text=format_volume(value,signed=i==2))

    def apply_theme(self):
        dark = self.app.theme.get()
        bg,fg,selected = ('#1B2732','#EDF3F5','#007F75') if dark else ('#FFFFFF','#172832','#007F75')
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('Cross.Treeview',background=bg,fieldbackground=bg,foreground=fg,rowheight=29,font=('Segoe UI',10))
        style.configure('Cross.Treeview.Heading',background='#253541' if dark else '#E5ECEF',foreground=fg,font=('Segoe UI',10,'bold'))
        style.map('Cross.Treeview',background=[('selected',selected)],foreground=[('selected','#FFFFFF')])
        style.map('Cross.Treeview.Heading',background=[('active',selected)],foreground=[('active','#FFFFFF')])
        self.redraw()

    def failed(self,error):
        if self.reading_role:
            self.labels[self.reading_role].configure(text='Nie wczytano pliku — wybierz ponownie.')
            self.reading_role = None
        self.summary.configure(text='Nie można wykonać operacji: '+user_message(error),text_color=WARNING)
        self.app.set_text(self.details,user_message(error))
        self.app.status.configure(text='Błąd danych lub obliczeń — zobacz komunikat')

    def refresh(self,busy):
        run = self.ui_state.run
        for button in self.report_buttons:
            button.configure(state='normal' if not busy and run is not None and run.sections else 'disabled')
        self.export_button.configure(state='normal' if not busy and run is not None and run.complete and not isinstance(run,EarthworksSnapshot) else 'disabled')
        for i,button in enumerate(self.project_buttons):
            button.configure(state='normal' if not busy and (i < 2 or self.project.can_save) else 'disabled')
        for widget in self.controls: widget.configure(state='disabled' if busy else 'normal')
        for role,menu in self.menus.items(): menu.configure(state='normal' if not busy and role in self.choices and self.paths[role] else 'disabled')
        self.check_button.configure(state='normal' if not busy and all(self.paths.values()) else 'disabled')
        self.calculate_button.configure(state='normal' if not busy and self.ui_state.prepared else 'disabled')
        index = self.ui_state.selected
        self.previous.configure(state='normal' if not busy and index is not None and index > 0 else 'disabled')
        self.next.configure(state='normal' if not busy and index is not None and index+1 < len(self.ui_state.run.sections) else 'disabled')
