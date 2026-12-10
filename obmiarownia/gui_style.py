"""Shared layout tokens, in logical CustomTkinter units.

Keep the existing 14/10/6 spacing and CTk's six-unit corner vocabulary.
Only main surfaces are rounded; edge-to-edge inner viewports are square
and inset so native Tk widgets never cover a parent's rounded corners.
"""
OUTER_MARGIN = 14
PANEL_GAP = 10
PANEL_INSET = 6
PANEL_RADIUS = 6
CARD_RADIUS = 6
BUTTON_RADIUS = 6
