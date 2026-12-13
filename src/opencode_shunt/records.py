"""Atomic run journals and metadata-only consultation commands."""
from __future__ import annotations
import json
import os
import pathlib
import re
import signal
import tempfile
from . import accounting


def write(path, value):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.shunt-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.write('\n')
        os.replace(temporary, path)
    finally:
        pathlib.Path(temporary).unlink(missing_ok=True)


def locate(repo, run_id=None):
    root = repo/'.opencode/shunt-runs'
    if run_id and run_id != 'last':
        if not re.fullmatch(r'[A-Za-z0-9_-]+', run_id):
            raise ValueError('Invalid run identifier')
        candidates = [root/run_id/'report.json']
    else:
        candidates = sorted(root.glob('*/report.json'), key=lambda p:p.stat().st_mtime, reverse=True)
    if not candidates or not candidates[0].is_file():
        raise ValueError('No Shunt run found. Ordinary chat usage is available with shunt usage --chat.')
    return candidates[0]


def identity(pid):
    try:
        # Linux process start time prevents signalling an unrelated reused PID.
        text = pathlib.Path(f'/proc/{pid}/stat').read_text()
        return text[text.rfind(')')+2:].split()[19]
    except (OSError, IndexError):
        return None


def alive(lock):
    pid = lock.get('pid')
    return type(pid) is int and pid > 1 and lock.get('identity') is not None and identity(pid) == lock['identity']


def cancel(repo):
    try:
        lock = json.loads((repo/'.opencode/shunt-runs/.lock').read_text())
        if not alive(lock):
            raise ValueError('No live controller owns this run. Inspect status or use resume.')
        os.kill(lock['pid'], signal.SIGINT)
        print('Cancellation requested. The controller will stop its phase and preserve the working files.')
        return 0
    except (ValueError, OSError, TypeError) as error:
        print(f'Cannot cancel: {error}')
        return 1


def attribute_phases(report, usage):
    """Attribute already-collected metadata, with no additional host or model calls."""
    parents={s['id']:s.get('parent_id') for s in usage.get('sessions',[])}
    for phase in report.get('phases',[]):
        owned=set(phase.get('session_ids',[]))
        while True:
            children={sid for sid,parent in parents.items() if parent in owned}
            if children<=owned:break
            owned.update(children)
        requests=[r for r in usage.get('requests',[]) if r.get('session_id') in owned]
        total=accounting.empty_tokens()
        for request in requests:
            if request.get('tokens'):accounting.add(total,request['tokens'])
        complete=bool(requests) and usage.get('coverage')=='complete' and all(r.get('tokens') is not None for r in requests)
        prices=[r.get('estimated_api_cost_usd') for r in requests]
        phase['usage']={'tokens':total,'total_tokens':sum(total.values()),
            'coverage':'complete' if complete else 'partial',
            'estimated_api_cost_usd':sum(prices) if complete and all(p is not None for p in prices) else None}


def public_report(report):
    """Export metadata, not task text, model responses, test output or credentials."""
    result = {k:report[k] for k in ('id','version','status','started_at','seconds','roles',
        'policy','decisions','usage','error_code','recovery','budget','review_state','checkpoint') if k in report}
    if 'budget' in result:
        result['budget']={k:v for k,v in result['budget'].items() if k in ('schema_version','profile','timeout','phase_timeout','max_calls','max_tokens','max_cost_usd','max_output_tokens')}
    result['phases'] = [{k:v for k,v in p.items() if k in ('role','model','status','seconds',
        'session_ids','requests','usage_unknown','purpose','error_code','usage')} for p in report.get('phases',[])]
    result['checks'] = [{k:v for k,v in c.items() if k in ('exit_code','seconds','model_calls','name')}
                        for c in report.get('checks',[])]
    result['findings'] = [{k:v for k,v in issue.items() if k in ('id','file','severity','state','check')}
                          for issue in report.get('findings',[])]
    return result


def consult(repo, command, *, run_id=None, json_output=False, chat=False, all_sessions=False, db=None):
    try:
        if chat or all_sessions:
            from .setup import assignments
            shared,local,_ = assignments(repo)
            prices=local.get('accounting',shared.get('accounting',{})).get('prices')
            result={'scope':'project sessions' if all_sessions else 'latest OpenCode session',
                    'usage':accounting.collect(repo,db=db,latest=not all_sessions,prices=prices)}
        else:
            target=locate(repo,run_id)
            report=json.loads(target.read_text())
            if report.get('usage'):attribute_phases(report,report['usage'])
            result=public_report(report)
            result['scope']='Shunt run '+report.get('id',target.parent.name)
            if command=='usage':
                ids={sid for p in report.get('phases',[]) for sid in p.get('session_ids',[])}
                if ids:
                    current=accounting.collect(repo,session_ids=ids,db=db,
                        prices=(report.get('usage') or {}).get('pricing'),
                        unmetered=(report.get('usage') or {}).get('unmetered',False))
                    if current['coverage']!='unavailable':
                        result['usage']=current
                        attribute_phases(result,current)
        if json_output:
            print(json.dumps(result,indent=2,ensure_ascii=False))
        else:
            print('Ámbito: '+result['scope'])
            if result.get('status'):
                print(f"Estado: {result['status']} | {result.get('seconds',0):.1f} s")
            if command in ('status','explain'):
                effective=result.get('policy',{})
                if effective:
                    print(f"Perfil: {effective.get('profile')} | planificación: {effective.get('plan')} | revisión: {effective.get('review')}")
                    signals=effective.get('risk_terms',[])+effective.get('sensitive_paths',[])
                    if signals:print('Señales de riesgo: '+', '.join(signals))
                for p in result.get('phases',[]):
                    phase_usage=p.get('usage',{})
                    amount=phase_usage.get('estimated_api_cost_usd')
                    cost=f'${amount:.6f} API' if amount is not None else 'coste desconocido'
                    print(f"  {p['role']}: {p['model']} — {p.get('status','recorded')} ({p.get('seconds',0):.1f}s, {phase_usage.get('total_tokens',0):,} tokens, {cost})")
                for d in result.get('decisions',[]):
                    print('  '+d.get('reason',str(d)))
                if result.get('error_code'): print('Motivo: '+result['error_code'])
                if result.get('recovery'): print('Siguiente paso: '+result['recovery'])
            usage=result.get('usage') or {}
            print(f"Tokens observados: {usage.get('total_tokens',0):,} | cobertura: {usage.get('coverage','unknown')}")
            for model,m in usage.get('by_model',{}).items():
                t=m['tokens']
                print(f"  {model}: {m['total_tokens']:,} tokens ({t['input']:,} entrada, "
                      f"{t['cache_read']:,} caché, {t['output']:,} salida, {t['reasoning']:,} razonamiento)")
            amount=usage.get('estimated_api_cost_usd')
            print(f'Equivalente API estimado: ${amount:.6f}' if amount is not None else 'Coste: desconocido (no significa cero).')
            if amount is None and usage.get('known_api_cost_usd',0)>0:
                print(f"Subtotal API estimado con precio conocido: ${usage['known_api_cost_usd']:.6f} (parcial).")
            print('El equivalente API no es una factura ni demuestra ahorro por sí solo.')
            if usage.get('gaps'):print('Cobertura pendiente: '+', '.join(usage['gaps']))
        return 0
    except (ValueError,OSError,TypeError) as error:
        print(f'Consulta no disponible: {error}')
        return 1
