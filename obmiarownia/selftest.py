"""Packaged acceptance smoke. No network, returns a JSON result and test artifacts."""
import json
from pathlib import Path
import traceback


def run(folder):
    folder = Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    try:
        import numpy as np
        from obmiarownia.model import Mesh
        from obmiarownia.engine import Options, analyze, calculate
        from obmiarownia.landxml import save, load
        from obmiarownia.view import render
        from obmiarownia.report import export_pdf
        from obmiarownia.gui import App
        from obmiarownia import __version__
        from obmiarownia.branding import APP_NAME, asset_path
        from obmiarownia.crs import diagnose
        from pyproj import network,datadir
        import sys
        database=Path(datadir.get_data_dir())/'proj.db'
        assert database.is_file(),'Brak lokalnej bazy proj.db'
        if getattr(sys,'frozen',False):
            assert database.resolve().is_relative_to(Path(sys._MEIPASS).resolve()),'PROJ korzysta z danych poza paczką EXE'
        known=[(2176,5470277.3954539085,5921949.857399481),
               (2177,6426859.806273656,5808657.181162394),
               (2178,7500835.5623887675,5788454.261621828),
               (2179,8444374.020400843,5889234.172347468),
               (2180,531461.39860827,432639.2236529812)]
        crs_checks={}
        for code,e,n in known:
            model=Mesh('CRS offline',[[e,n,3],[e+1,n,3],[e,n+1,3]],[[0,1,2]],'meter')
            for swapped in (False,True):
                tested=Mesh('CRS EN',model.points[:,[1,0,2]],model.faces,'meter') if swapped else model
                d=diagnose(tested)
                expected_order='EN' if swapped else 'NE'
                assert any(c.code==f'EPSG:{code}' and c.axis_order==expected_order for c in d.candidates)
            assert model.crs is None
            crs_checks[str(code)]=True
        assert not network.is_network_enabled()
        points = np.array([[0,0,3],[1,0,3],[1,1,3],[0,1,3]],float)
        top = Mesh('Autotest',points,[[0,1,2],[0,2,3]],'meter','EPSG:2180')
        a = analyze(top,options=Options('B',level=1))
        r = calculate(a)
        assert abs(r.above-2) < 1e-10 and r.below == 0
        save(folder/'roundtrip.xml',[top])
        np.testing.assert_array_equal(load(folder/'roundtrip.xml').faces,top.faces)
        png = render(top,45,False)
        (folder/'preview.png').write_bytes(png)
        export_pdf(folder/'report.pdf','Autotest EXE','2026-12-03',r,png,45)
        app = App()
        app.withdraw()
        app.after(350,app.quit)
        app.mainloop()  # include CustomTkinter's delayed titlebar icon setup
        app.update()
        assert APP_NAME in app.title() and __version__ in app.title()
        assert all(asset_path(name).is_file() for name in ('logo.png','app.png','app.ico'))
        branding={'version':__version__,'window_title':app.title(),'logo':True}
        if sys.platform=='win32':
            assert app.windows_identity_set
            # Tk's bitmap query is empty for Windows ICO handles; verify the
            # native small/large window icons after CTk's delayed setup instead.
            import ctypes
            from ctypes import wintypes
            user32=ctypes.WinDLL('user32',use_last_error=True)
            user32.SendMessageW.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
            user32.SendMessageW.restype=ctypes.c_ssize_t
            hwnd=int(str(app.tk.call('wm','frame',app._w)),0)
            assert user32.SendMessageW(hwnd,0x7f,0,0) and user32.SendMessageW(hwnd,0x7f,1,0)
            branding['taskbar_identity_set']=True
            branding['window_icon']='app.ico'
            branding['native_window_icons_verified']=True
        app.destroy()
        data = {'ok':True,'above':r.above,'tk':True,'pdf':True,'landxml_roundtrip':True,
                'crs_offline':crs_checks,'proj_database_packaged':True,'proj_network_enabled':network.is_network_enabled(),
                'branding':branding}
    except Exception:
        data = {'ok':False,'traceback':traceback.format_exc()}
    (folder/'selftest.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if data['ok'] else 1
