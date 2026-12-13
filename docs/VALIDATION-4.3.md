# Shunt 4.3 validation and release scope

Date: 2026-12-13. This report closes the implementation plan for Linux and the
documented execution contract. It does not certify every model, operating system,
repository size or future OpenCode version. The complete results accompany the
release archive; [the Spanish comparison](COMPARATIVA-4.3.es.md) presents every
exercise and both native baselines.

## Product checks

| Check | Result | Evidence in the release archive |
|---|---|---|
| Python tests, including TypeScript runtime suites | 223 passed, none skipped | `validation/final-checks.json`, source tests |
| TypeScript against the pinned OpenCode SDK | Passed | `validation/final-checks.json` |
| Actual OpenCode host with simulated local providers | 19/19 scenarios passed | `validation/host-tests-final.json` |
| Python 3.10 syntax compatibility | All source parsed | `validation/static-checks.json` |
| Current documentation links | Local targets exist | `validation/static-checks.json` |
| Fresh wheel and npm installations | Passed | `validation/packages/result.json` |
| Upgrade from 4.2.1, repeated update | Config preserved; legacy policy retained | `validation/packages/result.json` |
| Setup, model catalog, doctor, exact operation and uninstall | Passed using packaged CLI | `validation/packages/result.json` |
| Installed runtime dependency audit | 0 reported vulnerabilities | `validation/packages/dependency-audit.json` |

The wheel audit compares every packaged source/runtime file byte-for-byte with
the final source. The npm launcher is tested with a fresh private environment;
its embedded wheel has the same version. Package smoke checks query the actual
OpenCode catalog but do not perform inference.

The host scenarios cover exact tools, light and planning routes, provider denial,
native-worker accounting gaps, retries, stalled output, direct checks and
escalation, controlled implementation and repair, request/cost budgets, phase
timeouts, authentication failure, unsupported review claims, cancellation and
resumption, the CLI/plugin deadline override, and uninstall. No paid providers
are used by those fixtures. The cancel/resume scenario restarts an interrupted
required plan before implementation.

Unit regressions cover missing/interrupted usage, deduplication and descendants,
price validation, budget ownership, output limits, protected files, concurrent
controllers, changed checkpoints, fabricated review evidence, old reports and
Python/TypeScript decision parity. Passing tests establishes these contracts;
it is not a claim that arbitrary model-generated code is correct.

The tested environment is Linux, OpenCode 2.5.1, Python 3.14.4 and Node 22.23.5.
Python 3.10 is the declared syntax minimum; the broader Python runtime matrix is
configured in CI but was not executed locally. Windows and macOS controlled
execution are not supported. The existing user changes to CI and `.gitignore`
were preserved.

## Paid experiment

The main matrix contains **24 exercises × 3 arms × 3 repetitions = 216 attempts**.
Every arm completed 72/72 with fixed acceptance tests and unchanged protected
files. All 216 have complete, priced host usage. Sixteen exercises were development
cases; eight were held out. The corpus was frozen before measurement.

| Arm | Total API-equivalent USD | Total tokens, including cache | Median seconds | p90 seconds |
|---|---:|---:|---:|---:|
| Native OpenCode, Sol high | 2.772719 | 2,890,281 | 25.79 | 36.23 |
| Native OpenCode, Luna low | 0.091452 | 2,065,165 | 14.60 | 19.53 |
| Shunt balanced, Sol high + Luna low | 0.183641 | 1,415,236 | 13.62 | 26.16 |

Against always using the strong model, total equivalent cost fell **93.38%** and
total tokens fell **51.03%**. The strongest per-exercise median cost reduction was
**98.19%**; the weakest was **50.11%**. These are measurements of small bounded
Python functions, not a forecast for complete applications.

**Native Luna was cheaper overall than Shunt.** Shunt's total cost was 100.81%
higher, despite 31.47% fewer tokens and a 6.71% faster median. Its p90 latency was
worse. The two security exercises activated strong planning and independent
review; both were slower with Shunt than with the strong native baseline. One
exercise also required a configured-check repair. All three arms passed the same
acceptance scope, so this corpus does not demonstrate a quality benefit from the
additional security phases. Do not market the strong-model comparison as proof
that orchestration always beats selecting a cheap model directly.

The predeclared paired-performance gates, calculated across all 72 successful
pairs, were met:

| Gate | Target | Observed |
|---|---:|---:|
| Median cost reduction versus strong native | >=25% | 97.01% |
| Median time penalty versus strong native | <=10% | -44.63% |
| p90 time penalty versus strong native | <=20% | -11.86% |
| Median cost overhead versus cheap native | <=10% | -5.13% |
| Median time overhead versus cheap native | <=10% | -4.06% |

Negative overhead means a reduction. Paired medians and aggregate totals answer
different questions: the cheap-reference median hides a small number of expensive
cases. Its paired p90 time penalty was **78.90%**, so those tail costs must remain
visible alongside the gates. The gates are not confidence intervals and three
repetitions per exercise do not establish universal performance.

## Measurement and traceability

