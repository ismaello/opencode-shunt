"""Summarize every attempt; never silently drop failures or unpriced usage."""
import argparse,csv,json,pathlib,statistics,math
p=argparse.ArgumentParser();p.add_argument('directory');args=p.parse_args()
root=pathlib.Path(args.directory)
rows=[json.loads(path.read_text()) for path in sorted(root.glob('result-*.json'))]
def median(values):return statistics.median(values) if values else None
def pct(values,q):
 ordered=sorted(values)
 return ordered[min(len(ordered)-1,max(0,math.ceil(q*len(ordered))-1))] if ordered else None
by_task={}
for row in rows:by_task.setdefault(row['task'],{}).setdefault(row['arm'],[]).append(row)
summary=[]
for task,arms in sorted(by_task.items()):
 item={'task':task}
 for arm in ('strong','cheap','shunt'):
  group=arms.get(arm,[]);priced=[r['usage']['estimated_api_cost_usd'] for r in group if r['usage'].get('estimated_api_cost_usd') is not None]
  item[arm]={'attempts':len(group),'successes':sum(r['success'] for r in group),
   'seconds':median([r['seconds'] for r in group]),'p90_seconds':pct([r['seconds'] for r in group],.9),
   'tokens':median([r['usage']['total_tokens'] for r in group]),'api_usd':median(priced) if len(priced)==len(group) else None,
   'all_usage_complete':all(r['usage']['coverage']=='complete' for r in group)}
 for ref in ('strong','cheap'):
  a,b=item[ref],item['shunt']
  item['vs_'+ref]={name:100*(a[field]-b[field])/a[field] if a[field] and b[field] is not None else None
       for name,field in [('time_saved_pct','seconds'),('tokens_saved_pct','tokens'),('cost_saved_pct','api_usd')]}
 summary.append(item)
aggregate={}
for arm in ('strong','cheap','shunt'):
 group=[r for r in rows if r['arm']==arm];successful=sum(r['success'] for r in group)
 costs=[r['usage'].get('estimated_api_cost_usd') for r in group]
 known=sum(c for c in costs if c is not None)
 aggregate[arm]={'attempts':len(group),'successes':successful,'known_api_usd':known,
  'unpriced_attempts':sum(c is None for c in costs),'cost_per_completed_task':known/successful if successful and all(c is not None for c in costs) else None,
  'median_seconds':median([r['seconds'] for r in group]),'p90_seconds':pct([r['seconds'] for r in group],.9),
  'observed_tokens':sum(r['usage']['total_tokens'] for r in group)}
pairs={}
lookup={(r['task'],r['repetition'],r['arm']):r for r in rows}
for ref in ('strong','cheap'):
 ratios=[];time_ratios=[]
 for row in rows:
  control=lookup.get((row['task'],row['repetition'],ref))
  if row['arm']!='shunt' or not row['success'] or not control or not control['success']:continue
  left=control['usage'].get('estimated_api_cost_usd');right=row['usage'].get('estimated_api_cost_usd')
  if left and right is not None:ratios.append(1-right/left)
  time_ratios.append(row['seconds']/control['seconds']-1)
 pairs[ref]={'successful_pairs':len(time_ratios),'median_cost_saved_pct':100*median(ratios) if ratios else None,
  'median_time_penalty_pct':100*median(time_ratios) if time_ratios else None,'p90_time_penalty_pct':100*pct(time_ratios,.9) if time_ratios else None}
result={'cases':summary,'aggregate':aggregate,'paired_successful':pairs,'method':'Per-exercise medians include every attempt; paired performance uses only both-success pairs and is accompanied by all-attempt success/cost totals. Tokens include cached input. Prices are API equivalents, not invoices.'}
(root/'comparison.json').write_text(json.dumps(result,indent=2))
with (root/'comparison.csv').open('w',newline='') as f:
 writer=csv.writer(f);writer.writerow(['task','arm','successes','attempts','median_seconds','median_tokens','median_api_usd','complete_usage'])
 for item in summary:
  for arm in ('strong','cheap','shunt'):
   v=item[arm];writer.writerow([item['task'],arm,v['successes'],v['attempts'],v['seconds'],v['tokens'],v['api_usd'],v['all_usage_complete']])
lines=['# Comparativa OpenAI / Shunt','','Medianas por ejercicio. Tiempo en segundos; tokens con caché; USD equivalentes API. Los fallos permanecen en la muestra.','','| Ejercicio | Alternativa | Éxitos | Tiempo | Tokens | USD |','|---|---|---:|---:|---:|---:|']
for item in summary:
 for arm,label in [('strong','OpenAI fuerte'),('cheap','OpenAI barato'),('shunt','Shunt · 2 modelos OpenAI')]:
  v=item[arm]
  if not v['attempts']:continue
  cost=f"{v['api_usd']:.6f}" if v['api_usd'] is not None else 'desconocido'
  lines.append(f"| {item['task']} | {label} | {v['successes']}/{v['attempts']} | {v['seconds']:.2f} | {v['tokens']:,.0f} | {cost} |")
lines+=['','El ahorro frente al modelo fuerte no mide por sí solo el valor añadido de Shunt: la referencia con el económico muestra cuánto procede de elegir un modelo más barato.','', '```json',json.dumps({'aggregate':aggregate,'paired_successful':pairs},indent=2),'```']
(root/'COMPARATIVA.md').write_text('\n'.join(lines)+'\n')
print(json.dumps({'attempts':len(rows),'aggregate':aggregate,'paired_successful':pairs},indent=2))
