# How Shunt 4.2 works

Setup assigns models and prepares direct chat. Choose the sequence per task:
chat starts with the executor; `shunt run` adds verification and independent review;
`shunt run --plan` starts with the planner too. Manual/assisted and savings/balanced/
speed control model selection, not activation. Use `shunt modes` to inspect the
project-specific explanation and verification prerequisites without running a model.
A direct-chat task can complete entirely on the executor. There is no automatic
requirement to consult the strong planner first.

Catalog detection starts a temporary loopback OpenCode server, reads sanitized
model metadata and provider policies, and stops it afterward. No inference or
credential-file access occurs. Suggestions use enabled text/tool capabilities,
context size, endpoint locality and known prices. Economical-family names are
explicitly labeled hints when prices are unknown. Unknown/zero prices are never
reported as free. Assignment choices are stored per project, not continuously changed.

The interactive `shunt` agent uses an economical executor. Direct mode permits one
expert dispatch per turn: explicit planning/review, or repair after two failed
configured checks. Existing tools and host permission checks apply.

`shunt run` instead controls a fixed sequence: optional planning, implementation,
verification and review. Failure allows one economical repair and then one expert
repair. Every repair is followed by verification and, if it passes, independent
review. Invalid review output and authentication/time failures stop the run. A
favorable reviewer cannot override failing tests. Planner/reviewer tools are
read-only; recursive delegation is unavailable to workflow roles.

Existing tests/configuration are fingerprinted; changes stop execution and remain
for inspection. Additional acceptance paths can be supplied with `--protect`.
This is tamper detection, not an OS sandbox or proof of correctness. A good test
command and an adequate reviewer are still necessary.

The report records phase models, time, verification output, structured reviews and
available host usage. Ancillary usage can be missing. Total cost remains unknown
for unpriced/subscription/local inference. Bounds are on steps, phases and elapsed
time, not money. See [README](../README.md) for the exact defaults and commands.
