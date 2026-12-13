import json
import subprocess
import pytest
from opencode_shunt import policy, paths


@pytest.mark.parametrize('task,profile,plan,review,changed',[
    ('Fix typo','balanced',False,False,[]),
    ('Fix typo','legacy',False,False,[]),
    ('Add endpoint','thorough',False,False,[]),
    ('Plan architecture','fast',True,False,[]),
    ('Revisa la autenticación','balanced',False,False,[]),
    ('Add endpoint','balanced',False,False,['src/auth/login.py']),
    ('Add endpoint','balanced',False,True,[]),
    ('Plan the smallest fix','balanced',False,False,[]),
    ('Planifica la corrección','balanced',False,False,[]),
    ('Implement without planning or review','balanced',False,False,[]),
    ('Corrige sin planificación ni revisión','fast',False,False,[]),
    ('Do not plan or review','balanced',True,True,[]),
    ('Security change','fast',False,False,[]),
])
def test_python_typescript_decisions_identical(task,profile,plan,review,changed):
    module=(paths.runtime()/'lib/policy.ts').as_uri()
    script=f'import {{ workflowDecision }} from {json.dumps(module)}; console.log(JSON.stringify(workflowDecision(...JSON.parse(process.argv[1]))))'
    value=json.dumps([task,profile,plan,review,changed])
    result=subprocess.run(['node','--experimental-strip-types','--no-warnings','--input-type=module','-e',script,value],capture_output=True,text=True,check=True)
    assert json.loads(result.stdout)==policy.decide(task,profile,plan=plan,review=review,changed_paths=changed)


def test_small_balanced_task_has_no_expert_overhead():
    d=policy.decide('Fix one calculation','balanced')
    assert not d['plan'] and not d['review']
    assert policy.decide('Fix one calculation','legacy')['review']


def test_explicit_intent_and_negation():
    assert policy.decide('Plan the smallest fix','balanced')['plan']
    assert policy.decide('Planifica la corrección','balanced')['plan']
    d=policy.decide('Implement without planning or review','balanced')
    assert not d['plan'] and not d['review']
    d=policy.decide('Corrige sin planificación ni revisión','fast')
    assert not d['plan'] and not d['review']
    assert policy.decide('Do not plan','balanced',plan=True)['plan']
    assert policy.decide('Do not review','balanced',review=True)['review']
    assert not policy.decide('Security change','fast')['review']
    assert policy.decide('Security change without review','balanced')['review']


@pytest.mark.parametrize('value',[{'profile':'invented'},{'max_calls':False},{'phase_timeout':0},
    {'max_cost_usd':float('nan')},{'max_tokens':-1},{'schema_version':2}])
def test_invalid_budget_configuration_rejected(value):
    with pytest.raises(ValueError):policy.settings(value)


def test_invalid_empty_configuration_is_not_silently_defaulted():
    with pytest.raises(ValueError):policy.settings([])
