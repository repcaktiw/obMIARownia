import json
from pathlib import Path
import pytest
from obmiarownia.landxml import load
from obmiarownia.engine import Options, analyze, calculate

DATA = Path(__file__).parent/'data'
CASES = json.loads((DATA/'validation.json').read_text(encoding='utf-8'))


@pytest.mark.parametrize('case',CASES,ids=[c['name'] for c in CASES])
def test_external_validation(case):
    top = load(DATA/case['top'],case.get('top_surface',0))
    bottom = load(DATA/case['bottom'],case.get('bottom_surface',0)) if case.get('bottom') else None
    options = Options(case.get('mode','A'),case.get('level',0),case.get('fill_top',False),case.get('fill_bottom',False))
    r = calculate(analyze(top,bottom,options),case.get('accept_extrapolation',False))
    for key in ('above','below'):
        assert getattr(r,key) == pytest.approx(case[key],abs=case.get('tolerance_m3',.01),rel=0)
