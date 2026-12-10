"""Small presentation widgets shared by the compact application shell."""
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
from .gui_style import PANEL_RADIUS, CARD_RADIUS, BUTTON_RADIUS, PANEL_INSET


def keyboard_button(widget, command):
    """CTk buttons are frames: explicitly include them in Tk focus traversal."""
    tk.Frame.configure(widget, takefocus=True)
    invoke = lambda e: command() if widget.cget('state') != 'disabled' else None
    border = widget.cget('border_width')
    events = (('<Return>',invoke),('<space>',invoke),
        ('<FocusIn>',lambda e:widget.configure(border_width=2,border_color=('#007F75','#31C5B5'))),
        ('<FocusOut>',lambda e:widget.configure(border_width=border)))
    # CTk's public focus_set targets the text child, while Tab traversal can
    # target the outer frame. Bind both through the appropriate public APIs.
    for sequence,handler in events:
        tk.Misc.bind(widget,sequence,handler)
        widget.bind(sequence,handler,add='+')


def keyboard_tabs(widget, values, select):
    tk.Frame.configure(widget,takefocus=True)
    def move(delta):
        choices = values()
        index = choices.index(widget.get())
        select(choices[(index+delta)%len(choices)])
        return 'break'
    tk.Misc.bind(widget,'<Left>',lambda e:move(-1))
    tk.Misc.bind(widget,'<Right>',lambda e:move(1))
    normal = widget.cget('fg_color')
    tk.Misc.bind(widget,'<FocusIn>',lambda e:widget.configure(fg_color=('#007F75','#31C5B5')))
    tk.Misc.bind(widget,'<FocusOut>',lambda e:widget.configure(fg_color=normal))


class ActionMenu(ctk.CTkButton):
    """Native keyboard-accessible menu; callbacks retain their original guards."""
    def __init__(self, master, text, **kwargs):
        kwargs.setdefault('corner_radius',BUTTON_RADIUS)
        super().__init__(master, text=text+' ▾', command=self.popup, **kwargs)
        self.menu = tk.Menu(self, tearoff=False)
        keyboard_button(self, self.popup)
        tk.Misc.bind(self, '<Down>', lambda e:self.popup())
        self.bind('<Down>',lambda e:self.popup(),add='+')

    def set_actions(self, actions):
        self.menu.delete(0, 'end')
        for label, command in actions:
            self.menu.add_command(label=label, command=lambda c=command:self.choose(c))

    def choose(self, command):
        self.menu.unpost()
        self.focus_set()
        command()

    def popup(self):
        if self.cget('state') == 'disabled':return
        dark = ctk.get_appearance_mode() == 'Dark'
        self.menu.configure(background='#253541' if dark else '#FFFFFF',
            foreground='#EDF3F5' if dark else '#172832', activebackground='#007F75',
            activeforeground='#FFFFFF', disabledforeground='#AABCC5' if dark else '#526A76', font=('Segoe UI',11))
        try:
            self.menu.tk_popup(self.winfo_rootx(),self.winfo_rooty()+self.winfo_height(),0)
        finally:
            self.menu.grab_release()

    def entry_state(self, index):
        return self.menu.entrycget(index, 'state')


class FullTextHint:
    """Hover text for long source selections; never replaces their stored value."""
    def __init__(self, widget, text):
        self.widget, self.text = widget, text
        self.pending = self.window = None
        widget.bind('<Enter>', self.enter, add='+')
        widget.bind('<Leave>', self.hide, add='+')
        widget.bind('<ButtonPress>', self.hide, add='+')
        widget.bind('<Destroy>', self.hide, add='+')

    def enter(self, event=None):
        self.hide()
        self.pending = self.widget.after(550,self.show)

    def show(self):
        if self.pending:self.widget.after_cancel(self.pending)
        self.pending = None
        if self.window:self.window.destroy();self.window=None
        if not self.widget.winfo_exists():return
        value = self.text()
        if not value:return
        self.window = tk.Toplevel(self.widget)
        self.window.overrideredirect(True)
        self.window.attributes('-topmost',True)
        dark = ctk.get_appearance_mode() == 'Dark'
        label = tk.Label(self.window,text=value,justify='left',wraplength=600,padx=10,pady=7,
            background='#253541' if dark else '#FFFFFF',foreground='#EDF3F5' if dark else '#172832',
            relief='solid',borderwidth=1,font=('Segoe UI',10))
        label.pack()
        self.window.update_idletasks()
        x = min(self.widget.winfo_rootx(),self.widget.winfo_screenwidth()-self.window.winfo_width()-8)
        y = min(self.widget.winfo_rooty()+self.widget.winfo_height()+3,
                self.widget.winfo_screenheight()-self.window.winfo_height()-8)
        self.window.geometry(f'+{max(0,x)}+{max(0,y)}')

    def hide(self, event=None):
        if self.pending:
            self.widget.after_cancel(self.pending);self.pending=None
        if self.window:
            self.window.destroy();self.window=None


