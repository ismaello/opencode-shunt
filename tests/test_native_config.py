import json
import pytest
from opencode_shunt import native_config, installer

def test_native_models_keep_existing_policy_and_need_no_keys():
    shared, local = native_config.build({"writePaths":["test/**"],"allowedProviders":["local","paid"]},{},orchestrator="paid/strong",light="local/small",writer="local/code")
    assert shared["writePaths"] == ["test/**"]
    assert local["routing"]["models"]["plan"] == "paid/strong"
    assert local["profiles"]["native-reader"]["kind"] == "opencode"
    assert "apiKeyEnv" not in local["profiles"]["native-reader"]
    assert shared["economics"]["cacheReadPerMillion"] == 0

def test_disallowed_or_missing_models_fail_before_writing():
    with pytest.raises(ValueError,match="allowedProviders"):
        native_config.build({"allowedProviders":["local"]},{},orchestrator="paid/strong",light="local/small")
    with pytest.raises(ValueError,match="valid orchestrator"):
        native_config.build({},{})

def test_dry_run_does_not_change_config(tmp_path):
    assert native_config.run(tmp_path,dry_run=True,orchestrator="paid/strong",light="local/small") == 0
    assert not (tmp_path/".opencode").exists()

def test_migration_removes_only_known_unmodified_legacy_entrypoints(tmp_path):
    destination=tmp_path/".opencode"
    old=destination/"plugins/shunt.ts"
    old.parent.mkdir(parents=True)
    old.write_text("old runtime")
    (destination/".shunt-manifest.json").write_text(json.dumps({"files":{"plugins/shunt.ts":installer.sha256(old)}}))
    assert installer.install(tmp_path,quiet=True) == 0
    assert not old.exists()
    assert old.with_suffix(".ts.bak").read_text() == "old runtime"
    assert (destination/"plugins/shunt/index.ts").exists()

def test_untracked_legacy_plugin_is_not_silently_removed(tmp_path):
    old=tmp_path/".opencode/plugins/shunt.ts"
    old.parent.mkdir(parents=True)
    old.write_text("my runtime")
    assert installer.install(tmp_path,quiet=True) == 1
    assert old.read_text() == "my runtime"

def test_registration_preserves_jsonc_and_existing_plugins(tmp_path):
    from opencode_shunt.registration import entry_plan, clean_jsonc
    target = tmp_path/"opencode.jsonc"
    target.write_text('{\n // Keep this note\n "plugins": ["other-plugin",],\n "agents": {"build": {"description":"plugins: [not a key]"}},\n}\n')
    path, text, changed = entry_plan(tmp_path)
    assert changed and path == target
    assert '// Keep this note' in text
    assert json.loads(clean_jsonc(text))["plugins"] == ["./plugins/shunt","other-plugin"]
    target.write_text(text)
    assert entry_plan(tmp_path)[2] is False


def test_first_configuration_enables_routing_and_local_cannot_override_mode():
    shared, local = native_config.build({"routing":{"mode":"off"}}, {"routing":{"mode":"off"}}, orchestrator="paid/strong",light="local/small")
    assert shared["routing"]["mode"] == "enforce"
    assert "mode" not in local["routing"]


def test_explicit_provider_policy_preserves_other_controls(tmp_path):
    from opencode_shunt.registration import clean_jsonc
    directory = tmp_path/".opencode"
    directory.mkdir()
    target = directory/"opencode.jsonc"
    target.write_text('{//keep me\n "policies":[{"action":"tool.use","resource":"shell:git push *","effect":"deny"}],"plugins":["existing"]}')
    assert native_config.run(tmp_path,orchestrator="paid/strong",light="local/small",allowed_providers=["local","paid"]) == 0
    text = target.read_text()
    data = json.loads(clean_jsonc(text))
    assert '//keep me' in text
    assert data["plugins"] == ["existing"]
    assert data["policies"][0]["action"] == "tool.use"
    assert data["policies"][1] == {"action":"provider.use","resource":"*","effect":"deny"}
    assert [r["resource"] for r in data["policies"][2:]] == ["local","paid"]


def test_local_provider_policy_cannot_be_widened_implicitly():
    with pytest.raises(ValueError,match="allowedProviders"):
        native_config.build({"allowedProviders":["local","paid"]},{"allowedProviders":["local"]},orchestrator="paid/strong",light="local/small")


def test_direct_executor_and_experts_are_separately_configurable():
    shared, local = native_config.build({}, {}, orchestrator="paid/strong", light="local/fast", writer="local/coder", executor="local/fast", repairer="paid/repair", verify_command="python3 'tests/acceptance suite.py'")
    assert shared["routing"]["strategy"] == "direct"
    assert shared["routing"]["verification"] == ["python3", "tests/acceptance suite.py"]
    assert local["routing"]["executor"] == "local/fast"
    assert local["routing"]["models"]["repair"] == "paid/repair"
    shared, local = native_config.build(shared,local,strategy="delegated",verify_command="")
    assert shared["routing"]["strategy"] == "delegated"
    assert "verification" not in shared["routing"]
    assert local["routing"]["executor"] == "local/fast"


def test_executor_and_repairer_respect_provider_policy():
    for kw in [{"executor":"forbidden/model"}, {"repairer":"forbidden/model"}]:
        with pytest.raises(ValueError,match="allowedProviders"):
            native_config.build({"allowedProviders":["local","paid"]},{},orchestrator="paid/strong",light="local/fast",**kw)
    with pytest.raises(ValueError,match="strategy"):
        native_config.build({}, {}, orchestrator="paid/strong", light="local/fast",strategy="unknown")
