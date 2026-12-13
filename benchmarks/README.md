# Paid comparison protocol

These scripts make real inference calls using the OpenCode connections on your
machine. They do not collect credentials or save raw model reasoning/transcripts.
Install the development runtime dependencies with `npm ci` first.

```sh
python3 benchmarks/run.py micro --out /tmp/shunt-comparison
python3 benchmarks/run_full.py --out /tmp/shunt-comparison
python3 benchmarks/summarize.py /tmp/shunt-comparison/full
```

The micro stage uses four tasks, three arms and two repetitions (24 attempts),
sequentially. The full stage starts only after all 24 clean micro attempts pass;
it uses 24 tasks and three repetitions (216 attempts) in two sequential shards.
Each shard has a 7.50 USD-equivalent cap, for a 15 USD-equivalent total. The micro
cap is 3 USD equivalent; earlier experiment cost/reservations can be deducted with
`--prior-micro-cost`. Every inference is admitted through a controller-owned budget.
Limits are conservative reservations, not measured charges. Unknown measured cost
uses the reservation and stops that shard. Every real run has a 240-second deadline.

The three arms are native OpenCode `build` with strong OpenAI, native `build` with
economical OpenAI, and Shunt `balanced` with strong planning/expert repair and
an economical executor/reviewer. The native arms retain only budget instrumentation:
Shunt's auto-discovered plugin directory is removed. The harness detects accidental
Shunt loading in the native reference and marks that attempt invalid.

Each attempt starts from a fresh project with the same contract, source and public
acceptance cases. Tests/configuration are frozen and checked for modification.
Acceptance runs again from an external copy after the model finishes. The corpus
contains bounded Python functions for maintenance, refactoring and small utility
projects; it is not representative evidence for large applications. Sixteen tasks
are development cases and eight are held out from tuning. Corpus hashes and protocol
files are written before measurement. Do not edit the corpus inside an existing run.

The output limit is 4096 tokens in every arm. Strong/cheap order rotates over
repetitions. Time starts after project preparation and includes host startup,
execution and accounting; the external acceptance check is outside that timer.
Shunt's own configured checks are part of its execution time. Full-stage timing
is under up to two concurrent experiments; micro timing is sequential. Their
latency distributions should be reported separately.

Tokens include cached input. Prices are explicitly dated, short-context Standard
API equivalents; ChatGPT subscription invoices are not inferred. Input, cached
input, output and reasoning are recorded separately. Unknown coverage is never
reported as zero cost. Retries, failed runs, timeouts and pending reviews remain
in the dataset. Reports include all-attempt completion rates and cost per completed
task, alongside paired successful comparisons. No percentage from this small corpus
is a guarantee for another workload or model configuration.

`comparison.json`, `comparison.csv` and `COMPARATIVA.md` contain the per-exercise
results. Keep earlier invalid instrumentation batches separately and disclose why
they were excluded from performance claims. Never delete them to improve a score.
