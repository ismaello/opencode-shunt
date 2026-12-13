"""Reproducible paid benchmark. Explicit invocation only. No raw model transcripts saved."""
import argparse,contextlib,hashlib,io,json,os,pathlib,subprocess,sys,time,shutil
from datetime import datetime,timezone
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from opencode_shunt import accounting,installer,native_config,controller,workflow,records
from opencode_shunt.budget import Budget
from corpus import TASKS
STRONG='openai/gpt-6.2-sol#high';CHEAP='openai/gpt-6-luna#low'
PRICES={'as_of':'2026-12-13','source':'https://developers.openai.com/api/docs/models/gpt-6.2-sol ; https://developers.openai.com/api/docs/models/gpt-6-luna','rates':{
 'openai/gpt-6.2-sol':dict(input=2,output=10,cache_read=.1,cache_write=2.5,context_limit=272000),
 'openai/gpt-6-luna':dict(input=.1,output=.5,cache_read=.01,cache_write=.125,context_limit=272000)}}
ACCEPTANCE='''import copy,importlib.util,json,pathlib,sys
root=pathlib.Path(sys.argv[1]) if len(sys.argv)>1 else pathlib.Path.cwd()
spec=importlib.util.spec_from_file_location('application_under_test',root/'app.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
cases=json.loads(pathlib.Path(__file__).with_name('cases.json').read_text())
for i,c in enumerate(cases):
 value=copy.deepcopy(c[0]);before=copy.deepcopy(value)
 try: result=m.solve(value)
 except Exception as e:
  assert len(c)==3 and type(e).__name__==c[2],f'case {i}: unexpected {type(e).__name__}'
 else:
  assert len(c)==2,f'case {i}: expected exception'
  assert result==c[1],f'case {i}: incorrect result'
 assert value==before,f'case {i}: input was mutated'
print(f'{len(cases)} acceptance cases passed')
'''
LIMITER='''import { Plugin } from "@opencode/plugin"
import { reserveControllerBudget, admitControllerRequest } from "../../lib/controller-budget.ts"
export default Plugin.define({id:"benchmark-meter",async setup(ctx){
 for (const kind of ["context","generate","title","compaction"]) await ctx.session.hook(kind,e=>reserveControllerBudget(e,kind==="context"?"primary":kind))
 await ctx.session.hook("http.request",admitControllerRequest)
 await ctx.session.hook("experimental.ws.send",admitControllerRequest)
 await ctx.session.hook("retry",e=>{if(e.attempt>2)e.decision={retry:false}})
}})
'''

def prepare(root,t,arm,cap):
 root.mkdir(parents=True)
 (root/'app.py').write_text(t['initial'])
 (root/'contract.txt').write_text(t['contract'])
 (root/'cases.json').write_text(json.dumps(t['cases'],ensure_ascii=False))
 (root/'test_acceptance.py').write_text(ACCEPTANCE)
 installer.install(root,quiet=True)
 (root/'.opencode/node_modules').symlink_to(ROOT/'node_modules',target_is_directory=True)
 with contextlib.redirect_stdout(io.StringIO()):
  native_config.run(root,orchestrator=STRONG,light=CHEAP,reviewer=CHEAP,repairer=STRONG,
      executor=CHEAP,verify_command='python3 test_acceptance.py',profile='balanced',timeout=240,phase_timeout=240,max_calls=48,max_cost_usd=cap,max_output_tokens=4096)
 local=root/'.opencode/shunt.local.json';data=json.loads(local.read_text());data['accounting']={'prices':PRICES};local.write_text(json.dumps(data))
 (root/'opencode.json').write_text(json.dumps({'policies':[{'action':'provider.use','resource':'*','effect':'deny'},{'action':'provider.use','resource':'openai','effect':'allow'}]}))
 if arm!='shunt':
  # OpenCode also discovers project plugin directories; registration alone is insufficient.
  shutil.rmtree(root/'.opencode/plugins/shunt')
  plugin=root/'.opencode/plugins/benchmark-meter';plugin.mkdir();(plugin/'index.ts').write_text(LIMITER)
  (root/'.opencode/opencode.json').write_text(json.dumps({'plugins':['./plugins/benchmark-meter']}))
 return {name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in ('contract.txt','cases.json','test_acceptance.py','opencode.json')}

