# Shunt 4.3 quick start

1. Install Linux prerequisites: OpenCode >=2.5.1,<3, Python 3.10+, Node 22.18+,
   npm, Git and ripgrep. Connect providers in OpenCode.
2. Install the supplied wheel: `pipx install ./opencode_shunt-4.3.0-py3-none-any.whl`.
   Alternatively use `npm install -g ./opencode-shunt-4.3.0.tgz`.
3. Create or enter a project and run `shunt setup`. Choose roles manually or use
   assisted recommendations. Select a work profile and an existing test command.
   Nothing is inferred during setup. In an empty project leave tests unset.
4. Run `shunt doctor --models`, `shunt roles` and `shunt modes`. Model discovery
   checks availability, not live authentication. Reconnect in OpenCode if needed.
5. For a new project, open `opencode`, select `shunt`, and request initial code and
   meaningful tests. Then configure their command, e.g.
   `shunt config --verify-command 'npm test' --profile balanced`.
6. Run a bounded task: `shunt run --task 'Fix the parser' --auto`. Use `--plan`
   and/or `--review` to require those phases. Use `--profile thorough` for both.
7. Inspect `shunt status`, `shunt explain`, `shunt usage --last`. Inspect previous
   ordinary chat with `shunt usage --chat`. These commands make no model calls.

`balanced` normally uses executor + tests; risk signals can add strong planning
and review. `fast` has one economical repair and no expert repair. `legacy`
retains the old always-review behavior. Existing projects are not silently migrated.
Chat uses the same policy for delegation eligibility, but only CLI execution
controls sequencing, protected tests, global budgets and resume.

For interruptions, use `shunt cancel`, inspect the working diff, then
`shunt resume --run last --verify-current --auto`. Changed configuration or an
expired total budget requires a new run. Unverified reviewer claims remain
`review_pending`; strengthen the acceptance evidence before starting another run.
No automatic rollback is performed.

Optional pricing: create a JSON object with `as_of`, `source`, and `rates`, keyed
by `provider/model` without variant. Each rate contains nonnegative per-million
`input`, `output`, `cache_read`, `cache_write`, plus a positive `context_limit`.
Load with `shunt config --price-file prices.json`. Then a controlled run may use
`--max-cost-usd 1`. Prices apply only within their context scope; estimates are
API equivalents, not subscription charges. Output and reasoning are priced once.

Defaults are 600 active seconds total, 120 seconds per phase, 48 reserved model
attempts and 8192 maximum output tokens per inference. Override with `shunt config`
or per-run flags. Each outgoing model request reserves one attempt; retries need a new admission.
Token/cost reservations use UTF-8 input size and maximum output, so they can be
substantially higher than measured tokens/cost. `shunt usage` shows measured usage.

For reviewer-referenced checks, configure a trusted name beforehand:
`shunt config --review-check 'numbers=python3 test_numbers.py'`.
Model-suggested shell commands never become trusted evidence automatically.

For a model-free operation, run `shunt exact --action diff`. For sharing, use
`shunt status --json`; private journals can contain task text and check output.
Update with `shunt update`; preview removal with `shunt uninstall --check`.

The release source includes `examples/prices.openai-2026-12-13.json` for the two
OpenAI models used in validation. Load that file with `shunt config --price-file`
when using those exact model IDs. Review the dated rates before using them later.
