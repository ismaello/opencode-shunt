import json
from types import SimpleNamespace
from opencode_shunt import bench, cli


def test_benchmark_accounts_only_for_observed_parent(monkeypatch, tmp_path):
    seen = []
    def run(argv, **kwargs):
        seen.append((argv, kwargs))
        return SimpleNamespace(returncode=0,stderr="",stdout=json.dumps({"type":"step_finish","part":{"cost":0,"tokens":{"input":10,"output":2,"cache":{"write":3,"read":5}}}}))
    monkeypatch.setattr(bench.subprocess,"run",run)
    result=bench.run_once(str(tmp_path),"Count",True,model="paid/model",timeout=5)
    assert result["ingested_tokens"] == 18
    assert result["total_cost_usd"] is None
    assert result["quality"] == "not_evaluated"
    assert "--auto" not in seen[0][0]
    assert seen[0][1]["timeout"] == 5


def test_cli_forwards_question_and_repository(monkeypatch,tmp_path):
    forwarded=[]
    monkeypatch.setattr(bench,"main",lambda args: forwarded.extend(args) or 0)
    assert cli.main(["bench",str(tmp_path),"--question","Explain the parser","--timeout","10"]) == 0
    assert forwarded[:2] == ["--repo",str(tmp_path)]
    assert "Explain the parser" in forwarded
