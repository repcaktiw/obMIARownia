"""Own-app integration check: separate CRS assertions and explicit axis choices."""
import json
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from obmiarownia.gui import App
from obmiarownia.landxml import save
from obmiarownia.model import Mesh
from tools.gui_dataset_smoke import select,wait


if __name__=='__main__':
    folder=Path('output/crs_qa')
    folder.mkdir(parents=True,exist_ok=True)
    e,n=5470277.3954539085,5921949.857399481
    pts=np.array([[e,n,3],[e+1,n,3],[e+1,n+1,3],[e,n+1,3]])
    top=Mesh('Góra CRS',pts,[[0,1,2],[0,2,3]],'meter')
    bottom=Mesh('Dół CRS',pts-[0,0,2],top.faces,'meter')
    save(folder/'top.xml',[top]);save(folder/'bottom.xml',[bottom])
    app=App();app.withdraw()
    messages=[]
    app.report_callback_exception=lambda exc,value,tb:messages.append(str(value))
    result={}
    try:
        with patch('obmiarownia.gui.messagebox.showerror',side_effect=lambda title,message,**_:messages.append(str(message))):
            select(app,folder/'top.xml',folder/'bottom.xml')
            app.run_analysis();wait(app)
            assert app.workflow.ready
            text=app.analysis_text.get('1.0','end')
            assert 'Układ zadeklarowany:' in text and 'Sugestia: EPSG:2176' in text
            app.run_calculation();wait(app)
            assert app.workflow.result.above==2
            app.user_crs['top'].set('EPSG:2177');app.spatial_changed('top')
            assert not app.workflow.ready and app.workflow.result is None
            assert app.calc_button.cget('state')=='disabled' and app.pdf_button.cget('state')=='disabled'
            app.run_analysis();wait(app)
            assert app.workflow.analysis.top.user_crs=='EPSG:2177'
            assert app.workflow.analysis.top.crs is None
            np.testing.assert_array_equal(app.workflow.analysis.top.points,top.points)
            assert any('Wybór użytkownika' in s for s in app.workflow.analysis.spatial['top'].warnings)
            app.run_calculation();wait(app)
            assert app.workflow.result.above==2
            result['manual_crs_does_not_transform']=True
            app.axis_choice['top'].set('E N H');app.spatial_changed('top',axes=True)
            assert not app.workflow.ready and app.preview_mesh is None
            app.run_analysis();wait(app)
            assert not app.workflow.analysis.can_calculate
            assert app.calc_button.cget('state')=='disabled'
            np.testing.assert_array_equal(app.workflow.analysis.top.points,top.points[:,[1,0,2]])
            result['single_axis_change_rechecks_overlap']=True
            app.axis_choice['bottom'].set('E N H');app.spatial_changed('bottom',axes=True)
            app.run_analysis();wait(app)
            assert app.workflow.ready
            app.run_calculation();wait(app)
            assert app.workflow.result.above==2
            result['matching_axis_changes_preserve_volume']=True
            app.user_crs['top'].set('Nie wskazano');app.spatial_changed('top')
            assert app.workflow.result is None and not app.accept.get()
            app.run_analysis();wait(app)
            assert app.workflow.analysis.top.user_crs is None
            result['manual_choice_can_be_cleared']=True
            assert not messages,messages
            result['ok']=True
    finally:
        app.pool.shutdown(wait=True);app.destroy()
        result['messages']=messages
        (folder/'gui.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('GUI CRS smoke passed')
