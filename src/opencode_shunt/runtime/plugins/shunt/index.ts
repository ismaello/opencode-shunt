import { Plugin } from "@opencode/plugin"
import type { ToolContext } from "@opencode/plugin/promise/tool"
import fs from "node:fs/promises"
import path from "node:path"
import { execFile } from "node:child_process"
import { promisify } from "node:util"
const exec = promisify(execFile)
import { loadConfig } from "../../lib/worker.ts"
import { executions, loadLimits, withExecution } from "../../lib/limits.ts"
import { assertProvider, classify, DIRECT_PROMPT, decide, loadRouting, modelRef, ORCHESTRATOR_PROMPT, ROLES, ROLE_PROMPTS, type Role } from "../../lib/routing.ts"
import { createVolumeHooks } from "../../lib/volume.ts"
import { exact, type ExactInput } from "../../lib/exact.ts"
import { reserveControllerBudget, admitControllerRequest, phaseTimeout } from "../../lib/controller-budget.ts"
import { workflowDecision } from "../../lib/policy.ts"
import { DATA_DIR } from "../../lib/state.ts"
import bulkRead from "../../operations/bulk-read.ts"
import delegateWrite from "../../operations/delegate-write.ts"
import delegateEdit from "../../operations/delegate-edit.ts"
import readOutput from "../../operations/read-output.ts"
import { registerArtifact } from "../../lib/output-shunt.ts"

async function record(entry: Record<string, unknown>) {
  try {
    await fs.mkdir(DATA_DIR, { recursive: true })
    await fs.appendFile(path.join(DATA_DIR, "telemetry.jsonl"), JSON.stringify({ ts: new Date().toISOString(), ...entry }) + "\n")
  } catch { /* Observability must not block work. */ }
}

