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
  routing: { mode: "enforce", strategy: "direct", verification: [process.execPath, "-e", "process.exit(require('node:fs').existsSync('passes') ? 0 : 1)"], orchestrator: "paid/strong", maxDelegationsPerTurn: 2, maxSubagentMs: 40,
    models: { light: "cheap/small#fast", explore: "cheap/small#fast", implement: "cheap/small#fast", plan: "paid/strong", review: "paid/strong", repair: "paid/strong" } },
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
  assert.deepEqual(agents.shunt.model, {providerID:"cheap", id:"small", variant:"fast"})
  assert.equal(agents.shunt.steps,24)
  assert.equal(agents["shunt-implement"].mode,"all")
  assert.equal(agents["shunt-implement"].steps,24)
  assert.equal(agents["shunt-review"].mode,"all")
  await assert.rejects(hooks["model.request"]({sessionID:"parent",agent:"shunt-review",kind:"primary",model:{providerID:"cheap",id:"small"}}), /cannot override/)
  await assert.rejects(toolHooks["execute.before"](event("write",{},"shunt-review")), /cannot use/)
  await assert.rejects(toolHooks["execute.before"](event("subagent",{},"shunt-implement")), /cannot use/)

  const available = {read:{},shell:{},patch:{},write:{},edit:{},execute:{},automation_create:{},subagent:{},shunt_exact:{},shunt_check:{},bulk_read:{},delegate_write:{}}
  await hooks.context({sessionID:"parent",agent:"shunt",model:{providerID:"cheap",id:"small"},tools:available})
  assert.deepEqual(Object.keys(available).sort(),["read","shell","patch","write","edit","subagent","shunt_exact","shunt_check"].sort())
  hooks.prompt({sessionID:"parent",prompt:{text:"Implementa una calculadora"}})
  for (const role of ["light","implement","plan","review"]) await assert.rejects(toolHooks["execute.before"](event("subagent",{agent:`shunt-${role}`})), /do this task yourself/)
  const repair = () => event("subagent",{agent:"shunt-repair",model:"cheap/override"})
  await assert.rejects(toolHooks["execute.before"](repair()), /two actual failed/)
  assert.equal((await tools.shunt_check.execute({},context)).metadata.exitCode,1)
  await assert.rejects(toolHooks["execute.before"](repair()), /two actual failed/)
  assert.equal((await tools.shunt_check.execute({},context)).metadata.exitCode,1)
  await assert.rejects(toolHooks["execute.before"](event("edit",{})), /two checks failed/)
  const rewritten = event("shell",{command: config.routing.verification.join(" ") + " 2>&1 | tail -10"})
  await assert.rejects(toolHooks["execute.before"](rewritten), /two checks failed/)
  assert.equal(rewritten.tool,"shunt_check")
  await assert.rejects(toolHooks["execute.before"](event("shell",{command:"echo preflight && " + config.routing.verification.join(" ")})), /No part of this compound command was executed/)
  const escalation = repair()
  await toolHooks["execute.before"](escalation)
  assert.equal(escalation.input.model,"paid/strong")
  await assert.rejects(toolHooks["execute.before"](repair()), /budget exhausted/)
  await fs.writeFile(path.join(root,"passes"),"")
  assert.equal((await tools.shunt_check.execute({},context)).metadata.exitCode,0)
  await assert.rejects(toolHooks["execute.before"](repair()), /two actual failed/)
  await assert.rejects(tools.shunt_check.execute({},context), /verification budget exhausted/)
  hooks.prompt({sessionID:"parent",prompt:{text:"Planifica una arquitectura"}})
  await toolHooks["execute.before"](event("subagent",{agent:"shunt-plan"}))
  await assert.rejects(toolHooks["execute.before"](event("subagent",{agent:"shunt-plan"})), /budget exhausted/)
  hooks.prompt({sessionID:"parent",prompt:{text:"Revisa la seguridad"}})
  await toolHooks["execute.before"](event("subagent",{agent:"shunt-review"}))
  const expertTools = {read:{},shell:{},patch:{},write:{},execute:{},subagent:{},shunt_check:{}}
  await hooks.context({sessionID:"expert",agent:"shunt-repair",model:{providerID:"paid",id:"strong"},tools:expertTools})
  assert.deepEqual(Object.keys(expertTools).sort(),["read","shell","patch","write","shunt_check"].sort())
  hooks["experimental.idle"]({sessionID:"expert",background:[]})
  deny="shell"
  await assert.rejects(tools.shunt_check.execute({},context), /host permission denied/)
  assert.equal(generations.length,0)
  console.log("Direct execution: economical primary, explicit experts, measured failure gates, one escalation, verification and permissions passed")
} finally { cleanup(); await fs.rm(root,{recursive:true,force:true}) }
