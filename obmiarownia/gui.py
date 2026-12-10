from concurrent.futures import ThreadPoolExecutor
from datetime import date
from io import BytesIO
import logging
from pathlib import Path
from queue import Queue, Empty
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk
from PIL import Image
from . import __version__
from . import landxml
from .engine import MODES, Options, analyze, calculate
from .model import GeometryError
from .report import export_pdf
from .view import render
from .workflow import Workflow
from .crs import SUPPORTED, with_interpretation
from .branding import APP_NAME,asset_path,prepare_windows_identity,set_window_icon
from .gui_components import ActionMenu, ProjectCaption, WrappedLabel, keyboard_button, keyboard_tabs, DataPanel, source_header, FullTextHint, ResultTabs
from .gui_style import OUTER_MARGIN, PANEL_GAP, PANEL_INSET, PANEL_RADIUS, CARD_RADIUS, BUTTON_RADIUS

BG = ('#F2F5F7', '#111820')
PANEL = ('#FFFFFF', '#1B2732')
AUX = ('#E5ECEF', '#253541')
TEXT = ('#172832', '#EDF3F5')
MUTED = ('#526A76', '#AABCC5')
ACCENT = ('#007F75', '#31C5B5')
WARNING = ('#925B00', '#F1B85B')
ERROR = ('#B23A35', '#F07B73')


