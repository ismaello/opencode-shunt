import json
import os
import pathlib
import sys
import time
import pytest
from opencode_shunt import workflow as w, catalog, native_config, installer

@pytest.fixture
def project(tmp_path,monkeypatch):
    installer.install(tmp_path,quiet=True)
    native_config.run(tmp_path,orchestrator='paid/strong',light='local/fast',reviewer='paid/mini',repairer='paid/strong',verify_command='python test_app.py')
    (tmp_path/'test_app.py').write_text('assert True\n')
    monkeypatch.setattr(catalog,'discover',lambda repo:[catalog.Model(x,x,False,32768) for x in ('paid/strong','local/fast','paid/mini')])
    from opencode_shunt import budget, accounting
    monkeypatch.setattr(budget.Budget,"start",lambda self:self)
    monkeypatch.setattr(budget.Budget,"activate",lambda self,ref:{})
    monkeypatch.setattr(accounting,"collect",lambda *a,**k:{"coverage":"partial","total_tokens":0,"estimated_api_cost_usd":None})
    return tmp_path


def stub(monkeypatch,checks,reviews,change=None):
    sequence=[]
    results=iter(checks); verdicts=iter(reviews)
    def phase(repo,role,model,prompt,timeout,auto,**kwargs):
        sequence.append((role,model))
        if change: change(repo,role)
        answer='Scoped implementation completed'
        if role=='review':
            verdict=next(verdicts)
            answer=json.dumps({'verdict':verdict,'issues':[] if verdict=='pass' else [{'file':'README.md','problem':'Contradiction','evidence':'claims unlimited amount'}],'checked':['contract and source']})
        return answer,{'role':role,'model':model,'seconds':.1,'session_ids':['fake']}
    monkeypatch.setattr(w,'phase',phase)
    monkeypatch.setattr(w,'verify',lambda *a:{'exit_code':next(results),'output':'fixed evidence','seconds':.1})
    return sequence


def report(repo):
    return json.loads(next((repo/'.opencode/shunt-runs').glob('*/report.json')).read_text())


def test_three_roles_and_separate_final_review_after_expert(project,monkeypatch):
    calls=stub(monkeypatch,[1,1,0],['pass'])
    assert w.run(project,task='Repair amount parsing',plan=True)==0
    assert [r for r,m in calls]==['plan','implement','implement','repair','review']
    assert calls[-2][1]=='paid/strong' and calls[-1][1]=='paid/mini'
    r=report(project)
    assert r['status']=='passed' and len(r['checks'])==3 and r['total_cost_usd'] is None


def test_failed_tests_never_overridden_by_reviewer(project,monkeypatch):
    calls=stub(monkeypatch,[1,1,1],[])
    assert w.run(project,task='Repair')==1
    assert [r for r,m in calls]==['implement','implement','repair']
    assert report(project)['status']=='incomplete'


def test_happy_path_does_not_use_planner_or_expert(project,monkeypatch):
    calls=stub(monkeypatch,[0],['pass'])
    assert w.run(project,task='Fix')==0
    assert [r for r,m in calls]==['implement','review']


def test_protected_tests_abort_without_automatic_revert(project,monkeypatch):
    calls=stub(monkeypatch,[0],['pass'],lambda repo,role:(repo/'test_app.py').write_text('assert False\n'))
    assert w.run(project,task='Fix')==1
    assert len(calls)==1 and report(project)['error_code']=='protected_files_changed'
    assert (project/'test_app.py').read_text()=='assert False\n'


def test_lock_prevents_two_writers_and_is_not_removed(project):
    p=project/'.opencode/shunt-runs';p.mkdir();(p/'.lock').write_text('other')
    assert w.run(project,task='Fix')==1
    assert (p/'.lock').read_text()=='other'


def test_missing_verification_refuses_inference(project,monkeypatch):
    native_config.run(project,verify_command='')
    monkeypatch.setattr(catalog,'discover',lambda *a:pytest.fail('must not contact host'))
    assert w.run(project,task='Fix')==1

@pytest.mark.parametrize('value',[
    '{}','not JSON','{"verdict":"pass","issues":[{}],"checked":["test"]}',
    '{"verdict":"pass","issues":[],"checked":[]}',
    '{"verdict":"repair","issues":[{"file":"x","problem":"bad"}],"checked":["x"]}',
])
def test_invalid_review_does_not_count_as_success(value):
    with pytest.raises(ValueError):w.parse_review(value)


