# opencode-shunt

Run mechanical work without an LLM, ordinary implementation with an economical
model, and planning or difficult repairs with a stronger model. Choose three
roles per project, manually or with an assisted setup. OpenCode owns the model
connections and credentials.

**4.2.1 · OpenCode >=2.5.1, <3.** Tested on Linux with OpenCode 2.5.1.
Python 3.10+, Node 22.18+, npm, Git and ripgrep are required. The Python CLI has no
runtime dependencies. The TypeScript plugin pins `@opencode/plugin` 2.5.1 and corrected transitive
versions of glob, minimatch and tar; see [dependency maintenance](docs/DEPENDENCIES.md).

- [Guía en español](TUTORIAL.es.md)
- [English quick start](TUTORIAL.md)
- [Routing and limits](docs/HOW_IT_WORKS.md) · [Cómo funciona](docs/COMO_FUNCIONA.es.md)
- [Share with friends](docs/DISTRIBUTION.md) · [Distribución](docs/DISTRIBUCION.es.md)
- [Release notes](CHANGELOG.md)

## Install this release

Use the wheel supplied with the release; these commands do not assume that this
version has already been published to a registry:

```sh
pipx install ./opencode_shunt-4.2.1-py3-none-any.whl
cd your-project
shunt setup
shunt doctor --models
```

`shunt setup` detects the project's OpenCode catalog, offers **manual** or
**assisted** selection, previews the three assignments, installs the runtime and
its npm dependencies, then saves project configuration. It explains who starts in each way of working
and whether verification is configured. It never makes an
inference call. Existing credentials and the global/default agent are unchanged.
Connect providers in OpenCode before setup. A visible model can still have expired
authentication; catalog checks do not prove that inference works.

The npm launcher bundles the same wheel. Install the supplied local tarball with
`npm install -g ./opencode-shunt-4.2.1.tgz`, then use `shunt setup`.
For source development: `pip install -e '.[dev]'` and `npm ci`.

## Three roles

| Role | Responsibility |
|---|---|
| Planner | Optional planning; the same strong model handles the final repair escalation |
| Executor | Bounded implementation and one focused local repair |
| Reviewer | Independent read-only inspection of requirements, source and documentation |

Tests, search, counts, file lists and diff generation use normal programs.
An LLM interprets their results only when the task needs it. `shunt exact` is the
entirely model-free path; requesting a search in a chat still uses the chat model.

```sh
shunt models
shunt roles
shunt modes
shunt exact --action diff
shunt exact --action search --pattern TODO --path src
```

Assisted setup needs your chosen strong model. It filters enabled text/tool models
and provider policies, uses catalog prices where available, and otherwise labels
an economical-family name as a heuristic. Local means a **loopback endpoint**, not
a provider named `local`. Zero or missing prices remain unknown. The choices stay
fixed until you change them; no model is hired to decide the route.

- `balanced`: prefer a local executor and an economical reviewer from the selected provider.
- `savings`: allow economical reviewer candidates across available providers.
- `speed`: use the economical remote candidate for execution, avoiding unmeasured local latency.

These are selection preferences, not measured speed or quality guarantees. You can
change every proposed role and choose an advertised model variant.

```sh
# Substitute identifiers from YOUR shunt models output.
shunt setup --assisted --strong provider/strong --dry-run --yes
shunt setup --manual --strong provider/strong --executor local/coder \
  --reviewer provider/small --verify-command 'python3 -m unittest discover -s tests' --yes
```

## Choose how to work

**Assigning three roles does not run all three on every request.** Manual/assisted
setup chooses the models. `savings`, `balanced` and `speed` guide that selection;
they do not activate a workflow. Setup prepares **direct chat**. Choose the work
sequence when you start each task:

| Way to work | Who starts and who follows | How to start |
|---|---|---|
| Direct chat | Executor first; planner/reviewer are conditional | Open OpenCode and select `shunt` |
| Implementation with review | Executor → tests → reviewer if tests pass; no initial planner | `shunt run --task "…" --auto` |
| Planning, implementation and review | Planner → executor → tests → reviewer if tests pass | `shunt run --task "…" --plan --auto` |

Use the third form when you want the strong model to plan before implementation.
The sequence can stop early on errors, unavailable models or exhausted budgets.

**Inspect your project's actual models and readiness without running a task:**

```sh
shunt modes
```

In direct chat, the executor may complete an ordinary task entirely by itself.
Explicit planning/review requests permit one corresponding delegation; they do
not guarantee a fixed three-role sequence. Two actual failing `shunt_check` runs
permit one expert repair. There is no automatic complexity assessment that always
asks the strongest model first. The advanced `delegated` strategy starts a
coordinator instead; `shunt modes` reports it accurately if configured, but it
also does not enforce the three-role sequence.

**From an empty directory:** leave the test command unset, start in direct chat,
and create the first implementation and real tests. Once the tests exist,
configure their command. If the project has an `npm test` script, for example:

```sh
shunt config --verify-command 'npm test'
shunt modes
shunt run --task 'Add the specified validation and update the documentation' --plan --auto
```

Without a configured test command, both `run` forms are blocked and direct chat
cannot escalate through failed `shunt_check` runs. Running `npm test` yourself or
seeing the executor say "tests pass" does not configure this mechanism. Restart
OpenCode after changing configuration if an interactive session was already open.

