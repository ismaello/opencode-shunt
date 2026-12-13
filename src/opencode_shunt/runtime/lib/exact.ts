/** Exact operations: argv-only subprocesses, no model, no generated shell code. */
import fs from "node:fs/promises"
import path from "node:path"
import { execFile } from "node:child_process"
import { promisify } from "node:util"
const exec = promisify(execFile)
export type ExactInput = { action: "diff" | "search" | "count" | "list"; paths?: string[]; pattern?: string; staged?: boolean }
export async function exact(root: string, input: ExactInput, signal: AbortSignal, permission: (action: string, resources: string[]) => Promise<void> = async () => {}) {
  const realRoot = await fs.realpath(root)
  const paths = input.paths?.length ? input.paths : ["."]
  if (paths.length > 100) throw new Error("At most 100 paths per exact operation.")
  const resolved: string[] = []
  for (const p of paths) {
    if (p.includes("\0")) throw new Error("Invalid path")
    const absolute = path.resolve(realRoot, p)
    let real: string
    try { real = await fs.realpath(absolute) } catch (error: any) {
      // A deleted tracked path is a valid git diff target.
      if (input.action !== "diff" || error.code !== "ENOENT") throw error
      let parent = path.dirname(absolute)
      while (true) { try { real = path.join(await fs.realpath(parent), path.relative(parent, absolute)); break } catch { const next = path.dirname(parent); if (next === parent) throw error; parent = next } }
    }
    if (real !== realRoot && !real.startsWith(realRoot + path.sep)) throw new Error(`Path outside repository: ${p}`)
    await permission("read", [real])
    resolved.push(path.relative(realRoot, real) || ".")
  }
  if (input.action === "count") {
    const rows = []
    for (const p of resolved) {
      signal.throwIfAborted()
      const target = path.join(realRoot, p)
      const stat = await fs.stat(target)
      if (!stat.isFile() || stat.size > 16 * 1024 * 1024) throw new Error(`count requires files of at most 16 MiB: ${p}`)
      const bytes = await fs.readFile(target)
      // wc -l semantics: number of LF bytes, not an invented trailing line.
      let lines = 0
      for (const byte of bytes) if (byte === 10) lines++
      rows.push({ path: p, bytes: bytes.length, lines })
    }
    return JSON.stringify({ files: rows, total: { files: rows.length, bytes: rows.reduce((n, r) => n + r.bytes, 0), lines: rows.reduce((n, r) => n + r.lines, 0) } }, null, 2)
  }
  let binary: string, args: string[]
  switch (input.action) {
    case "diff": binary = "git"; args = ["--no-pager", "-c", "core.fsmonitor=false", "diff", "--no-ext-diff", "--no-textconv", ...(input.staged ? ["--cached"] : []), "--", ...resolved.map(p => `:(literal)${p === "." ? "" : p}`)]; break
    case "search":
      if (typeof input.pattern !== "string" || !input.pattern.length || input.pattern.length > 2000) throw new Error("search needs a nonempty pattern of at most 2000 characters")
      binary = "rg"; args = ["--fixed-strings", "--line-number", "--no-heading", "--color", "never", "--", input.pattern, ...resolved]; break
    case "list": binary = "rg"; args = ["--files", "--", ...resolved]; break
    default: throw new Error(`Unknown exact operation: ${input.action}`)
  }
  await permission("shell", [[binary, ...args.map(a => JSON.stringify(a))].join(" ")])
  try {
    const result = await exec(binary, args, { cwd: realRoot, signal, timeout: 10_000, maxBuffer: 4 * 1024 * 1024, env: { ...process.env, GIT_PAGER: "cat", PAGER: "cat" } })
    return result.stdout || "No matches or changes."
  } catch (error: any) {
    if (binary === "rg" && error.code === 1) return "No matches."
    if (error.code === "ERR_CHILD_PROCESS_STDIO_MAXBUFFER") throw new Error("Output exceeds 4 MiB; narrow the paths or search. No partial result is reported as complete.")
    throw error
  }
}
