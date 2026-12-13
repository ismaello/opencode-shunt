import json
from opencode_shunt import catalog, cli, native_config, modes


def test_modes_reads_actual_project_without_models_or_writes(tmp_path, monkeypatch, capsys):
    native_config.run(tmp_path, orchestrator='paid/architect', light='local/coder',
                      reviewer='paid/checker', repairer='paid/architect')
    capsys.readouterr()
    before = {p.relative_to(tmp_path):p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    def no_discovery(*args, **kwargs):
        raise AssertionError('The usage guide must not start OpenCode/model discovery')
    monkeypatch.setattr(catalog, 'discover', no_discovery)
    assert cli.main(['modes', str(tmp_path)]) == 0
    output = capsys.readouterr().out
    assert 'Empieza el ejecutor: local/coder' in output
    assert 'Planificador paid/architect' in output and 'revisor paid/checker' in output
    assert 'SIN CONFIGURAR' in output and 'están bloqueadas' in output
    after = {p.relative_to(tmp_path):p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    assert after == before


def test_modes_uses_effective_strategy_and_local_verification(tmp_path, capsys):
    d=tmp_path/'.opencode';d.mkdir()
    (d/'shunt.json').write_text(json.dumps({'routing':{'mode':'enforce','strategy':'direct',
        'orchestrator':'paid/coordinator','executor':'local/coder','verification':['wrong'],
        'models':{'plan':'paid/planner','implement':'local/coder','review':'paid/reviewer','repair':'paid/expert'}}}))
    (d/'shunt.local.json').write_text(json.dumps({'routing':{'strategy':'delegated','verification':['python','test suite.py']}}))
    assert modes.run(tmp_path)==0
    text=capsys.readouterr().out
    assert 'Empieza el coordinador: paid/coordinator' in text
    assert 'Empieza el ejecutor:' not in text
    assert "python 'test suite.py'" in text
    assert 'SIN CONFIGURAR' not in text
