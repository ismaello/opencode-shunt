import assert from "node:assert/strict"
import fs from "node:fs/promises"
import os from "node:os"
import path from "node:path"
import { loadConfig, providerOf, resolveProfile, callWorker } from "../lib/worker.ts"
import { loadLimits, withExecution } from "../lib/limits.ts"
const root=await fs.mkdtemp(path.join(os.tmpdir(),"shunt-worker-"))
try {
 assert.equal((await loadConfig(root)).profile,"")
 assert.throws(()=>resolveProfile({profile:"",profiles:{}}),/unknown/)
 assert.equal(providerOf({kind:"openai-compatible",provider:"qengine",baseURL:"http://127.0.0.1:18082/v1"}),"qengine")
 assert.equal(providerOf({kind:"openai-compatible",baseURL:"http://127.0.0.1:18082/v1"}),"local")
 await fs.mkdir(path.join(root,".opencode"))
 await fs.writeFile(path.join(root,".opencode/shunt.json"),JSON.stringify({allowedProviders:["qengine"]}))
 await fs.writeFile(path.join(root,".opencode/shunt.local.json"),JSON.stringify({allowedProviders:["qengine","paid"]}))
 assert.deepEqual((await loadConfig(root)).allowedProviders,["qengine"])
 let calls=0
 const result=await withExecution(loadLimits(),new AbortController().signal,{native:async(ref,prompt)=>{calls++;assert.equal(ref,"qengine/qwen4#rapido");return {text:"ok",promptTokens:0,outputTokens:0}}},()=>callWorker({kind:"opencode",model:"qengine/qwen4#rapido",contextTokens:32768,local:true},"system","user",new AbortController().signal))
 assert.equal(result.text,"ok"); assert.equal(calls,1)
} finally { await fs.rm(root,{recursive:true,force:true}) }
console.log("worker identity, policy and native-provider checks passed")
