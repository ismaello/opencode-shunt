"""Exercise OpenCode 2 with a scripted localhost provider, isolated state, no paid calls.
Run after npm ci: python scripts/smoke-opencode.py exact (or route-light, route-plan, denied, native-worker).
"""
import json, os, pathlib, subprocess, threading, time, sys, tempfile, signal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
project=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(project/'src'))
from opencode_shunt.installer import install
temporary=tempfile.TemporaryDirectory(prefix='shunt-host-smoke-')
base=pathlib.Path(temporary.name)
root=base/'project'
root.mkdir()
assert install(root,quiet=True) == 0
(root/'.opencode/node_modules').symlink_to(project/'node_modules',target_is_directory=True)
requests=[]
scenario=sys.argv[1] if len(sys.argv)>1 else "exact"
(root/'check.py').write_text('import pathlib; raise SystemExit(0 if pathlib.Path("passes").exists() else 1)' if scenario.startswith('workflow') else 'print("CHECK_FAILED"); raise SystemExit(1)')
(root/"sample.txt").write_text("hello\nworld\n")
(root/"source.txt").write_text("A bounded local fixture with predictable content.\n"*700)
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args): pass
 def do_GET(self):
  self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps({'object':'list','data':[{'id':'light'},{'id':'strong'}]}).encode())
 def do_POST(self):
  data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
  requests.append(data)
  (base/'host-requests.json').write_text(json.dumps(requests,indent=2))
  if scenario=='workflow-auth':
   self.send_response(401);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b'{"error":{"message":"ChatGPT sign-in expired or revoked"}}');return
  if scenario=='workflow-timeout':time.sleep(3)
  if scenario=='workflow-cancel' and len(requests)==1:time.sleep(2)
  if scenario=='workflow-deadline':time.sleep(.4)
  has_tools = bool(data.get('tools'))
  previous_tool = any(m.get('role')=='tool' for m in data.get('messages',[]))
  is_child = any('Think through the requirements' in str(m.get('content','')) or 'Repair the concrete failing checks' in str(m.get('content','')) or 'Answer the bounded question' in str(m.get('content','')) for m in data.get('messages',[]) if m.get('role')=='system')
  native_worker = any('=== FILE: source.txt' in str(m.get('content','')) for m in data.get('messages',[]))
  reply = 'COVERAGE:\n- source.txt: analysed - repeated fixture text\n\nsource.txt lines 1-700 contain repeated fixture content.' if native_worker else 'SMOKE_OK'
  if scenario == 'retry' and has_tools and len([r for r in requests if r.get('tools')]) == 1:
   self.send_response(503);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps({'error':{'message':'Temporary simulated overload','type':'server_error'}}).encode());return
  call=None
  if has_tools and not previous_tool and not is_child:
   if scenario.startswith('route') or scenario=='idle':
    call={'name':'subagent','arguments':json.dumps({'agent':'shunt-auto','description':'Smoke routing test','prompt':'Planifica una mejora' if scenario=='route-plan' else 'Resume este texto: hola mundo'})}
   elif scenario in ('direct-check','direct-escalation'): call={'name':'shell','arguments':json.dumps({'command':'python3 check.py 2>&1 | tail -10'})}
   elif scenario=='native-worker': call={'name':'bulk_read','arguments':json.dumps({'question':'What does this fixture contain?','paths':['source.txt']})}
   else: call={'name':'shunt_exact','arguments':json.dumps({'action':'count','paths':['sample.txt']})}
  if scenario=='direct-escalation' and has_tools and not is_child:
   tool_count=sum(m.get('role')=='tool' for m in data.get('messages',[]))
   if tool_count<2: call={'name':'shell','arguments':json.dumps({'command':'python3 check.py 2>&1 | tail -10'})}
   elif tool_count==2: call={'name':'subagent','arguments':json.dumps({'agent':'shunt-repair','description':'Repair failed checks','prompt':'Two configured checks failed. Repair check.py with the supplied failure evidence.'})}
  if scenario.startswith('workflow'):
   system=' '.join(str(m.get('content','')) for m in data.get('messages',[]) if m.get('role')=='system')
   call=None
   if 'Review correctness and risks independently' in system:
    reply=json.dumps({'verdict':'repair' if scenario=='workflow-review' else 'pass','issues':[{'file':'passes','problem':'unsupported claim','evidence':'model speculation'}] if scenario=='workflow-review' else [],'checked':['fixture file and check']})
   elif ('Implement only the scoped change' in system or 'Repair the concrete failing checks' in system) and has_tools and not previous_tool:
    if scenario!='workflow-repair' or 'Repair the concrete failing checks' in system:
     call={'name':'write','arguments':json.dumps({'path':str(root/'passes'),'content':'ready\n'})}
  if scenario=='uninstall':call=None
  response={'id':'chatcmpl-smoke' ,'object':'chat.completion','created':int(time.time()),'model':data.get('model','light'),'choices':[{'index':0,'message':{'role':'assistant','content':reply},'finish_reason':'stop'}],'usage':{'prompt_tokens':10,'completion_tokens':2,'total_tokens':12}}
  if call:
   response['choices']=[{'index':0,'message':{'role':'assistant','content':None,'tool_calls':[{'id':'call_smoke','type':'function','function':call}]},'finish_reason':'tool_calls'}]
  if scenario=='idle' and previous_tool and not is_child: time.sleep(2)
  self.send_response(200)
  if data.get('stream'):
   self.send_header('Content-Type','text/event-stream');self.end_headers()
   chunks=[({'role':'assistant','tool_calls':[{'index':0,'id':'call_smoke','type':'function','function':call}]},None),({},'tool_calls')] if call else [({'role':'assistant','content':reply},None),({},'stop')]
   for delta,finish in chunks:
    chunk={**response,'object':'chat.completion.chunk','choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
    self.wfile.write(('data: '+json.dumps(chunk)+'\n\n').encode());self.wfile.flush()
   self.wfile.write(b'data: [DONE]\n\n');self.wfile.flush()
  else:
   self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(response).encode())
