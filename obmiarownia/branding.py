"""Shared application artwork and stable Windows taskbar identity."""
import logging
from pathlib import Path
import sys

APP_NAME = 'obMIARownia'
APP_USER_MODEL_ID = 'obMIARownia.Desktop.Application'


def asset_path(name):
    # __file__ also points into the application directory inside frozen bundles.
    return Path(__file__).resolve().parent/'assets'/name


def prepare_windows_identity():
    """Set before constructing Tk; keep taskbar grouping stable across updates."""
    if sys.platform!='win32':
        return False
    import ctypes
    from ctypes import wintypes
    shell=ctypes.WinDLL('shell32',use_last_error=True)
    setter=shell.SetCurrentProcessExplicitAppUserModelID
    setter.argtypes=[wintypes.LPCWSTR]
    setter.restype=ctypes.c_long
    result=setter(APP_USER_MODEL_ID)
    if result!=0:
        logging.warning('Nie udało się ustawić identyfikatora paska zadań: HRESULT %s',result)
    return result==0


def set_window_icon(window, *, default=False):
    if sys.platform=='win32':
        icon=str(asset_path('app.ico'))
        window.iconbitmap(icon)
        if default:
            window.iconbitmap(default=icon)
    else:
        from PIL import Image,ImageTk
        with Image.open(asset_path('app.png')) as image:
            window._app_icon_images=[ImageTk.PhotoImage(image.resize((size,size)),master=window) for size in (32,128,256)]
        window.iconphoto(default,*window._app_icon_images)
