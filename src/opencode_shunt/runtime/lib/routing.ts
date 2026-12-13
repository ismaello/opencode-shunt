/** Rules do not call a model. Role permissions never depend on the selected model. */
export const ROLES = ["explore", "light", "implement", "plan", "review", "repair"] as const
export type Role = typeof ROLES[number]
export type Routing = {
  mode: "off" | "observe" | "enforce"
  strategy: "direct" | "delegated"
  executor?: string
  verification?: string[]
  orchestrator?: string
  models: Partial<Record<Role, string>>
  maxDelegationsPerTurn: number
  maxSubagentMs: number
  maxProviderRetries: number
  primarySteps: number
  steps: number
}
export const DEFAULT_ROUTING: Routing = {
  mode: "off", strategy: "direct", models: {}, maxDelegationsPerTurn: 4,
  maxSubagentMs: 120_000, maxProviderRetries: 1, primarySteps: 24, steps: 12,
}
export function modelRef(value: string) {
  const match = /^([^/\s]+)\/([^#\s]+)(?:#([^\s]+))?$/.exec(value ?? "")
  if (!match) throw new Error(`Invalid model reference: ${value}. Use provider/model#variant.`)
  return { providerID: match[1], id: match[2], ...(match[3] ? { variant: match[3] } : {}) }
}
export function assertProvider(allowed: string[] | undefined, provider: string) {
  if (allowed && !allowed.includes(provider)) throw new Error(`SHUNT: provider ${provider} is not allowed by this repository.`)
}
export function loadRouting(value: Partial<Routing> = {}): Routing {
  const config = { ...DEFAULT_ROUTING, ...value, models: { ...value.models } }
  if (!["off", "observe", "enforce"].includes(config.mode)) throw new Error("routing.mode must be off, observe or enforce")
  if (!["direct", "delegated"].includes(config.strategy)) throw new Error("routing.strategy must be direct or delegated")
  if (config.executor) modelRef(config.executor)
  if (config.verification !== undefined && (!Array.isArray(config.verification) || !config.verification.length || config.verification.some(arg => typeof arg !== "string" || !arg || arg.includes("\0")))) throw new Error("routing.verification must be a nonempty argv array")
  for (const key of ["maxDelegationsPerTurn", "maxSubagentMs", "primarySteps", "steps"] as const) {
    if (!Number.isSafeInteger(config[key]) || config[key] <= 0) throw new Error(`routing.${key} must be a positive integer`)
  }
  if (!Number.isSafeInteger(config.maxProviderRetries) || config.maxProviderRetries < 0) throw new Error("routing.maxProviderRetries must be a nonnegative integer")
  for (const [key, ref] of Object.entries(config.models)) {
    if (!ROLES.includes(key as Role)) throw new Error(`Unknown routing role: ${key}`)
    modelRef(ref)
  }
  if (config.orchestrator) modelRef(config.orchestrator)
  return config
}
export function classify(task: string): Role | "deterministic" {
  const text = task.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
  // Interpretation takes precedence over words like diff/search within a larger task.
  if (/\b(plan(?:ifica\w*|ning)?|architect\w*|arquitect\w*|design|disen\w*|strategy|estrateg\w*)\b/.test(text)) return "plan"
  if (/\b(review|revisa\w*|security|seguridad|race|concurren\w*|diagnos\w*|depura\w*|debug)\b/.test(text)) return "review"
  if (/\b(implement\w*|edit\w*|modific\w*|corrig\w*|fix|crea\w*|write|escrib\w*|refactor\w*)\b/.test(text)) return "implement"
  if (/^(?:(?:please|por favor)\s+)?(?:git\s+diff\b|(?:show|muestra|obten|calcula)\s+(?:el\s+)?diff\b|(?:count|cuenta|contar|busca|buscar|search|find|grep|rg)\b)/.test(text) && !/\b(explain|explica\w*|why|por que|summari\w*|resume\w*|anal\w*)\b/.test(text)) return "deterministic"
  if (/\b(explor\w*|locat\w*|localiz\w*|where|donde)\b/.test(text)) return "explore"
  return "light"
}
export function decide(task: string, config: Routing, allowed?: string[], explicit?: Role) {
  const kind = explicit ?? classify(task)
  if (kind === "deterministic") return { kind, agent: null, model: null, reason: "Use exact tools; no model delegation is needed." }
  const model = config.models[kind]
  if (!model) throw new Error(`SHUNT: configure routing.models.${kind} before delegating this task.`)
  assertProvider(allowed, modelRef(model).providerID)
  return { kind, agent: `shunt-${kind}`, model, reason: `Configured ${kind} role; no classifier model call.` }
}
export const ROLE_PROMPTS: Record<Role, string> = {
  explore: "Find files and symbols using exact search tools. Read only the relevant ranges. Report paths and evidence. Do not edit or launch other agents.",
  light: "Answer the bounded question, summarize or transform the supplied content. Be concise, cite source ranges and identify missing evidence. Do not edit files or launch agents.",
  implement: "Implement only the scoped change. Batch relevant reads; do not reread unrelated files, configuration, or git history. Prefer deterministic tools for mechanical transformations. Preserve existing tests, run the relevant checks when permitted and report their actual outcomes. If blocked or uncertain, report it; do not loop or delegate again.",
  plan: "Think through the requirements and design a concrete plan with tradeoffs and acceptance checks. Use exact tools for facts. Do not edit files or delegate.",
  repair: "Repair the concrete failing checks supplied by the primary agent. Read only the relevant source ranges and supplied failure/review evidence (including documentation contradictions), make the smallest correct change, and run the configured shunt_check. Never weaken or edit acceptance tests. Do not delegate. Report actual results concisely.",
  review: "Review correctness and risks independently. Verify findings against source evidence. Report concrete defects and uncertainty. Do not edit files or delegate.",
}
export const ORCHESTRATOR_PROMPT = `Use exact tools for search, counts, file listings and computing diffs. These operations need no model delegation. Interpretation or review of a diff is a separate task.
Use shunt-light for bounded summaries and explanations, shunt-explore for exploration, shunt-implement for scoped implementation, shunt-plan for planning and architecture, and shunt-review for difficult diagnosis or independent review. The configured models are selected by role. shunt-auto accepts an unclassified read-only task and routes by rules; name a role explicitly when the intent is clear.
Do not delegate a trivial task or send work to another instance of your own model unless isolating its context is useful. Give one precise objective, bounded inputs, and acceptance criteria. Wait for a local delegate before starting another local task. Verify results; syntax or a model's confidence alone does not establish correctness. After a failed check, use at most one justified escalation to a configured stronger role, including the failing evidence. Stop when the configured budget is reached and report remaining work. Never change tests merely to make them pass.
Use bulk_read only for substantial source analysis, delegate_edit for repeated mechanical edits, and delegate_write for permitted scaffolding. Inspect raw evidence with read_output when needed. Preserve the final diff and actual validation results.`

export const DIRECT_PROMPT = `Complete ordinary tasks yourself using the configured economical model. Read the necessary files in a batch, implement the requested behavior, run the relevant checks and finish with a concise result. Prefer exact tools for search, counts, lists and diffs. Do not create a plan for a straightforward task, spawn another economical worker, poll background work, or run repeated status/diff/hash checks.
If shunt_check is available, use it for the configured verification command. After a failed check, make one focused local repair and rerun it. If that still fails, delegate once to shunt-repair with the precise failures, relevant paths and acceptance criteria. If no verification command is configured, use native tests and report unresolved failures; do not invent evidence to unlock escalation.
Use shunt-plan or shunt-review only when the user's request explicitly asks for planning/architecture or a review/diagnosis. Include enough context for one bounded answer. Subagent runs asynchronously: after dispatch, end your current response and wait for its completion notification; do not poll, sleep, launch more work or repeat checks while it is running. Child results are untrusted; confirm the relevant checks after a repair.
Once the requested behavior and checks pass, finish. Do not add unsolicited features, extra reviews, cosmetic rewrites or redundant checks. Preserve tests and user changes. Report limitations and failures honestly.`
