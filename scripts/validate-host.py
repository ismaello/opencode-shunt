"""Run isolated host fixtures, never paid providers. Writes compact release evidence."""
import argparse,concurrent.futures,json,pathlib,subprocess,sys,time
p=argparse.ArgumentParser();p.add_argument('--out',required=True);args=p.parse_args()
scenarios=['exact','route-light','route-plan','denied','native-worker','retry','idle','direct-check','direct-escalation','workflow','workflow-repair','workflow-budget','workflow-cost','workflow-timeout','workflow-auth','workflow-review','workflow-cancel','workflow-deadline','uninstall']
def run(s):
 start=time.monotonic()
 try:
  r=subprocess.run([sys.executable,'scripts/smoke-opencode.py',s],capture_output=True,text=True,timeout=140)
  return {'scenario':s,'exit_code':r.returncode,'seconds':round(time.monotonic()-start,2),'output':r.stdout[-3500:],'stderr':r.stderr[-2000:]}
 except subprocess.TimeoutExpired:return {'scenario':s,'exit_code':124,'seconds':140}
rows=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
 for row in pool.map(run,scenarios):
  rows.append(row);print(json.dumps({k:v for k,v in row.items() if k not in ('output','stderr')}),flush=True)
path=pathlib.Path(args.out);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(rows,indent=2))
raise SystemExit(any(r['exit_code'] for r in rows))
