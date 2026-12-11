"""Project controls for CrossSectionPanel. Workers never touch Tk widgets."""
from pathlib import Path
from copy import copy
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

from .project_session import ProjectSession, SaveOptions, save_session
from .project_file import load_project
from .earthworks_snapshot import EarthworksSnapshot, ProfilesSnapshot
from .additional_models_gui import CHAINAGE_LABELS, WIDTH_LABELS
from .cross_section_ui import BoundaryInput, MODE_LABELS, format_boundary
from .landxml import SurfaceInfo


class ProjectPanelMixin:
    def init_project_controls(self):
        self.project = ProjectSession()
        self.prepared_context = None
        self.prepared_paths = {}
        self.project_actions = self.app.project_menu
        self.project_actions.set_actions((('Nowy projekt    Ctrl+N',self.new_project),
                ('Otwórz projekt…    Ctrl+O',self.open_project),('Zapisz projekt    Ctrl+S',self.save_project),
                ('Zapisz projekt jako…    Ctrl+Shift+S',lambda:self.save_project(as_new=True))))
        self.project_label = self.app.project_label
        self.project_caption()

    def project_caption(self):
        if not hasattr(self,'project'):return
        text = self.project.label()
        if isinstance(self.ui_state.run,(EarthworksSnapshot,ProfilesSnapshot)):
            text += '\nPodgląd i eksport zapisanego wyniku bez TIN.'
        self.project_label.configure(text=text)

    def guard_project(self, action):
        """Continuation runs ONLY after a successful asynchronous save."""
        if self.app.busy:
            self.app.status.configure(text='Trwa operacja — poczekaj przed zmianą lub zamknięciem projektu.')
            return
        if not self.project.dirty:
            action();return
        choice = messagebox.askyesnocancel('Niezapisany projekt przekrojów',
            'Zapisać wynik przed kontynuowaniem?\nTak — zapisz; Nie — odrzuć zmiany; Anuluj — pozostań.\n'
            'Projekt nie zapisuje stanu modułu Różnica modeli.',parent=self.app)
        if choice is None:return
        if choice:self.save_project(after_saved=action)
        else:action()  # do not mutate old session before a new project loads

    def new_project(self):
        self.guard_project(self.reset_project)

    def reset_project(self):
        self.project.new()
        self.ui_state.invalidate()
        self.prepared_context = None;self.prepared_paths = {}
        self.updating = True
        self.paths = dict(axis=None,measurement=None,reference=None);self.choices = {}
        for role in self.paths:
            self.set_source_status(role,'Nie wybrano pliku','Nie wybrano pliku')
            self.menus[role].configure(values=['Brak danych']);self.menus[role].set('Brak danych')
        self.boundaries = {key:BoundaryInput() for key in ('start','end')}
        for key,value in [('start',''),('end',''),('step','25'),('mode',MODE_LABELS['full_chainage']),('left',''),('right','')]:
            self.variables[key].set(value)
        for key,field in self.boundaries.items():self.boundary_labels[key].configure(text=field.description())
        self.vertices.set(False)
        self.chainage_mode.set(CHAINAGE_LABELS['range']);self.width_mode.set(WIDTH_LABELS['models'])
        self.additional_expanded = False;self.additional_frame.grid_forget()
        self.updating = False
        self.clear_results();self.project_caption();self.app.refresh()

    def open_project(self,path=None):
        if self.app.busy:return
        if path is None:
            path = filedialog.askopenfilename(parent=self.app,title='Otwórz projekt przekrojów',filetypes=[('Projekt obMIARowni','*.obmiar')])
        if not path:return
        def begin():
            token = self.project.token
            def done(document):
                if token != self.project.token:return
                previous = self.capture_project_ui()
                try:
                    self.project.opened(document,token)
                    self.install_project(document)
                except Exception as error:
                    self.restore_project_ui(previous)
                    self.project_error(error,token)
            self.app.start_job('Otwieranie projektu i sprawdzanie źródeł…',lambda:load_project(path),done,
                on_error=lambda error:self.project_error(error,token))
        self.guard_project(begin)

    def capture_project_ui(self):
        return dict(project=copy(self.project),ui=dict(self.ui_state.__dict__),
            paths=dict(self.paths),choices=dict(self.choices),boundaries={k:copy(v) for k,v in self.boundaries.items()},
            variables={k:v.get() for k,v in self.variables.items()},vertices=self.vertices.get(),
            range_options=(self.chainage_mode.get(),self.width_mode.get()),
            labels={k:v.cget('text') for k,v in self.labels.items()},menus={k:v.get() for k,v in self.menus.items()},
            source_descriptions=dict(self.source_descriptions),
            boundary_labels={k:v.cget('text') for k,v in self.boundary_labels.items()},
            prepared_context=self.prepared_context,prepared_paths=self.prepared_paths,
            summary=self.summary.cget('text'),color=self.summary.cget('text_color'),
            details=self.details.get('1.0','end-1c'))

    def restore_project_ui(self,old):
        self.updating = True
        self.project,self.paths,self.choices,self.boundaries = old['project'],old['paths'],old['choices'],old['boundaries']
        self.ui_state.__dict__.update(old['ui'])
        self.prepared_context,self.prepared_paths = old['prepared_context'],old['prepared_paths']
        for key,value in old['variables'].items():self.variables[key].set(value)
        self.vertices.set(old['vertices'])
        self.chainage_mode.set(old['range_options'][0]);self.width_mode.set(old['range_options'][1])
        for role in self.paths:
            self.set_source_status(role,old['labels'][role],old['source_descriptions'].get(role,''))
            self.menus[role].configure(values=[n for n,_ in self.choices.get(role,())] or ['Brak danych'])
            self.menus[role].set(old['menus'][role])
        for key,label in old['boundary_labels'].items():self.boundary_labels[key].configure(text=label)
        self.updating = False
        if self.ui_state.run is not None:
            self.show_result()
            if old['ui']['selected'] is not None:self.select(old['ui']['selected'])
        else:self.clear_results()
        self.summary.configure(text=old['summary'],text_color=old['color'])
        self.app.set_text(self.details,old['details']);self.project_caption();self.app.refresh()

    def install_project(self,document):
        snapshot = document.snapshot
        self.ui_state.invalidate();self.prepared_context = None;self.prepared_paths = {}
        self.updating = True
        self.choices = {};self.paths = dict(axis=None,measurement=None,reference=None)
        for role in self.paths:
            self.menus[role].configure(values=['Brak danych']);self.menus[role].set('Brak danych')
            self.set_source_status(role,'Nie wybrano pliku','Nie wybrano pliku')
        files = {f.file_id:f for f in snapshot.inputs.files}
        for selection in snapshot.inputs.selections:
            role = selection.role
            source = next((s for s in document.sources if role in s.roles),None)
            if source and source.external_status == 'matching' and selection.element_index is not None:
                self.paths[role] = str(source.external_path)
            item = (snapshot.axis.info if role == 'axis' else selection.surface_info or
                SurfaceInfo(selection.element_index or 0,selection.element_name,
                    getattr(snapshot,role).point_count,getattr(snapshot,role).face_count))
            title = f'{selection.element_index+1 if selection.element_index is not None else "?"}. {selection.element_name}'
            self.choices[role] = [(title,item)]
            self.menus[role].configure(values=[title]);self.menus[role].set(title)
            f = files.get(selection.file_id)
            state = source.external_status if source else 'unrecorded'
            label = {'matching':'zgodne XML','changed':'ZMIENIONE XML — nie użyto do obliczeń',
                'missing':'brak XML','unreadable':'XML niedostępne','unverified':'XML niesprawdzone',
                'unrecorded':'brak zapisanego odwołania','not_checked':'XML niesprawdzone'}[state]
            self.set_source_status(role,label,
                f'{f.original_name if f else "Źródło nieustalone"}\n{selection.element_name}\n{label}')
        for key,boundary in [('start',snapshot.inputs.start),('end',snapshot.inputs.end)]:
            source = snapshot.axis.info.station_start if key == 'start' else snapshot.axis.station_end
            field = BoundaryInput(source,format_boundary(boundary.value),boundary.origin == 'axis',
                                  None if boundary.origin == 'axis' else boundary.value)
            self.boundaries[key] = field;self.variables[key].set(field.text)
            text = field.description()
            if boundary.origin == 'unknown':text += '\nPochodzenie granicy nie było zapisane; zachowano dokładną wartość.'
            elif boundary.origin == 'api':text += '\nGranica była parametrem API; zachowano jej dokładną wartość.'
            self.boundary_labels[key].configure(text=text)
        s = snapshot.settings
        self.variables['step'].set(repr(s.step));self.variables['mode'].set(MODE_LABELS[s.mode])
        self.vertices.set(s.include_vertices)
        distances = (-s.t_range[0], s.t_range[1]) if s.t_range else ('', '')
        for key,value in zip(('left','right'),distances,strict=True):
            self.variables[key].set('' if value == '' else repr(value))
        options = snapshot.options
        self.chainage_mode.set(CHAINAGE_LABELS[options.chainage if options else 'range'])
        self.width_mode.set(WIDTH_LABELS[options.width if options else 'range' if s.t_range else 'models'])
        self.updating = False
        self.ui_state.run = snapshot
        self.show_result()
        self.summary.configure(text=self.summary.cget('text')+' Zapisany wynik; bez ponownego obliczenia.')
        self.app.status.configure(text='Otwarto projekt. Wybrano pierwszy przekrój z problemem lub pierwszy w zakresie.')
        self.project_caption();self.app.refresh()

    def project_error(self,error,token):
        if token != self.project.token:return
        # Never clear the current result, diagnostic view or project identity.
        text = str(error).replace('uzupełnij SnapshotContext.',
            'wyłącz dołączanie źródeł albo wskaż XML i wykonaj nowe obliczenie.')
        messagebox.showerror('Operacja projektu nie powiodła się',text,parent=self.app)
        self.app.status.configure(text='Błąd projektu — bieżąca sesja pozostała bez zmian.')

    def save_project(self,as_new=False,*,path=None,options=None,after_saved=None):
        if self.app.busy:return
        if not self.project.can_save:
            messagebox.showinfo('Brak aktualnego wyniku',
                'Najpierw wygeneruj przekroje albo oblicz roboty ziemne. Format zapisuje wynik, nie nieobliczone zmiany formularza.\n'
                'Możesz też anulować operację albo jawnie odrzucić zmiany.',parent=self.app)
            return
        choose = as_new or self.project.path is None
        if path is None:
            path = (filedialog.asksaveasfilename(parent=self.app,title='Zapisz projekt przekrojów',
                initialfile=self.project.path.name if self.project.path else 'przekroje.obmiar',
                defaultextension='.obmiar',filetypes=[('Projekt obMIARowni','*.obmiar')]) if choose else self.project.path)
        if not path:return
        if choose and options is None:
            self.project_options(lambda selected:self.save_project(as_new,path=path,options=selected,after_saved=after_saved))
            return
        options = options or self.project.options
        old = self.project.options
        if (old.sources and not options.sources) or (old.cad and not options.cad):
            if not messagebox.askyesno('Zmiana załączników',
                'Wyłączona grupa dotychczas dołączonych plików nie znajdzie się w nowym zapisie. Kontynuować?',parent=self.app):return
        target = Path(path).resolve()
        overwrite = target.exists()
        if overwrite and target != self.project.path:
            if not messagebox.askyesno('Zastąpić projekt?',str(target)+'\n'
                'Zastąpienie usuwa poprzednią zawartość tego pliku, także jego załączniki. '
                'Nowy zapis zawiera wybrane grupy załączników. Kontynuować?',parent=self.app):return
        token = self.project.token
        snapshot,previous,paths = self.project.snapshot,self.project.loaded,dict(self.project.paths)
        def done(document):
            if not self.project.saved(document,options,token):return
            if isinstance(self.ui_state.run,(EarthworksSnapshot,ProfilesSnapshot)):self.ui_state.run = document.snapshot
            self.project_caption();self.update_details()
            self.app.status.configure(text='Projekt przekrojów zapisany: '+document.path.name)
            if after_saved:self.app.after_idle(after_saved)
        self.app.start_job('Zapisywanie projektu i załączników…',
            lambda:save_session(target,snapshot,previous,paths,options,overwrite=overwrite),done,
            on_error=lambda error:self.project_error(error,token))

    def project_options(self,accepted):
        from .gui import ACCENT, TEXT
        dialog = ctk.CTkToplevel(self.app);dialog.title('Załączniki projektu przekrojów')
        dialog.geometry('580x340');dialog.transient(self.app)
        sources = tk.BooleanVar(value=self.project.options.sources)
        cad = tk.BooleanVar(value=self.project.options.cad)
        paths = []
        ctk.CTkLabel(dialog,text='Bez XML można przeglądać zapisany wynik.\nPonowne przeliczenie wymaga zewnętrznych XML.\nCAD jest załącznikiem — nie zmienia wyniku.\nProjekt nie zapisuje stanu Różnicy modeli.',justify='left').pack(padx=16,pady=14)
        ctk.CTkCheckBox(dialog,text='Dołącz dane źródłowe',variable=sources,fg_color=ACCENT,text_color=TEXT).pack(anchor='w',padx=20,pady=6)
        ctk.CTkCheckBox(dialog,text='Dołącz pliki CAD',variable=cad,fg_color=ACCENT,text_color=TEXT).pack(anchor='w',padx=20,pady=6)
        note = ctk.CTkLabel(dialog,text='Zachowane zostaną dotychczas dołączone pliki zaznaczonych grup.',wraplength=540)
        note.pack(padx=16,pady=5)
        def pick():
            selected = filedialog.askopenfilenames(parent=dialog,title='Dodaj pliki CAD jako załączniki',filetypes=[('DXF','*.dxf')])
            if selected:
                paths.extend(p for p in selected if p not in paths);cad.set(True)
                note.configure(text=f'Dodatkowe pliki CAD: {len(paths)}. Dotychczasowe załączniki zostaną zachowane.')
        self.app.button(dialog,'Dodaj pliki CAD…',pick).pack(pady=5)
        def finish():
            selected = SaveOptions(sources.get(),cad.get(),tuple(paths))
            dialog.grab_release();dialog.destroy();accepted(selected)
        actions = ctk.CTkFrame(dialog,fg_color='transparent');actions.pack(pady=10)
        self.app.button(actions,'Zapisz',finish).pack(side='left',padx=5)
        self.app.button(actions,'Anuluj',dialog.destroy).pack(side='left',padx=5)
        dialog.after(100,dialog.grab_set)
