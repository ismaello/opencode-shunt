import fs from "node:fs"

const rules = JSON.parse(fs.readFileSync(new URL("../policy.json", import.meta.url), "utf8"))
const normalize = (text: string) => text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
export function workflowDecision(task: string, profile = "legacy", plan = false, review = false, changedPaths: string[] = []) {
  const selected = rules.profiles[profile]
  if (!selected) throw new Error("Unknown workflow profile")
  const words = new Set(normalize(task).match(/[a-z]+/g) ?? [])
  const intentWords = new Set(normalize(task).replace(new RegExp(rules.negated_intent, "g"), "").match(/[a-z]+/g) ?? [])
  const matches = (terms: string[]) => terms.filter(word => words.has(word))
  const risk = matches(rules.risk_terms).sort()
  const sensitive = [...new Set(changedPaths.filter(p => normalize(p).split(/[/\\.]/).some(c => rules.sensitive_components.includes(c))))].sort()
  const riskPresent = !!(risk.length || sensitive.length)
  const planningRequested = plan || rules.planning_terms.some((word: string) => intentWords.has(word))
  const reviewRequested = review || rules.review_terms.some((word: string) => intentWords.has(word))
  const planning = planningRequested || selected.planning === "always" || selected.planning === "risk" && riskPresent
  const reviewing = reviewRequested || selected.review === "always" || selected.review === "risk" && riskPresent
  return { profile, plan: planning, review: reviewing, repairs: selected.repairs, expert: selected.expert,
    risk_terms: risk, sensitive_paths: sensitive,
    reasons: [`profile:${profile}`, planningRequested ? "planning:requested" : planning ? "planning:policy" : "planning:omitted",
      reviewRequested ? "review:requested" : reviewing ? "review:policy" : "review:omitted"] }
}
