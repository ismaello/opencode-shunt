import assert from "node:assert/strict"
import { loadLimits, withExecution, withLocalSlot, workerSignal } from "../lib/limits.ts"
const limits=loadLimits({maxCallMs:1000,maxToolMs:3000,maxCallsPerTool:2,maxQueueMs:1000})
await withExecution(limits,new AbortController().signal,{},async()=>{
 workerSignal(new AbortController().signal);workerSignal(new AbortController().signal)
 assert.throws(()=>workerSignal(new AbortController().signal),/budget/)
})
let active=0, maximum=0
await Promise.all([1,2,3].map(()=>withExecution(limits,new AbortController().signal,{},()=>withLocalSlot("engine",new AbortController().signal,async()=>{
 maximum=Math.max(maximum,++active)
 await new Promise(resolve=>setTimeout(resolve,5));active--
}))))
assert.equal(maximum,1)
const cancellation=new AbortController()
await assert.rejects(withExecution(limits,cancellation.signal,{},async()=>{cancellation.abort(new Error("user cancelled"));workerSignal(cancellation.signal)}),/user cancelled/)
assert.throws(()=>loadLimits({localConcurrency:0}),/positive/)
console.log("worker budgets, queue and cancellation checks passed")
