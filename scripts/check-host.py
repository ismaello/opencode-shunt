"""Run the no-paid-call host integration matrix and retain compact outcomes."""
import json,pathlib,subprocess,sys,time
root=pathlib.Path(__file__).resolve().parents[1]
scenarios=sys.argv[1:] or ['exact','route-light','route-plan','denied','native-worker','retry','idle','direct-check','direct-escalation','workflow','workflow-repair']
results=[]
for scenario in scenarios:
 start=time.monotonic()
 result=subprocess.run([sys.executable,str(root/'scripts/smoke-opencode.py'),scenario],cwd=root,capture_output=True,text=True,timeout=120)
 row={'scenario':scenario,'passed':result.returncode==0,'seconds':round(time.monotonic()-start,3)}
 print(json.dumps(row),flush=True)
 results.append(row)
 if result.returncode:
  print(result.stdout[-4000:]);print(result.stderr[-2000:]);raise SystemExit(result.returncode)
print(json.dumps({'passed':len(results),'paid_calls':0,'scenarios':results}),flush=True)
