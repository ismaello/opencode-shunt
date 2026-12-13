import json
import sqlite3
import pytest
from opencode_shunt import accounting as a


@pytest.fixture
def ledger(tmp_path):
    db = tmp_path/'host.db'
    c = sqlite3.connect(db)
    c.executescript('''CREATE TABLE session_v2 (id TEXT PRIMARY KEY, parent_id TEXT,
        directory TEXT,time_created INT,cost REAL,tokens_input INT,tokens_output INT,
        tokens_reasoning INT,tokens_cache_read INT,tokens_cache_write INT);
        CREATE TABLE session_message (id TEXT PRIMARY KEY,session_id TEXT,type TEXT,seq INT,data TEXT);''')
    def add(sid, parent=None, directory=None, created=1, usage=True, error=False):
        t = {'input': 20, 'output': 4, 'reasoning': 3, 'cache': {'read': 10, 'write': 0}}
        c.execute('INSERT INTO session_v2 VALUES(?,?,?,?,?,?,?,?,?,?)',
                  (sid,parent,str(directory or tmp_path),created,0,20 if usage else 0,
                   4 if usage else 0,3 if usage else 0,10 if usage else 0,0))
        data={'model':{'providerID':'paid','id':'mini','variant':'low'},'tokens':t if usage else None,
              'error':{'type':'aborted','message':'SECRET'} if error else None, 'reasoning':'PRIVATE',
              'finish':'stop' if usage and not error else None}
        c.execute('INSERT INTO session_message VALUES(?,?,?,?,?)',(sid+'-m',sid,'assistant',1,json.dumps(data)))
        c.commit()
    yield db,add,c
    c.close()


def test_counts_descendants_once_and_never_selects_private_content(tmp_path,ledger):
    db,add,_=ledger
    add('a');add('b','a');add('elsewhere',directory=tmp_path/'other')
    r=a.collect(tmp_path,db=db,session_ids=['a','b'])
    assert r['coverage']=='complete' and r['total_tokens']==74
    assert len(r['requests'])==2 and len(r['sessions'])==2
    assert 'PRIVATE' not in json.dumps(r) and 'SECRET' not in json.dumps(r)
    assert r['actual_billed_usd'] is None and r['estimated_api_cost_usd'] is None


def test_failed_request_is_partial_and_keeps_known_tokens(tmp_path,ledger):
    db,add,_=ledger;add('a');add('b','a',usage=False,error=True)
    r=a.collect(tmp_path,db=db,session_ids=['a'])
    assert r['coverage']=='partial' and r['total_tokens']==37
    assert r['estimated_api_cost_usd'] is None


def test_discrepancy_and_stateless_workers_are_not_complete(tmp_path,ledger):
    db,add,c=ledger;add('a')
    c.execute('UPDATE session_v2 SET tokens_input=21');c.commit()
    r=a.collect(tmp_path,db=db,unmetered=True)
    assert r['coverage']=='partial'
    assert set(r['gaps'])=={'session_message_totals_differ','unmetered_native_worker'}


def test_prices_are_estimates_and_reasoning_is_priced_once(tmp_path,ledger):
    db,add,_=ledger;add('a')
    prices={'as_of':'2026-12-13','source':'test fixture','rates':{'paid/mini':{
        'input':2,'output':10,'cache_read':.1,'cache_write':2.5,'context_limit':100}}}
    r=a.collect(tmp_path,db=db,prices=prices)
    assert r['estimated_api_cost_usd']==pytest.approx(.000111)
    assert r['actual_billed_usd'] is None
    prices['rates']['paid/mini']['context_limit']=10
    assert a.collect(tmp_path,db=db,prices=prices)['estimated_api_cost_usd'] is None


def test_latest_and_explicit_scope_do_not_include_other_runs(tmp_path,ledger):
    db,add,_=ledger;add('a',created=1);add('b',created=2)
    assert a.collect(tmp_path,db=db,latest=True)['sessions'][0]['id']=='b'
    assert len(a.collect(tmp_path,db=db,since_ms=2)['requests'])==1
    r=a.collect(tmp_path,db=db,session_ids=['missing'])
    assert r['coverage']=='partial' and 'missing_requested_sessions' in r['gaps']


def test_unsupported_schema_and_invalid_prices(tmp_path):
    assert a.collect(tmp_path,db=tmp_path/'absent')['coverage']=='unavailable'
    assert not (tmp_path/'absent').exists()
    with pytest.raises(ValueError):a.validate_prices({'rates':{}})


def test_latest_scopes_root_and_detects_native_gap(tmp_path,ledger,monkeypatch):
    db,add,_=ledger;add('root',created=1);add('child','root',created=2)
    from opencode_shunt import paths
    telemetry=tmp_path/'telemetry.jsonl'
    telemetry.write_text(json.dumps({'event':'native-worker','sessionID':'child'})+'\n')
    monkeypatch.setattr(paths,'telemetry_file',lambda:telemetry)
    r=a.collect(tmp_path,db=db,latest=True)
    assert len(r['sessions'])==2 and r['total_tokens']==74
    assert r['coverage']=='partial' and 'unmetered_native_worker' in r['gaps']


def test_in_progress_zero_usage_is_not_a_complete_zero_bill(tmp_path,ledger):
    db,add,c=ledger;add('active')
    c.execute("UPDATE session_message SET data=json_set(data,'$.finish',NULL)");c.commit()
    r=a.collect(tmp_path,db=db)
    assert r['coverage']=='partial' and 'request_not_finished' in r['gaps']
    assert r['estimated_api_cost_usd'] is None