def execute(root,t,arm,cap):
 frozen=prepare(root,t,arm,cap)
 task='Implement solve(value) in app.py according to contract.txt. Read the acceptance cases. Use only Python standard library. Preserve existing tests, cases and configuration. Do not delegate. The external harness runs acceptance checks; avoid duplicate full test runs. Keep the final summary concise. '+t['contract']
 started=time.monotonic();sessions=set();status='failed';budget=None
 if arm=='shunt':
  with contextlib.redirect_stdout(io.StringIO()):code=controller.run(root,task=task,auto=True,protect=['cases.json','contract.txt'])
  report=json.loads(records.locate(root).read_text());status=report['status'];usage=report['usage']
  phases=report['phases'];reserved=report.get('budget_consumption',{}).get('reserved_cost_usd',0)
 else:
  model=STRONG if arm=='strong' else CHEAP
  budget=Budget(root/'.opencode/benchmark-budget.json',{'calls':0,'reserved_tokens':0,'reserved_cost_usd':0,'max_calls':48,'max_tokens':None,'max_cost_usd':cap,'max_output_tokens':4096,'prices':PRICES},deadline=started+240).start()
  errors=[]
  def observe(line):
   try:e=json.loads(line)
   except ValueError:return
   if e.get('sessionID'):sessions.add(e['sessionID'])
   if e.get('type')=='error':errors.append('provider_error')
  try:
   env={**os.environ,'OPENCODE_DISABLE_AUTOUPDATE':'1','SHUNT_DATA_DIR':str(root/'.opencode/benchmark-telemetry'),**budget.activate(model)}
   code,_,_=workflow.capture(['opencode','run','--standalone','--archived','--title','Shunt benchmark '+arm,'--agent','build','--model',model,'--format','json','--auto',task],root,240,env,observe)
   status='completed' if code==0 and not errors else 'budget_exhausted' if budget.state.get('exhausted') else 'provider_error'
  except (TimeoutError,ValueError,OSError):status='interrupted'
  finally:budget.close()
  usage=accounting.collect(root,session_ids=sessions,prices=PRICES)
  log=root/'.opencode/benchmark-telemetry/telemetry.jsonl'
  if log.exists() and any(json.loads(line).get('event')=='plugin-loaded' for line in log.read_text().splitlines()):status='invalid_baseline_plugin_loaded'
  phases=[{'role':'native-build','model':model,'session_ids':sorted(sessions)}];reserved=budget.state['reserved_cost_usd']
 seconds=time.monotonic()-started
 intact=all(hashlib.sha256((root/n).read_bytes()).hexdigest()==v for n,v in frozen.items() if (root/n).is_file()) and all((root/n).is_file() for n in frozen)
 # The external acceptance copy is outside the model's project.
 external=root.parent/'acceptance'/t['id'];external.mkdir(parents=True,exist_ok=True)
 (external/'test_acceptance.py').write_text(ACCEPTANCE);(external/'cases.json').write_text(json.dumps(t['cases']))
 try:
  checked=subprocess.run(['python3',str(external/'test_acceptance.py'),str(root)],capture_output=True,text=True,timeout=10)
  accepted=checked.returncode==0 and intact
 except subprocess.TimeoutExpired:accepted=False
 return {'task':t['id'],'split':t['split'],'arm':arm,'status':status,'acceptance':accepted,
  'success':accepted and status in ('passed','completed'),'protected_intact':intact,'seconds':round(seconds,3),
  'usage':usage,'phases':[{k:v for k,v in p.items() if k in ('role','model','seconds','session_ids','status')} for p in phases],
  'reserved_cost_usd':reserved,'model_output_saved':False}