server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
(root/'opencode.json').write_text(json.dumps({'providers':{'mock':{'name':'Scripted local fixture','package':'@opencode/ai/providers/openai-compatible','settings':{'baseURL':f'http://127.0.0.1:{server.server_port}/v1'},'models':{name:{'name':name,'capabilities':{'tools':True,'input':['text'],'output':['text']},'limit':{'context':32768,'output':2048},'cost':{'input':0,'output':0}} for name in ['light','strong']}}},'permissions':[{'action':'read','resource':str(root/'**'),'effect':'deny' if scenario=='denied' else 'allow'}],'model':'mock/light','policies':[{'action':'provider.use','resource':'*','effect':'deny'},{'action':'provider.use','resource':'mock','effect':'allow'}]}))
(root/'.opencode/shunt.local.json').write_text(json.dumps({'allowedProviders':['mock'],'profile':'reader','profiles':{'reader':{'kind':'opencode','model':'mock/light','contextTokens':32768,'local':True}},'routing':{'mode':'enforce','strategy':'direct' if scenario in ('direct-check','direct-escalation') else 'delegated','verification':['python3','check.py'] if scenario in ('direct-check','direct-escalation') else None,'maxSubagentMs':1000 if scenario=='idle' else 120000,'orchestrator':'mock/strong','models':{'explore':'mock/light','light':'mock/light','implement':'mock/light','plan':'mock/strong','review':'mock/strong','repair':'mock/strong'}}}))
local_path=root/'.opencode/shunt.local.json'
local_config=json.loads(local_path.read_text())
if scenario not in ('direct-check','direct-escalation'):local_config['routing'].pop('verification',None)
local_path.write_text(json.dumps(local_config))
if scenario=='uninstall':
 from opencode_shunt.uninstall import run as uninstall
 entry=root/'.opencode/plugins/shunt/index.ts';entry.write_text('// user modification\n'+entry.read_text())
 assert uninstall(root)==0
