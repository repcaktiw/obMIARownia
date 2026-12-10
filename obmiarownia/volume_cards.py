"""Responsive presentation of whole-range volumes (no calculation logic)."""
import math

import customtkinter as ctk
from .gui_style import CARD_RADIUS


class VolumeCards(ctk.CTkFrame):
    """Equal cards, centered and capped; wrap to 2+1 or one column."""
    def __init__(self, master, app, *, background):
        super().__init__(master, fg_color='transparent', height=1)
        self.grid_columnconfigure(0, weight=1)
        self.group = ctk.CTkFrame(self, fg_color='transparent', width=1, height=1)
        self.group.grid(row=0, column=0)
        self.font = ctk.CTkFont(size=16, weight='bold')
        self.cards, self.values = [], []
        for title, color in (('Wykop', '#C37762'), ('Nasyp', '#3CA99B'),
                             ('Bilans: nasyp − wykop', '#82939B')):
            card = ctk.CTkFrame(self.group, fg_color=background, border_color=color,
                               border_width=1, corner_radius=CARD_RADIUS)
            card.grid_columnconfigure(0, weight=1)
            card.grid_rowconfigure(1, weight=1)
            app.label(card, title, font=ctk.CTkFont(size=11), height=18).grid(
                row=0, column=0, sticky='ew', padx=8, pady=(5, 0))
            value = app.label(card, '— m³', font=self.font, height=24)
            value.grid(row=1, column=0, sticky='nsew', padx=8, pady=(0, 5))
            self.cards.append(card)
            self.values.append(value)
            card.grid_propagate(False)
        self._layout_key = None
        self.bind('<Configure>', lambda _: self.reflow())

    def reflow(self):
        scale = self._get_widget_scaling()
        available = max(1, int(self.winfo_width()/scale))
        texts = tuple(value.cget('text') for value in self.values)
        minimum = max(160, min(210, math.ceil(max(self.font.measure(t) for t in texts))+24))
        columns = 3 if available >= 3*(minimum+8) else 2 if available >= 2*(minimum+8) else 1
        width = min(260, max(1, available//columns-8))
        # Thousands separators provide safe wrapping points for long volumes.
        lines = 1
        for text in texts:
            count, line = 1, ''
            for word in text.split():
                candidate = (line+' '+word).strip()
                if line and self.font.measure(candidate) > width-16:
                    count += 1
                    line = word
                else:
                    line = candidate
            lines = max(lines, count)
        height = 28+24*lines
        key = columns, width, height, texts, scale
        if key == self._layout_key:
            return
        self._layout_key = key
        for i in range(6):
            self.group.grid_columnconfigure(i, weight=0, minsize=0, uniform='')
        # Tk's column minsize uses physical pixels. Equal integer half-cells
        # avoid a one-pixel difference between cards at fractional CTk scales.
        cell_pixels = max(1, int((width+8)*scale/2))
        for i in range(columns*2):
            self.group.grid_columnconfigure(i, minsize=cell_pixels)
        rows = math.ceil(3/columns)
        self.group.configure(width=columns*2*cell_pixels/scale, height=rows*(height+4))
        for i, card in enumerate(self.cards):
            row, column = divmod(i, columns)
            # Center the last card in the two-column fallback.
            column = 1 if columns == 2 and i == 2 else column*2
            card.grid_forget()
            card.configure(width=width, height=height)
            self.values[i].configure(wraplength=max(1, width-16))
            card.grid(row=row, column=column, columnspan=2, padx=4, pady=2)
            card.grid_propagate(False)
        self.group.grid_propagate(False)
