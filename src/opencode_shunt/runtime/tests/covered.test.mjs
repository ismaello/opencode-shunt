/**
 * Tests for the record of what a worker already summarised.
 *
 * The failure this guards is quiet and expensive: the orchestrator delegates a
 * read, gets a summary, and then reads the files in full anyway, paying for
 * both. Nothing errors, nothing looks wrong, the bill is simply higher than not
 * delegating at all.
 *
 * Run: node --experimental-strip-types --no-warnings tests/covered.test.mjs
 */

import fs from "node:fs/promises"
import os from "node:os"
import path from "node:path"
const isolated = await fs.mkdtemp(path.join(os.tmpdir(), "shunt-coverage-state-"))
process.env.SHUNT_DATA_DIR = isolated
const { fingerprint, markCovered, prune, wasCovered } = await import("../lib/covered.ts")

let failed = 0
const ok = (name, condition, detail = "") => {
  if (!condition) failed++
  console.log(`${condition ? "ok  " : "FAIL"}  ${name}${detail ? `  (${detail})` : ""}`)
}

const worktree = await fs.mkdtemp(path.join(os.tmpdir(), "covered-"))
const session = `test-${Date.now()}`
await fs.mkdir(path.join(worktree, "app"))
for (const name of ["a", "b", "c"]) await fs.writeFile(path.join(worktree, "app", `${name}.py`), "old content")

ok("nothing is covered before a delegation", !(await wasCovered(session, worktree, "app/a.py")))

await markCovered(session, worktree, ["app/a.py", "app/b.py"])
ok("a summarised file is remembered", await wasCovered(session, worktree, "app/a.py"))
ok("so is the second one", await wasCovered(session, worktree, "app/b.py"))
ok("an untouched file is not", !(await wasCovered(session, worktree, "app/c.py")))

// The tool records what it resolved; the hook asks about whatever the model
// typed. They have to agree, or the check silently never fires.
ok("./ prefix resolves to the same file", await wasCovered(session, worktree, "./app/a.py"))
ok("an absolute path does too", await wasCovered(session, worktree, path.join(worktree, "app/a.py")))

await markCovered(session, worktree, ["app/c.py"])
ok("a later call adds rather than replaces", await wasCovered(session, worktree, "app/a.py"))
ok("and records the new file", await wasCovered(session, worktree, "app/c.py"))

const other = `other-${Date.now()}`
ok("sessions do not leak into each other", !(await wasCovered(other, worktree, "app/a.py")))

// Failing open matters more than bookkeeping: a missing record must allow the
// read, never block it.
ok("no session id means no record", !(await wasCovered("", worktree, "app/a.py")))
await markCovered("", worktree, ["app/a.py"])
ok("and writing without one is a no-op", !(await wasCovered("", worktree, "app/a.py")))

const snapshots = { "app/a.py": fingerprint("old content") }
await fs.writeFile(path.join(worktree, "app/a.py"), "new content")
ok("a changed file is no longer covered", !(await wasCovered(session, worktree, "app/a.py")))
await markCovered(session, worktree, ["app/a.py"], snapshots)
ok("changes during summarization are not marked as covered", !(await wasCovered(session, worktree, "app/a.py")))
await markCovered(session, worktree, ["app/a.py"], undefined, "question A")
ok("a new snapshot is covered", await wasCovered(session, worktree, "app/a.py", "question A"))
ok("different questions are not treated as answered", !(await wasCovered(session, worktree, "app/a.py", "question B")))
const otherRoot = await fs.mkdtemp(path.join(os.tmpdir(), "shunt-other-"))
ok("worktrees do not share relative path records", !(await wasCovered(session, otherRoot, "app/a.py")))
await fs.rm(otherRoot, {recursive:true, force:true})
await new Promise(resolve => setTimeout(resolve, 5))
await prune(0)
ok("pruning clears expired sessions", !(await wasCovered(session, worktree, "app/a.py")))

await fs.rm(worktree, { recursive: true, force: true })

console.log(failed ? `\n${failed} check(s) failed` : "\nall checks passed")
await fs.rm(isolated, { recursive: true, force: true })
process.exit(failed ? 1 : 0)
