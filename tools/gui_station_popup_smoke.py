"""Own-widget QA: popup follows its anchor on every connected Windows monitor."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import customtkinter as ctk

from obmiarownia.popup_position import monitor_work_area, popup_rectangle
from obmiarownia.station_picker import StationPicker


def settle(app):
    deadline = time.monotonic()+.6
    while time.monotonic() < deadline:
        app.update()
        time.sleep(.02)


def main():
    monitors = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                      ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    @callback_type
    def collect(handle, dc, rectangle, data):
        r = rectangle.contents
        monitors.append((r.left, r.top, r.right, r.bottom))
        return True

    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                          callback_type, wintypes.LPARAM]
    user32.EnumDisplayMonitors.restype = wintypes.BOOL
    if not user32.EnumDisplayMonitors(None, None, collect, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    app = ctk.CTk()
    try:
        picker = StationPicker(app, lambda index: None)
        picker.pack(padx=30, pady=30)
        picker.set_stations(range(0, 1000, 20))
        picker.configure(state='normal')
        picker.select(4)
        for rectangle in monitors:
            left, top, right, bottom = rectangle
            picker.close()
            app.geometry(f'600x400+{left+60}+{top+60}')
            settle(app)
            picker.open()
            settle(app)
            area = monitor_work_area(picker)
            anchor = (picker.winfo_rootx(), picker.winfo_rooty(),
                      picker.winfo_width(), picker.winfo_height())
            assert left <= anchor[0] < right and top <= anchor[1] < bottom, (rectangle, anchor)
            expected = popup_rectangle(anchor, area, picker._get_widget_scaling())
            actual = (picker.window.winfo_rootx(), picker.window.winfo_rooty(),
                      picker.window.winfo_width(), picker.window.winfo_height())
            assert actual == expected, (rectangle, area, expected, actual)
            # Keep the existing popup open while moving the main window.
            app.geometry(f'600x400+{left+160}+{top+160}')
            settle(app)
            expected = popup_rectangle((picker.winfo_rootx(), picker.winfo_rooty(),
                                       picker.winfo_width(), picker.winfo_height()),
                                      monitor_work_area(picker), picker._get_widget_scaling())
            assert (picker.window.winfo_rootx(), picker.window.winfo_rooty()) == expected[:2]
            print('Monitor OK:', rectangle, 'popup:', expected, flush=True)
        # Verify Tk's absolute negative coordinate syntax even on single-monitor QA hosts.
        picker.window.geometry('450x240+-1200+-100')
        app.update()
        assert (picker.window.winfo_rootx(), picker.window.winfo_rooty()) == (-1200, -100)
        print('Station popup GUI OK; monitors:', len(monitors), '; negative desktop coordinates OK')
    finally:
        app.destroy()


if __name__ == '__main__':
    main()