def label_text_width(label):
    """Available physical pixels, excluding CTk's grid and native Tk padding."""
    native = label._label
    padding = native.grid_info().get('padx', 0)
    parts = label.tk.splitlist(padding) if isinstance(padding, (str, tuple)) else (padding,)
    pixels = [label.winfo_pixels(part) for part in parts]
    grid_padding = sum(pixels) if len(pixels) == 2 else 2*pixels[0]
    native_padding = 2*sum(native.winfo_pixels(native.cget(key))
                           for key in ('padx', 'borderwidth', 'highlightthickness'))
    return max(1, label.winfo_width()-grid_padding-native_padding-2)


class WrappedLabel(ctk.CTkLabel):
    """Wrap to allocated width; the parent viewport already excludes its scrollbar."""
    def __init__(self, master, **kwargs):
        kwargs.setdefault('width', 1)
        kwargs.setdefault('wraplength', 200)
        kwargs.setdefault('justify', 'left')
        super().__init__(master, **kwargs)
        self.bind('<Configure>', lambda e: self.fit_wrap(), add='+')

    def fit_wrap(self):
        if self.winfo_width() <= 1:
            return
        width = max(1, int(label_text_width(self)/self._get_widget_scaling()))
        if self.cget('wraplength') != width:
            super().configure(wraplength=width)

    def _set_scaling(self, *args, **kwargs):
        super()._set_scaling(*args, **kwargs)
        self.fit_wrap()


class ProjectCaption(ctk.CTkLabel):
    """Single-line project identity, full text on hover, click or Enter."""
    def __init__(self, master, **kwargs):
        self.full_text = ''
        super().__init__(master,text='',width=100,anchor='w',**kwargs)
        # A long child must not become the header column's minimum width.
        self.grid_propagate(False)
        self.hint = FullTextHint(self,lambda:self.full_text)
        self.bind('<Configure>',lambda e:self.fit(),add='+')
        self.bind('<Button-1>',lambda e:self.show_full(),add='+')
        tk.Frame.configure(self,takefocus=True)
        tk.Misc.bind(self,'<Return>',lambda e:self.show_full())
        self.bind('<Return>',lambda e:self.show_full(),add='+')
        tk.Misc.bind(self,'<FocusIn>',lambda e:self.configure(fg_color=('#E5ECEF','#253541')))
        tk.Misc.bind(self,'<FocusOut>',lambda e:self.configure(fg_color='transparent'))

    def show_full(self):
        self.hint.hide()
        messagebox.showinfo('Stan projektu przekrojów',self.full_text,parent=self.winfo_toplevel())

    def configure(self, require_redraw=False, **kwargs):
        if 'text' in kwargs:
            self.full_text = kwargs.pop('text')
            kwargs['text'] = self.full_text.split('\n')[0][:35]
        super().configure(require_redraw=require_redraw,**kwargs)
        if hasattr(self,'hint'):self.fit()

    def fit(self):
        text = self.full_text.split('\n')[0]
        width = label_text_width(self)
        # Measure the actual scaled Tk font without allocating temporary Font
        # objects (their destruction must not migrate to a worker thread).
        measure = lambda value: int(self.tk.call('font', 'measure',
            self._label.cget('font'), '-displayof', self._label, value))

        def shorten(value, suffix=''):
            if measure(value+suffix) <= width:
                return value+suffix
            lo, hi = 0, len(value)
            while lo < hi:
                middle = (lo+hi+1)//2
                if measure(value[:middle]+'…'+suffix) <= width:lo = middle
                else:hi = middle-1
            return value[:lo]+'…'+suffix if measure('…'+suffix) <= width else ''

        if measure(text) > width:
            name, separator, state = text.rpartition(' · ')
            if separator:
                dirty = name.endswith(' *')
                name = name[:-2] if dirty else name
                suffix = (' *' if dirty else '')+' · '+state
                if measure('…'+suffix) <= width:
                    text = shorten(name, suffix)
                else:
                    # Preserve the dirty marker even if only status can fit.
                    text = shorten(('* · ' if dirty else '')+state)
            else:
                text = shorten(text)
        super().configure(text=text)

    def _set_scaling(self, *args, **kwargs):
        super()._set_scaling(*args, **kwargs)
        self.fit()