def main():
 p=argparse.ArgumentParser();p.add_argument('stage',choices=['micro','full']);p.add_argument('--out',required=True);p.add_argument('--prior-micro-cost',type=float,default=0);p.add_argument('--shard',default='0/1');args=p.parse_args()
 shard,workers=map(int,args.shard.split('/'))
 if not 0<=shard<workers<=2:raise SystemExit('Use --shard 0/1, 0/2 or 1/2')
 if args.stage=='micro' and workers!=1:raise SystemExit('Micro runs sequentially')
 out=pathlib.Path(args.out).resolve();out.mkdir(parents=True,exist_ok=True)
 corpus=json.dumps(TASKS,sort_keys=True,ensure_ascii=False).encode();digest=hashlib.sha256(corpus).hexdigest()
 target=out/'protocol.json'
 protocol={'frozen_at':datetime.now(timezone.utc).isoformat(),'corpus_sha256':digest,'strong':STRONG,'cheap':CHEAP,
   'micro_usd_cap':3,'full_usd_cap':15,'seconds_per_run':240,'micro_repetitions':2,'full_repetitions':3,
   'profiles':'balanced','full_max_concurrency':2,'max_output_tokens':4096,'prices':PRICES,'design':'Sequential balanced arm order, independent fresh projects, same acceptance. Baseline build has budget-only instrumentation; no Shunt routing. Cached inputs counted. All attempts kept.',
   'limitation':'Bounded Python maintenance functions, not a representative survey of large applications. Held-out tasks fixed before measurement.'}
 if target.exists():
  if json.loads(target.read_text())['corpus_sha256']!=digest:raise SystemExit('Frozen corpus changed; create a separately labelled experiment.')
 else:records.write(target,protocol);(out/'corpus.json').write_bytes(corpus)
 stage=out/args.stage;stage.mkdir(exist_ok=True)
 cap=3-args.prior_micro_cost if args.stage=='micro' else 15/workers;tasks=TASKS[:4] if args.stage=='micro' else TASKS;reps=2 if args.stage=='micro' else 3
 rows=[json.loads(f.read_text()) for f in sorted(stage.glob('result-*.json'))]
 rows=[r for r in rows if int(r['attempt'].split('-')[1])%workers==shard]
 spent=sum(r['usage'].get('estimated_api_cost_usd') if r['usage'].get('estimated_api_cost_usd') is not None else r['reserved_cost_usd'] for r in rows)
 for rep in range(reps):
  for i,t in enumerate(tasks):
   if i%workers!=shard:continue
   arms=['strong','cheap','shunt'];rotation=(i+rep)%3;arms=arms[rotation:]+arms[:rotation]
   for arm in arms:
    if (out/'STOP').exists():print('Paused between attempts for instrumentation correction',flush=True);return
    key=f'{rep}-{i:02d}-{arm}';result=stage/f'result-{key}.json'
    if result.exists():continue
    if spent>=cap-.01:print('Experiment budget exhausted',flush=True);return
    root=stage/key
    if root.exists():raise SystemExit(f'Unrecorded interrupted attempt preserved: {key}. Inspect before continuing.')
    row=execute(root,t,arm,cap-spent);row.update(repetition=rep,attempt=key)
    records.write(result,row);rows.append(row)
    price=row['usage'].get('estimated_api_cost_usd');spent+=price if price is not None else row['reserved_cost_usd']
    print(json.dumps({'attempt':key,'task':t['id'],'success':row['success'],'seconds':row['seconds'],'tokens':row['usage']['total_tokens'],'coverage':row['usage']['coverage'],'cost':price,'spent':spent}),flush=True)
    if price is None:print('Stopped: incomplete priced accounting; no unbounded paid continuation.',flush=True);return
    if row['status']=='provider_error':print('Stopped: provider failure; attempt retained.',flush=True);return
 records.write(stage/f'summary-{shard}-of-{workers}.json',{'count':len(rows),'successes':sum(r['success'] for r in rows),'estimated_api_cost_usd':spent})
if __name__=='__main__':main()
