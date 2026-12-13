import assert from "node:assert/strict"
import fs from "node:fs/promises"
import os from "node:os"
import path from "node:path"
import { applyVerified } from "../lib/guards.ts"
import { withExecution, DEFAULT_LIMITS } from "../lib/limits.ts"
const root=await fs.mkdtemp(path.join(os.tmpdir(),"shunt-execution-"))
const target={absolute:path.join(root,"test.py"),displayPath:"test.py"}
const before="VALUE = 1\n", after="VALUE = 2\n", concurrent="VALUE = 3\n"
try {
  await fs.writeFile(target.absolute,before)
  const changed=await withExecution(DEFAULT_LIMITS,new AbortController().signal,{permission:async () => {await fs.writeFile(target.absolute,concurrent)}},() => applyVerified(root,target,before,after))
  assert.equal(changed.kind,"changed-underneath")
  assert.equal(await fs.readFile(target.absolute,"utf8"),concurrent)
  assert.deepEqual(await fs.readdir(root),["test.py"])
  await fs.writeFile(target.absolute,before)
  const controller=new AbortController()
  await assert.rejects(withExecution(DEFAULT_LIMITS,controller.signal,{permission:async () => controller.abort(new Error("cancel validation"))},() => applyVerified(root,target,before,after)),/cancel validation/)
  assert.equal(await fs.readFile(target.absolute,"utf8"),before)
  assert.deepEqual(await fs.readdir(root),["test.py"])
  console.log("Concurrent validation changes and cancellation preserve the target and remove scratch files")
} finally {await fs.rm(root,{recursive:true,force:true})}
