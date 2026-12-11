"""Themed, virtualized station proposals. Editing never selects a section."""
import tkinter as tk
import customtkinter as ctk
from .station_search import StationIndex
from .cross_section_ui import format_chainage
from .gui_components import keyboard_button, FullTextHint
from .popup_position import monitor_work_area, popup_rectangle


class StationPicker(ctk.CTkFrame):
    VISIBLE_ROWS=10

    def __init__(self,master,command):
        super().__init__(master,fg_color='transparent',width=210,height=30)
        self.command=command;self.index=StationIndex();self.selected=None
        self.results=self.index.search('');self.active=None;self.offset=0
        self.window=None;self.pending=None;self.editing=False;self.internal=False;self._state='disabled'
        self.grid_columnconfigure(0,weight=1)
        self.variable=tk.StringVar(value='Brak przekrojów')
        self.entry=ctk.CTkEntry(self,textvariable=self.variable,width=175,height=30,
            fg_color=('#E5ECEF','#253541'),text_color=('#172832','#EDF3F5'),font=ctk.CTkFont(size=13))
        self.entry.grid(row=0,column=0,sticky='ew')
        self.button=ctk.CTkButton(self,text='▾',width=30,height=30,command=self.open,
            fg_color=('#007F75','#31C5B5'),text_color=('#FFFFFF','#111820'))
        self.button.grid(row=0,column=1)
        keyboard_button(self.button,self.open)
        self.variable.trace_add('write',self.changed)
        for key,handler in (('<Return>',self.accept),('<Escape>',self.cancel),
                ('<Down>',lambda e:self.move(1)),('<Up>',lambda e:self.move(-1)),
                ('<Next>',lambda e:self.move(self.VISIBLE_ROWS)),('<Prior>',lambda e:self.move(-self.VISIBLE_ROWS))):
            self.entry.bind(key,handler,add='+')
        self.entry.bind('<FocusOut>',lambda e:self.after_idle(self.focus_left),add='+')
        self.entry.bind('<FocusIn>',lambda e:self.entry.select_range(0,'end') if not self.editing else None,add='+')
        self.bind('<Configure>',lambda e:self.place_popup() if self.window else None,add='+')
        self.root=self.winfo_toplevel()
        self.click_binding=self.root.bind('<ButtonPress-1>',self.outside,add='+')
        self.position_binding=self.root.bind('<Configure>',self.reposition,add='+')
        FullTextHint(self.entry,lambda:'Wpisz metry lub km+metry. Enter: dokładny, jednoznaczny wynik; '
            'strzałki: jawny wybór propozycji. Escape: anuluj.\n'+
            (self.index.labels[self.selected] if self.selected is not None else 'Brak przekrojów.'))
        self.configure(state='disabled')

    def configure(self,require_redraw=False,**kwargs):
        state=kwargs.pop('state',None)
        if state is not None:
            self._state='disabled' if state=='disabled' else 'normal'
            self.entry.configure(state=self._state);self.button.configure(state=self._state)
            if self._state=='disabled':self.cancel()
        super().configure(require_redraw=require_redraw,**kwargs)

    def cget(self,name):
        return self._state if name=='state' else super().cget(name)

    def get(self):return self.variable.get()
    def current(self):return self.selected

    def set_text(self,text):
        self.internal=True
        self.variable.set(text)
        self.internal=False

    def set_stations(self,stations):
        self.close();self.index=StationIndex(stations);self.selected=None;self.editing=False
        self.results=self.index.search('');self.active=None;self.offset=0
        self.set_text('Brak przekrojów')

    def select(self,index):
        if index is None:
            self.selected=None;self.set_text('Brak przekrojów');return
        if not 0<=index<len(self.index.stations):raise IndexError(index)
        self.close();self.selected=index;self.editing=False
        self.set_text(format_chainage(self.index.stations[index]))

    def choose_index(self,index):
        if self._state=='disabled':return
        self.select(index);self.command(index)

    def changed(self,*_):
        if self.internal or self._state=='disabled':return
        self.editing=True;self.active=None
        if self.window is not None:
            self.listbox.delete(0,'end')
            self.message.configure(text='Wyszukiwanie… wybór przekroju pozostaje bez zmian.')
        if self.pending:self.after_cancel(self.pending)
        self.pending=self.after(120,self.filter)

    def filter(self):
        if self.pending:self.after_cancel(self.pending);self.pending=None
        if self._state=='disabled':return
        self.results=self.index.search(self.get() if self.editing else '')
        self.active=None;self.offset=0
        self.open(refresh=False)
        self.render()

    def open(self,refresh=True):
        if self._state=='disabled':return
        if refresh and self.pending:
            self.filter();return
        if refresh:
            if self.editing:self.results=self.index.search(self.get())
            else:self.results=self.index.search('')
            self.active=None;self.offset=0
            if not self.editing and self.selected is not None:
                self.active=self.selected;self.offset=max(0,self.selected-4)
        if self.window is None:
            # A borderless Tk popdown avoids CTkToplevel's delayed Windows
            # title-bar/icon updates stealing focus from the search entry.
            self.window=tk.Toplevel(self)
            self.window.withdraw();self.window.overrideredirect(True);self.window.transient(self.root)
            self.window.minsize(100,80)
            self.window.grid_columnconfigure(0,weight=1);self.window.grid_rowconfigure(1,weight=1)
            self.message=ctk.CTkLabel(self.window,text='',wraplength=390,justify='left',anchor='w',height=38)
            self.message.grid(row=0,column=0,columnspan=2,sticky='ew',padx=8,pady=3)
            self.listbox=tk.Listbox(self.window,activestyle='dotbox',exportselection=False,
                highlightthickness=1,borderwidth=0,takefocus=False)
            self.listbox.grid(row=1,column=0,sticky='nsew',padx=(6,0))
            self.scrollbar=ctk.CTkScrollbar(self.window,command=self.scroll)
            self.scrollbar.grid(row=1,column=1,sticky='ns',padx=(0,3))
            self.horizontal=ctk.CTkScrollbar(self.window,orientation='horizontal',command=self.listbox.xview)
            self.horizontal.grid(row=2,column=0,sticky='ew',padx=6)
            self.listbox.configure(xscrollcommand=self.horizontal.set)
            self.listbox.bind('<Button-1>',self.click)
            self.listbox.bind('<MouseWheel>',self.wheel)
            self.listbox.bind('<Button-4>',lambda e:self.scroll('scroll',-1,'units'))
            self.listbox.bind('<Button-5>',lambda e:self.scroll('scroll',1,'units'))
            self.listbox.bind('<Return>',self.accept);self.listbox.bind('<Escape>',self.cancel)
            self.apply_theme()
            self.place_popup()
            self.window.deiconify();self.window.lift()
        self.render()
        self.entry.focus_set()

    def place_popup(self):
        scale=self._get_widget_scaling()
        anchor=(self.winfo_rootx(),self.winfo_rooty(),self.winfo_width(),self.winfo_height())
        x,y,width,height=popup_rectangle(anchor,monitor_work_area(self),scale)
        # A leading '+' preserves absolute desktop coordinates even for a
        # negative origin (e.g. '+-1200'); '-' alone means right/bottom offset.
        self.window.geometry(f'{width}x{height}+{x}+{y}')
        self.message.configure(wraplength=max(100,int(width/scale)-24))

    def apply_theme(self):
        if self.window is None:return
        dark=ctk.get_appearance_mode()=='Dark'
        bg,fg=('#253541','#EDF3F5') if dark else ('#FFFFFF','#172832')
        self.window.configure(background=bg);self.message.configure(text_color=fg,fg_color=bg,bg_color=bg)
        self.scrollbar.configure(fg_color=bg,bg_color=bg)
        self.horizontal.configure(fg_color=bg,bg_color=bg)
        self.listbox.configure(background=bg,foreground=fg,selectbackground='#007F75',
            selectforeground='#FFFFFF',highlightbackground='#526A76',
            font=('Segoe UI',-max(10,round(13*self._get_widget_scaling()))))
        self.place_popup()

    def render(self,message=None):
        if self.window is None:return
        count=len(self.results.indices)
        self.offset=max(0,min(self.offset,max(0,count-self.VISIBLE_ROWS)))
        self.listbox.delete(0,'end')
        for index in self.results.indices[self.offset:self.offset+self.VISIBLE_ROWS]:
            self.listbox.insert('end',self.index.labels[index])
        if self.active is not None and self.offset<=self.active<self.offset+self.VISIBLE_ROWS:
            self.listbox.selection_set(self.active-self.offset)
            self.listbox.activate(self.active-self.offset)
        self.scrollbar.set(self.offset/max(1,count),min(1,(self.offset+self.VISIBLE_ROWS)/max(1,count)))
        self.message.configure(text=message or self.results.error or (
            'Brak pasujących przekrojów. Bieżący wybór pozostaje bez zmian.' if not count else
            f'{count} propozycji. Wybierz strzałkami lub kliknij; Enter zatwierdza.'))

    def move(self,delta):
        if self._state=='disabled':return 'break'
        if self.pending:self.filter()
        if self.window is None:self.open()
        if self.results.indices:
            origin=self.active if self.active is not None else (self.offset-1 if delta>0 else min(len(self.results.indices),self.offset+self.VISIBLE_ROWS))
            self.active=max(0,min(len(self.results.indices)-1,origin+delta))
            if self.active<self.offset:self.offset=self.active
            elif self.active>=self.offset+self.VISIBLE_ROWS:self.offset=self.active-self.VISIBLE_ROWS+1
            self.render()
        return 'break'

    def accept(self,event=None):
        if self._state=='disabled':return 'break'
        if self.pending:self.filter()
        if self.window is None and not self.editing:return 'break'
        index=self.results.indices[self.active] if self.active is not None else self.results.automatic
        if index is not None:self.choose_index(index)
        else:
            query=self.get()
            self.restore_text()
            self.open(refresh=False)
            self.render(self.results.error or (f'Brak wyników dla „{query}”. Wybór bez zmian.' if not self.results.indices else
                'Niejednoznaczny lub skrócony zapis. Wskaż konkretny wiersz strzałkami lub kliknięciem.'))
        return 'break'

    def click(self,event):
        if self.pending:return 'break'
        row=self.listbox.nearest(event.y)
        box=self.listbox.bbox(row)
        if box and box[1]<=event.y<=box[1]+box[3]:
            position=self.offset+row
            if position<len(self.results.indices):self.choose_index(self.results.indices[position])
        return 'break'

    def scroll(self,kind,value,unit=None):
        if self.pending:self.filter()
        self.active=None
        if kind=='moveto':self.offset=int(float(value)*len(self.results.indices))
        else:self.offset+=int(value)*(self.VISIBLE_ROWS if unit=='pages' else 1)
        self.render()

    def wheel(self,event):
        self.scroll('scroll',-int(event.delta/120) or (-1 if event.delta>0 else 1),'units')
        return 'break'

    def restore_text(self):
        self.editing=False
        self.set_text(format_chainage(self.index.stations[self.selected]) if self.selected is not None else 'Brak przekrojów')

    def cancel(self,event=None):
        self.close();self.restore_text()
        return 'break'

    def close(self):
        if self.pending:self.after_cancel(self.pending);self.pending=None
        if self.window is not None:
            self.window.destroy();self.window=None
        self.active=None

    def outside(self,event):
        if self.window is not None and not str(event.widget).startswith(str(self)):self.cancel()

    def reposition(self,event):
        if event.widget==self.root and self.window is not None:self.apply_theme()

    def focus_left(self):
        if not self.winfo_exists():return
        focused=self.focus_get()
        if self.window is not None and (focused is None or not (
                str(focused).startswith(str(self)) or str(focused).startswith(str(self.window)))):self.cancel()
        elif self.window is None and self.editing:self.cancel()

    def destroy(self):
        self.close()
        try:
            self.root.unbind('<ButtonPress-1>',self.click_binding)
            self.root.unbind('<Configure>',self.position_binding)
        except tk.TclError:pass
        super().destroy()
