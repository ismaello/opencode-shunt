# Shunt 4.3.0

Shunt 4.3 makes economical execution easier to inspect and control. Routine tasks
can finish with an economical model and configured checks; stronger planning and
independent review are requested by the selected policy instead of added to every
task. Existing projects keep their previous behavior until explicitly changed.

## What's new

- **Four work profiles:** fast, balanced, thorough and legacy, with shared Python /
  TypeScript rules and visible decisions.
- **Native usage reports:** `shunt usage`, `status` and `explain` show models, phases,
  input/output/reasoning/cache tokens and explicit accounting gaps. Optional dated
  prices produce API-equivalent estimates, not subscription invoices.
- **Evidence-based repair:** reviewer claims alone no longer trigger another repair.
  Only failing configured checks authorize automatic changes; unresolved findings
  remain pending.
- **Bounded execution:** global time, request, token-reservation and cost-reservation
  limits, output caps and unified CLI/plugin deadlines.
- **Cancellation and recovery:** stop active work, preserve the diff and resume from
  verified checkpoints without blindly repeating implementation.
- **Safer maintenance:** configuration backups, explicit single-model setup, detected
  test-command suggestions and uninstall that preserves user modifications.
- Updated English and Spanish tutorials, a frozen benchmark corpus and reproducible
  comparisons against both strong and economical native OpenCode execution.

## Install or upgrade

Install the attached wheel or npm tarball, then run `shunt setup` for a new project.
For an existing project, run `shunt update` followed by
`npm --prefix .opencode install --ignore-scripts`. Review local conflicts before
using `--force`; backups are retained. Restart an already-open OpenCode session.

```sh
pipx install ./opencode_shunt-4.3.0-py3-none-any.whl
# Alternative: npm install -g ./opencode-shunt-4.3.0.tgz
shunt setup
shunt doctor --models
shunt run --task "Fix the parser" --auto
shunt usage --last
```

Supported validation environment: Linux, OpenCode 2.5.1, Python 3.14 and Node 22.
Declared minimums: Python 3.10, Node 22.18, OpenCode >=2.5.1,<3. Windows and macOS
controlled execution are not supported in this release.

## Interpreting results

The main comparison completed 216/216 attempts: 24 bounded Python exercises,
three alternatives and three repetitions. Shunt used 51.03% fewer tokens and
93.38% less API-equivalent cost than always using the strong model. The economical
native baseline had the lowest total cost; Shunt's extra security phases added
cost and latency without a demonstrated quality advantage in this acceptance
scope. See [the full validation](VALIDATION-4.3.md) before generalizing the result.

Use the accompanying validation report and per-exercise comparison. Small Python
maintenance tasks are a bounded test scope, not a guarantee of savings on large
applications. The economical native baseline distinguishes the benefit of choosing
a cheaper model from the additional behavior provided by Shunt. Failed, interrupted
and unpriced attempts remain visible.

Ordinary chat remains model-driven; the CLI provides ordered phases, protected
acceptance checks, global budgets and recovery. Conservative reservations can stop
before measured usage reaches a configured cap. Stateless native workers have a
known host accounting gap and are reported as partial.
