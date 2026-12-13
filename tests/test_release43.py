import json
from opencode_shunt import cli, installer, native_config, uninstall, records


def test_configuration_backup_and_profile_migration(tmp_path):
    assert native_config.run(tmp_path,orchestrator='p/strong',light='p/cheap')==0
    shared=tmp_path/'.opencode/shunt.json';before=shared.read_bytes()
    assert 'workflow' not in json.loads(before)
    assert cli.main(['config',str(tmp_path),'--profile','balanced','--max-calls','12','--review-check','numbers=python3 test_numbers.py','--yes'])==0
    value=json.loads(shared.read_text())['workflow']
    assert value['profile']=='balanced' and value['max_calls']==12
    assert value['review_checks']['numbers']==['python3','test_numbers.py']
    assert any(p.read_bytes()==before for p in shared.parent.glob('shunt.json.*.bak'))
    assert '*.bak' in (shared.parent/'.gitignore').read_text().splitlines()
    backups=list(shared.parent.glob('*.bak'))
    assert cli.main(['config',str(tmp_path),'--profile','balanced','--yes'])==0
    assert list(shared.parent.glob('*.bak'))==backups


def test_uninstall_preserves_user_files_and_other_plugins(tmp_path):
    installer.install(tmp_path,quiet=True)
    root=tmp_path/'.opencode'
    entry=root/'opencode.json'
    entry.write_text('{"plugins":["other", "./plugins/shunt"], "custom":true}')
    edited=root/'lib/policy.ts';edited.write_text('// user edit')
    plugin=root/'plugins/shunt/index.ts';plugin.write_text('// user plugin edit')
    config=(root/'shunt.json').read_bytes()
    assert uninstall.run(tmp_path,check=True)==0
    assert (root/'plugins/shunt/index.ts').exists()
    assert uninstall.run(tmp_path)==0
    assert json.loads(entry.read_text())=={'plugins':['other'],'custom':True}
    assert edited.read_text()=='// user edit' and (root/'shunt.json').read_bytes()==config
    assert not (root/'plugins/shunt/index.ts').exists()
    assert (root/'shunt-uninstalled-backup/plugins/shunt/index.ts').read_text()=='// user plugin edit'


def test_public_export_does_not_include_prompts_or_model_answers():
    private={'task':'secret','context':{'plan':'secret'},'reviews':[{'evidence':'secret'}],
        'phases':[{'role':'implement','model':'p/m','answer':'secret'}],
        'checks':[{'exit_code':0,'output':'secret'}], 'status':'passed'}
    assert 'secret' not in json.dumps(records.public_report(private))


def test_consult_does_not_start_work(tmp_path,capsys):
    folder=tmp_path/'.opencode/shunt-runs/r1'
    records.write(folder/'report.json',{'id':'r1','status':'passed','phases':[],
        'usage':{'coverage':'partial','total_tokens':20,'estimated_api_cost_usd':None}})
    assert cli.main(['usage',str(tmp_path),'--last'])==0
    assert '20' in capsys.readouterr().out
    assert cli.main(['status',str(tmp_path),'--json'])==0
    assert json.loads(capsys.readouterr().out)['status']=='passed'


def test_phase_usage_counts_children_once_and_keeps_unknown_prices():
    from opencode_shunt import accounting
    def request(sid,price):return {'session_id':sid,'tokens':{**accounting.empty_tokens(),'input':10},'estimated_api_cost_usd':price}
    report={'phases':[{'session_ids':['parent','child']},{'session_ids':['review']}]}
    usage={'coverage':'complete','sessions':[{'id':'parent','parent_id':None},{'id':'child','parent_id':'parent'},{'id':'review','parent_id':None}],
        'requests':[request('parent',.1),request('child',.2),request('review',None)]}
    records.attribute_phases(report,usage)
    assert report['phases'][0]['usage']['total_tokens']==20
    assert round(report['phases'][0]['usage']['estimated_api_cost_usd'],6)==.3
    assert report['phases'][1]['usage']['estimated_api_cost_usd'] is None
    assert 'usage' in records.public_report(report)['phases'][0]


def test_old_run_status_is_readable_without_new_phase_fields(tmp_path,capsys):
    records.write(tmp_path/'.opencode/shunt-runs/old/report.json',{'status':'passed',
        'phases':[{'role':'implement','model':'p/m','seconds':1,'session_ids':['old-session']}]})
    assert cli.main(['status',str(tmp_path)])==0
    assert 'recorded' in capsys.readouterr().out
