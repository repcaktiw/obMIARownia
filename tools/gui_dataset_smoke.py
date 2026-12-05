"""Hidden own-app integration checks for real data errors and consent state."""
import json
import logging
from pathlib import Path
import sys
from time import monotonic, sleep
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from obmiarownia.gui import App
from obmiarownia.landxml import metadata


def wait(app, timeout=180):
    deadline=monotonic()+timeout
    while app.busy and monotonic()<deadline:
        app.update()
        sleep(.02)
    app.update()
    assert not app.busy,'UI worker did not finish in time'


def select(app, top, bottom):
    for key,path in [('top',top),('bottom',bottom)]:
        path=str(Path(path).resolve())
        catalog,_,_=metadata(path)
        app.paths[key]=path
        app.catalogs[key]=catalog
        names=[f'{s.index+1}. {s.name} ({s.faces:,} tr.)' for s in catalog]
        app.surface_menus[key].configure(values=names)
        app.surface_menus[key].set(names[0])
    app.invalidate()


if __name__=='__main__':
    folder=Path('output/dataset_audit/gui')
    folder.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(filename=folder/'errors.log',encoding='utf-8',level=logging.INFO)
    messages=[]
    results={}
    app=App()
    app.withdraw()
    try:
        with patch('obmiarownia.gui.messagebox.showerror',side_effect=lambda title,message,**_:messages.append(str(message))):
            select(app,'output/dataset_audit/controlled-polupin/PLAC-plus-2m-CONTROL.xml','_haldy2/PLAC_ektrapolacja_Polupin.xml')
            app.run_analysis();wait(app)
            assert app.workflow.ready and app.workflow.analysis.extrapolation_area>0
            assert not app.accept.get() and app.calc_button.cget('state')=='disabled'
            app.accept.set(True);app.accept_changed()
            assert app.calc_button.cget('state')=='normal'
            app.run_calculation();wait(app)
            assert app.workflow.result is not None
            results['accepted_volume']=app.workflow.result.above
            assert app.pdf_button.cget('state')=='normal'
            app.accept.set(False);app.accept_changed()
            assert app.workflow.result is None and app.pdf_button.cget('state')=='disabled'
            results['consent_and_stale_result_guard']=True
            for name,expected in [('H1','Zdegenerowany trójkąt'),('H2','Trójkąty nakładają')]:
                select(app,f'_haldy2/Polupin_{name}_kruszywo.xml','_haldy2/PLAC_Polupin.xml')
                before=len(messages)
                app.run_analysis();wait(app)
                assert len(messages)==before+1 and expected in messages[-1]
                assert not app.workflow.ready and app.workflow.result is None
                assert app.calc_button.cget('state')=='disabled'
                assert app.pdf_button.cget('state')=='disabled'
                assert app.analyze_button.cget('state')=='normal'
                results[name+'_invalid_data_handled']=True
            assert not app.accept.get()
        results['messages']=messages
        results['ok']=True
    finally:
        app.pool.shutdown(wait=True)
        app.destroy()
        (folder/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print('GUI dataset checks passed')
