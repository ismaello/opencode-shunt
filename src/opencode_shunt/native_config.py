"""Configure OpenCode-native models without handling their credentials."""
from __future__ import annotations
import json
import pathlib
import re
import sys
import shlex

MODEL = re.compile(r"^[^/\s]+/[^#\s]+(?:#[^\s]+)?$")
LOCAL_PROVIDERS = {"qengine", "ollama", "lmstudio", "llamacpp", "local"}

def read(path: pathlib.Path) -> dict:
    if not path.exists():
        return {}
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return value


def build(shared: dict, local: dict, *, orchestrator: str | None = None, light: str | None = None,
          writer: str | None = None, planner: str | None = None, reviewer: str | None = None,
          executor: str | None = None, repairer: str | None = None, strategy: str | None = None,
          verify_command: str | None = None, mode: str | None = None, local_providers: list[str] | None = None,
          allowed_providers: list[str] | None = None, context_tokens: int | None = None,
          max_call_seconds: int | None = None, max_tool_seconds: int | None = None,
          max_worker_calls: int | None = None, profile=None, price_file=None, review_check=None,
          max_calls=None, max_tokens=None, max_cost_usd=None, max_output_tokens=None, timeout=None, phase_timeout=None) -> tuple[dict, dict]:
    shared = json.loads(json.dumps(shared))
    local = json.loads(json.dumps(local))
    previous = {**shared.get("routing", {}), **local.get("routing", {})}
    models = {**shared.get("routing", {}).get("models", {}), **local.get("routing", {}).get("models", {})}
    orchestrator = orchestrator or previous.get("orchestrator")
    light = light or models.get("light")
    writer = writer or models.get("implement") or light
    planner = planner or models.get("plan") or orchestrator
    reviewer = reviewer or models.get("review") or orchestrator
    executor = executor or previous.get("executor") or writer
    repairer = repairer or models.get("repair") or reviewer
    selected = {"explore": light, "light": light, "implement": writer, "plan": planner, "review": reviewer, "repair": repairer}
    for name, value in {"orchestrator": orchestrator, "executor": executor, **selected}.items():
        if not isinstance(value, str) or not MODEL.fullmatch(value):
            raise ValueError(f"Supply a valid {name} model as provider/model#variant")
    context_tokens = context_tokens if context_tokens is not None else local.get("profiles", {}).get("native-reader", {}).get("contextTokens", 32768)
    if context_tokens < 4096:
        raise ValueError("context_tokens must be at least 4096")
    if allowed_providers is not None:
        if not allowed_providers or any(not re.fullmatch(r"[A-Za-z0-9_.-]+", p) for p in allowed_providers):
            raise ValueError("allowed providers must be explicit provider IDs, without wildcards")
        shared["allowedProviders"] = list(dict.fromkeys(allowed_providers))
    allowed = shared.get("allowedProviders")
    if local.get("allowedProviders") is not None:
        allowed = [p for p in local["allowedProviders"] if allowed is None or p in allowed]
    if allowed is not None:
        for value in [orchestrator, executor, *selected.values()]:
            if value.split("/", 1)[0] not in allowed:
                raise ValueError(f"{value} is outside allowedProviders; update the explicit project policy first")
    local_ids = set(local_providers) if local_providers is not None else LOCAL_PROVIDERS
    profiles = local.setdefault("profiles", {})
    for name, value in [("native-reader", light), ("native-writer", writer)]:
        profiles[name] = {"kind": "opencode", "model": value, "provider": value.split("/", 1)[0],
                          "local": value.split("/", 1)[0] in local_ids, "contextTokens": context_tokens, "reservedOutputTokens": min(8192, context_tokens // 4)}
    local.update(profile="native-reader", writerProfile="native-writer")
    local["routing"] = {**local.get("routing", {}), "orchestrator": orchestrator, "executor": executor, "models": selected}
    shared["routing"] = {**shared.get("routing", {}), "mode": mode or (previous.get("mode", "enforce") if previous.get("orchestrator") else "enforce")}
    shared["routing"]["strategy"] = strategy or previous.get("strategy", "direct")
    if shared["routing"]["strategy"] not in {"direct", "delegated"}:
        raise ValueError("strategy must be direct or delegated")
    if verify_command is not None:
        if not verify_command.strip():
            shared["routing"].pop("verification", None)
        else:
            argv = shlex.split(verify_command)
            if not argv or any(not arg or "\0" in arg for arg in argv):
                raise ValueError("verify command must contain a valid executable and arguments")
            shared["routing"]["verification"] = argv
        local["routing"].pop("verification", None)
    local["routing"].pop("strategy", None)
    local["routing"].pop("mode", None)
    if shared["routing"]["mode"] not in {"off", "observe", "enforce"}:
        raise ValueError("mode must be off, observe or enforce")
    limits = shared.setdefault("limits", {})
    for key, value in [("maxCallMs", None if max_call_seconds is None else max_call_seconds * 1000),
                       ("maxToolMs", None if max_tool_seconds is None else max_tool_seconds * 1000),
                       ("maxCallsPerTool", max_worker_calls)]:
        if value is not None:
            if value <= 0:
                raise ValueError(f"{key} must be positive")
            limits[key] = value
    # Unpriced/native subscriptions are not a zero-dollar savings claim.
    shared.setdefault("volume", {"mode": "observe", "output": "exact", "minDelegateBytes": 25000})
    economics = shared.setdefault("economics", {})
    for key in ("cacheWritePerMillion", "cacheReadPerMillion", "workerInPerMillion", "workerOutPerMillion"):
        if previous.get("orchestrator") != orchestrator or models.get("light") != light or models.get("implement") != writer:
            economics[key] = 0
        else:
            economics.setdefault(key, 0)
    shared["bulkExempt"] = list(dict.fromkeys([*shared.get("bulkExempt", []), *local_ids, *[ref for ref in (light, writer) if ref != orchestrator]]))
    from . import policy, accounting
    workflow={**shared.get('workflow',{}),**local.get('workflow',{})}
    changes={k:v for k,v in dict(profile=profile,max_calls=max_calls,max_tokens=max_tokens,
        max_cost_usd=max_cost_usd,max_output_tokens=max_output_tokens,timeout=timeout,phase_timeout=phase_timeout).items() if v is not None}
    if changes or review_check:
        workflow.update(changes)
        if review_check:
            checks=workflow.setdefault('review_checks',{})
            for item in review_check:
                name,separator,value=item.partition('=')
                argv=shlex.split(value)
                if not separator or not name.strip() or len(name)>80 or not argv:raise ValueError('Use --review-check NAME=command')
                checks[name]=argv
        shared['workflow']=policy.settings(workflow)
        local.pop('workflow',None)
    if price_file:
        prices=accounting.validate_prices(read(pathlib.Path(price_file)))
        local['accounting']={'prices':prices}
    return shared, local


def run(repo: pathlib.Path, *, dry_run: bool = False, assume_yes: bool = False, **kwargs) -> int:
    directory = repo / ".opencode"
    try:
        shared, local = read(directory / "shunt.json"), read(directory / "shunt.local.json")
        if sys.stdin.isatty() and not assume_yes and not kwargs.get("orchestrator") and not local.get("routing", {}).get("orchestrator"):
            kwargs["orchestrator"] = input("Planning/orchestrator model (provider/model#variant): ").strip()
            kwargs["light"] = input("Economical model for light work (provider/model#variant): ").strip()
            kwargs["writer"] = input("Implementation model (Enter = light model): ").strip() or None
        shared, local = build(shared, local, **kwargs)
        from .registration import provider_policy_plan
        host_policy = provider_policy_plan(directory, shared["allowedProviders"]) if kwargs.get("allowed_providers") is not None else None
    except (ValueError, OSError) as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 1
    if dry_run:
        print(json.dumps({"shared": shared, "local": local, "host_policy": host_policy[1] if host_policy else None}, indent=2))
        return 0
    save(repo, shared, local, host_policy)
    print("Configured native models. Restart OpenCode and select the shunt agent. Existing default agent and credentials are unchanged.")
    return 0


def save(repo: pathlib.Path, shared: dict, local: dict, host_policy=None) -> None:
    import os
    import tempfile
    directory = repo / ".opencode"
    directory.mkdir(parents=True, exist_ok=True)
    values = [(directory / "shunt.json", json.dumps(shared, indent=2) + "\n"),
              (directory / "shunt.local.json", json.dumps(local, indent=2) + "\n")]
    if host_policy:
        values.append(host_policy)
    for target, content in values:
        if target.exists() and target.read_text()!=content:
            import hashlib
            previous=target.read_bytes()
            backup=target.with_name(target.name+'.'+hashlib.sha256(previous).hexdigest()[:12]+'.bak')
            if not backup.exists():
                backup.write_bytes(previous)
                backup.chmod(0o600)
        descriptor, name = tempfile.mkstemp(prefix=".shunt-", suffix=".tmp", dir=directory)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(content)
            os.replace(name, target)
        finally:
            pathlib.Path(name).unlink(missing_ok=True)
    from .installer import update_gitignore
    update_gitignore(directory)