export default Plugin.define({
  id: "opencode-shunt",
  async setup(ctx) {
    const version = ctx.app.version.replace(/^v/, "").split(".").map(Number)
    if (version[0] !== 2 || !(version[1] > 5 || version[1] === 5 && version[2] >= 1)) throw new Error("Shunt requires OpenCode >=2.5.1 and <3")
    const root = ctx.location.directory
    const config = await loadConfig(root)
    const routing = loadRouting(config.routing)
    routing.maxSubagentMs = phaseTimeout(routing.maxSubagentMs)
    if (process.env.SHUNT_BUDGET_URL) routing.maxProviderRetries = 1
    const workflowProfile = config.workflow?.profile ?? "legacy"
    workflowDecision("", workflowProfile)
    const limits = loadLimits(config.limits)
    const volumes = new Map<string, Awaited<ReturnType<typeof createVolumeHooks>>>()
    const repairDispatched = new Set<string>()
    const requests = new Map<string, string>()
    const checks = new Map<string, { runs: number; failed: boolean; failures: number }>()
    const counts = new Map<string, number>()
    const timers = new Map<string, ReturnType<typeof setTimeout>>()
    const stop = new AbortController()
    const childTools = new Set(["read", "glob", "grep", "skill", "read_output", "shunt_exact", "shunt_route"])
    const implementTools = new Set([...childTools, "edit", "write", "patch", "shell", "shunt_check"])
    const directTools = new Set([...implementTools, "subagent"])
    const permittedTool = (agent: string, tool: string) => agent === "shunt" && routing.strategy === "direct" ? directTools.has(tool) : !agent.startsWith("shunt-") || (["shunt-implement", "shunt-repair"].includes(agent) ? implementTools : childTools).has(tool)
    const managed = (agent: string) => agent === "shunt" || agent.startsWith("shunt-")

    const sessionRoot = async (sessionID: string) => (await ctx.session.get({ sessionID })).location.directory
    const volumeFor = async (directory: string) => {
      let hooks = volumes.get(directory)
      if (!hooks) { hooks = await createVolumeHooks({ worktree: directory }); volumes.set(directory, hooks) }
      return hooks
    }
    const policy = async (sessionID: string, providerID: string) => {
      const current = await loadConfig(await sessionRoot(sessionID))
      assertProvider(current.allowedProviders, providerID)
    }
    // Includes primary, delegated, title and compaction requests. OAuth stays in the host.
    await ctx.session.hook("model.request", async event => {
      await policy(event.sessionID, event.model.providerID)
      const role = event.agent?.replace(/^shunt-/, "") as Role
      const ref = event.agent?.startsWith("shunt-") ? routing.models[role] : undefined
      if (event.kind === "primary" && ref) {
        const expected = modelRef(ref)
        if (event.model.providerID !== expected.providerID || event.model.id !== expected.id) throw new Error("SHUNT: a role cannot override its configured model.")
      }
    })
    await ctx.session.hook("experimental.ws.handshake", async event => policy(event.sessionID, event.model.providerID))
    await ctx.session.hook("experimental.ws.send", async event => {
      await policy(event.sessionID, event.model.providerID)
      await admitControllerRequest(event)
    })
    await ctx.session.hook("http.request", async event => {
      await policy(event.sessionID, event.model.providerID)
      await admitControllerRequest(event)
    })
    if (config.allowedProviders) {
      await ctx.model.transform(editor => {
        for (const model of editor.list()) if (!config.allowedProviders!.includes(model.providerID)) editor.remove(model.providerID, model.id)
      })
    }

    if (routing.mode !== "off") {
      for (const ref of [routing.orchestrator, routing.executor, ...Object.values(routing.models)].filter(Boolean) as string[]) assertProvider(config.allowedProviders, modelRef(ref).providerID)
      await ctx.agent.transform(editor => {
        const primary = routing.strategy === "direct" ? routing.executor ?? routing.models.implement ?? routing.models.light : routing.orchestrator
        if (primary) editor.update("shunt", agent => {
          agent.mode = "primary"
          agent.description = routing.strategy === "direct" ? "Executes with an economical model; uses experts only for explicit reasoning tasks or failing checks." : "Plans and coordinates configured workers."
          agent.model = modelRef(primary) as typeof agent.model
          agent.system = routing.strategy === "direct" ? DIRECT_PROMPT + `\nWorkflow profile: ${workflowProfile}. CLI-only monetary/time reservations are not active in ordinary chat. Use shunt run for controlled execution.` : ORCHESTRATOR_PROMPT
          agent.steps = routing.primarySteps
          // This new opt-in agent can launch only Shunt roles. Existing agents are untouched.
          agent.permissions = [{ action: "execute", resource: "*", effect: "deny" }, { action: "subagent", resource: "*", effect: "deny" }, ...[...ROLES.map(r => `shunt-${r}`), "shunt-auto"].map(resource => ({ action: "subagent", resource, effect: "allow" as const }))]
        })
        for (const role of ROLES) {
          const ref = routing.models[role]
          if (!ref) continue
          editor.update(`shunt-${role}`, agent => {
            agent.mode = ["plan", "implement", "review", "repair"].includes(role) ? "all" : "subagent"
            agent.model = modelRef(ref) as typeof agent.model
            agent.description = ROLE_PROMPTS[role]
            agent.system = ROLE_PROMPTS[role]
            agent.steps = role === "implement" ? routing.primarySteps : routing.steps
            agent.permissions = [
              { action: "subagent", resource: "*", effect: "deny" },
              { action: "execute", resource: "*", effect: "deny" },
              ...(["implement", "repair"].includes(role) ? [] : [
                ...["edit", "shell"].map(action => ({ action, resource: "*", effect: "deny" as const })),
                // Only exact tools are exposed; their fixed argv subprocesses still respect host permissions.
                ...["rg *", 'git "--no-pager" *'].map(resource => ({ action: "shell", resource, effect: "allow" as const })),
              ]),
            ]
          })
        }
        if (routing.models.light) editor.update("shunt-auto", agent => {
          agent.mode = "subagent"
          agent.model = modelRef(routing.models.light!) as typeof agent.model
          agent.description = "Routes a bounded read-only task by rules. Prefer an explicit Shunt role when intent is known."
          agent.system = ROLE_PROMPTS.light
          agent.steps = routing.steps
          agent.permissions = [...["edit", "shell", "subagent", "execute"].map(action => ({ action, resource: "*", effect: "deny" as const })), ...["rg *", 'git "--no-pager" *'].map(resource => ({ action: "shell", resource, effect: "allow" as const }))]
        })
      })
    }

    const clearChildTimer = (sessionID: string) => {
      const timer = timers.get(sessionID)
      if (timer) { clearTimeout(timer); timers.delete(sessionID) }
    }
    await ctx.session.hook("experimental.idle", event => {
      if (!event.background.some(item => item.sessionID === event.sessionID)) clearChildTimer(event.sessionID)
    })
    await ctx.session.hook("prompt", event => {
      counts.set(event.sessionID, 0)
      requests.set(event.sessionID, event.prompt?.text ?? "")
      if (workflowProfile !== "legacy") void record({ event: "workflow-policy", sessionID: event.sessionID, directory: root, ...workflowDecision(event.prompt?.text ?? "", workflowProfile), capability: "chat permissions and delegation gates; guaranteed workflow via shunt run" })
      checks.delete(event.sessionID)
      repairDispatched.delete(event.sessionID)
    })
    await ctx.session.hook("retry", event => {
      if (managed(event.agent) && event.attempt > routing.maxProviderRetries + 1) event.decision = { retry: false }
    })
    await ctx.session.hook("generate", event => reserveControllerBudget(event, "generate"))
    await ctx.session.hook("compaction", event => reserveControllerBudget(event, "compaction"))
    await ctx.session.hook("title", event => reserveControllerBudget(event, "title"))
    await ctx.session.hook("context", async event => {
      await reserveControllerBudget(event)
      if (event.agent === "shunt" && workflowProfile !== "legacy" && event.system) {
        const decision = workflowDecision(requests.get(event.sessionID) ?? "", workflowProfile)
        event.system.push({ type: "text", text: `Effective workflow policy: ${JSON.stringify(decision)}. Planning and review delegation are allowed according to this policy; each delegation still uses the per-turn quota. Review claims alone never authorize repair. Use shunt run for guaranteed sequencing and protected acceptance checks.` })
      }
      for (const name of Object.keys(event.tools)) if (!permittedTool(event.agent, name)) delete event.tools[name]
      const directory = await sessionRoot(event.sessionID)
      const hooks = await volumeFor(directory)
      await hooks["chat.params"]({ sessionID: event.sessionID, agent: event.agent, model: { providerID: event.model.providerID, id: event.model.id } })
      if (event.agent.startsWith("shunt-") && !timers.has(event.sessionID)) {
        const timer = setTimeout(() => {
          timers.delete(event.sessionID)
          void ctx.session.interrupt({ sessionID: event.sessionID, resume: false }).catch(() => {})
          void record({ event: "route-timeout", sessionID: event.sessionID, agent: event.agent, max_ms: routing.maxSubagentMs })
        }, routing.maxSubagentMs)
        timer.unref?.()
        timers.set(event.sessionID, timer)
      }
    })
    void (async () => {
      try {
        for await (const event of ctx.event.subscribe({ signal: stop.signal })) {
          if (event.type !== "session.idle" && !(event.type === "session.status" && event.data.status.type === "idle")) continue
          const sid = event.data.sessionID
          const timer = timers.get(sid)
          if (timer) { clearTimeout(timer); timers.delete(sid) }
        }
      } catch (error) { if (!stop.signal.aborted) void record({ event: "event-stream-failed", error: String(error) }) }
    })()

    await ctx.tool.hook("execute.before", async event => {
      if (!permittedTool(event.agent, event.tool)) throw new Error(`SHUNT: ${event.agent} cannot use ${event.tool}. Its role does not grant that capability.`)
      let input = event.input as Record<string, any>
      if (managed(event.agent) && event.tool === "shell" && routing.verification && typeof input.command === "string") {
        const escaped = routing.verification.map(arg => {
          const forms = [arg, JSON.stringify(arg), "'" + arg.replaceAll("'", "'\\''") + "'"]
          return "(?:" + forms.map(form => form.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|") + ")"
        }).join("\\s+")
        if (new RegExp("(?:^|&&|;|\\|\\|)\\s*" + escaped + "(?:\\s|$|[;&|<>])").test(input.command)) {
          const simple = new RegExp("^\\s*" + escaped + "\\s*(?:2>&1\\s*)?(?:\\|\\s*(?:tail|head|grep)\\b[^;&<>|]*)?$")
          if (!simple.test(input.command)) throw new Error("SHUNT: split the shell commands and run the configured verification with shunt_check. No part of this compound command was executed.")
          // Only a standalone verification, optionally piped to a display filter,
          // is redirected. Never silently discard other commands or extra test flags.
          event.tool = "shunt_check"
          event.input = input = {}
        }
      }
      const check = checks.get(event.sessionID)
      if (event.agent === "shunt" && routing.strategy === "direct" && check?.failed && check.failures >= 2 && !repairDispatched.has(event.sessionID) && ["edit", "write", "patch", "shell", "shunt_check"].includes(event.tool)) {
        if (!workflowDecision("", workflowProfile).expert) throw new Error("SHUNT: this profile has exhausted local repair; stop and report the failing checks.")
        throw new Error("SHUNT: two checks failed. Call subagent shunt-repair once with the failures and relevant files, then wait for its result. Do not keep repairing locally.")
      }
      if (event.tool === "subagent" && routing.mode !== "off" && typeof input.agent === "string" && input.agent.startsWith("shunt-")) {
        const current = await loadConfig(await sessionRoot(event.sessionID))
        let target = input.agent
        if (input.sessionID) {
          const child = await ctx.session.get({ sessionID: input.sessionID })
          if (child.parentID !== event.sessionID || !child.agent?.startsWith("shunt-")) throw new Error("SHUNT: cannot resume a session outside this delegation.")
          target = child.agent
        }
        if (target === "shunt-auto" && !input.sessionID) {
          const decision = decide(String(input.prompt ?? ""), routing, current.allowedProviders)
          await record({ event: "route", sessionID: event.sessionID, mode: routing.mode, ...decision })
          if (routing.mode === "enforce") {
            if (decision.kind === "deterministic") throw new Error("SHUNT: use shunt_exact (diff/search/count/list) or native tools directly. No model delegation is needed.")
            // Automatic read-only delegation never gains edit authority from a keyword.
            if (decision.kind === "implement") throw new Error("SHUNT: implementation requires explicit shunt-implement delegation with its own permissions.")
            target = decision.agent!
          }
        }
        const role = target.replace(/^shunt-/, "") as Role
        const ref = role === ("auto" as Role) ? routing.models.light : routing.models[role]
        if (!ref) throw new Error(`SHUNT: no model configured for ${target}`)
        assertProvider(current.allowedProviders, modelRef(ref).providerID)
        if (event.agent === "shunt" && routing.strategy === "direct") {
          const request = requests.get(event.sessionID) ?? ""
          const decision = workflowDecision(request, workflowProfile)
          if (workflowProfile === "legacy") { decision.plan = classify(request) === "plan"; decision.review = classify(request) === "review" }
          const check = checks.get(event.sessionID)
          if (role === "repair") {
            if (!decision.expert || !check?.failed || check.failures < 2) throw new Error("SHUNT: expert repair requires two actual failed shunt_check runs, including one local repair attempt. Run the configured checks; never manufacture a failure.")
          } else if (!((role === "plan" && decision.plan) || (role === "review" && decision.review))) {
            throw new Error("SHUNT direct mode: do this task yourself. Expert planning/review requires an explicit user request; expert repair requires failed checks.")
          }
        }
        const used = counts.get(event.sessionID) ?? 0
        if (used >= (routing.strategy === "direct" && event.agent === "shunt" ? 1 : routing.maxDelegationsPerTurn)) throw new Error("SHUNT delegation budget exhausted for this turn. Finish with the evidence available; do not loop.")
        counts.set(event.sessionID, used + 1)
        try {
          await ctx.permission.assert({ sessionID: event.sessionID, agent: event.agent, source: { type: "tool", messageID: event.messageID, id: event.id }, action: "subagent", resources: [target] })
        } catch (error) { counts.set(event.sessionID, Math.max(0, (counts.get(event.sessionID) ?? 1) - 1)); throw error }
        if (role === "repair") repairDispatched.add(event.sessionID)
        input.agent = target
        // Prevent a caller overriding a role's configured model with a more expensive one.
        input.model = ref
        await record({ event: "route-dispatch", sessionID: event.sessionID, agent: target, model: ref, dispatch: used + 1 })
      }
      const hooks = await volumeFor(await sessionRoot(event.sessionID))
      await hooks["tool.execute.before"]({ tool: event.tool === "shell" ? "bash" : event.tool, sessionID: event.sessionID }, { args: { ...input, filePath: input.filePath ?? input.path } })
    })

    await ctx.tool.hook("execute.after", async event => {
      if (event.status !== "completed" || event.tool !== "shell" || typeof event.result.content !== "string") return
      const directory = await sessionRoot(event.sessionID)
      const current = await loadConfig(directory)
      const hooks = await volumeFor(directory)
      const output = { output: event.result.content, title: "shell" }
      await withExecution(loadLimits(current.limits), stop.signal, {
        permission: permissionFor(event),
        native: async (ref, prompt, signal) => {
          const model = modelRef(ref)
          assertProvider(current.allowedProviders, model.providerID)
          const result = await ctx.experimental.generate.text({ model, prompt }, { signal })
          return { text: result.text, promptTokens: 0, outputTokens: 0 }
        },
      }, () => hooks["tool.execute.after"]({ tool: "bash", sessionID: event.sessionID, callID: event.id, args: event.input }, output)).catch(async error => record({ event: "output-budget-exhausted", sessionID: event.sessionID, error: String(error) }))
      event.result = { ...event.result, content: output.output }
    })

    const permissionFor = (context: Pick<ToolContext, "sessionID" | "agent" | "messageID" | "id">) => async (action: string, resources: string[]) => {
      try {
        await ctx.permission.assert({ sessionID: context.sessionID, agent: context.agent, source: { type: "tool", messageID: context.messageID, id: context.id }, action, resources })
      } catch (error) {
        const scope = executions.getStore()
        if (scope) scope.permissionError = error
        throw error
      }
    }
    const run = async (context: ToolContext, fn: (directory: string, permission: ReturnType<typeof permissionFor>) => Promise<any>) => {
      const directory = await sessionRoot(context.sessionID)
      const current = await loadConfig(directory)
      const permission = permissionFor(context)
      return withExecution(loadLimits(current.limits), context.signal, {
        permission,
        native: async (ref, prompt, signal) => {
          const model = modelRef(ref)
          assertProvider(current.allowedProviders, model.providerID)
          const result = await ctx.experimental.generate.text({ model, prompt }, { signal })
          await record({ event: "native-worker", sessionID: context.sessionID, model: ref, usage: null, note: "Stateless native generation does not expose usage through this host API." })
          return { text: result.text, promptTokens: 0, outputTokens: 0 }
        },
      }, () => fn(directory, permission))
    }
    await ctx.tool.transform(editor => {
      for (const [name, operation] of Object.entries({ bulk_read: bulkRead, delegate_write: delegateWrite, delegate_edit: delegateEdit, read_output: readOutput })) {
        editor.add({
          name, description: operation.description, input: operation.input, options: { codemode: false, permission: name.startsWith("delegate_") ? "edit" : "read" },
          execute: async (input, context) => run(context, async (directory, permission) => {
            const started = Date.now()
            const result = await operation.execute(input, { worktree: directory, sessionID: context.sessionID, agent: context.agent, abort: context.signal, metadata: value => { void context.progress(value) }, assertPermission: permission })
            await record({ event: "operation-finished", tool: name, sessionID: context.sessionID, directory, duration_ms: Date.now() - started })
            return typeof result === "string" ? { content: result } : { content: result.output, metadata: result.metadata }
          }),
        })
      }
      if (routing.verification) editor.add({
        name: "shunt_check", options: { codemode: false },
        description: "Run the project's configured verification command, with no model call. Use after implementing and after one local repair. Two actual failing runs allow one expert repair. Never change tests to force a result.",
        input: { type: "object", properties: {}, additionalProperties: false },
        execute: async (_input, context) => {
          const directory = await sessionRoot(context.sessionID)
          const state = checks.get(context.sessionID) ?? { runs: 0, failed: false, failures: 0 }
          if (state.runs >= 3) throw new Error("SHUNT: verification budget exhausted (three checks per turn). Report the remaining failure.")
          const argv = routing.verification!
          await permissionFor(context)("shell", [[argv[0], ...argv.slice(1).map(arg => JSON.stringify(arg))].join(" ")])
          context.signal.throwIfAborted()
          state.runs++
          checks.set(context.sessionID, state)
          let output: string, exitCode: number
          const started = Date.now()
          try {
            const result = await exec(argv[0], argv.slice(1), { cwd: directory, signal: context.signal, timeout: 45_000, maxBuffer: 1024 * 1024 })
            output = result.stdout + result.stderr; exitCode = 0
          } catch (error: any) {
            state.failed = false
            if (context.signal.aborted || error.killed || !Number.isInteger(error.code)) throw error
            output = String(error.stdout ?? "") + String(error.stderr ?? ""); exitCode = error.code
          }
          state.failed = exitCode !== 0
          if (state.failed) state.failures++
          await record({ event: "verification", sessionID: context.sessionID, exitCode, run: state.runs, duration_ms: Date.now() - started, model_calls: 0 })
          return { content: `Exit code: ${exitCode}\n${output.slice(-16_000)}`, metadata: { exitCode, run: state.runs, model_calls: 0, truncated: output.length > 16_000 } }
        },
      })
      editor.add({
        name: "shunt_exact", options: { codemode: false },
        description: "Compute a diff, fixed-string search, file list or byte/line counts with deterministic tools. No model call. Counts use wc -l semantics. Use this for facts; delegate only interpretation.",
        input: { type: "object", properties: { action: { type: "string", enum: ["diff", "search", "count", "list"] }, paths: { type: "array", items: { type: "string" } }, pattern: { type: "string" }, staged: { type: "boolean" } }, required: ["action"], additionalProperties: false },
        execute: async (input, context) => run(context, async (directory, permission) => {
          const result = await exact(directory, input as ExactInput, context.signal, permission)
          if (result.length <= 20_000) return { content: result, metadata: { model_calls: 0 } }
          const id = `exact-${context.sessionID}-${context.id}`.replace(/[^A-Za-z0-9_-]/g, "").slice(-80)
          await registerArtifact(id, { text: result, recovered: false })
          return { content: `${result.slice(0, 20_000)}\n\n[Exact output truncated for display. Complete output: read_output id=${id}, offset=1, limit=200.]`, metadata: { model_calls: 0, id, truncated: true } }
        }),
      })
      editor.add({
        name: "shunt_route", options: { codemode: false },
        description: "Inspect the configured route without running a model or dispatching work. Normally select the named role directly to avoid an extra round trip.",
        input: { type: "object", properties: { task: { type: "string" }, role: { type: "string", enum: [...ROLES] } }, required: ["task"], additionalProperties: false },
        execute: async (input, context) => {
          const args = input as { task: string; role?: Role }
          const current = await loadConfig(await sessionRoot(context.sessionID))
          return { content: JSON.stringify(decide(args.task, loadRouting(current.routing), current.allowedProviders, args.role)) }
        },
      })
    })
    await record({ event: "plugin-loaded", api: 2, directory: root, mode: routing.mode, limits })
    return () => { stop.abort(); for (const timer of timers.values()) clearTimeout(timer); timers.clear(); volumes.clear(); counts.clear(); requests.clear(); checks.clear(); repairDispatched.clear() }
  },
})
