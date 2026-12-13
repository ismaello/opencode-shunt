import json,sys
from opencode_shunt import evidence,workflow

def test_previous_numeric_review_claims_are_false(tmp_path):
    p=tmp_path/'numbers.py'
    p.write_text('import math,json\nassert math.isfinite(sum([1.7e308/2,1.7e308/2]))\nassert len(json.dumps(10**1000))==1001\n')
    assert workflow.verify(tmp_path,[sys.executable,'numbers.py'],5)['exit_code']==0
    review=evidence.parse(json.dumps({'verdict':'repair','issues':[
        {'file':'numbers.py','problem':'the sum overflows','evidence':'model claim','check':'python -c evil'}],
        'checked':['numeric bounds']}))
    findings=evidence.findings(review,tmp_path,{'numbers':[sys.executable,'numbers.py']})
    assert findings[0]['state']=='unconfirmed' and findings[0]['check'] is None


def test_suggestions_do_not_gain_authority_and_ids_invalidate_on_source_change(tmp_path):
    file=tmp_path/'app.py';file.write_text('x=1')
    review={'issues':[{'file':'app.py','problem':'could be clearer','evidence':'style','severity':'suggestion'}]}
    first=evidence.findings(review,tmp_path,{})[0]
    assert first['state']=='suggestion'
    assert evidence.findings(review,tmp_path,{})[0]['id']==first['id']
    file.write_text('x=2')
    assert evidence.findings(review,tmp_path,{})[0]['id']!=first['id']
