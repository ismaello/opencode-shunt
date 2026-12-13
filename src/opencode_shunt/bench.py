"""Bounded A/B runs. CLI usage is partial accounting, never a total-savings claim."""
from __future__ import annotations
import argparse
import json
import os
import pathlib
import statistics
import subprocess
import sys
import time
from . import paths
from .native_config import read

RESULTS = paths.shunt_data() / "benchmarks.jsonl"


def run_once(repo: str, question: str, enforce: bool, *, model: str, timeout: int = 300) -> dict:
    agent = "shunt" if enforce else "build"
    env = {**os.environ, "SHUNT_MODE": "off", "OPENCODE_DISABLE_AUTOUPDATE": "1"}
    # Volume interception is disabled in both arms: measure role routing separately.
    started = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(["opencode", "run", "--standalone", "--agent", agent,
                               "--model", model, "--format", "json", question],
                              cwd=repo, env=env, capture_output=True, text=True, timeout=timeout)
        stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as error:
        timed_out = True
        stdout = error.stdout or ""
        stderr = error.stderr or ""
        if isinstance(stdout, bytes): stdout = stdout.decode(errors="replace")
        if isinstance(stderr, bytes): stderr = stderr.decode(errors="replace")
        code = 124
    totals = {"input": 0, "output": 0, "reasoning": 0, "cache_write": 0, "cache_read": 0}
    cost, steps, tools, answers = 0.0, 0, [], []
    errors = []
    for line in stdout.splitlines():
        try: event = json.loads(line)
        except json.JSONDecodeError: continue
        part = event.get("part", {})
        if event.get("type") == "step_finish":
            tokens = part.get("tokens", {})
            for key in ("input", "output", "reasoning"): totals[key] += tokens.get(key, 0)
            for key in ("write", "read"): totals[f"cache_{key}"] += tokens.get("cache", {}).get(key, 0)
            cost += part.get("cost", 0) or 0
            steps += 1
        if part.get("tool"): tools.append(part["tool"])
        if event.get("type") == "text" and part.get("text"): answers.append(part["text"])
        if event.get("type") == "error": errors.append(event)
    return {"arm": "shunt" if enforce else "baseline", "agent": agent, "model": model,
            "tokens": totals, "ingested_tokens": totals["input"] + totals["cache_write"] + totals["cache_read"],
            "observed_parent_cost_usd": round(cost, 6), "total_cost_usd": None,
            "accounting_scope": "parent_session_only; excludes child sessions and stateless workers",
            "quality": "not_evaluated", "steps": steps, "tools": sorted(set(tools)),
            "wall_s": round(time.monotonic() - started, 2), "timeout": timed_out,
            "answer": "\n".join(answers), "returncode": code, "errors": errors,
            "stderr": stderr[-1000:]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--name", default="unnamed")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=300, help="maximum seconds per arm")
    parser.add_argument("--model", help="same parent model for both arms; default: configured orchestrator")
    args = parser.parse_args(argv)
    if args.report:
        rows = [json.loads(line) for line in RESULTS.read_text().splitlines() if line] if RESULTS.exists() else []
        if not rows:
            print("No benchmarks recorded."); return 1
        groups = {}
        for row in rows:
            if row.get("accounting_scope") and row.get("returncode") == 0 and not row.get("errors"):
                groups.setdefault((row["name"], row["arm"]), []).append(row)
        print("name | arm | n | median seconds | median parent tokens | observed parent USD")
        for (name, arm), runs in groups.items():
            print(f"{name} | {arm} | {len(runs)} | {statistics.median(r['wall_s'] for r in runs):.2f} | "
                  f"{statistics.median(r['ingested_tokens'] for r in runs):.0f} | "
                  f"{statistics.median(r['observed_parent_cost_usd'] for r in runs):.6f}")
        print("Partial accounting: child/worker costs and quality are missing. No total savings percentage can be inferred.")
        return 0
    if not args.question: parser.error("a question is required unless --report is used")
    if args.repeat <= 0 or args.timeout <= 0: parser.error("repeat and timeout must be positive")
    directory = pathlib.Path(args.repo).resolve() / ".opencode"
    routing = {**read(directory / "shunt.json").get("routing", {}), **read(directory / "shunt.local.json").get("routing", {})}
    model = args.model or routing.get("orchestrator")
    if not model or routing.get("mode") == "off": parser.error("configure and enable Shunt routing first")
    print("Real model calls. Compare read-only questions; use separate disposable checkouts for edits. Total cost and quality need independent verification.", file=sys.stderr)
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    failed = False
    for number in range(1, args.repeat + 1):
        # Alternate order to reduce systematic warm-cache bias.
        for enforce in ((False, True) if number % 2 else (True, False)):
            result = run_once(args.repo, args.question, enforce, model=model, timeout=args.timeout)
            result.update(ts=time.strftime("%FT%T"), name=args.name, question=args.question, round=number)
            with RESULTS.open("a") as handle: handle.write(json.dumps(result) + "\n")
            print(f"{result['arm']}: {result['wall_s']}s; parent tokens={result['ingested_tokens']}; quality unchecked", file=sys.stderr)
            failed |= result["returncode"] != 0 or bool(result["errors"])
    return int(failed)
