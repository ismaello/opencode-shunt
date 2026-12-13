# Execution contract in 4.3

Shunt separates model selection from workflow selection. Setup resolves available
models and saves role assignments; it performs no inference. Python and TypeScript
read the same `runtime/policy.json`, with parity tests for profile decisions.

Intent detection uses a small English/Spanish keyword list, including common
negations; it is a transparent heuristic, not language understanding. `--plan`
and `--review` explicitly request those phases. Risk requirements in `balanced`
and mandatory phases in `thorough` still apply even when a prompt asks to omit
them. Use `explain` to inspect the effective decision. `fast` adds independent
review only when requested.

The controlled CLI freezes existing acceptance tests and configuration, takes a
working-file snapshot, records each phase before starting it, and applies this loop:

1. Plan when requested by the effective policy.
2. Implement with the executor.
3. Run the fixed acceptance argv outside the model.
4. Review when the policy requests it, after passing checks.
5. Repair only after a failing configured check, up to the profile's ceiling.

A reviewer cannot promote a suggested command into trusted execution. Findings have
stable IDs tied to source content, severity and evidence state. A registered check
can confirm a failure. Unsupported important claims stop at `review_pending`;
suggestions do not force repairs. Tests define a bounded acceptance scope and are
not a proof of universal correctness.

The controller protects existing tests, configuration and explicit `--protect`
paths. It detects changes after each phase/check and stops, preserving the diff.
It does not undo user files. Large projects currently have a snapshot ceiling of
128 MiB / approximately 20,000 files, excluding generated directories. Run from a
smaller project directory if necessary. Linux process locks prevent concurrent
controlled writers in one project; independent chats are outside that lock.

A controller-owned loopback service admits model transport requests. Workers may
consume reservations but cannot refund them or raise limits through the journal.
Repeated context preparation is not a request. HTTP and WebSocket sends are gated;
output size is limited before generation. Reservations use UTF-8 bytes + maximum
output with retries admitted separately, so they intentionally overestimate actual usage.
Unknown prices/context tiers stop monetary admission. Default time/call limits also
apply without prices. These are execution controls, not a sandbox against malicious
code running with your own OS permissions.

The CLI supplies the effective remaining phase deadline to the plugin, avoiding
conflicting timers. Cancellation stops the phase process group. Resume requires
unchanged configuration, preserves consumed budget and revalidates checkpoints.
`--verify-current` acknowledges changed working files and runs checks again; it
does not reset budgets or accept modified protected tests. A killed controller can
leave a stale lock, which is checked against Linux PID/start-time identity.

Accounting reads only OpenCode 2 session/message metadata, recursively includes
children once, reconciles session totals and records missing usage. No private
reasoning is exported. Complete coverage refers to the observed host ledger, not
an invoice. Stateless native workers have no host usage result and are marked
partial. Price estimates distinguish cached input, output and reasoning, with
explicit source/date/context scope. Output and reasoning are charged once.

Ordinary chat starts with the executor and uses profile decisions as delegation
permissions. It remains model-driven, with per-turn limits and native host
permissions. CLI phase order, snapshots, global reservations and resume do not
apply to ordinary chat. A pure `shunt exact` CLI invocation is inference-free;
asking a model to invoke it still uses a model turn.

Configuration backups and runtime updates preserve user changes. Uninstall removes
only unchanged manifest-owned files and the Shunt registration. Credentials remain
owned by OpenCode. Historical `stats`, `report` and `costs` commands are retained
for old telemetry and explicitly warn that they are not current total usage.
Use `usage`, `status` and `explain` for 4.3.
