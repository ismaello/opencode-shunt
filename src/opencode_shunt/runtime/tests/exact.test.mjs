import assert from "node:assert/strict"
import fs from "node:fs/promises"
import os from "node:os"
import path from "node:path"
import { execFile } from "node:child_process"
import { promisify } from "node:util"
const execFileAsync = promisify(execFile)
import { exact } from "../lib/exact.ts"
const root=await fs.mkdtemp(path.join(os.tmpdir(),"shunt-exact-"))
const signal=new AbortController().signal
try {
 await fs.writeFile(path.join(root,"sample.txt"),"hola\nmundo\nlast")
 const value=JSON.parse(await exact(root,{action:"count",paths:["sample.txt"]},signal))
 assert.equal(value.total.lines,2);assert.equal(value.total.bytes,15)
 assert.match(await exact(root,{action:"search",pattern:"mundo"},signal),/sample.txt:2:mundo/)
 assert.equal(await exact(root,{action:"search",pattern:"absent"},signal),"No matches.")
 await assert.rejects(exact(root,{action:"count",paths:["../"]},signal),/outside/)
 await assert.rejects(exact(root,{action:"search",pattern:"hola"},signal,async(action)=>{if(action==="shell")throw new Error("denied")}),/denied/)
 await execFileAsync("git",["init","-q"],{cwd:root})
 await execFileAsync("git",["add","sample.txt"],{cwd:root})
 await fs.writeFile(path.join(root,"sample.txt"),"new\n")
 const diff=await exact(root,{action:"diff"},signal)
 assert.match(diff,/diff --git/);assert.match(diff,/\+new/)
 await fs.symlink(os.tmpdir(),path.join(root,"outside"))
 await assert.rejects(exact(root,{action:"list",paths:["outside"]},signal),/outside/)
} finally { await fs.rm(root,{recursive:true,force:true}) }
console.log("exact operations, permissions and containment checks passed")