- Model references: `openai/gpt-6.2-sol#high` and `openai/gpt-6-luna#low`.
  Shunt uses the strong model for planning/expert repair and the economical one
  for implementation/review. Only risk or an explicit request adds extra phases.
- The native arms use OpenCode `build` with budget instrumentation only. Shunt's
  auto-discovered plugin directory is absent. Agent/context differences are part
  of the measured system and prevent attributing every saved token to routing.
- Fresh projects share initial code, contracts and public acceptance cases. A
  separate external copy runs acceptance after the model finishes; tests and
  configuration are checked for changes.
- The full matrix rotates arm order and runs two sequential shards concurrently,
  at most two experiments at a time. Timing starts after project preparation and
  includes host startup, model work, internal Shunt checks and accounting. External
  acceptance is outside the timer. Sequential micro results are reported separately.
- Each run has a 240-second deadline and 4096-token output limit. The experiment
  budgets are 3 USD equivalent for calibration/micro and 15 for the full matrix.
  Reservations deliberately exceed expected usage and are not invoices.
- Native session/message metadata is reconciled with per-session totals and
  transport admissions. Descendants are counted once. Cached input, uncached
  input, output and reasoning are separate; output/reasoning is priced once.
- Prices come from the dated configuration in
  `examples/prices.openai-2026-12-13.json`, with sources and context scope.
  API-equivalent estimates are not ChatGPT subscription charges. Actual billed
  cost remains unknown.
- The source and corpus hashes were frozen in the protocol. Final changes to
  accounting diagnostics, phase attribution, installation/diagnostic messages
  and explicit English/Spanish intent handling were checked after the main run.
  All 24 corpus tasks retain identical plan/review/repair/expert decisions. Final
  host checks and package audits cover the distributed source.

Earlier instrumentation experiments remain available under separately labelled
directories. The first 20 attempts used faulty admission instrumentation or an
accidentally auto-loaded baseline plugin; one was interrupted during correction.
They are excluded from savings claims, not deleted. A subsequent 24-attempt micro
batch passed acceptance and its observed tokens reconciled, but reservations were
double-counted. It is also excluded from release performance claims. The final
transport gate reserves only on actual HTTP/WebSocket transmission. The full
216-attempt matrix has one admission per recorded request. The final-source release
micro repeat completed **24/24**, with complete usage and one admission per request.
All **240 release-validation attempts** reconcile with the host's token totals,
dated prices, transport admissions and expected model variants. There are zero
reconciliation mismatches. The 44 historical attempts are retained separately;
the release includes 284 attempt records in total.

The main matrix consumed 3.047812 USD equivalent; the final micro repeat consumed
0.353003 USD equivalent. Including earlier calibration costs/reservations, the
micro budget used 1.005208 of its 3 USD equivalent and the full matrix used
3.047812 of 15. The combined conservative experiment amount is 4.053019 USD
equivalent, not an actual subscription invoice. See `validation/closure.json`.

The release exports only usage metadata, generated application files, fixed corpus
and reports. It does not export the OpenCode database, credentials, private model
reasoning, full transcripts or private controller journals.

## Roadmap closure

| Block | Status and scope |
|---|---|
| 0 — Baseline and regressions | Preserved 4.2.1 baseline and existing changes; regressions cover false reviews, conflicting timers and failed-phase metadata. |
| 1 — Accounting and diagnosis | Native ledger adapter, explicit coverage, per-phase attribution and read-only `usage/status/explain`; host totals reconciled. |
| 2 — Controller and recovery | Bounded states, global reservations/deadlines, cancellation, checkpoint validation and protected files; unit and real-host failure tests passed. |
| 3 — Review evidence | Only configured failing checks authorize automatic repair; unsupported important findings remain pending; model-proposed commands are not executed as trusted checks. |
| 4 — Work policies | Shared fast/balanced/thorough/legacy decisions, explicit roles and provider controls; parity tests passed. Performance evidence is limited to balanced with this model pair. |
| 5 — Context and latency | Bounded handoffs and omitted unnecessary phases measured in the full matrix. No speculative reuse of test results or unsafe continuation optimization was added. |
| 6 — Installation and docs | Manual/assisted setup, visible profiles, backups, legacy-preserving migration, safe uninstall and bilingual tutorials; clean artifact verification is attached. |
| 7 — Validation and release | Main matrix complete, all attempts retained, both native baselines reported, packages and checksums prepared; publication remains separate. |

The paid corpus is deliberately narrower than every scenario mentioned in the
original plan: incomplete requirements, provider failures and recovery are covered
by deterministic and host fixtures rather than paid performance comparisons.
Large applications, other model pairs and profiles, mixed local/remote providers
and other platforms are not announced as performance-validated here.

Remaining documented limits include keyword-based risk/intent detection,
conservative early budget stops, a 128 MiB / approximately 20,000-file snapshot
ceiling, and a host accounting gap for stateless native workers. Ordinary chat is
model-driven and does not inherit the CLI's ordered phases, global budgets,
snapshots or recovery. These boundaries appear in the tutorials and execution
contract. There is no known critical or severe defect within the tested contract;
that statement is not a promise of future bug-free operation or universal savings.
