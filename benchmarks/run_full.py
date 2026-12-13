"""Expand only after the clean micro suite passes; two equal-budget sequential shards."""
import argparse,hashlib,json,pathlib,subprocess,sys,time
from datetime import datetime,timezone
p=argparse.ArgumentParser();p.add_argument('--out',required=True);args=p.parse_args()
root=pathlib.Path(args.out).resolve()
deadline=time.monotonic()+900
while True:
 rows=[json.loads(p.read_text()) for p in (root/'micro').glob('result-*.json')]
 if len(rows)==24:break
 if time.monotonic()>deadline:raise SystemExit('Micro prerequisite not complete; no full calls started.')
 time.sleep(2)
if not all(r['success'] and r['usage']['coverage']=='complete' for r in rows):raise SystemExit('Micro did not pass; no full calls started.')
source=pathlib.Path(__file__).resolve().parents[1]
protocol={'started_at':datetime.now(timezone.utc).isoformat(),'attempts':216,'tasks':24,'development':16,'heldout':8,'repetitions':3,
 'concurrency':2,'order':'Two sequential shards, even/odd task index; rotate three arm orders across repetitions.',
 'budget_usd_equivalent':15,'budget_per_shard':7.5,'timeout_seconds':240,'output_limit':4096,
 'latency_scope':'Per-run wall time under at most two concurrent experiments; micro timings are single-experiment. Do not mix their latency distributions.',
 'source_sha256':{str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (source/'src/opencode_shunt').rglob('*') if p.is_file() and p.suffix in ('.py','.ts','.json')},
 'corpus_sha256':json.loads((root/'protocol.json').read_text())['corpus_sha256']}
(root/'full-protocol.json').write_text(json.dumps(protocol,indent=2))
processes=[]
for shard in range(2):
 log=(root/f'full-{shard}.log').open('w')
 process=subprocess.Popen([sys.executable,'benchmarks/run.py','full','--out',str(root),'--shard',f'{shard}/2'],stdout=log,stderr=subprocess.STDOUT)
 processes.append((process,log))
print('Full comparison started: 216 attempts, 2 equal-budget sequential shards.',flush=True)
for process,log in processes:
 code=process.wait();log.close()
 print(f'Shard finished with exit {code}',flush=True)
subprocess.run([sys.executable,'benchmarks/summarize.py',str(root/'full')],check=True)
