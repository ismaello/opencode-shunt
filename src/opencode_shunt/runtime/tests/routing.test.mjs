import assert from "node:assert/strict"
import { classify, decide, loadRouting, modelRef } from "../lib/routing.ts"
const routing = loadRouting({ mode:"enforce", models:{light:"local/small", explore:"local/small", implement:"local/code", plan:"paid/strong", review:"paid/strong"} })
for (const task of ["Muestra el diff", "Cuenta las líneas", "Busca la cadena error", "git diff --stat", "search for hello"]) assert.equal(classify(task), "deterministic", task)
for (const task of ["Planifica el refactor", "Diseña la arquitectura", "Design a search service"]) assert.equal(decide(task,routing).model,"paid/strong",task)
assert.equal(classify("Revisa el diff por seguridad"),"review")
assert.equal(classify("Explica el diff"),"light")
assert.equal(classify("Corrige el error"),"implement")
assert.equal(decide("Busca error",routing).model,null)
assert.throws(()=>decide("Planifica",routing,["local"]),/not allowed/)
assert.throws(()=>loadRouting({maxSubagentMs:NaN}),/positive/)
assert.throws(()=>modelRef("model-without-provider"),/Invalid/)
assert.deepEqual(modelRef("qengine/qwen4#razonar"),{providerID:"qengine",id:"qwen4",variant:"razonar"})
console.log("routing checks passed")

assert.throws(()=>loadRouting({strategy:"unknown"}),/strategy/)
for (const verification of [[],"pytest",[""],["node",null]]) assert.throws(()=>loadRouting({verification}),/verification/)
assert.throws(()=>loadRouting({executor:"invalid"}),/model reference/)
