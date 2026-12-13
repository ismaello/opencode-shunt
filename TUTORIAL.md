# Shunt 4.2 quick start

1. Install OpenCode 2.5.1, Python 3.10+, Node 22.18+, npm, Git and ripgrep. Connect
   your providers through OpenCode. End-to-end validation currently covers Linux.
2. Install the supplied wheel with `pipx install ./opencode_shunt-4.2.1-py3-none-any.whl`.
3. Enter your project and run `shunt setup`. Choose manual or assisted roles, set
   your actual verification command, review the proposal and save it. No model is
   called during setup. Runtime dependencies install through npm with scripts disabled.
4. Run `shunt doctor --models`. This checks catalog visibility, not live inference
   authentication. Use `opencode auth login` if a later request reports expired auth.
5. Run `shunt modes` to see **when** each assigned model participates and whether
   the project has a verification command. This does not run a model.

**Choosing three roles does not run all three on every request.** Manual/assisted
setup selects models; savings/balanced/speed are model-selection preferences.
Setup prepares direct chat. Choose the work sequence for each task:

| Way to work | Sequence | Start with |
|---|---|---|
| Direct chat | Executor first; other roles are conditional | OpenCode, then select `shunt` |
| Implementation with review | Executor → tests → reviewer if tests pass | `shunt run --task "…" --auto` |
| Planning and review | Planner → executor → tests → reviewer if tests pass | `shunt run --task "…" --plan --auto` |

Use the last form to start with your strong planner. In direct chat, a task may
finish entirely on the executor. Explicit planning/review requests permit a
corresponding delegation but do not guarantee the full three-role sequence.

From an empty project, leave verification unset and create the initial code and
real tests in direct chat. Then configure their actual command, for example
`shunt config --verify-command 'npm test'` if the project has that test script.
Both `run` forms require verification; direct chat's failed-check escalation also
needs it. Running tests yourself does not configure `shunt_check`. Restart an
already-open OpenCode session after changing configuration.

`shunt run` starts a **new task**; it does not inspect the cost of an earlier chat.

The controller allows one economical repair, then one expert repair, checking and
reviewing again after each. It exits nonzero on incomplete work, malformed review,
protected-file edits or timeouts. `--auto` respects explicit OpenCode denies; the
configured test command runs directly as your user. Review the working diff before
committing or restarting an interrupted task.

Use `shunt exact` for entirely model-free diff/search/count/list operations. Use
`shunt roles` to inspect assignments and `shunt setup --dry-run` to preview changes.
Reports live in `.opencode/shunt-runs/`; inspect them before sharing project data.

See the [README](README.md) for role mappings, limits and accounting caveats, or
[the Spanish tutorial](TUTORIAL.es.md) for a detailed walkthrough.
