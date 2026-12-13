/** Context preparation can run repeatedly. Admit only at the model transport boundary. */
type Model = { providerID: string; id: string }
type Context = { sessionID: string; model: Model; system: unknown; messages: unknown; tools?: unknown; options: Record<string, unknown> }
const quotes = new Map<string, number>()
const key = (event: { sessionID: string; model: Model }, kind: string) => `${event.sessionID}:${kind}:${event.model.providerID}/${event.model.id}`
export function reserveControllerBudget(event: Context, kind = "primary") {
  if (!process.env.SHUNT_BUDGET_URL) return
  const size = Buffer.byteLength(JSON.stringify([event.system, event.messages, event.tools ?? {}]), "utf8") + 4096
  quotes.set(key(event, kind), size)
  const maximum = Number(process.env.SHUNT_MAX_OUTPUT_TOKENS)
  if (!Number.isSafeInteger(maximum) || maximum <= 0) throw new Error("SHUNT: invalid controller output limit")
  const previous = event.options.maxTokens
  event.options.maxTokens = typeof previous === "number" ? Math.min(previous, maximum) : maximum
}

export async function admitControllerRequest(event: { sessionID: string; model: Model; kind: string }) {
  const url = process.env.SHUNT_BUDGET_URL
  if (!url) return
  if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) throw new Error("SHUNT: invalid budget controller endpoint")
  const size = quotes.get(key(event, event.kind))
  if (size === undefined) throw new Error("SHUNT: unprepared model request")
  const response = await fetch(url, { method: "POST", signal: AbortSignal.timeout(3000),
    headers: { "Authorization": `Bearer ${process.env.SHUNT_BUDGET_TOKEN ?? ""}`, "Content-Type": "application/json" },
    body: JSON.stringify({ model: `${event.model.providerID}/${event.model.id}`, input_bytes: size, lease: process.env.SHUNT_BUDGET_LEASE }) })
  const value = await response.json() as { max_tokens?: number; error?: string }
  if (!response.ok) throw new Error(`SHUNT budget: ${value.error ?? "reservation unavailable"}`)
}

export function phaseTimeout(configured: number): number {
  const override = process.env.SHUNT_PHASE_TIMEOUT_MS
  if (override === undefined) return configured
  const value = Number(override)
  if (!Number.isSafeInteger(value) || value <= 0 || value > 24 * 60 * 60 * 1000) throw new Error("SHUNT: invalid controller phase deadline")
  return value
}