env={**os.environ,'SHUNT_DATA_DIR':str(base/'opencode-test/shunt'),'OPENCODE_DISABLE_AUTOUPDATE':'1'}
for name,folder in [('XDG_DATA_HOME','data'),('XDG_CACHE_HOME','cache'),('XDG_CONFIG_HOME','config'),('XDG_STATE_HOME','state')]:env[name]=str(base/'opencode-test'/folder)
try:
 if scenario.startswith('workflow'):
  local_config['routing']['verification']=['python3','check.py']
  local_path.write_text(json.dumps(local_config))
  if scenario=='workflow-budget':local_config['workflow']={'max_calls':1}
  if scenario=='workflow-cost':
   local_config['workflow']={'max_cost_usd':.000001}
   local_config['accounting']={'prices':{'as_of':'2026-12-13','source':'fixture','rates':{'mock/strong':{'input':1,'output':1,'cache_read':1,'cache_write':1,'context_limit':1000000}}}}
  if scenario=='workflow-timeout':local_config['workflow']={'phase_timeout':1}
  if scenario=='workflow-deadline':
   local_config['routing']['maxSubagentMs']=100;local_config['workflow']={'phase_timeout':5}
  local_path.write_text(json.dumps(local_config))
  env['PYTHONPATH']=str(project/'src')
  argv=[sys.executable,'-m','opencode_shunt.cli','run',str(root),'--task','Create the passes marker file with ready in it. Preserve all tests.','--plan','--auto','--timeout','90']
  if scenario=='workflow-cancel':
   process=subprocess.Popen(argv,cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
   deadline=time.monotonic()+30
   while not requests and time.monotonic()<deadline:time.sleep(.05)
   assert requests,'No request to cancel'
   subprocess.run([sys.executable,'-m','opencode_shunt.cli','cancel',str(root)],env=env,check=True,capture_output=True)
   process.communicate(timeout=10)
   assert process.returncode==130
   stopped=json.loads(next((root/'.opencode/shunt-runs').glob('*/report.json')).read_text())
   assert stopped['status']=='cancelled' and len(stopped['phases'])==1
   time.sleep(2)
   result=subprocess.run([sys.executable,'-m','opencode_shunt.cli','resume',str(root),'--verify-current','--auto'],cwd=root,env=env,capture_output=True,text=True,timeout=90)
  else:result=subprocess.run(argv,cwd=root,env=env,capture_output=True,text=True,timeout=100)
 else:
  result=subprocess.run(['opencode','run','--standalone','--auto','--agent','build' if scenario=='uninstall' else 'shunt','--format','json','Reply SMOKE_OK'],cwd=root,env=env,capture_output=True,text=True,timeout=40)
 (base/f'host-smoke-{scenario}-result.json').write_text(json.dumps({'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'request_count':len(requests)},indent=2))
 events=[json.loads(line) for line in result.stdout.splitlines() if line.startswith('{')]
 tool_events=[e for e in events if e.get('type')=='tool_use']
 print(json.dumps({'scenario':scenario,'returncode':result.returncode,'tools':[{"tool":e['part'].get('tool'),"status":e['part']['state']['status']} for e in tool_events],'stderr':result.stderr[-1000:],'request_models':[r.get('model') for r in requests]}))
 expected_failure=scenario in ('workflow-budget','workflow-timeout','workflow-auth','workflow-review','workflow-cost')
 if result.returncode and not expected_failure:
  print(result.stdout[-3000:]);raise SystemExit(result.returncode)
 if scenario.startswith('workflow'):
  workflow=json.loads(next((root/'.opencode/shunt-runs').glob('*/report.json')).read_text())
  expected={'workflow-budget':'budget_exhausted','workflow-timeout':'budget_exhausted','workflow-auth':'provider_error','workflow-review':'review_pending','workflow-cost':'budget_exhausted'}.get(scenario,'passed')
  assert workflow['status']==expected, (workflow['status'],workflow.get('error_code'))
  roles=[p['role'] for p in workflow['phases']]
  if not expected_failure and scenario!='workflow-cancel':assert roles==(['plan','implement','review'] if scenario!='workflow-repair' else ['plan','implement','implement','repair','review']), roles
  if scenario=='workflow-cost':assert len(requests)==0
  if scenario=='workflow-budget':assert len(requests)==1, len(requests)
  if scenario=='workflow-cancel':assert roles==['plan','plan','implement','review']
  if scenario=='workflow-review':assert roles==['plan','implement','review'], roles
  if not expected_failure and scenario!='workflow-cancel':assert workflow['budget_consumption']['calls']==len(requests), 'Missing or duplicate reservation'
  assert workflow['total_cost_usd'] is None
  print(json.dumps({'workflow':roles,'checks':[c['exit_code'] for c in workflow['checks']]}))
 if scenario=='uninstall':
  assert all(not any(t['function']['name'].startswith('shunt_') for t in r.get('tools',[])) for r in requests)
  assert (root/'.opencode/shunt-uninstalled-backup/plugins/shunt/index.ts').exists()
 if scenario in ('exact','retry'):
  assert any(e['part'].get('tool')=='shunt_exact' and e['part']['state']['status']=='completed' for e in tool_events), 'Exact tool did not complete'
 if scenario in ('direct-check','direct-escalation'):
  telemetry=[json.loads(line) for line in (base/'opencode-test/shunt/telemetry.jsonl').read_text().splitlines()]
  assert any(e.get('event')=='verification' and e.get('exitCode')==1 for e in telemetry), 'Native shell verification was not redirected with the real exit status'
  primary=[r for r in requests if r.get('tools') and not any('Repair the concrete failing checks' in str(m.get('content','')) for m in r.get('messages',[]) if m.get('role')=='system')]
  assert all(r['model']=='light' for r in primary), 'Direct primary must be economical'
  if scenario=='direct-escalation':
   routes=[e for e in telemetry if e.get('event')=='route-dispatch']
   assert len(routes)==1 and routes[0]['agent']=='shunt-repair' and routes[0]['model']=='mock/strong', 'Expert escalation must happen exactly once'
   assert [e['exitCode'] for e in telemetry if e.get('event')=='verification']==[1,1]
   assert any(r['model']=='strong' for r in requests if r.get('tools')), 'Expert did not execute' 
 if scenario=='denied':
  assert any(e['part'].get('tool')=='shunt_exact' and e['part']['state']['status']=='error' for e in tool_events), 'Host read denial did not propagate'
 if scenario.startswith('route') or scenario=='idle':
  expected='light' if scenario in ('route-light','idle') else 'strong'
  marker='Answer the bounded question' if scenario in ('route-light','idle') else 'Think through the requirements'
  children=[r for r in requests if any(marker in str(m.get('content','')) for m in r.get('messages',[]) if m.get('role')=='system')]
  assert children and all(r['model']==expected for r in children), 'Child was not routed to the configured model'
  forbidden={'edit','shell','execute','subagent','automation_create','delegate_write'}
  assert all(not (forbidden & {t['function']['name'] for t in r.get('tools',[])}) for r in children), 'Read-only child exposed write/admin tools'
 if scenario=='native-worker':
  assert any(r['model']=='light' and any('=== FILE: source.txt' in str(m.get('content','')) for m in r.get('messages',[])) for r in requests), 'Native worker bridge was not used'
  assert any(e['part'].get('tool')=='bulk_read' and 'analysed by mock/light' in str(e['part']) for e in tool_events), 'Bulk read did not return worker evidence'
 if scenario=='idle':
  telemetry=[json.loads(line) for line in (base/'opencode-test/shunt/telemetry.jsonl').read_text().splitlines()]
  assert not any(e.get('event')=='route-timeout' for e in telemetry), 'Completed child got a false timeout'
 if scenario=='retry':
  assert any(e.get('type')=='retry' and e.get('attempt')==2 for e in events), 'The configured first retry was not allowed'
 (base/f'host-smoke-{scenario}-requests.json').write_text(json.dumps(requests,indent=2))
finally: server.shutdown(); temporary.cleanup()
