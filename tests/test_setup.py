import json
import pytest
from opencode_shunt import catalog, setup, native_config, installer

@pytest.fixture
def candidates(monkeypatch):
    candidates=[catalog.Model('paid/strong','Strong',False,100000),catalog.Model('paid/mini','Mini',False,100000,economy_hint=True),catalog.Model('local/fast','Local',True,65536)]
    monkeypatch.setattr(catalog,'discover',lambda repo:candidates)
    return candidates


def test_assisted_dry_run_never_installs_or_writes(tmp_path,candidates,monkeypatch):
    monkeypatch.setattr(installer,'install',lambda *a,**kw:pytest.fail('must not install'))
    assert setup.run(tmp_path,method='assisted',strong='paid/strong',dry_run=True,assume_yes=True)==0
    assert list(tmp_path.iterdir())==[]


def test_manual_setup_maps_visible_roles_preserves_policy(tmp_path,candidates):
    d=tmp_path/'.opencode';d.mkdir()
    (d/'shunt.json').write_text(json.dumps({'allowedProviders':['paid','local'],'routing':{'verification':['python','test.py']},'writePaths':['src/**']}))
    assert setup.run(tmp_path,method='manual',strong='paid/strong',executor='local/fast',reviewer='paid/mini',skip_deps=True,assume_yes=True)==0
    s,l,r=setup.assignments(tmp_path)
    assert r['models']['plan']==r['models']['repair']=='paid/strong'
    assert r['executor']==r['models']['implement']==r['models']['light']=='local/fast'
    assert r['models']['review']=='paid/mini'
    assert r['verification']==['python','test.py']
    assert s['allowedProviders']==['paid','local'] and s['writePaths']==['src/**']
    assert l['profiles']['native-reader']['contextTokens']==65536


def test_missing_or_unavailable_manual_selection_no_writes(tmp_path,candidates):
    assert setup.run(tmp_path,method='manual',strong='paid/strong',executor='missing/m',reviewer='paid/mini',assume_yes=True)==1
    assert not (tmp_path/'.opencode').exists()


def test_noninteractive_has_no_surprise_selection(tmp_path,candidates):
    assert setup.run(tmp_path,assume_yes=True)==1
    assert not (tmp_path/'.opencode').exists()


def test_cancel_wizard_before_install(tmp_path,candidates,monkeypatch):
    monkeypatch.setattr('sys.stdin.isatty',lambda:True)
    responses=iter(['balanced','n'])
    monkeypatch.setattr('builtins.input',lambda _:next(responses))
    assert setup.run(tmp_path,method='manual',strong='paid/strong',executor='local/fast',reviewer='paid/mini',verify_command='python test.py')==0
    assert not (tmp_path/'.opencode').exists()


def test_config_change_keeps_context_budget():
    s,l=native_config.build({},{},orchestrator='paid/strong',light='local/fast',context_tokens=131072)
    s,l=native_config.build(s,l,verify_command='python test.py')
    assert l['profiles']['native-reader']['contextTokens']==131072


def test_model_picker_filters_large_catalog_without_guessing(monkeypatch, capsys):
    options=[f"provider/model-{i}" for i in range(40)]
    answers=iter(['model-37','38'])
    monkeypatch.setattr('builtins.input',lambda _:next(answers))
    assert setup.choose('Model',options)=='provider/model-37'
    assert '40 opciones' in capsys.readouterr().out


def test_fresh_setup_defaults_balanced_and_update_preserves_legacy(tmp_path,candidates):
    assert setup.run(tmp_path,method='manual',strong='paid/strong',single_model=True,assume_yes=True,skip_deps=True)==0
    assert setup.assignments(tmp_path)[0]['workflow']['profile']=='balanced'
    shared=tmp_path/'.opencode/shunt.json';data=json.loads(shared.read_text());data.pop('workflow');shared.write_text(json.dumps(data))
    assert setup.run(tmp_path,method='manual',strong='paid/strong',single_model=True,assume_yes=True,skip_deps=True)==0
    assert 'workflow' not in setup.assignments(tmp_path)[0]


def test_detected_commands_are_only_suggestions(tmp_path):
    (tmp_path/'package.json').write_text('{"scripts":{"test":"node --test"}}')
    assert setup.detected_checks(tmp_path)==['npm test']
    (tmp_path/'package.json').write_text('{"scripts":{"test":"echo no test specified; exit 1"}}')
    assert setup.detected_checks(tmp_path)==[]
