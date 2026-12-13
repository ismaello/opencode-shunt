/** Coverage is evidence for one snapshot, never a permanent property of a path. */
import fs from "node:fs/promises"
import path from "node:path"
import { createHash, randomUUID } from "node:crypto"
import { DATA_DIR } from "./state.ts"
const STATE_DIR = path.join(DATA_DIR, "covered")
export function fingerprint(text: string | Buffer): string { return createHash("sha256").update(text).digest("hex") }
function stateFile(sessionID: string, worktree: string): string {
  return path.join(STATE_DIR, `${fingerprint(`${sessionID}\0${path.resolve(worktree)}`)}.json`)
}
function key(worktree: string, filePath: string): string { return path.relative(worktree, path.resolve(worktree, filePath)) }
type RecordFile = { hash: string; question?: string }
async function read(file: string): Promise<Record<string, RecordFile>> {
  try { const data = JSON.parse(await fs.readFile(file, "utf8")); return data.version === 2 ? data.files : {} } catch { return {} }
}
const locks = new Map<string, Promise<void>>()
export async function markCovered(sessionID: string, worktree: string, filePaths: string[], snapshots?: Record<string, string>, question?: string): Promise<void> {
  if (!sessionID || !filePaths.length) return
  const file = stateFile(sessionID, worktree)
  const pending = (locks.get(file) ?? Promise.resolve()).then(async () => {
    const records = await read(file)
    for (const filePath of filePaths) {
      try {
        const relative = key(worktree, filePath)
        const current = fingerprint(await fs.readFile(path.resolve(worktree, filePath)))
        const analysed = snapshots?.[relative] ?? current
        if (analysed !== current) { delete records[relative]; continue }
        records[relative] = { hash: analysed, ...(question ? { question } : {}) }
      } catch { delete records[key(worktree, filePath)] }
    }
    await fs.mkdir(STATE_DIR, { recursive: true })
    const temporary = `${file}.${randomUUID()}.tmp`
    try {
      await fs.writeFile(temporary, JSON.stringify({ version: 2, at: Date.now(), files: records }))
      await fs.rename(temporary, file)
    } finally { await fs.rm(temporary, { force: true }) }
  }).catch(() => { /* Coverage must never break a successful read. */ })
  locks.set(file, pending)
  await pending
  if (locks.get(file) === pending) locks.delete(file)
}
export async function wasCovered(sessionID: string, worktree: string, filePath: string, question?: string): Promise<boolean> {
  if (!sessionID) return false
  try {
    const record = (await read(stateFile(sessionID, worktree)))[key(worktree, filePath)]
    return !!record && (!question || record.question === question) && record.hash === fingerprint(await fs.readFile(path.resolve(worktree, filePath)))
  } catch { return false }
}
export async function prune(maxAgeMs = 24 * 60 * 60 * 1000): Promise<void> {
  try {
    for (const name of await fs.readdir(STATE_DIR)) {
      if (!/^[a-f0-9]{64}\.json$/.test(name)) continue
      const file = path.join(STATE_DIR, name)
      if (Date.now() - (await fs.stat(file)).mtimeMs > maxAgeMs) await fs.rm(file, { force: true })
    }
  } catch { /* Best effort maintenance inside this module's state directory. */ }
}
