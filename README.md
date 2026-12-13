# opencode-shunt

Run mechanical work without a model, everyday implementation with an economical
model, and planning or difficult repairs with a stronger model. Configure roles
per project using the connections already available in OpenCode.

**4.3.0 — Linux, OpenCode 2.5.1 (supported range >=2.5.1,<3), Python 3.10+,
Node 22.18+, npm, Git and ripgrep.** Other operating systems are not validated.
The Python CLI has no runtime dependencies. [Dependency details](docs/DEPENDENCIES.md).

[English tutorial](TUTORIAL.md) · [Guía en español](TUTORIAL.es.md) ·
[Policies and limits](docs/HOW_IT_WORKS.md) · [Distribution](docs/DISTRIBUTION.md) ·
[Release notes](CHANGELOG.md) · [Validation](docs/VALIDATION-4.3.md) ·
[Measured comparison](docs/COMPARATIVA-4.3.es.md)

## Install and configure

Install an attached release package; registry publication is separate:

```sh
pipx install ./opencode_shunt-4.3.0-py3-none-any.whl
# Alternative: npm install -g ./opencode-shunt-4.3.0.tgz
cd your-project
shunt setup
shunt doctor --models
shunt modes
```

Setup detects OpenCode models, offers manual or assisted role selection, suggests
existing test commands and previews the result. It makes no inference calls.
Credentials remain in OpenCode. Catalog visibility does not prove that inference
authentication still works. Restart OpenCode after changing project settings.

## Roles and work profiles

| Role | Used for |
|---|---|
| Planner | Requested planning and risk-triggered planning |
| Executor | Implementation and one bounded repair |
| Reviewer | Independent read-only inspection when the profile requests it |
| Expert repair | A final repair after actual configured-check failures |

Roles may share a model. `shunt setup --manual --strong provider/model --single-model`
explicitly assigns one model to all roles. Assisted recommendations use catalog
metadata and name hints; they are not quality benchmarks.

| Controlled profile | Planning | Review after passing checks | Repair ceiling |
|---|---|---|---|
| `fast` | Explicit request | Explicit request | One economical repair |
| `balanced` | Request or risk signals | Request or risk signals, including changed paths | One economical, then one expert repair |
| `thorough` | Always | Always | One economical, then one expert repair |
| `legacy` | Explicit request | Always | One economical, then one expert repair |

Fresh setup selects `balanced`. Existing projects keep `legacy` unless changed
explicitly. Risk signals are deterministic words/path components, not complete
security analysis. Use `--plan --review` or `thorough` when independent inspection
is required. Profiles are configurable policies; no universal savings percentage
is promised. See the release validation report for measured scope.

```sh
shunt config --verify-command 'npm test' --profile balanced
shunt run --task 'Fix the amount parser' --auto
shunt run --task 'Design and implement the migration' --plan --review --auto
```

`run` starts **new work** and requires an actual acceptance command. In an empty
project, start with ordinary OpenCode chat, create code and tests, then configure
the test command. Test presence alone is not proof of test quality.

OpenCode's `shunt` agent starts chat with the executor. Profile rules gate expert
delegation, but chat remains model-driven: it does not guarantee the CLI's ordered
phases, protected acceptance snapshots, global budget or recovery journal. Use
`shunt run` when those controls matter. `shunt modes` explains the active setup.

## Inspect consumption without starting work

```sh
shunt status
shunt explain
shunt usage --last
shunt usage --chat
shunt usage --all --json
```

`--last` scopes the last controlled run; `--chat` scopes the latest root OpenCode
session and its descendants; `--all` scopes sessions in this project. Reports
include input, output, reasoning and cached tokens by model, completed and failed
phases, and coverage gaps. Cached tokens count as tokens even when cheaper.

Missing usage or prices are **unknown**, never zero. OpenCode stateless native
workers have a known accounting gap, which is marked partial. A dated price file
can produce an **API-equivalent estimate**, not a ChatGPT subscription invoice.
An estimate for one run alone does not demonstrate savings against a baseline.

## Bounded work and recovery

```sh
shunt run --task 'Fix the parser' --timeout 240 --phase-timeout 120 --max-calls 24 --auto
shunt cancel
shunt resume --run last --verify-current --auto
```

The controller bounds active time, model admissions, output and repairs. Optional
`--max-tokens` and `--max-cost-usd` use conservative reservations, with every
retry admitted separately. Reservations may stop work before measured usage reaches the
limit; they are not billed consumption. Monetary limits require explicitly dated
prices. Limits are operational controls, not an isolation boundary against an
adversarial process running as your user.

Only failing **configured checks** authorize automatic repair. Reviewer claims
without verified evidence produce `review_pending`, not another model repair.
Existing tests and Shunt configuration are protected: changes stop the run and
are left on disk for inspection, never silently reverted. Resume rechecks current
files, preserves consumed budgets and does not replay implementation blindly.
Inspect the diff before `--verify-current`. Expired budgets require a new explicit
run. `--auto` respects OpenCode's explicit permission denials; configured checks
are trusted commands executed directly as your user.

```sh
shunt exact --action diff
shunt exact --action search --pattern TODO --path src
shunt exact --action count --path src/app.py
```

These CLI operations make zero inference calls. Asking a model to invoke a tool
inside chat still incurs that model turn.

## Update, remove, develop

`shunt update` refreshes an installed runtime while preserving configuration and
locally modified files. `--check` previews; `--force` backs up explicit conflicts.
Configuration edits retain hashed `.bak` copies. `shunt uninstall --check` previews
removal; uninstall removes unchanged runtime files and registration, preserving
configuration, reports, dependencies and user edits.

```sh
pip install -e '.[dev]'
npm ci
pytest -q
npm run typecheck
python3 scripts/smoke-opencode.py workflow
```

Host smoke tests use a scripted localhost provider without paid inference.
`benchmarks/run.py` is an explicit paid benchmark, not part of ordinary tests.
Private journals live in `.opencode/shunt-runs/`; use `shunt status --json` for
metadata exports. Historic 4.2 demos are evidence of that version only.