class App(ctk.CTk):
    def __init__(self):
        self.windows_identity_set=prepare_windows_identity()
        super().__init__()
        set_window_icon(self,default=True)
        ctk.set_appearance_mode('Dark')
        self.active_module = 'Różnica modeli'
        self.module_status = {}
        self.job_error = None
        self.title(f'{APP_NAME} {__version__} | {self.active_module}')
        scale = self._get_window_scaling()
        self.geometry(f'{min(1500,int(self.winfo_screenwidth()/scale)-40)}x{min(900,int(self.winfo_screenheight()/scale)-90)}')
        self.minsize(860, 560)
        self.configure(fg_color=BG)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.workflow = Workflow()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='TIN')
        self.queue = Queue()
        self.busy = False
        self.paths = {'top': None, 'bottom': None}
        self.catalogs = {}
        self.mesh_cache = {}  # at most two currently selected source meshes
        self.preview_mesh = None
        self.preview_data = None
        self.preview_theme = None
        self.angle = 45
        self.narrow = None
        self.input_controls = []
        self.file_labels, self.surface_menus = {}, {}
        self.mode = tk.StringVar(value=MODES['A'])
        self.level = tk.StringVar(value='0.00')
        self.fill_top = tk.BooleanVar(value=False)
        self.fill_bottom = tk.BooleanVar(value=False)
        self.accept = tk.BooleanVar(value=False)
        self.theme = tk.BooleanVar(value=True)
        self.user_crs = {key:tk.StringVar(value='Nie wskazano') for key in ('top','bottom')}
        self.axis_choice = {key:tk.StringVar(value='Z pliku / standard LandXML') for key in ('top','bottom')}
        self.build_ui()
        from .cross_section_gui import CrossSectionPanel
        self.cross_panel = CrossSectionPanel(self)
        self.level.trace_add('write', lambda *_: self.invalidate())
        # Preserve CTk's own dimension tracking, used when DPI changes.
        self.bind('<Configure>', self.on_resize, add='+')
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.after(80, self.drain)
        self.refresh()

    def label(self, parent, text, **kwargs):
        return ctk.CTkLabel(parent, text=text, text_color=TEXT, **kwargs)

    def wrapped_label(self, parent, text, **kwargs):
        return WrappedLabel(parent, text=text, text_color=TEXT, **kwargs)

    def button(self, parent, text, command, primary=False, **kwargs):
        b = ctk.CTkButton(parent, text=text, command=command, height=kwargs.pop('height',36),
                          corner_radius=kwargs.pop('corner_radius',BUTTON_RADIUS),
                          fg_color=ACCENT if primary else AUX,
                          text_color=('#FFFFFF', '#111820') if primary else TEXT,
                          text_color_disabled=('#526A76','#AABCC5'),
                          hover_color=('#00665E', '#28A99B') if primary else ('#D6E1E6', '#344B5C'), **kwargs)
        keyboard_button(b,command)
        return b

    def build_ui(self):
        header = self.header = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0)
        header.grid(row=0, column=0, sticky='ew')
        header.grid_columnconfigure(3, weight=1)
        with Image.open(asset_path('app.png')) as logo:
            self.logo_image=ctk.CTkImage(light_image=logo.copy(),dark_image=logo.copy(),size=(36,36))
        self.header_title = self.label(header, ' obMIARownia',image=self.logo_image,compound='left',font=ctk.CTkFont(size=17, weight='bold'))
        self.header_title.grid(row=0, column=0, padx=(10,8), pady=5, sticky='w')
        self.theme_switch = ctk.CTkSwitch(header, text='Ciemny motyw', variable=self.theme, command=self.change_theme,
                               text_color=TEXT, progress_color=ACCENT,width=130)
        self.theme_switch.grid(row=0, column=4, padx=8)
        tk.Frame.configure(self.theme_switch,takefocus=True)
        tk.Misc.bind(self.theme_switch,'<Return>',lambda e:self.theme_switch.toggle() if not self.busy else None)
        tk.Misc.bind(self.theme_switch,'<space>',lambda e:self.theme_switch.toggle() if not self.busy else None)
        self.theme_switch.bind('<Return>',lambda e:self.theme_switch.toggle() if not self.busy else None,add='+')
        self.theme_switch.bind('<space>',lambda e:self.theme_switch.toggle() if not self.busy else None,add='+')
        tk.Misc.bind(self.theme_switch,'<FocusIn>',lambda e:self.theme_switch.configure(text_color=ACCENT))
        tk.Misc.bind(self.theme_switch,'<FocusOut>',lambda e:self.theme_switch.configure(text_color=TEXT))
        self.input_controls.append(self.theme_switch)
        self.help_button = self.button(header, 'Pomoc', self.help, width=65,height=30)
        self.help_button.grid(row=0, column=5, padx=(0,10))
        self.module_menu = ctk.CTkSegmentedButton(header,values=['Różnica modeli','Przekroje poprzeczne'],
            command=self.switch_module,selected_color=('#BDE6DF','#006B63'),
            selected_hover_color=('#AED9D1','#007F75'),unselected_color=AUX,text_color=TEXT,corner_radius=BUTTON_RADIUS)
        self.module_menu.set(self.active_module)
        keyboard_tabs(self.module_menu,lambda:['Różnica modeli','Przekroje poprzeczne'],self.switch_module)
        self.module_menu.grid(row=0,column=2,padx=5,pady=5)
        self.input_controls.append(self.module_menu)
        self.project_menu = ActionMenu(header,'Projekt',width=90,height=30,fg_color=AUX,text_color=TEXT)
        self.project_menu.grid(row=0,column=1,padx=5,pady=5)
        self.project_label = ProjectCaption(header,text_color=TEXT,font=ctk.CTkFont(size=12))
        self.header_compact = None
        self.bind('<F1>',lambda e:self.help())
        self.bind('<Control-n>',lambda e:self.project_shortcut('new_project'))
        self.bind('<Control-o>',lambda e:self.project_shortcut('open_project'))
        self.bind('<Control-s>',lambda e:self.project_shortcut('save_project'))
        self.bind('<Control-Shift-S>',lambda e:self.project_shortcut('save_project',as_new=True))
        self.body = ctk.CTkFrame(self, fg_color='transparent')
        self.body.grid(row=2, column=0, sticky='nsew', padx=OUTER_MARGIN,pady=OUTER_MARGIN)
        self.body.grid_rowconfigure(0, weight=1)
        self.body.grid_columnconfigure(1, weight=1)
        self.left_visible=True
        self.left_panel=DataPanel(self.body,self,'DANE WEJŚCIOWE',self.toggle_left_panel,width=260)
        self.left_panel.grid(row=0,column=0,sticky='nsew',padx=(0,PANEL_GAP))
        self.left=self.left_panel.content
        self.left_reopen=self.button(self.body,'▶\nPokaż\ndane',self.toggle_left_panel,width=46,height=68)
        FullTextHint(self.left_reopen,lambda:'Pokaż dane wejściowe')
        self.left.grid_columnconfigure(0, weight=1)
        self.label(self.left, 'Tryb obliczeń', anchor='w').grid(row=0,column=0,sticky='ew',padx=8,pady=(8,4))
        mode_menu = ctk.CTkOptionMenu(self.left, variable=self.mode, values=list(MODES.values()), command=lambda _: self.mode_changed(),
                                     fg_color=AUX, button_color=ACCENT, text_color=TEXT, dynamic_resizing=False)
        mode_menu.grid(row=1,column=0,sticky='ew',padx=8,pady=(0,14))
        self.input_controls.append(mode_menu)
        row = 2
        for key, title in [('top','Model góry'), ('bottom','Model dołu')]:
            section,b=source_header(self.left,self,title,lambda k=key:self.choose_file(k))
            section.grid(row=row,column=0,sticky='ew',padx=8,pady=(6,2))
            self.input_controls.append(b)
            lbl = self.label(self.left, 'Nie wybrano pliku', wraplength=230, anchor='w', justify='left', font=ctk.CTkFont(size=11))
            lbl.grid(row=row+2,column=0,sticky='ew',padx=8,pady=4)
            menu = ctk.CTkOptionMenu(self.left, values=['Brak powierzchni'], command=lambda _, k=key: self.surface_changed(k),
                                     fg_color=AUX, button_color=ACCENT, text_color=TEXT, dynamic_resizing=False)
            menu.grid(row=row+3,column=0,sticky='ew',padx=8,pady=(0,12))
            self.input_controls.append(menu)
            self.surface_menus[key], self.file_labels[key] = menu, lbl
            FullTextHint(lbl,lambda w=lbl:w.cget('text'))
            FullTextHint(menu,lambda w=menu:w.get())
            row += 4
        self.level_label = self.label(self.left, 'Rzędna odniesienia [m] (tryb B)', anchor='w')
        self.level_label.grid(row=10,column=0,sticky='ew',padx=8,pady=(8,4))
        self.level_entry = ctk.CTkEntry(self.left,textvariable=self.level,fg_color=AUX,text_color=TEXT)
        self.level_entry.grid(row=11,column=0,sticky='ew',padx=8)
        self.input_controls.append(self.level_entry)
        self.analyze_button = self.button(self.left, '▶  Analiza', self.run_analysis, primary=True)
        self.analyze_button.grid(row=12,column=0,sticky='ew',padx=8,pady=20)
        self.label(self.left, 'DANE RAPORTU', font=ctk.CTkFont(weight='bold'),anchor='w').grid(row=13,column=0,sticky='ew',padx=8,pady=(10,6))
        self.report_title = ctk.CTkEntry(self.left, placeholder_text='Nazwa obiektu / hałdy',fg_color=AUX,text_color=TEXT)
        self.report_title.grid(row=14,column=0,sticky='ew',padx=8,pady=4)
        self.report_date = ctk.CTkEntry(self.left,fg_color=AUX,text_color=TEXT)
        self.report_date.insert(0,date.today().isoformat())
        self.report_date.grid(row=15,column=0,sticky='ew',padx=8,pady=4)
        self.label(self.left,'Data: RRRR-MM-DD',font=ctk.CTkFont(size=11),anchor='w').grid(row=16,column=0,sticky='ew',padx=8)
        self.report_location = ctk.CTkEntry(self.left,placeholder_text='Lokalizacja (opcjonalnie)',fg_color=AUX,text_color=TEXT)
        self.report_location.grid(row=17,column=0,sticky='ew',padx=8,pady=4)
        self.report_contractor = ctk.CTkEntry(self.left,placeholder_text='Wykonawca (opcjonalnie)',fg_color=AUX,text_color=TEXT)
        self.report_contractor.grid(row=18,column=0,sticky='ew',padx=8,pady=4)
        self.center = ctk.CTkFrame(self.body,fg_color=PANEL,corner_radius=PANEL_RADIUS)
        self.center.grid(row=0,column=1,sticky='nsew')
        self.center.grid_columnconfigure(0,weight=1)
        self.center.grid_rowconfigure(1,weight=1)
        self.preview_title = self.label(self.center,'RZUT IZOMETRYCZNY | model góry',font=ctk.CTkFont(size=15,weight='bold'))
        self.preview_title.grid(row=0,column=0,padx=12,pady=6)
        self.preview = self.label(self.center,'Wczytaj model i wykonaj analizę.\nObliczenia korzystają z pełnej siatki TIN.',font=ctk.CTkFont(size=13))
        self.preview.grid(row=1,column=0,sticky='nsew',padx=PANEL_INSET)
        self.preview.bind('<Configure>',self.schedule_preview_fit)
        rot = ctk.CTkFrame(self.center,fg_color='transparent')
        rot.grid(row=2,column=0,pady=5)
        self.rot_left = self.button(rot,'↶  −30°',lambda: self.rotate(-30),width=110)
        self.rot_left.grid(row=0,column=0,padx=7)
        self.rot_right = self.button(rot,'↷  +30°',lambda: self.rotate(30),width=110)
        self.rot_right.grid(row=0,column=1,padx=7)
        self.angle_label = self.label(self.center,'Azymut 45° • bez przewyższenia',font=ctk.CTkFont(size=11))
        self.angle_label.grid(row=3,column=0,pady=(0,PANEL_INSET))
        self.analysis_panel=ctk.CTkFrame(self.body,width=350,height=160,fg_color=PANEL,corner_radius=PANEL_RADIUS)
        self.analysis_panel.grid(row=0,column=2,sticky='nsew',padx=(PANEL_GAP,0))
        self.analysis_panel.grid_columnconfigure(0,weight=1)
        self.analysis_panel.grid_rowconfigure(1,weight=1)
        self.analysis_toolbar=ctk.CTkFrame(self.analysis_panel,fg_color='transparent',corner_radius=0)
        self.analysis_toolbar.grid(row=0,column=0,sticky='ew',padx=PANEL_INSET,pady=(PANEL_INSET,2))
        self.right = ResultTabs(self.analysis_panel,self.analysis_toolbar,fg_color=PANEL,
            text_color=TEXT,selected_color=ACCENT,aux=AUX)
        self.right.selector.grid(row=0,column=0)
        self.right.grid(row=1,column=0,sticky='nsew',padx=PANEL_INSET,pady=(0,PANEL_INSET))
        # Scrollbars request 200 px by default. Keep the requested panel height
        # compact; grid still expands it, and each tab scrolls within its space.
        self.analysis_panel.grid_propagate(False)
        analysis_page = self.right.add('Analiza')
        analysis_page.grid_columnconfigure(0,weight=1)
        analysis_page.grid_rowconfigure(0,weight=1)
        analysis_tab = self.analysis_controls = ctk.CTkScrollableFrame(analysis_page,height=120,fg_color=PANEL,corner_radius=0)
        analysis_tab.grid(row=0,column=0,sticky='nsew')
        result_tab = self.right.add('Wyniki')
        spatial_tab = self.right.add('Układy i osie')
        spatial_tab.grid_columnconfigure(0,weight=1)
        spatial_tab.grid_rowconfigure(0,weight=1)
        spatial_controls=self.spatial_controls=ctk.CTkScrollableFrame(spatial_tab,height=120,fg_color=PANEL,corner_radius=0)
        spatial_controls.grid(row=0,column=0,sticky='nsew')
        spatial_controls.grid_columnconfigure(0,weight=1)
        for i,(key,title) in enumerate([('top','Góra'),('bottom','Dół')]):
            row=i*5
            self.wrapped_label(spatial_controls,title+' — deklaracja użytkownika',anchor='w').grid(row=row,column=0,sticky='ew',pady=(10,4))
            menu=ctk.CTkOptionMenu(spatial_controls,variable=self.user_crs[key],values=['Nie wskazano',*SUPPORTED],
                                  command=lambda _,k=key:self.spatial_changed(k),fg_color=AUX,button_color=ACCENT,text_color=TEXT)
            menu.grid(row=row+1,column=0,sticky='ew',pady=4)
            self.input_controls.append(menu)
            self.wrapped_label(spatial_controls,'Kolejność zapisu punktów wejściowych',anchor='w').grid(row=row+2,column=0,sticky='ew',pady=4)
            menu=ctk.CTkOptionMenu(spatial_controls,variable=self.axis_choice[key],
                                  values=['Z pliku / standard LandXML','N E H','E N H'],
                                  command=lambda _,k=key:self.spatial_changed(k,axes=True),fg_color=AUX,button_color=ACCENT,text_color=TEXT)
            menu.grid(row=row+3,column=0,sticky='ew',pady=4)
            self.input_controls.append(menu)
            self.wrapped_label(spatial_controls,'\n'.join(SUPPORTED.values()),anchor='w',font=ctk.CTkFont(size=11)).grid(row=row+4,column=0,sticky='ew',pady=4)
        self.wrapped_label(spatial_controls,'Ręczne wskazanie CRS jest deklaracją, nie potwierdzeniem. Nie transformuje XY ani wysokości.\n\nZmiana osi przestawia E/N w modelu. Każda zmiana wyboru wymaga ponownej analizy geometrii i pokrycia. Wyniki diagnostyki obu modeli są w zakładce Analiza.',anchor='w').grid(row=10,column=0,sticky='ew',pady=12)
        analysis_tab.grid_columnconfigure(0,weight=1)
        analysis_tab.grid_rowconfigure(0,weight=1)
        self.analysis_text = ctk.CTkTextbox(analysis_tab,height=160,wrap='word',fg_color=PANEL,text_color=TEXT,font=ctk.CTkFont(size=13),corner_radius=0)
        self.analysis_text.grid(row=0,column=0,sticky='nsew')
        self.set_text(self.analysis_text,'Wybierz tryb, wczytaj dane i naciśnij „Analiza”.\n\nWypełnienie dziur jest dobrowolne. Zmiana checkboxa wymaga ponownej analizy.')
        self.fill_top_cb = ctk.CTkCheckBox(analysis_tab,text='Wypełnij dziury góry',variable=self.fill_top,command=self.invalidate,text_color=TEXT,fg_color=ACCENT)
        self.fill_top_cb.grid(row=1,column=0,sticky='w',pady=(10,6),padx=6)
        self.fill_bottom_cb = ctk.CTkCheckBox(analysis_tab,text='Wypełnij dziury dołu',variable=self.fill_bottom,command=self.invalidate,text_color=TEXT,fg_color=ACCENT)
        self.fill_bottom_cb.grid(row=2,column=0,sticky='w',pady=6,padx=6)
        self.accept_cb = ctk.CTkCheckBox(analysis_tab,text='Akceptuję ekstrapolację dołu',variable=self.accept,command=self.accept_changed,text_color=WARNING,fg_color=ACCENT)
        self.accept_cb.grid(row=3,column=0,sticky='w',pady=6,padx=6)
        self.switch_c = self.button(analysis_tab,'Przejdź do trybu z obwiednią (C)',self.switch_to_c)
        self.switch_c.grid(row=4,column=0,sticky='ew',padx=6,pady=(8,12))
        self.input_controls += [self.fill_top_cb,self.fill_bottom_cb]
        result_tab.grid_columnconfigure(0,weight=1)
        result_tab.grid_rowconfigure(0,weight=1)
        self.results = ctk.CTkScrollableFrame(result_tab,height=120,fg_color=PANEL,corner_radius=0)
        self.results.grid(row=0,column=0,sticky='nsew')
        self.results.grid_columnconfigure(0,weight=1)
        self.result_placeholder = self.label(self.results,'Brak aktualnych wyników.\nWykonaj analizę i obliczenia.',wraplength=300)
        self.result_placeholder.grid(row=0,column=0,pady=30)
        bottom = ctk.CTkFrame(self,fg_color=PANEL,corner_radius=0)
        self.footer = bottom
        bottom.grid(row=3,column=0,sticky='ew')
        bottom.grid_columnconfigure(0,weight=1)
        self.status = self.label(bottom,'Gotowy',anchor='w',font=ctk.CTkFont(size=12))
        self.status.grid(row=0,column=0,padx=12,pady=5,sticky='ew')
        self.progress = ctk.CTkProgressBar(bottom,progress_color=ACCENT,height=5)
        self.progress.set(0)
        self.calc_button = self.button(bottom,'Oblicz',self.run_calculation,primary=True,width=120)
        self.calc_button.grid(row=0,column=1,rowspan=2,padx=6,pady=6)
        self.pdf_button = self.button(bottom,'Eksport PDF',self.save_pdf,width=130)
        self.pdf_button.grid(row=0,column=2,rowspan=2,padx=6)
        self.xml_button = self.button(bottom,'Zapisz LandXML',self.save_xml,width=140)
        self.xml_button.grid(row=0,column=3,rowspan=2,padx=(6,16))

    def set_text(self, widget, text):
        widget.configure(state='normal')
        widget.delete('1.0','end')
        widget.insert('1.0',text)
        widget.configure(state='disabled')

    def mode_key(self):
        return next(key for key,value in MODES.items() if value == self.mode.get())

    def toggle_left_panel(self):
        self.left_visible=not self.left_visible
        if self.left_visible:
            self.left_reopen.grid_forget()
            self.left_panel.grid(row=0,column=0,sticky='nsew',padx=(0,PANEL_GAP))
            self.after_idle(self.left_panel.toggle.focus_set)
        else:
            self.left_panel.grid_forget()
            self.left_reopen.grid(row=0,column=0,sticky='nw',padx=(0,4))
            self.after_idle(self.left_reopen.focus_set)

    def invalidate(self):
        self.workflow.invalidate()
        self.accept.set(False)
        self.set_text(self.analysis_text,'Dane lub ustawienia zmienione. Wykonaj ponowną analizę.\n\nWypełnienie dziur tworzy geometrię szacunkową. Bez wypełnienia obszary dziur zostaną pominięte.')
        for child in self.results.winfo_children():
            child.destroy()
        self.label(self.results,'Brak aktualnych wyników. Wymagana analiza.',wraplength=300).grid(row=0,column=0,pady=20)
        self.status.configure(text='Wymagana analiza po zmianie danych')
        self.refresh()

    def mode_changed(self):
        self.invalidate()

    def surface_changed(self, key):
        info=self.catalogs[key][self.selected_index(key)]
        self.user_crs[key].set(info.user_crs or 'Nie wskazano')
        self.axis_choice[key].set('Z pliku / standard LandXML')
        self.mesh_cache.pop(key,None)
        if key == 'top':
            self.clear_preview()
        self.invalidate()

    def spatial_changed(self,key,axes=False):
        if axes:
            self.clear_preview()
        self.invalidate()
        self.status.configure(text=('Zmiana interpretacji osi przestawia E/N. Wymagana ponowna analiza geometrii i pokrycia.' if axes else 'Zmieniono deklarację użytkownika CRS. Wymagana ponowna analiza; współrzędne pozostają bez zmian.'))

    def accept_changed(self):
        self.workflow.result = None
        for child in self.results.winfo_children():
            child.destroy()
        self.label(self.results,'Decyzja zmieniona. Uruchom obliczenia.',wraplength=300).grid(row=0,column=0,pady=20)
        self.refresh()

    def refresh(self):
        available = not self.busy
        for control in self.input_controls:
            control.configure(state='normal' if available else 'disabled')
        self.level_entry.configure(state='normal' if available and self.mode_key() == 'B' else 'disabled')
        self.fill_bottom_cb.configure(state='normal' if available and self.mode_key() == 'A' else 'disabled')
        for key, menu in self.surface_menus.items():
            menu.configure(state='normal' if available and key in self.catalogs else 'disabled')
        a = self.workflow.analysis
        ready = self.workflow.ready and available
        can_analyze=available and self.paths['top'] and (self.mode_key() != 'A' or self.paths['bottom'])
        self.analyze_button.configure(state='normal' if can_analyze else 'disabled',fg_color=ACCENT if can_analyze else AUX)
        self.accept_cb.configure(state='normal' if ready and a.extrapolation_area else 'disabled')
        can_calc = ready and (not a.extrapolation_area or self.accept.get())
        self.calc_button.configure(state='normal' if can_calc else 'disabled',fg_color=ACCENT if can_calc else AUX)
        self.pdf_button.configure(state='normal' if available and self.workflow.result else 'disabled')
        self.xml_button.configure(state='normal' if available and a and a.exports else 'disabled')
        self.switch_c.configure(state='normal' if available and self.mode_key() == 'A' and a and (not a.can_calculate or a.extrapolation_area) else 'disabled')
        for b in (self.rot_left,self.rot_right):
            b.configure(state='normal' if available and self.preview_mesh else 'disabled')
        if hasattr(self,'cross_panel'):
            self.cross_panel.refresh(self.busy)

    def start_job(self, text, function, done, on_error=None):
        if self.busy:
            return
        self.busy = True
        self.job_error = on_error
        self.status.configure(text=text)
        self.progress.grid(row=1,column=0,sticky='ew',padx=12,pady=(0,3))
        self.progress.configure(mode='indeterminate')
        self.progress.start()
        self.refresh()
        def work():
            try:
                value = function()
                self.queue.put(('done',done,value))
            except Exception as exc:
                logging.exception(text)
                self.queue.put(('error',exc,None))
        self.pool.submit(work)

    def progress_callback(self, value, text):
        self.queue.put(('progress',value,text))

    def drain(self):
        try:
            while True:
                kind, first, second = self.queue.get_nowait()
                if kind == 'progress':
                    self.progress.stop()
                    self.progress.configure(mode='determinate')
                    self.progress.set(first)
                    self.status.configure(text=second)
                else:
                    self.busy = False
                    error_handler,self.job_error = self.job_error,None
                    self.progress.stop()
                    self.progress.grid_forget()
                    self.progress.configure(mode='determinate')
                    if kind == 'done':
                        self.progress.set(1)
                        first(second)
                    else:
                        self.progress.set(0)
                        self.status.configure(text='Błąd operacji - sprawdź komunikat')
                        if error_handler:
                            error_handler(first)
                        else:
                            messagebox.showerror('Nie można wykonać operacji',str(first),parent=self)
                    self.refresh()
        except Empty:
            pass
        self.after(80,self.drain)

    def choose_file(self, key):
        path = filedialog.askopenfilename(parent=self,title='Wybierz model ' + ('góry' if key == 'top' else 'dołu'),filetypes=[('LandXML','*.xml *.landxml'),('Wszystkie pliki','*.*')])
        if not path:
            return
        def done(data):
            surfaces, unit, crs = data
            self.paths[key] = path
            self.catalogs[key] = surfaces
            names = [f'{s.index+1}. {s.name} ({s.faces:,} tr.)' for s in surfaces]
            self.surface_menus[key].configure(values=names)
            self.surface_menus[key].set(names[0])
            self.user_crs[key].set(surfaces[0].user_crs or 'Nie wskazano')
            self.axis_choice[key].set('Z pliku / standard LandXML')
            self.file_labels[key].configure(text=f'{Path(path).name}\n{unit or "jednostki nieznane"} | deklaracja: {crs or "brak jednoznacznej"}')
            self.mesh_cache.pop(key,None)
            if key == 'top':
                self.clear_preview()
            self.invalidate()
        self.start_job('Odczyt listy powierzchni…',lambda:landxml.metadata(path),done)

    def selected_index(self, key):
        return int(self.surface_menus[key].get().split('.',1)[0]) - 1

    def run_analysis(self):
        try:
            options = Options(self.mode_key(),float(self.level.get().replace(',','.')) if self.mode_key() == 'B' else 0,
                              self.fill_top.get(),self.fill_bottom.get())
        except ValueError:
            messagebox.showerror('Nieprawidłowa rzędna','Wpisz poprawną wysokość w metrach.',parent=self)
            return
        self.invalidate()
        revision = self.workflow.revision
        selections = {k:(p,self.selected_index(k)) for k,p in self.paths.items() if p and (k=='top' or options.mode=='A')}
        cache = dict(self.mesh_cache)
        dark = self.theme.get()
        angle = self.angle
        spatial_choices={key:(None if self.user_crs[key].get()=='Nie wskazano' else self.user_crs[key].get(),
                              {'N E H':'NE','E N H':'EN'}.get(self.axis_choice[key].get())) for key in selections}
        def work():
            meshes = {}
            for key, selection in selections.items():
                signature = (*selection,Path(selection[0]).stat().st_mtime_ns,Path(selection[0]).stat().st_size)
                if key in cache and cache[key][0] == signature:
                    mesh = cache[key][1]
                else:
                    mesh = landxml.load(*selection,progress=self.progress_callback)
                cache[key] = (signature,mesh)
                meshes[key] = with_interpretation(mesh,*spatial_choices[key])
            a = analyze(meshes['top'],meshes.get('bottom'),options,self.progress_callback)
            self.progress_callback(.98,'Rysowanie rzutu izometrycznego')
            image = render(a.top,angle,dark)
            return a,image,cache
        def done(data):
            a,image,cache = data
            if not self.workflow.set_analysis(a,revision):
                return
            self.mesh_cache = cache
            self.preview_mesh = a.top
            self.set_preview(image)
            lines = ['ANALIZA GOTOWA',f'Tryb: {MODES[options.mode]}','']
            for label,mesh in [('GÓRA',a.top),('DÓŁ / ODNIESIENIE',a.bottom)]:
                if mesh:
                    s = mesh.stats
                    lines += [f'{label}: {mesh.name}',f'Punkty: {s["points"]:,} | Trójkąty: {s["triangles"]:,}',
                              f'Pole XY: {s["area2d"]:.2f} m²','']
            for key,label in [('top','GÓRA — UKŁAD I OSIE'),('bottom','DÓŁ — UKŁAD I OSIE')]:
                if key in a.spatial:
                    lines += [label,*a.spatial[key].lines(),'']
            lines += [f'Wspólne pole: {a.overlap_area:.2f} m²',
                      f'Ekstrapolacja: {a.extrapolation_area:.2f} m² ({a.extrapolation_area/a.top.footprint.area*100:.2f}%)','',*a.messages,
                      '', 'Brak ostrzeżeń nie stanowi potwierdzenia dokładności pomiaru ani poprawności układu wysokościowego.']
            self.set_text(self.analysis_text,'\n'.join(lines))
            self.right.set('Analiza')
            self.status.configure(text='Analiza gotowa. Sprawdź komunikaty i podejmij wymagane decyzje.')
        self.start_job('Analiza modeli…',work,done)

    def run_calculation(self):
        if not self.workflow.ready:
            return
        a, accepted = self.workflow.analysis,self.accept.get()
        def done(result):
            self.workflow.result = result
            self.show_results(result)
            self.right.set('Wyniki')
            self.status.configure(text='Obliczenia zakończone. Wyniki gotowe.')
        self.start_job('Obliczanie objętości…',lambda: calculate(a,accepted,self.progress_callback),done)

    def show_results(self, result):
        for widget in self.results.winfo_children():
            widget.destroy()
        row = 0
        for label,value,unit in result.rows():
            frame = ctk.CTkFrame(self.results,fg_color=AUX if row < 3 else 'transparent',corner_radius=CARD_RADIUS)
            frame.grid(row=row,column=0,sticky='ew',pady=3,padx=2)
            self.wrapped_label(frame,label,anchor='w',font=ctk.CTkFont(size=12)).pack(fill='x',padx=10,pady=(7,0))
            self.wrapped_label(frame,f'{value:,.2f}'.replace(',',' ').replace('.',',')+f' {unit}',
                       anchor='e',justify='right',font=ctk.CTkFont(size=23 if row < 3 else 16,weight='bold')).pack(fill='x',padx=10,pady=(0,7))
            row += 1
        if result.modified_top:
            self.wrapped_label(self.results,'⚠ Pola i rzędne góry po wypełnieniu dziur.').grid(row=row,column=0,pady=10,sticky='ew')
            row += 1
        for msg in result.messages:
            self.wrapped_label(self.results,msg,anchor='w').grid(row=row,column=0,padx=8,pady=7,sticky='ew')
            row += 1

    def clear_preview(self):
        self.preview_mesh = None
        self.preview_data = None
        # CTkLabel 5.2.2 leaves its Tk image name in place for image=None.
        # Clear that reference before the previous CTkImage can be released.
        self.preview._label.configure(image='')
        self.preview.configure(image=None,text='Wykonaj analizę wybranej powierzchni góry.')

    def set_preview(self, data):
        self.preview_data = data
        self.preview_theme = self.theme.get()
        self.preview_fit_size = None
        self.fit_preview()
        self.angle_label.configure(text=f'Azymut {self.angle % 360}° • bez przewyższenia')
        self.status.configure(text='Widok gotowy. Obliczenia korzystają z pełnej siatki TIN.')

    def fit_preview(self):
        if self.preview_data:
            img = Image.open(BytesIO(self.preview_data))
            # CTkImage sizes are logical, while winfo dimensions are physical.
            scale = self.preview._get_widget_scaling()
            width = max(1,int(self.preview.winfo_width()/scale)-2*PANEL_INSET)
            height = max(1,int(self.preview.winfo_height()/scale)-2*PANEL_INSET)
            scale = min(width/img.width,height/img.height)
            size = (max(1,int(img.width*scale)),max(1,int(img.height*scale)))
            if getattr(self,'preview_fit_size',None) == size:return
            self.preview_fit_size = size
            self.ctk_image = ctk.CTkImage(light_image=img,dark_image=img,size=size)
            self.preview.configure(image=self.ctk_image,text='')

    def rotate(self, delta):
        if not self.preview_mesh or self.busy:
            return
        self.angle = (self.angle + delta) % 360
        mesh,angle,dark = self.preview_mesh,self.angle,self.theme.get()
        self.start_job('Rysowanie widoku…',lambda: render(mesh,angle,dark),self.set_preview)

    def change_theme(self):
        ctk.set_appearance_mode('Dark' if self.theme.get() else 'Light')
        if self.active_module == 'Przekroje poprzeczne':
            self.cross_panel.apply_theme()
        if self.preview_mesh and self.active_module == 'Różnica modeli':
            self.rotate(0)

    def switch_module(self, name):
        if self.busy:
            self.module_menu.set(self.active_module)
            return
        if name not in ('Różnica modeli','Przekroje poprzeczne'):
            raise ValueError('Nieznany moduł.')
        self.module_status[self.active_module] = self.status.cget('text')
        self.active_module = name
        self.module_menu.set(name)
        self.title(f'{APP_NAME} {__version__} | {name}')
        for widget in (self.body,self.cross_panel,self.calc_button,self.pdf_button,self.xml_button,
                       self.cross_panel.check_button,self.cross_panel.calculate_button,self.cross_panel.generate_button):
            # Clear CTk's saved geometry too: grid_remove leaves it eligible
            # for automatic remapping on a later DPI/scaling notification.
            widget.grid_forget()
        if name == 'Różnica modeli':
            self.body.grid(row=2,column=0,sticky='nsew',padx=OUTER_MARGIN,pady=OUTER_MARGIN)
            self.calc_button.grid(row=0,column=1,rowspan=2,padx=6,pady=6)
            self.pdf_button.grid(row=0,column=2,rowspan=2,padx=6)
            self.xml_button.grid(row=0,column=3,rowspan=2,padx=(6,16))
        else:
            self.cross_panel.grid(row=2,column=0,sticky='nsew',padx=OUTER_MARGIN,pady=OUTER_MARGIN)
            self.cross_panel.apply_theme()
            self.cross_panel.check_button.grid(row=0,column=1,rowspan=2,padx=6,pady=6)
            self.cross_panel.calculate_button.grid(row=0,column=2,rowspan=2,padx=4,pady=6)
            self.cross_panel.generate_button.grid(row=0,column=3,rowspan=2,padx=(4,12),pady=6)
        self.status.configure(text=self.module_status.get(name,'Gotowy — wybierz dane modułu'))
        self.layout_header()
        self.refresh()
        if name == 'Różnica modeli' and self.preview_mesh and self.preview_theme != self.theme.get():
            self.rotate(0)

    def project_shortcut(self, action, **kwargs):
        if self.active_module == 'Przekroje poprzeczne' and not self.busy:
            getattr(self.cross_panel,action)(**kwargs)
        return 'break'

    def layout_header(self):
        compact = self.winfo_width()/self.header._get_widget_scaling() < 1180
        key = compact,self.active_module
        if getattr(self,'header_layout',None) == key:return
        self.header_layout = key
        self.header_compact = compact
        self.project_label.grid_forget()
        if self.active_module == 'Przekroje poprzeczne':
            if compact:self.project_label.grid(row=1,column=0,columnspan=6,sticky='ew',padx=12,pady=(0,3))
            else:self.project_label.grid(row=0,column=3,sticky='ew',padx=8)
        self.project_label.fit()

    def on_resize(self, event):
        if event.widget != self:
            return
        self.layout_header()
        narrow = self.winfo_width()/self.body._get_widget_scaling() < 1250
        if self.narrow != narrow:
            self.narrow = narrow
            self.analysis_panel.grid_forget()
            if narrow:
                self.analysis_panel.grid(row=1,column=0,columnspan=2,sticky='nsew',pady=(PANEL_GAP,0))
                self.body.grid_rowconfigure(1,weight=1,minsize=160)
                self.body.grid_rowconfigure(0,weight=2,minsize=180)
                self.body.grid_columnconfigure(2,weight=0,minsize=0)
            else:
                self.analysis_panel.grid(row=0,column=2,sticky='nsew',padx=(PANEL_GAP,0))
                self.body.grid_rowconfigure(1,weight=0,minsize=0)
                self.body.grid_rowconfigure(0,weight=1,minsize=0)
                self.body.grid_columnconfigure(2,weight=0,minsize=350)
        self.schedule_preview_fit()

    def schedule_preview_fit(self,event=None):
        if getattr(self,'resize_after',None):self.after_cancel(self.resize_after)
        def fit():
            self.resize_after=None
            self.fit_preview()
        self.resize_after=self.after(150,fit)

    def switch_to_c(self):
        self.mode.set(MODES['C'])
        self.invalidate()

    def save_xml(self):
        if not self.workflow.analysis or not self.workflow.analysis.exports:
            return
        exports = self.workflow.analysis.exports
        dialog = ctk.CTkToplevel(self)
        set_window_icon(dialog)
        # CTkToplevel 5.2.2 unconditionally installs its own icon after 200 ms.
        dialog.after(250,lambda:set_window_icon(dialog) if dialog.winfo_exists() else None)
        dialog.title('Wybierz powierzchnię do LandXML')
        dialog.geometry('480x180')
        dialog.transient(self)
        dialog.grab_set()
        self.label(dialog,'Eksport powierzchni utworzonej lub zmodyfikowanej').pack(pady=15)
        menu = ctk.CTkOptionMenu(dialog,values=list(exports),width=400)
        menu.pack(pady=8)
        def save():
            key = menu.get()
            if 'ekstrapolacją' in key and not self.accept.get():
                messagebox.showwarning('Wymagana decyzja','Najpierw zaakceptuj ekstrapolację w zakładce Analiza.',parent=dialog)
                return
            path = filedialog.asksaveasfilename(parent=dialog,title='Zapisz LandXML',defaultextension='.xml',filetypes=[('LandXML','*.xml')])
            if path:
                mesh = exports[key]
                dialog.destroy()
                self.start_job('Zapis LandXML…',lambda: landxml.save(path,[mesh]),lambda _: self.export_done(path))
        self.button(dialog,'Wybierz plik i zapisz',save,primary=True).pack(pady=12)

    def save_pdf(self):
        r = self.workflow.result
        if r is None:
            return
        title,when = self.report_title.get(),self.report_date.get()
        if not title.strip():
            messagebox.showerror('Dane raportu','Podaj nazwę obiektu lub hałdy.',parent=self)
            return
        location,contractor = self.report_location.get(),self.report_contractor.get()
        try:
            date.fromisoformat(when)
        except ValueError:
            messagebox.showerror('Data raportu','Wymagany format daty RRRR-MM-DD.',parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self,title='Zapisz raport PDF',defaultextension='.pdf',filetypes=[('PDF','*.pdf')])
        if not path:
            return
        analysis,angle = self.workflow.analysis,self.angle
        mesh = analysis.top
        def work():
            preview = lambda width,height: render(mesh,angle,False,report=True,height=8*height/width)
            export_pdf(path,title,when,r,preview,angle,location=location,contractor=contractor,
                       reference_name=analysis.bottom.name if analysis.bottom else None,
                       reference_level=analysis.options.level,
                       filled_bottom=bool(r.mode == 'A' and analysis.options.fill_bottom and analysis.bottom and analysis.bottom.modified))
        self.start_job('Generowanie raportu PDF…',work,lambda _: self.export_done(path))

    def export_done(self,path):
        self.status.configure(text=f'Zapisano: {path}')

    def help(self):
        if self.active_module == 'Przekroje poprzeczne':
            messagebox.showinfo('Przekroje poprzeczne',
                '1. Wybierz plik i konkretną oś oraz powierzchnie pomiaru i odniesienia.\n'
                '2. Ustaw zakres kilometrażu w metrach i krok przekrojów; opcjonalnie punkty trasy oraz zakres domiarów.\n'
                '3. Sprawdź dane, następnie Oblicz przekroje. Wybierz kilometraż nad wykresem albo wiersz tabeli.\n'
                '4. Diagnostyka zawiera alerty przekroju i jego przyległych odcinków.\n\n'
                'Przekroje w pełnych km: wielokrotności kroku od kilometrażu 0.\n'
                'Przekroje co wskazany krok: krok od początku zakresu.\n'
                'Granice pól są pokazane do 2 miejsc; dokładna wartość używana do obliczeń jest opisana pod polem.\n'
                'Wpisuj metry z przecinkiem lub kropką, bez zapisu km+metry.\n'
                'Wykop: pomiar poniżej odniesienia. Nasyp: pomiar powyżej. Bilans: nasyp minus wykop. '
                'Sprawdź metry i wspólny CRS/datum. Niepełny wynik nie tworzy tabeli objętości.\n'
                'Projekt: nowy / otwórz / zapisz / zapisz jako (Ctrl+N/O/S, Ctrl+Shift+S).\n'
                'PDF…, XLSX… i Eksport DXF… są w pasku wyników. DXF wymaga kompletnego wyniku z XML.\n'
                'Nawigacja: poprzedni/następny lub strzałki przy fokusie wykresu; Tab zmienia fokus.\n'
                'Punkty niwelety, edycja przekrojów i import zmienionego DXF nie są jeszcze dostępne.',parent=self)
            return
        messagebox.showinfo(f'Pomoc | {APP_NAME}',
            f'{APP_NAME} {__version__}\n\n'
            '1. Wybierz tryb i powierzchnie LandXML TIN.\n2. Naciśnij Analiza i przeczytaj komunikaty.\n'
            '3. Opcjonalnie zaznacz wypełnienie dziur i wykonaj analizę ponownie.\n'
            '4. Jeżeli brakuje pokrycia zewnętrznego dołu, zaakceptuj ekstrapolację.\n5. Oblicz i eksportuj wyniki.\n\n'
            'Bilans = powyżej minus poniżej. Bez wypełnienia dziur wynik pomija ich obszary. '
            'Wypełnienie, obwiednia i ekstrapolacja tworzą modele szacunkowe. Nie ma transformacji układów ani przeliczenia jednostek. '
            'Sprawdź metry i zgodność układu wysokościowego.\n\n'
            'Obwiednia: triangulacja ograniczona rzeczywistym obrysem, wysokości z jego punktów. '
            'Ekstrapolacja: wysokości najbliższych odcinków brzegu, bez przedłużania nachylenia. '
            'Dziury: triangulacja ich obwodów. Przerwy otwarte do zewnętrza nie są wykrywane jako dziury.\n\n'
            'Podgląd i raport rysują wszystkie trójkąty TIN. Gęsta siatka jest rysowana bez linii krawędzi.\n'
            'Dokumentacja metod, ograniczeń i walidacji znajduje się w README.md oraz docs/ARCHITEKTURA.md.',parent=self)

    def close(self):
        if hasattr(self,'cross_panel') and self.cross_panel.project.dirty:
            self.cross_panel.guard_project(self.close_after_project)
            return
        self.close_after_project()

    def close_after_project(self):
        if self.busy and not messagebox.askyesno('Operacja w toku','Trwa operacja. Zamknąć okno? Proces zakończy się po zakończeniu bieżącego zadania.',parent=self):
            return
        self.pool.shutdown(wait=False,cancel_futures=True)
        self.destroy()


def main():
    log_dir = Path(tempfile.gettempdir()) / APP_NAME
    log_dir.mkdir(exist_ok=True)
    logging.basicConfig(filename=log_dir/'application.log',level=logging.INFO,encoding='utf-8',
                        format='%(asctime)s %(levelname)s %(message)s')
    app = App()
    app.mainloop()
