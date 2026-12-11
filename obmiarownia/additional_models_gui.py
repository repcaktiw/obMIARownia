"""Collapsible, bounded optional-model editor in the existing data panel."""
from dataclasses import replace
from pathlib import Path
import tkinter as tk
import gc
from tkinter import filedialog, colorchooser, messagebox
import customtkinter as ctk

from . import landxml
from .additional_models import load_additional, generate_profiles, model_label, profile_status, import_messages
from .earthworks_snapshot import ProfilesSnapshot, EarthworksSnapshot, SectionOptions
from .gui_components import FullTextHint
from .optional_profile import conflict_gaps

CHAINAGE_LABELS = {'range':'Wskazany zakres od–do', 'whole_axis':'Cała oś'}
WIDTH_LABELS = {'range':'Lewa i prawa granica od osi', 'models':'Pełny zasięg modeli'}


class AdditionalModelsMixin:
    def init_additional(self, row):
        self.additional_expanded = False
        self.additional_signature = None
        self.additional_visibility = {}
        self.additional_toggle = self.app.button(self.form,'▶ Dodatkowe modele (0)',self.toggle_additional)
        self.additional_toggle.grid(row=row,column=0,sticky='ew',padx=8,pady=6)
        self.controls.append(self.additional_toggle)
        self.additional_frame = ctk.CTkFrame(self.form,fg_color='transparent')
        self.additional_frame.grid_columnconfigure(0,weight=1)
        self.additional_row = row+1
        self.additional_add = self.app.button(self.additional_frame,'Dodaj LandXML…',self.add_additional)
        self.additional_add.grid(row=0,column=0,sticky='ew',padx=2,pady=3)
        self.additional_list = ctk.CTkScrollableFrame(self.additional_frame,height=180,fg_color='transparent')
        self.additional_list._scrollbar.configure(height=20)
        self.additional_list.grid(row=1,column=0,sticky='ew')
        self.additional_list.grid_columnconfigure(1,weight=1)
        self.app.label(self.additional_frame,'Nazwę zatwierdź Enter. Modele służą do wykresu i DXF.',
                       wraplength=230,justify='left').grid(row=2,column=0,sticky='w',pady=3)
        return row+2

    def toggle_additional(self):
        self.additional_expanded = not self.additional_expanded
        if self.additional_expanded:
            self.additional_frame.grid(row=self.additional_row,column=0,sticky='ew',padx=6)
        else: self.additional_frame.grid_forget()
        self.render_additional()

    def section_options(self):
        return SectionOptions(next(k for k,v in CHAINAGE_LABELS.items() if v == self.chainage_mode.get()),
                              next(k for k,v in WIDTH_LABELS.items() if v == self.width_mode.get()))

    def models_updated(self, models, files, paths=None):
        selected = self.ui_state.selected
        self.project.models_changed(models,files,paths)
        if isinstance(self.ui_state.run,(ProfilesSnapshot,EarthworksSnapshot)) and not self.project.draft:
            self.ui_state.run = self.project.snapshot
        if isinstance(self.ui_state.run,ProfilesSnapshot):
            self.show_result()
            if selected is not None:self.select(selected)
        else:
            self.redraw();self.update_details()
        self.project_caption();self.app.refresh()

    def edit_additional(self, number, **changes):
        if self.app.busy:return
        if 'name' in changes:
            changes['name'] = changes['name'].strip()
            if not changes['name']:
                self.additional_signature = None;self.render_additional();return
        models = tuple(replace(m,**changes) if m.number == number else m for m in self.project.models)
        if models != self.project.models:self.models_updated(models,self.project.model_files)

    def remove_additional(self, number):
        if self.app.busy:return
        models = tuple(m for m in self.project.models if m.number != number)
        ids = {m.file_id for m in models}
        self.models_updated(models,tuple(f for f in self.project.model_files if f.file_id in ids))

    def choose_additional_color(self, model):
        if self.app.busy:return
        color = colorchooser.askcolor(model.color,parent=self.app,title=model_label(model))[1]
        if color:self.edit_additional(model.number,color=color.upper())

    def add_additional(self, path=None, index=None):
        if self.app.busy:return
        if path is None:
            path = filedialog.askopenfilename(parent=self.app,title='Dodaj model LandXML',
                                              filetypes=[('LandXML','*.xml *.landxml')])
        if not path:return
        def fail(error): messagebox.showerror('Dodatkowy model',str(error),parent=self.app)
        def read(selected):
            token = self.project.token
            number = self.project.next_model_number
            snapshot = self.project.snapshot if self.ui_state.run is not None and not self.project.draft else None
            def done(payload):
                if token != self.project.token:return
                model,file,physical = payload
                physical_paths = self.project.physical_paths()
                candidates = (*self.project.model_files,*(self.project.snapshot.inputs.files if self.project.snapshot else ()))
                existing = next((f for f in candidates if f.sha256 == file.sha256 and f.size_bytes == file.size_bytes
                    and f.file_id in physical_paths and Path(physical_paths[f.file_id]) == Path(physical)),None)
                if existing is not None:
                    file = existing;model = replace(model,file_id=file.file_id)
                files = {f.file_id:f for f in self.project.model_files};files[file.file_id] = file
                self.project.next_model_number = number+1
                self.models_updated((*self.project.models,model),tuple(files.values()),{file.file_id:physical})
            self.app.start_job('Wczytywanie dodatkowego modelu i jego przekrojów…',
                lambda:load_additional(path,selected,number,snapshot),done,on_error=fail)
        if index is not None:read(index);return
        def catalogue(payload):
            surfaces = payload[0]
            if not surfaces:fail(ValueError('Plik nie zawiera powierzchni TIN.'));return
            if len(surfaces) == 1:read(surfaces[0].index);return
            dialog = ctk.CTkToplevel(self.app);dialog.title('Wybierz powierzchnię TIN')
            dialog.geometry('510x170');dialog.transient(self.app)
            names = [f'{s.index+1}. {s.name}' for s in surfaces]
            menu = ctk.CTkOptionMenu(dialog,values=names,width=460);menu.pack(padx=16,pady=20)
            FullTextHint(menu,lambda:menu.get())
            def choose():
                selected = surfaces[names.index(menu.get())].index
                dialog.destroy();read(selected)
            self.app.button(dialog,'Dodaj wybraną powierzchnię',choose).pack(pady=12)
        self.app.start_job('Odczyt katalogu dodatkowego LandXML…',lambda:landxml.metadata(path),catalogue,on_error=fail)

    def render_additional(self):
        if not hasattr(self,'project'):return
        models = self.project.models
        self.additional_toggle.configure(text=('▼' if self.additional_expanded else '▶')+f' Dodatkowe modele ({len(models)})')
        self.additional_add.configure(state='disabled' if self.app.busy else 'normal')
        signature = models,self.app.busy
        if signature == self.additional_signature:return
        self.additional_signature = signature
        frame = self.additional_list
        for child in frame.winfo_children():child.destroy()
        # Release dynamic Tk/CTk fonts and callback cycles on the UI thread,
        # before the application submits its next worker.
        gc.collect()
        state = 'disabled' if self.app.busy else 'normal'
        files = {f.file_id:f for f in self.project.model_files}
        for row,model in enumerate(models):
            if model.number not in self.additional_visibility:
                self.additional_visibility[model.number] = tk.BooleanVar(value=model.visible)
            visible = self.additional_visibility[model.number]
            visible.set(model.visible)
            ctk.CTkCheckBox(frame,text=f'{model.number:02d}',width=55,variable=visible,state=state,
                command=lambda m=model,v=visible:self.edit_additional(m.number,visible=v.get())).grid(row=3*row,column=0,padx=2,pady=(5,1))
            entry = ctk.CTkEntry(frame,width=115,state=state)
            if state == 'disabled':entry.configure(state='normal')
            entry.insert(0,model.name);entry.configure(state=state)
            entry.grid(row=3*row,column=1,sticky='ew',padx=2)
            entry.bind('<Return>',lambda e,m=model,w=entry:self.edit_additional(m.number,name=w.get()))
            FullTextHint(entry,lambda m=model:model_label(m))
            color = ctk.CTkButton(frame,text='■',width=28,fg_color=model.color,hover_color=model.color,state=state,
                                 command=lambda m=model:self.choose_additional_color(m))
            color.grid(row=3*row,column=2,padx=2)
            FullTextHint(color,lambda m=model:m.color+' — zmień kolor')
            file = files.get(model.file_id)
            source = f'{file.original_name if file else "XML"} · TIN {model.surface_index+1}: {model.surface_name}'
            label = self.app.label(frame,source[:30]+('…' if len(source)>30 else ''),font=ctk.CTkFont(size=10),anchor='w')
            label.grid(row=3*row+1,column=0,columnspan=2,sticky='ew',padx=2)
            FullTextHint(label,lambda m=model,s=source:s+'\n'+'\n'.join(m.messages))
            self.app.button(frame,'×',lambda m=model:self.remove_additional(m.number),width=28,height=24,state=state).grid(row=3*row+1,column=2,padx=2)
            warnings = import_messages(model.messages)
            conflict_count = sum(bool(conflict_gaps(p)) for p in model.profiles if p is not None)
            if warnings or conflict_count:
                text = '\n'.join(w.split('Przykłady:')[0].removeprefix(landxml.OPTIONAL_IMPORT_PREFIX).strip() for w in warnings)
                if conflict_count:
                    text += ('\n' if text else '')+f'Konflikt wysokości: {conflict_count} przekrojów. Zakresy: Diagnostyka.'
                warning = self.app.label(frame,text,wraplength=220,justify='left',anchor='w',
                    font=ctk.CTkFont(size=10))
                warning.configure(text_color=('#925B00','#F1B85B'))
                warning.grid(row=3*row+2,column=0,columnspan=3,sticky='ew',padx=2,pady=(0,4))
                FullTextHint(warning,lambda m=model:'\n'.join(m.messages))

    def generate_only(self):
        if self.app.busy or not self.paths['axis'] or not self.project.models:return
        try:request = self.request(profiles_only=True)
        except ValueError as error:self.failed(error);return
        token,revision = self.project.token,self.ui_state.revision
        models,files,paths = self.project.models,self.project.model_files,self.project.physical_paths()
        next_number,options = self.project.next_model_number,self.section_options()
        def done(payload):
            if token != self.project.token or revision != self.ui_state.revision:return
            snapshot,axis_paths = payload
            self.project.calculated(snapshot,{**paths,**axis_paths},token)
            self.ui_state.prepared = None
            self.ui_state.run,self.ui_state.selected = snapshot,0
            self.show_result();self.project_caption()
        self.app.start_job('Generowanie samych przekrojów…',
            lambda:generate_profiles(request,models,files,paths,next_number,options),done,on_error=self.failed)

    def show_profiles_result(self):
        from .gui import TEXT
        run = self.ui_state.run
        self.tree.configure(displaycolumns=('station','status'))
        self.totals.grid_remove()
        self.station_choice.set_stations(s.station for s in run.sections)
        for tree in (self.tree,self.warning_tree):tree.delete(*tree.get_children())
        for i,s in enumerate(run.sections):
            status = profile_status(run,i)
            self.tree.insert('','end',iid=str(i),values=(format_station(s.station),'','','','','','','',status,''))
            self.warning_tree.insert('','end',iid=str(i),values=(format_station(s.station),status,'Szczegóły modeli poniżej'))
        self.summary.configure(text=f'{len(run.sections)} przekrojów modeli. Bez obliczania robót ziemnych.',text_color=TEXT)
        self.app.status.configure(text=f'Wygenerowano same przekroje w {run.elapsed_seconds:.2f} s')
        if run.sections:self.select(0)

    def profile_details(self):
        section = self.ui_state.section
        if section is None:return
        index = self.ui_state.selected
        lines = [f'Przekrój {format_station(section.station)} — '+profile_status(self.ui_state.run,index),
                 f'E/N: {section.geometry_frame.center_en}; normalna: {section.geometry_frame.normal_en}',
                 'Wynik zawiera geometrię profili. Nie obliczano robót ziemnych.']
        lines.extend(n.message for n in section.frame.notices)
        for model in self.project.models:
            lines.extend(['\n'+model_label(model),model.surface_name])
            if index < len(model.profiles) and model.profiles[index] is not None:
                profile = model.profiles[index]
                lines.append(f'Fragmenty: {len(profile.fragments)}; kontakty punktowe: {len(profile.isolated_points)}')
                lines.extend(n.message for n in profile.notices)
            else:lines.append('Profil niedostępny — wygeneruj ponownie ze zgodnych XML.')
            lines.extend(model.messages)
        self.app.set_text(self.details,'\n'.join(lines))


def format_station(value):
    from .cross_section_ui import format_chainage
    return format_chainage(value)