def test_capture_deadline_stops_process(tmp_path):
    started=time.monotonic()
    with pytest.raises(TimeoutError):
        w.capture([sys.executable,'-c','import time; time.sleep(20)'],tmp_path,.15)
    assert time.monotonic()-started<5


def test_capture_keeps_real_failure_status(tmp_path):
    code,out,err=w.capture([sys.executable,'-c','import sys; print("failed"); sys.exit(7)'],tmp_path,2)
    assert code==7 and 'failed' in out


def test_phase_ignores_reasoning_and_surfaces_authentication(tmp_path,monkeypatch):
    events=[{'type':'reasoning','part':{'text':'PRIVATE'}},{'type':'text','sessionID':'s','part':{'id':'p','messageID':'m','text':'public'}}]
    monkeypatch.setattr(w,'capture',lambda *a,**kw:(0,'\n'.join(map(json.dumps,events)),''))
    answer,record=w.phase(tmp_path,'implement','local/fast','task',10,False)
    assert answer=='public' and 'PRIVATE' not in json.dumps(record)
    events.append({'type':'error','error':{'message':'ChatGPT sign-in expired or revoked'}})
    with pytest.raises(ValueError,match='authentication'):w.phase(tmp_path,'implement','local/fast','task',10,False)


def test_false_review_never_authorizes_repair(project,monkeypatch):
    calls=stub(monkeypatch,[0],['repair'])
    assert w.run(project,task='Repair amount parsing')==1
    assert [r for r,m in calls]==['implement','review']
    assert report(project)['status']=='review_pending'
    assert report(project)['findings'][0]['state']=='unconfirmed'


def test_balanced_skips_unnecessary_models(project,monkeypatch):
    calls=stub(monkeypatch,[0],[])
    assert w.run(project,task='Fix amount parsing',profile='balanced')==0
    assert [r for r,m in calls]==['implement']


def test_phase_retains_session_on_timeout(tmp_path,monkeypatch):
    def capture(*a,observer=None,**kw):
        observer(json.dumps({'type':'text','sessionID':'interrupted','part':{'text':'partial'}}))
        raise TimeoutError()
    monkeypatch.setattr(w,'capture',capture)
    with pytest.raises(w.PhaseError) as error:w.phase(tmp_path,'implement','local/fast','task',1,False)
    assert error.value.record['session_ids']==['interrupted']


def test_resume_does_not_repeat_implementation(project,monkeypatch):
    calls=stub(monkeypatch,[1,1,1],[])
    assert w.run(project,task='Fix',profile='fast')==1
    assert len(calls)==2
    calls=stub(monkeypatch,[0],[])
    assert w.run(project,resume='last')==0
    assert calls==[]


def test_edited_controller_adapter_refuses_before_inference(project,monkeypatch):
    calls=stub(monkeypatch,[],[])
    (project/'.opencode/lib/controller-budget.ts').write_text('// disabled')
    assert w.run(project,task='Fix')==1
    assert calls==[]


def test_resume_changed_worktree_needs_explicit_revalidation(project,monkeypatch):
    stub(monkeypatch,[1,1],[])
    assert w.run(project,task='Fix',profile='fast')==1
    before=report(project)
    (project/'user.txt').write_text('my work')
    calls=stub(monkeypatch,[0],[])
    assert w.run(project,resume='last')==1
    assert report(project)==before and calls==[]
    assert w.run(project,resume='last',verify_current=True)==0
    assert calls==[] and (project/'user.txt').read_text()=='my work'


def test_invalid_policy_is_rejected_without_model_calls(project,monkeypatch):
    calls=stub(monkeypatch,[],[])
    local=project/'.opencode/shunt.local.json';value=json.loads(local.read_text());value['allowedProviders']='paid';local.write_text(json.dumps(value))
    assert w.run(project,task='Fix')==1
    assert calls==[]


def test_interrupted_required_plan_is_retried_before_implementation(project,monkeypatch):
    def interrupted(*a,**kw):raise w.PhaseError('host_failed',{'session_ids':[]})
    monkeypatch.setattr(w,'phase',interrupted)
    assert w.run(project,task='Fix',profile='balanced',plan=True)==1
    calls=stub(monkeypatch,[0],[])
    assert w.run(project,resume='last')==0
    assert [r for r,m in calls]==['plan','implement']