class ResultTabs(ctk.CTkFrame):
    """Tabs with their selector in the results toolbar, using public CTk widgets."""
    def __init__(self, master, selector_parent, *, fg_color, text_color, selected_color, aux):
        super().__init__(master,fg_color=fg_color,corner_radius=0)
        self.frames = {}
        self.current = ''
        self.grid_columnconfigure(0,weight=1);self.grid_rowconfigure(0,weight=1)
        self.selector = ctk.CTkSegmentedButton(selector_parent,values=['Tabela'],command=self.set,
            text_color=text_color,selected_color=selected_color,unselected_color=aux,height=30,corner_radius=BUTTON_RADIUS)
        keyboard_tabs(self.selector,lambda:list(self.frames),self.set)

    def add(self, name):
        frame = ctk.CTkFrame(self,fg_color=self.cget('fg_color'),corner_radius=0)
        self.frames[name] = frame
        self.selector.configure(values=list(self.frames))
        if not self.current:self.set(name)
        return frame

    def tab(self, name):return self.frames[name]
    def get(self):return self.current

    def set(self, name):
        if name not in self.frames:raise ValueError('Nieznana zakładka.')
        for frame in self.frames.values():frame.grid_forget()
        self.current = name
        self.frames[name].grid(row=0,column=0,sticky='nsew')
        self.selector.set(name)


class DataPanel(ctk.CTkFrame):
    """Fixed edge header plus existing scrollable inputs; collapse hides parent."""
    def __init__(self,master,app,title,command,width=255):
        from .gui import PANEL,AUX
        super().__init__(master,fg_color=PANEL,corner_radius=PANEL_RADIUS)
        self.grid_columnconfigure(0,weight=1);self.grid_rowconfigure(1,weight=1)
        header=ctk.CTkFrame(self,fg_color=AUX,corner_radius=CARD_RADIUS)
        header.grid(row=0,column=0,sticky='ew',padx=PANEL_INSET,pady=(PANEL_INSET,2));header.grid_columnconfigure(0,weight=1)
        self.header=header
        app.label(header,title,font=ctk.CTkFont(size=11,weight='bold')).grid(row=0,column=0,sticky='w',padx=5)
        self.toggle=app.button(header,'◀ Ukryj',command,width=70,height=28)
        self.toggle.grid(row=0,column=1,padx=2,pady=2)
        FullTextHint(self.toggle,lambda:'Ukryj dane — zachowuje ustawienia i wyniki.')
        self.content=ctk.CTkScrollableFrame(self,width=width,fg_color=PANEL,label_text=None,corner_radius=0)
        self.content.grid(row=1,column=0,sticky='nsew',padx=PANEL_INSET,pady=(0,PANEL_INSET))
        self.content.grid_columnconfigure(0,weight=1)


def source_header(parent,app,title,command):
    header=ctk.CTkFrame(parent,fg_color='transparent')
    header.grid_columnconfigure(0,weight=1)
    app.label(header,title,font=ctk.CTkFont(size=12,weight='bold'),anchor='w').grid(row=0,column=0,sticky='ew')
    button=app.button(header,'Otwórz…',command,width=82,height=30)
    button.grid(row=0,column=1,padx=(4,0))
    FullTextHint(button,lambda:'Otwórz plik: '+title)
    return header,button
