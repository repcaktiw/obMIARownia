"""Popup placement in desktop coordinates, including negative monitor origins."""
import sys


def monitor_work_area(widget):
    """Use the work area of the monitor nearest the anchor, excluding taskbars."""
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes

        class MonitorInfo(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT),
                        ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD)]

        user32 = ctypes.WinDLL('user32', use_last_error=True)
        user32.MonitorFromRect.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD]
        user32.MonitorFromRect.restype = wintypes.HANDLE
        user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
        user32.GetMonitorInfoW.restype = wintypes.BOOL
        anchor = wintypes.RECT(x, y, x + widget.winfo_width(), y + widget.winfo_height())
        monitor = user32.MonitorFromRect(ctypes.byref(anchor), 2)  # MONITOR_DEFAULTTONEAREST
        info = MonitorInfo()
        info.cbSize = ctypes.sizeof(info)
        if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            area = info.rcWork
            return area.left, area.top, area.right, area.bottom
        raise ctypes.WinError(ctypes.get_last_error())
    # Tk virtual-root coordinates may also begin to the left/above (0, 0).
    left, top = widget.winfo_vrootx(), widget.winfo_vrooty()
    return left, top, left + widget.winfo_vrootwidth(), top + widget.winfo_vrootheight()


def popup_rectangle(anchor, work_area, scale=1):
    """Return x, y, width, height beside an anchor in the same coordinate system."""
    ax, ay, aw, ah = anchor
    left, top, right, bottom = work_area
    margin = 8
    width = min(max(1, right-left-2*margin), max(aw, int(450*scale)))
    height = min(int(240*scale), max(1, bottom-top-2*margin))
    x = max(left+margin, min(ax, right-width-margin))
    below = ay+ah+3
    y = below if below+height <= bottom-margin else ay-height-3
    y = max(top+margin, min(y, bottom-height-margin))
    return x, y, width, height
