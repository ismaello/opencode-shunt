import assert from "node:assert/strict"
import fs from "node:fs/promises"
import os from "node:os"
import path from "node:path"
const root = await fs.mkdtemp(path.join(os.tmpdir(), "shunt-plugin-"))
process.env.SHUNT_DATA_DIR = path.join(root, "state")
const { default: plugin } = await import("../plugins/shunt/index.ts")
await fs.mkdir(path.join(root, ".opencode"))
await fs.mkdir(path.join(root, "tests"))
const config = {
  allowedProviders: ["cheap", "paid"], profile: "reader", writerProfile: "reader",
  profiles: { reader: { kind: "opencode", model: "cheap/small#fast", contextTokens: 32768 } },
  routing: { mode: "enforce", strategy: "delegated", orchestrator: "paid/strong", maxDelegationsPerTurn: 2, maxSubagentMs: 40,
    models: { light: "cheap/small#fast", explore: "cheap/small#fast", implement: "cheap/small#fast", plan: "paid/strong", review: "paid/strong" } },
  volume: { mode: "off" },
}
await fs.writeFile(path.join(root, ".opencode/shunt.json"), JSON.stringify(config))
await fs.writeFile(path.join(root, "sample.txt"), "uno\ndos\n")
const hooks = {}, toolHooks = {}, tools = {}, agents = {}, removed = [], permissions = [], generations = []
let deny, emitEvent
const interrupted = []
const ctx = {
  app: { version: "2.5.1" }, location: { directory: root },
  session: { hook: async (name, fn) => { hooks[name] = fn }, get: async ({sessionID}) => ({ location: {directory: root}, ...(sessionID === "child" ? {parentID:"parent",agent:"shunt-light"} : {}) }), interrupt: async ({sessionID}) => { interrupted.push(sessionID) } },
  tool: { hook: async (name, fn) => { toolHooks[name] = fn }, transform: async fn => fn({ add: tool => tools[tool.name] = tool }) },
  model: { transform: async fn => fn({list: () => [{providerID:"paid",id:"strong"},{providerID:"forbidden",id:"model"}], remove: (...ref) => removed.push(ref)}) },
  agent: { transform: async fn => fn({update: (name, apply) => apply(agents[name] ??= {})}) },
  permission: { assert: async request => { permissions.push(request); if (request.action === deny) throw new Error("host permission denied") } },
  experimental: { generate: { text: async request => { generations.push(request); return {text:"# a fixture\nVALUE = 1\n"} } } },
  event: { subscribe: ({signal}) => ({async *[Symbol.asyncIterator]() {
    while (!signal.aborted) {
      yield await new Promise(resolve => {emitEvent=resolve; signal.addEventListener("abort",()=>resolve({type:"stop"}),{once:true})})
    }
  }}) },
}
const cleanup = await plugin.setup(ctx)
const event = (tool, input, agent = "shunt") => ({tool,input,agent,sessionID:"parent",messageID:"msg",id:crypto.randomUUID()})
const context = {agent:"shunt",sessionID:"parent",messageID:"msg",id:"call",signal:new AbortController().signal,progress:async () => {}}
try {
  assert.deepEqual(removed, [["forbidden","model"]])
  for (const kind of ["primary","title","compaction","generate"]) await assert.rejects(hooks["model.request"]({sessionID:"parent",kind,model:{providerID:"forbidden"}}), /not allowed/)
  const light = event("subagent",{agent:"shunt-auto",prompt:"Resume este texto",model:"paid/strong"})
  await toolHooks["execute.before"](light)
  assert.equal(light.input.agent,"shunt-light")
  assert.equal(light.input.model,"cheap/small#fast")
  const plan = event("subagent",{agent:"shunt-auto",prompt:"Planifica una arquitectura"})
  await toolHooks["execute.before"](plan)
  assert.equal(plan.input.model,"paid/strong")
  await assert.rejects(toolHooks["execute.before"](event("subagent",{agent:"shunt-plan"})), /budget exhausted/)
  hooks.prompt({sessionID:"parent"})
  await assert.rejects(toolHooks["execute.before"](event("subagent",{agent:"shunt-auto",prompt:"Cuenta las líneas"})), /exact/)
  await assert.rejects(toolHooks["execute.before"](event("subagent",{agent:"shunt-auto",prompt:"Modifica el archivo"})), /explicit/)
  const resumed = event("subagent",{agent:"shunt-plan",sessionID:"child",prompt:"Planifica"})
  await toolHooks["execute.before"](resumed)
  assert.equal(resumed.input.agent,"shunt-light")
  const available = {read:{},edit:{},shell:{},execute:{},automation_create:{},subagent:{},shunt_exact:{}}
  await hooks.context({sessionID:"child",agent:"shunt-light",model:{providerID:"cheap",id:"small"},tools:available})
  assert.deepEqual(Object.keys(available).sort(),["read","shunt_exact"])
  hooks["experimental.idle"]({sessionID:"child",background:[]})
  await new Promise(resolve => setTimeout(resolve,80))
  assert.deepEqual(interrupted,[],"Completed children must not be interrupted by stale timers")
  await hooks.context({sessionID:"busy-child",agent:"shunt-light",model:{providerID:"cheap",id:"small"},tools:{read:{}}})
  await new Promise(resolve => setTimeout(resolve,80))
  assert.deepEqual(interrupted,["busy-child"],"Active children must still be interrupted at the deadline")
  for (const tool of ["edit","shell","automation_create","execute","delegate_write"]) await assert.rejects(toolHooks["execute.before"](event(tool,{},"shunt-light")), /cannot use/)
  const firstRetry = {agent:"shunt-light",attempt:2}
  hooks.retry(firstRetry)
  assert.equal(firstRetry.decision,undefined)
  const retry = {agent:"shunt-light",attempt:3}
  hooks.retry(retry)
  assert.equal(retry.decision.retry,false)
  const result = await tools.shunt_exact.execute({action:"count",paths:["sample.txt"]},context)
  assert.equal(JSON.parse(result.content).total.lines,2)
  assert.equal(result.metadata.model_calls,0)
  assert.equal(generations.length,0)
  deny = "read"
  await assert.rejects(tools.shunt_exact.execute({action:"count",paths:["sample.txt"]},context), /permission denied/)
  deny = "edit"
  await assert.rejects(tools.delegate_write.execute({path:"tests/example.py",instruction:"write a fixture",reference_paths:[]},context), /permission denied/)
  assert.equal(generations.length,0)
  deny = undefined
  const written = await tools.delegate_write.execute({path:"tests/example.py",instruction:"write a fixture",reference_paths:[]},context)
  assert.match(written.content,/example.py/)
  assert.equal(generations.length,1)
  assert.deepEqual(generations[0].model,{providerID:"cheap",id:"small",variant:"fast"})
  assert.equal(await fs.readFile(path.join(root,"tests/example.py"),"utf8"),"# a fixture\nVALUE = 1\n")
  assert(permissions.some(p => p.action === "shell"))
  console.log("Plugin integration: routing, native workers, exact tools, provider gates, budgets and permissions passed")
} finally { cleanup(); await fs.rm(root,{recursive:true,force:true}) }
