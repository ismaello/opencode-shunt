import { AsyncLocalStorage } from "node:async_hooks"
export type Limits = { maxCallMs: number; maxToolMs: number; maxCallsPerTool: number; maxQueueMs: number; localConcurrency: number }
export const DEFAULT_LIMITS: Limits = { maxCallMs: 45_000, maxToolMs: 90_000, maxCallsPerTool: 2, maxQueueMs: 5_000, localConcurrency: 1 }
export function loadLimits(value: Partial<Limits> = {}): Limits {
  const result = { ...DEFAULT_LIMITS, ...value }
  for (const [key, n] of Object.entries(result)) if (!Number.isSafeInteger(n) || n <= 0) throw new Error(`limits.${key} must be a positive integer`)
  return result
}
export type Execution = {
  limits: Limits
  signal: AbortSignal
  permissionError?: unknown
  calls: number
  deadline: number
  native?: (model: string, prompt: string, signal: AbortSignal) => Promise<{ text: string; promptTokens: number; outputTokens: number; cost?: number }>
  permission?: (action: string, resources: string[]) => Promise<void>
}
export const executions = new AsyncLocalStorage<Execution>()
export async function withExecution<T>(limits: Limits, signal: AbortSignal, extra: Pick<Execution, "native" | "permission">, fn: () => Promise<T>): Promise<T> {
  const combined = AbortSignal.any([signal, AbortSignal.timeout(limits.maxToolMs)])
  const execution = { limits, signal: combined, calls: 0, deadline: Date.now() + limits.maxToolMs, ...extra } as Execution
  return executions.run(execution, async () => {
    const result = await fn()
    if (execution.permissionError) throw execution.permissionError
    execution.signal.throwIfAborted()
    return result
  })
}
export function workerSignal(signal: AbortSignal, perCallMs?: number): AbortSignal {
  const scope = executions.getStore()
  const limits = scope?.limits ?? DEFAULT_LIMITS
  if (scope) {
    if (scope.permissionError) throw scope.permissionError
    scope.signal.throwIfAborted()
    if (Date.now() >= scope.deadline || scope.calls >= limits.maxCallsPerTool) throw new Error("SHUNT worker budget exhausted; return evidence or use a direct tool.")
    scope.calls++
  }
  return AbortSignal.any([signal, ...(scope ? [scope.signal] : []), AbortSignal.timeout(Math.min(perCallMs ?? limits.maxCallMs, limits.maxCallMs))])
}
const queues = new Map<string, { active: number; waiters: Set<() => void> }>()
export async function withLocalSlot<T>(key: string, signal: AbortSignal, fn: () => Promise<T>): Promise<T> {
  const limits = executions.getStore()?.limits ?? DEFAULT_LIMITS
  const queue = queues.get(key) ?? { active: 0, waiters: new Set<() => void>() }
  queues.set(key, queue)
  const waiting = AbortSignal.any([signal, AbortSignal.timeout(limits.maxQueueMs)])
  while (queue.active >= limits.localConcurrency) {
    waiting.throwIfAborted()
    await new Promise<void>((resolve, reject) => {
      const finish = () => { queue.waiters.delete(wake); waiting.removeEventListener("abort", abort) }
      const wake = () => { finish(); resolve() }
      const abort = () => { finish(); reject(waiting.reason) }
      queue.waiters.add(wake)
      waiting.addEventListener("abort", abort, { once: true })
      if (waiting.aborted) abort()
    })
  }
  signal.throwIfAborted()
  queue.active++
  try { return await fn() } finally {
    queue.active--
    for (const wake of [...queue.waiters]) wake()
    if (!queue.active && !queue.waiters.size) queues.delete(key)
  }
}
