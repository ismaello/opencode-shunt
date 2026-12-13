import assert from "node:assert/strict"
import { reserveControllerBudget, admitControllerRequest, phaseTimeout } from "../lib/controller-budget.ts"
const original=globalThis.fetch
let calls=0
process.env.SHUNT_BUDGET_URL="http://127.0.0.1:12345"
process.env.SHUNT_MAX_OUTPUT_TOKENS="512"
globalThis.fetch=async (url,args)=>{calls++;assert.ok(JSON.parse(args.body).input_bytes>4096);return {ok:true,json:async()=>({max_tokens:512})}}
try {
 const event={sessionID:'s',model:{providerID:'p',id:'m'},system:[],messages:[],tools:{},options:{}}
 for(let i=0;i<5;i++)reserveControllerBudget(event)
 assert.equal(calls,0)
 assert.equal(event.options.maxTokens,512)
 await admitControllerRequest({...event,kind:'primary'})
 assert.equal(calls,1)
 await assert.rejects(admitControllerRequest({...event,kind:'title'}),/unprepared/)
 process.env.SHUNT_PHASE_TIMEOUT_MS='240000'
 assert.equal(phaseTimeout(120000),240000)
 console.log('Repeated context preparation does not consume reservations; transport admission and deadline override passed')
} finally {globalThis.fetch=original;for(const k of ['SHUNT_BUDGET_URL','SHUNT_MAX_OUTPUT_TOKENS','SHUNT_PHASE_TIMEOUT_MS'])delete process.env[k]}
