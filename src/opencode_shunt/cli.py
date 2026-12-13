"""Command line entry point.

Commands are shaped like git's: they run inside a repository and default to the
current directory. There is deliberately no registry of which repositories have
been installed into, which means nothing will tell you that another eight repos
are on an old version. That is the cost of not maintaining a registry, and it
seemed the better trade for a tool people install once per project.
"""

from __future__ import annotations

import argparse
import sys

from . import paths

EPILOG = """First use: shunt setup --assisted --strong provider/model#variant
Choose roles with setup; choose work with --profile fast|balanced|thorough.
  shunt run --task "..." --auto   new work with configured acceptance checks
  shunt usage --last             measured usage of the last controlled run
  shunt usage --chat             latest OpenCode session; no new model work
  shunt status | shunt explain   phases, evidence and routing decisions
  shunt exact --action diff      no inference
Existing projects retain legacy policy until explicitly changed.
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shunt",
        description="Keep bulk work off your expensive model, in any repository.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"opencode-shunt {paths.version()}")
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        child = sub.add_parser(name, help=help_text, description=help_text)
        child.add_argument("repo", nargs="?", default=".", help="repository (default: current directory)")
        return child

    initialise = add("init", "Install the runtime into a repository.")
    initialise.add_argument("--force", action="store_true", help="replace files edited here, keeping .bak copies")
    initialise.add_argument("--check", action="store_true", help="report what would change, write nothing")

    update = add("update", "Update an installed runtime to this package's version.")
    update.add_argument("--force", action="store_true", help="replace files edited here, keeping .bak copies")
    update.add_argument("--check", action="store_true", help="report what would change, write nothing")

    config = add("config", "Advanced role/policy settings; use setup for the three-role wizard.")
    config.add_argument("--yes", action="store_true", help="do not prompt; requires explicit or existing assignments")
    config.add_argument("--dry-run", action="store_true", help="print the configuration, write nothing")

    for name in ("orchestrator", "light", "writer", "planner", "reviewer", "executor", "repairer"):
        config.add_argument(f"--{name}", help="OpenCode model reference: provider/model#variant")
    config.add_argument("--strategy", choices=("direct", "delegated"), help="direct uses an economical executor; delegated uses a coordinator")
    config.add_argument("--verify-command", help="fixed verification command (argv, no shell); empty disables it")
    config.add_argument("--mode", choices=("off", "observe", "enforce"))
    config.add_argument("--local-provider", action="append", dest="local_providers")
    config.add_argument("--allow-provider", action="append", dest="allowed_providers")
    config.add_argument("--context-tokens", type=int)
    config.add_argument("--max-call-seconds", type=int)
    config.add_argument("--max-tool-seconds", type=int)
    config.add_argument("--max-worker-calls", type=int)
    config.add_argument("--profile", choices=("legacy","fast","balanced","thorough"))
    config.add_argument("--price-file", help="dated API-equivalent price JSON; never credentials")
    config.add_argument("--review-check", action="append", help="trusted NAME=command for reviewer findings")
    for flag in ("max-calls","max-tokens","max-output-tokens","timeout","phase-timeout"):
        config.add_argument("--"+flag,type=int)
    config.add_argument("--max-cost-usd",type=float)

    setup = add("setup", "Install and configure three roles manually or with recommendations; no model calls.")
    setup.epilog = "Manual/assisted selects WHO works. Setup prepares direct chat, which starts with the executor. For obligatory planning and review use shunt run --plan --review. Details: shunt modes"
    method = setup.add_mutually_exclusive_group()
    method.add_argument("--manual", action="store_const", const="manual", dest="method")
    method.add_argument("--assisted", action="store_const", const="assisted", dest="method")
    setup.add_argument("--profile", choices=("legacy","fast","balanced","thorough"))
    setup.add_argument("--single-model", action="store_true", help="explicitly use --strong for every role")
    setup.add_argument("--strong", help="planner and expert repair model")
    setup.add_argument("--executor")
    setup.add_argument("--reviewer")
    setup.add_argument("--preference", choices=("savings", "balanced", "speed"), default="balanced")
    setup.add_argument("--verify-command", help="test command as argv, not shell; empty disables")
    setup.add_argument("--dry-run", action="store_true")
    setup.add_argument("--yes", action="store_true")
    setup.add_argument("--skip-deps", action="store_true", help="skip npm installation (offline/managed dependencies)")
    add("roles", "Show model assignments; see modes for when each role participates.")
    add("modes", "Explain ways to work, assigned models and test requirements. No model calls or writes.")
    models = add("models", "Detect available text/tool models without making inference calls.")
    models.add_argument("--json", action="store_true", dest="json_output")
    task = add("run", "Execute with bounded implementation, checks, review and expert repair. Makes model calls.")
    task.add_argument("--task", required=True, help="concrete implementation or repair objective")
    task.add_argument("--plan", action="store_true", help="require the strong planner; profile/risk may also request planning")
    task.epilog = "run starts NEW work; it does not inspect an earlier chat or its cost. Tests must be configured; review depends on profile and task. See: shunt modes"
    task.add_argument("--auto", action="store_true", help="enable OpenCode auto-approvable operations; explicit denies still apply")
    task.add_argument("--timeout", type=int, help="total deadline in seconds")
    task.add_argument("--phase-timeout", type=int)
    task.add_argument("--review",action="store_true")
    task.add_argument("--profile",choices=("legacy","fast","balanced","thorough"))
    task.add_argument("--max-calls",type=int)
    task.add_argument("--max-tokens",type=int)
    task.add_argument("--max-cost-usd",type=float)
    task.add_argument("--protect", action="append", default=[], help="additional file/directory to preserve; existing tests/config are protected automatically")

    for name in ("status","usage","explain"):
        consult = add(name,"Inspect existing execution and native usage; no inference.")
        consult.add_argument("--json",action="store_true",dest="json_output")
        scope=consult.add_mutually_exclusive_group()
        scope.add_argument("--run",dest="run_id")
        scope.add_argument("--last",action="store_true")
        if name=="usage":
            scope.add_argument("--chat",action="store_true")
            scope.add_argument("--all",action="store_true",dest="all_sessions")
    add("cancel","Stop the active controller and preserve working files.")
    resume=add("resume","Recheck a stopped run without repeating completed implementation.")
    resume.add_argument("--run",default="last",dest="run_id")
    resume.add_argument("--verify-current",action="store_true")
    resume.add_argument("--auto",action="store_true")
    uninstall=add("uninstall","Remove unchanged Shunt runtime; preserve configuration and project files.")
    uninstall.add_argument("--check",action="store_true")

    exact = add("exact", "Run diff/search/count/list directly, with no model or API usage.")
    exact.add_argument("--action", choices=("diff", "search", "count", "list"), required=True)
    exact.add_argument("--path", action="append", dest="exact_paths")
    exact.add_argument("--pattern")
    exact.add_argument("--staged", action="store_true")

    doctor = add("doctor", "Check installation and configuration; inference authentication is not verified.")
    doctor.add_argument("--models", action="store_true", help="also validate roles against the live project catalog (no inference)")

    stats = add("stats", "Per-operation savings, from the shunt's own telemetry.")
    stats.add_argument("--since", help="ISO date, e.g. 2026-09-01")
    stats.add_argument("--all-repos", action="store_true", help="every repository, not just this one")

    report = add("report", "Session-level savings, joined against opencode's accounting.")
    report.add_argument("--since", help="ISO date, e.g. 2026-09-01")
    report.add_argument("--all-repos", action="store_true", help="every repository, not just this one")
    report.add_argument("--detail", action="store_true", help="one line per session")

    costs = add("costs", "Write a readable Markdown bill for this repository.")
    costs.add_argument("--out", help="file to write (default: shunt-costs.md in the repository)")
    costs.add_argument("--days", type=int, help="only the last N days")
    costs.add_argument("--all-repos", action="store_true", help="every repository, not just this one")
    costs.add_argument("--stdout", action="store_true", help="print instead of writing a file")

    replay = add("replay", "Re-judge recorded reads against a different threshold. Free.")
    replay.add_argument("--floor", type=int, help="byte threshold to test, instead of the economic one")
    replay.add_argument("--turns", type=int, help="assume content survives this many turns in context")
    replay.add_argument("--all-repos", action="store_true", help="every repository, not just this one")

    bench = add("bench", "A/B the shunt on real questions. Slow and it costs money.")
    bench.add_argument("--question", help="read-only task to compare")
    bench.add_argument("--name", default="unnamed")
    bench.add_argument("--model", help="parent model for both arms")
    bench.add_argument("--timeout", type=int, default=300)
    bench.add_argument("--repeat", type=int, default=1, help="runs per arm; medians are reported")
    bench.add_argument("--report", action="store_true", help="show previous results without running")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 0

    repo = paths.resolve_repo(args.repo)

    if args.command in ("init", "update"):
        from .installer import install

        if args.command == "update" and not (repo / ".opencode").is_dir():
            print(f"nothing installed in {repo}. Run: shunt init")
            return 1
        code = install(repo, check=args.check, force=args.force)
        if code == 0 and args.command == "init" and not args.check:
            local = repo / ".opencode" / paths.LOCAL_CONFIG
            if not local.is_file():
                print("\nNo configuration yet. Run: shunt config")
        return code

    if args.command == "setup":
        from .setup import run
        return run(repo, method=args.method, strong=args.strong, executor=args.executor,
            reviewer=args.reviewer, preference=args.preference, verify_command=args.verify_command,
            dry_run=args.dry_run, assume_yes=args.yes, skip_deps=args.skip_deps,
            profile=args.profile, single_model=args.single_model)
    if args.command == "roles":
        from .setup import show
        return show(repo)
    if args.command == "modes":
        from .modes import run
        return run(repo)
    if args.command == "models":
        from .catalog import run
        return run(repo, json_output=args.json_output)
    if args.command == "run":
        from .workflow import run
        return run(repo, task=args.task, plan=args.plan, auto=args.auto, timeout=args.timeout,
                   phase_timeout=args.phase_timeout, protect=args.protect,review=args.review,
                   profile=args.profile,max_calls=args.max_calls,max_tokens=args.max_tokens,max_cost_usd=args.max_cost_usd)
    if args.command in ("status","usage","explain"):
        from .records import consult
        return consult(repo,args.command,run_id=args.run_id,json_output=args.json_output,
            chat=getattr(args,"chat",False),all_sessions=getattr(args,"all_sessions",False))
    if args.command=="cancel":
        from .records import cancel
        return cancel(repo)
    if args.command=="resume":
        from .controller import run
        return run(repo,resume=args.run_id,verify_current=args.verify_current,auto=args.auto)
    if args.command=="uninstall":
        from .uninstall import run
        return run(repo,check=args.check)
    if args.command == "config":
        if sys.stdin.isatty() and not any(getattr(args, k) for k in ("orchestrator", "light", "writer", "planner", "reviewer", "executor", "repairer", "strategy", "verify_command", "mode", "allowed_providers", "local_providers", "context_tokens", "max_call_seconds", "max_tool_seconds", "max_worker_calls", "yes", "dry_run", "profile", "price_file", "review_check", "max_calls", "max_tokens", "max_cost_usd", "max_output_tokens", "timeout", "phase_timeout")):
            from .setup import run as setup_run
            return setup_run(repo)
        from .native_config import run
        keys = ("orchestrator", "light", "writer", "planner", "reviewer", "executor", "repairer", "strategy", "verify_command", "mode", "local_providers", "allowed_providers", "context_tokens", "max_call_seconds", "max_tool_seconds", "max_worker_calls", "profile", "price_file", "review_check", "max_calls", "max_tokens", "max_cost_usd", "max_output_tokens", "timeout", "phase_timeout")
        return run(repo, assume_yes=args.yes, dry_run=args.dry_run, **{key: getattr(args, key) for key in keys})

    if args.command == "exact":
        import json
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            print("Node 22.18+ is required for exact operations.", file=sys.stderr)
            return 1
        payload = {"action": args.action, "paths": args.exact_paths, "pattern": args.pattern, "staged": args.staged}
        return subprocess.run([node, "--experimental-strip-types", "--no-warnings", str(paths.runtime() / "exact-cli.ts"), str(repo), json.dumps(payload)]).returncode

    if args.command == "doctor":
        from .doctor import run

        return run(repo, check_models=args.models)

    if args.command in ("stats", "report", "costs", "replay"):
        print("Historical accounting: these reports do not include all OpenCode 2 child/native-worker usage; do not treat them as total savings.", file=sys.stderr)

    if args.command == "stats":
        from .stats import main as stats_main

        forwarded = [str(repo)]
        if args.since:
            forwarded += ["--since", args.since]
        if args.all_repos:
            forwarded.append("--all-repos")
        return stats_main(forwarded)

    if args.command == "report":
        from .report import main as report_main

        forwarded = [str(repo)]
        if args.since:
            forwarded += ["--since", args.since]
        if args.all_repos:
            forwarded.append("--all-repos")
        if args.detail:
            forwarded.append("--detail")
        return report_main(forwarded)

    if args.command == "costs":
        from .costs import main as costs_main

        forwarded = [str(repo)]
        if args.out:
            forwarded += ["--out", args.out]
        if args.days:
            forwarded += ["--days", str(args.days)]
        if args.all_repos:
            forwarded.append("--all-repos")
        if args.stdout:
            forwarded.append("--stdout")
        return costs_main(forwarded)

    if args.command == "replay":
        from .replay import main as replay_main

        forwarded = [str(repo)]
        if args.floor:
            forwarded += ["--floor", str(args.floor)]
        if args.turns:
            forwarded += ["--turns", str(args.turns)]
        if args.all_repos:
            forwarded.append("--all-repos")
        return replay_main(forwarded)

    if args.command == "bench":
        from .bench import main as bench_main

        forwarded = ["--repo", str(repo), "--name", args.name, "--timeout", str(args.timeout)]
        if args.question:
            forwarded.append(args.question)
        if args.model:
            forwarded += ["--model", args.model]
        if args.repeat != 1:
            forwarded += ["--repeat", str(args.repeat)]
        if args.report:
            forwarded.append("--report")
        return bench_main(forwarded)

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
