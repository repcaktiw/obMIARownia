"""Small presentation widgets shared by the compact application shell."""
import tkinter as tk
from tkinter import font as tkfont, messagebox
import customtkinter as ctk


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
            activeforeground='#FFFFFF', disabledforeground='#82939B', font=('Segoe UI',11))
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


class ProjectCaption(ctk.CTkLabel):
    """Single-line project identity, full text on hover, click or Enter."""
    def __init__(self, master, **kwargs):
        self.full_text = ''
        super().__init__(master,text='',width=100,anchor='w',**kwargs)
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
        font = tkfont.Font(self,font=('Segoe UI',-max(1,int(12*self._get_widget_scaling()))))
        width = max(30,self.winfo_width()-10)
        if font.measure(text)>width:
            while text and font.measure(text+'…')>width:text=text[:-1]
            text += '…'
        super().configure(text=text)


class ResultTabs(ctk.CTkFrame):
    """Tabs with their selector in the results toolbar, using public CTk widgets."""
    def __init__(self, master, selector_parent, *, fg_color, text_color, selected_color, aux):
        super().__init__(master,fg_color=fg_color)
        self.frames = {}
        self.current = ''
        self.grid_columnconfigure(0,weight=1);self.grid_rowconfigure(0,weight=1)
        self.selector = ctk.CTkSegmentedButton(selector_parent,values=['Tabela'],command=self.set,
            text_color=text_color,selected_color=selected_color,unselected_color=aux,height=30)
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