`shunt run` starts **new model work**. It does not retrieve the cost of an earlier
chat. `shunt modes` and `shunt roles` are information-only commands.

The controller executes:

1. Optional strong plan (`--plan`).
2. Economical implementation, followed by deterministic verification.
3. Independent review if verification passes.
4. If needed, one economical repair and another check/review.
5. If still needed, one strong repair and a final check/review.

A reviewer cannot override failed tests. The final strong repair is reviewed too.
A malformed review, expired authentication, timeout or protected-file change ends
the run with a nonzero exit; it never silently counts as success or loops.

`--auto` enables OpenCode's auto-approvable operations. Explicit host denies still
apply. Your configured verification command runs directly as your user, without a
shell wrapper. Run tasks only in projects whose code you intend to execute.

The report is saved under `.opencode/shunt-runs/<run>/report.json`, which setup
adds to the local ignore file. It records roles, phase durations, check output,
structured reviews and available host usage. It does not store raw reasoning or
claim unknown subscription/GPU costs are zero. Test output and findings can contain
project information: inspect reports before sharing them.

## Configuration and limits

- `.opencode/shunt.json`: shared policy, verification command and budgets.
- `.opencode/shunt.local.json`: local role assignments, ignored by Git.
- `.opencode/opencode.json` or existing JSONC: plugin registration.
- `shunt setup --dry-run`: proposal only, no configuration/dependency writes.
- `shunt setup --skip-deps`: use already managed dependencies.
- `shunt config`: advanced flags; see `shunt config --help`.

Setup maps `plan` and `repair` to the strong model; `implement`, `light`, `explore`
and the direct executor to the economical executor; `review` to the reviewer.
Advanced assignments can differ. The workflow uses `routing.models.implement`;
the interactive primary uses `routing.executor`. `shunt roles` displays both.

| Limit | Default |
|---|---:|
| Workflow total deadline | 600 seconds (`--timeout`) |
| Each workflow model phase | 120 seconds (`--phase-timeout`) |
| Implementation phases | 2 maximum |
| Strong repair phases | 1 maximum |
| Reviews | Up to 3, only after passing verification |
| Planning | 0, or 1 with `--plan` |
| Each deterministic verification | 45 seconds |
| Model steps | 24 for executor/implementation; 12 for other roles |
| Provider retries | 1 per model request |

Model step budgets and `routing.maxSubagentMs` apply in addition to the CLI
phase deadline; increasing one limit does not remove another. These bound work,
not dollars: output sizes, model pricing and ancillary host calls still vary.
Concurrent `shunt run` controllers in one project are refused. Existing tests and
routing/config files are fingerprinted; `--protect path` adds other acceptance
files. Changes to protected files stop the controller and remain for inspection.
This detects tampering; it is not an operating-system sandbox or a guarantee of
functional correctness. An external editor should not modify these files mid-run.

Allowed-provider lists can only be narrowed locally. Setup never widens them.
`shunt config --allow-provider ID` is the explicit advanced operation that also
writes native OpenCode `provider.use` policy. Other native policies and JSONC
comments are preserved; higher-level denies still apply.

## Updates, checks and measurement

```sh
pipx install --force ./opencode_shunt-4.2.1-py3-none-any.whl
shunt update
npm --prefix .opencode install --ignore-scripts
shunt doctor --models
```

Updates preserve configuration and locally edited runtime files. A held-back
runtime returns nonzero. Inspect it; `--force` replaces runtime edits with `.bak`
copies. Known V1 entrypoints are backed up and removed during migration. Shunt 4
cannot run on OpenCode 1.

The direct executor reduced OpenAI usage and time in our small previous tests,
but some additional boundary tests revealed quality gaps. The three-role workflow
addresses independent review; there is no evidence that adding a planner is always
cheaper or faster. See [the recorded experiments](docs/BENCHMARK_DIRECT.es.md).
No guaranteed savings percentage or equal-quality claim is made.

Legacy `stats`, `report`, `costs`, `replay` and `bench` remain available. Their
accounting is incomplete for OpenCode 2 children/native workers; do not treat them
as total billing or savings reports. Workflow reports likewise leave total cost
unknown rather than infer a price from a subscription. Native bulk workers expose
no usage through the current text-generation API.

```sh
npm ci
npm run typecheck
pytest -q
python scripts/smoke-opencode.py workflow
python scripts/smoke-opencode.py workflow-repair
```

The smoke scripts use isolated state and a scripted localhost provider, without
paid calls. The release also includes a real three-model run report, separately
identified from simulated integration checks. Windows/macOS have not been
validated end to end; start distribution with the tested Linux setup.

## Upstream references

Checked against the installed 2.5.1 SDK and the official documentation:
[models](https://opencode.ai/docs/models/),
[agents](https://opencode.ai/docs/agents/),
[configuration](https://opencode.ai/docs/config/),
[policies](https://opencode.ai/docs/policies/),
[API](https://opencode.ai/docs/build/api).
The model API is experimental; detection fails visibly if its shape changes.

Shunt's original volume-reduction work was inspired by Spotify's Portal write-up.
Bulk tools remain available in delegated mode. Automatic output compression stays
disabled by default: exact operations do not need a summarizer.
