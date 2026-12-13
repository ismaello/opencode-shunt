"""Bounded state machine. Only configured checks can authorize automatic repair."""
from __future__ import annotations
from datetime import datetime, timezone
import hashlib
import json
import os
import pathlib
import subprocess
import signal
import sys
import time
import uuid

from . import accounting, evidence, paths, policy, records, workflow as io
from .setup import assignments
from .budget import Budget


class Halt(ValueError):
    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code


def snapshot(repo):
    ignored={'.git','.opencode','node_modules','.venv','venv','__pycache__','.pytest_cache','dist','build'}
    result={}
    total=0
    for base,directories,names in os.walk(repo,followlinks=False):
        directories[:]=[d for d in directories if d not in ignored and not pathlib.Path(base,d).is_symlink()]
        for name in sorted(names):
            path=pathlib.Path(base,name)
            if path.is_symlink():
                result[str(path.relative_to(repo))]='symlink:'+os.readlink(path)
                continue
            size=path.stat().st_size
            total+=size
            if len(result)>20000 or total>128*1024*1024:
                raise ValueError('Project snapshot exceeds the supported size; narrow the working directory.')
            result[str(path.relative_to(repo))]=hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def changed(before,after):
    return sorted(k for k in before.keys() | after.keys() if before.get(k)!=after.get(k))


def command(value):
    if not isinstance(value,list) or not value or not all(isinstance(s,str) and s and '\0' not in s for s in value):
        raise ValueError('Verification must be a nonempty argv array')
    return value


def run(repo, *, task=None, plan=False, review=False, auto=False, timeout=None,
        phase_timeout=None, protect=None, profile=None, max_calls=None, max_tokens=None,
        max_cost_usd=None, resume=None, verify_current=False):
    repo=pathlib.Path(repo).resolve()
    started=time.monotonic()
    previous_seconds=0
    report={'version':paths.version(),'status':'running','phases':[],'checks':[],
            'reviews':[],'findings':[],'decisions':[],'total_cost_usd':None}
    folder=None; lock_stream=None; owns=False; previous_sigterm=None
    shared=local={}; prices=None; state_path=None; budget_server=None

    def save():
        if folder:
            report['seconds']=round(previous_seconds+time.monotonic()-started,3)
            records.write(folder/'report.json',report)

    def note(reason, **details):
        report['decisions'].append({'reason':reason,**details})
        save()

    def remaining(limit):
        left=report['budget']['timeout']-previous_seconds-(time.monotonic()-started)
        if left<=0:raise Halt('budget_exhausted','total_timeout')
        return min(left,limit)

    def intact():
        current=io.protected(repo,report['protect'])
        frozen=report['protected_hashes']
        differences=[name for name,digest in frozen.items() if current.get(name)!=digest]
        new_configs=[p for p in current if p not in frozen and (p.startswith('.opencode/') or pathlib.Path(p).name in ('opencode.json','opencode.jsonc'))]
        if differences or new_configs:
            raise Halt('protected_files_changed','protected_files_changed')

    def checkpoint():
        intact()
        report['working_snapshot']=snapshot(repo)
        report['checkpoint']=report['state']
        save()

    def refresh_usage():
        ids={sid for p in report['phases'] for sid in p.get('session_ids',[])}
        unmetered=False
        log=folder/'telemetry/telemetry.jsonl'
        if log.exists():
            for line in log.read_text().splitlines():
                try:event=json.loads(line)
                except ValueError:continue
                if event.get('event')=='native-worker' and event.get('sessionID') in ids:
                    unmetered=True
        if ids:
            usage=accounting.collect(repo,session_ids=ids,prices=prices,unmetered=unmetered)
        else:
            usage={'coverage':'partial' if report['phases'] else 'empty','total_tokens':0,
                   'gaps':['no_session_identifiers'] if report['phases'] else [],
                   'estimated_api_cost_usd':None,'actual_billed_usd':None,'by_model':{},'pricing':prices}
        admitted=report.get('budget_consumption',{}).get('calls',0)
        recorded=len(usage.get('requests',[]))
        if admitted>recorded:
            usage['gaps']=sorted(set(usage.get('gaps',[])) | {'admitted_requests_without_complete_usage'})
            usage['coverage']='partial'
            usage['estimated_api_cost_usd']=None
        elif recorded>admitted:
            usage['gaps']=sorted(set(usage.get('gaps',[])) | {'unverified_budget_admissions'})
            usage['coverage']='partial'
            usage['estimated_api_cost_usd']=None
            if report['status']=='passed':report.update(status='failed',error_code='unverified_budget_admissions')
        usage['unmetered']=unmetered
        report['usage']=usage
        records.attribute_phases(report,usage)

    def call(role,prompt,purpose=None):
        intact()
        budget=dict(budget_server.state)
        if budget['calls']>=budget['max_calls']:raise Halt('budget_exhausted','model_calls')
        duration=remaining(report['budget']['phase_timeout'])
        record={'role':role,'model':report['roles'][role],'status':'running',
                'session_ids':[],'requests':0,'purpose':purpose or role}
        report['state']=purpose or role
        report['phases'].append(record)
        save()
        print(f"{role}: {record['model']} | {purpose or role}",flush=True)
        def progress(value):
            record.update(value)
            save()
        env={'SHUNT_PHASE_TIMEOUT_MS':str(max(1,int(duration*1000))),
             **budget_server.activate(record['model']),
             'SHUNT_DATA_DIR':str(folder/'telemetry')}
        try:
            answer,value=io.phase(repo,role,record['model'],prompt,duration,auto,progress=progress,env=env)
            record.update(value,status='completed')
        except io.PhaseError as error:
            record.update(error.record,status='failed',error_code=error.code,usage_unknown=True)
            save()
            state=budget_server.state
            if state.get('exhausted'):
                raise Halt('budget_exhausted',state['exhausted']) from None
            raise Halt('budget_exhausted' if error.code=='timeout' else 'provider_error',error.code) from None
        finally:
            # Test adapters / older event streams may not update the transport ledger.
            state=budget_server.state
            if state['calls']==budget['calls']:
                state['calls']+=max(record.get('requests',0),1)
                records.write(state_path,state)
            budget_server.deactivate()
            report['budget_consumption']=dict(state)
            save()
        checkpoint()
        return answer

    def check(name,argv):
        intact()
        report['state']='verification'
        save()
        result=io.verify(repo,argv,remaining(45))
        result['name']=name
        report['checks'].append(result)
        checkpoint()
        return result

    try:
        if sys.platform!='linux':raise ValueError('Controlled execution and recovery currently require Linux.')
        shared,local,routing=assignments(repo)
        config=policy.settings({**shared.get('workflow',{}),**local.get('workflow',{})})
        for key,value in [('profile',profile),('timeout',timeout),('phase_timeout',phase_timeout),
                          ('max_calls',max_calls),('max_tokens',max_tokens),('max_cost_usd',max_cost_usd)]:
            if value is not None:config[key]=value
        config=policy.settings(config)
        prices=accounting.validate_prices(local.get('accounting',shared.get('accounting',{})).get('prices'))
        if config['max_cost_usd'] is not None and not prices:
            raise ValueError('A dated price file is required for a monetary budget; otherwise use calls/time limits.')
        if routing.get('mode')!='enforce':raise ValueError('shunt run requires routing.mode=enforce. Run shunt setup.')
        verify=command(routing.get('verification'))
        maps=[c.get('workflow',{}).get('review_checks',{}) for c in (shared,local)]
        if any(not isinstance(c,dict) for c in maps):raise ValueError('review_checks must be a map')
        trusted_checks=maps[0] | maps[1]
        if not isinstance(trusted_checks,dict):raise ValueError('review_checks must be a map of trusted names to argv')
        for name,argv in trusted_checks.items():
            if not isinstance(name,str) or not name or len(name)>80:raise ValueError('Invalid trusted check name')
            command(argv)
        required=['plugins/shunt/index.ts','lib/controller-budget.ts','lib/policy.ts','policy.json']
        if any(not (repo/'.opencode'/name).is_file() or
               hashlib.sha256((repo/'.opencode'/name).read_bytes()).digest()!=hashlib.sha256((paths.runtime()/name).read_bytes()).digest() for name in required):
            raise ValueError('The installed runtime needs Shunt 4.3. Run shunt update before controlled execution.')
        roles={key:routing.get('models',{}).get(key) for key in ('plan','implement','review','repair')}
        from .native_config import MODEL
        if any(not isinstance(ref,str) or not MODEL.fullmatch(ref) for ref in roles.values()):
            raise ValueError('Complete the role assignments with shunt setup.')
        allowed=shared.get('allowedProviders')
        if local.get('allowedProviders') is not None:
            allowed=[p for p in local['allowedProviders'] if allowed is None or p in allowed]
        if allowed is not None and any(ref.split('/')[0] not in allowed for ref in roles.values()):
            raise ValueError('A role is outside the configured provider policy.')
        configuration_hash=hashlib.sha256(json.dumps([shared,local],sort_keys=True).encode()).hexdigest()
        runs=repo/'.opencode/shunt-runs';runs.mkdir(parents=True,exist_ok=True)
        import fcntl
        lock_stream=(runs/'controller.lock').open('a+')
        try:fcntl.flock(lock_stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise Halt('busy','another_controller') from None
        lock=runs/'.lock'
        if lock.exists():
            try:old=json.loads(lock.read_text())
            except ValueError:raise Halt('busy','legacy_or_unknown_lock') from None
            if not isinstance(old,dict) or records.alive(old):raise Halt('busy','another_controller')
        if resume:
            target=records.locate(repo,resume)
            previous=json.loads(target.read_text())
            if previous.get('schema_version')!=2:raise ValueError('This run cannot be resumed by the current controller.')
            if previous.get('status')=='passed':raise ValueError('Run already completed; no work repeated.')
            if previous['configuration_hash']!=configuration_hash:raise ValueError('Configuration changed; start a new run after reviewing it.')
            if snapshot(repo)!=previous['working_snapshot'] and not verify_current:
                raise ValueError('Working files changed since the checkpoint. Inspect the diff, then resume --verify-current to recheck them.')
            report=previous
            folder=target.parent
            previous_seconds=report.get('seconds',0)
            report['status']='running'
            report.pop('error_code',None)
            task=report['task'];plan=report['requested_plan'];review=report['requested_review'];auto=auto or report['auto']
            intact()
            if snapshot(repo)!=report['working_snapshot'] and not verify_current:
                raise ValueError('Working files changed since the checkpoint. Inspect the diff, then resume --verify-current to recheck them.')
            for item in report['phases']:
                if item['status']=='running':item.update(status='interrupted',usage_unknown=True)
            note('Resume revalidates the current files; implementation is not replayed blindly.')
        else:
            if not isinstance(task,str) or not task.strip():raise ValueError('A concrete task is required.')
            run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]
            folder=runs/run_id;folder.mkdir(mode=0o700)
            report.update(id=run_id,schema_version=2,started_at=datetime.now(timezone.utc).isoformat(),
                task=task,roles=roles,verification=verify,budget=config,configuration_hash=configuration_hash,
                protect=protect or [],requested_plan=plan,requested_review=review,auto=auto,
                protected_hashes=io.protected(repo,protect or []),working_snapshot=snapshot(repo),
                original_snapshot=snapshot(repo),repairs_used=0,implementation_started=False,
                implementation_completed=False,context={},state='prepared',review_state='not_requested')
        records.write(lock,{'pid':os.getpid(),'identity':records.identity(os.getpid()),'run_id':report['id']})
        owns=True
        def stop_requested(signum,frame):raise KeyboardInterrupt
        previous_sigterm=signal.signal(signal.SIGTERM,stop_requested)
        state_path=folder/'budget.json'
        if resume:
            records.write(state_path,report['budget_consumption'])
        if not state_path.exists():
            records.write(state_path,{'schema_version':1,'calls':0,'reserved_tokens':0,'reserved_cost_usd':0,
                'max_calls':report['budget']['max_calls'],'max_tokens':report['budget']['max_tokens'],
                'max_cost_usd':report['budget']['max_cost_usd'],
                'max_output_tokens':report['budget']['max_output_tokens'],'prices':prices})
        budget_server=Budget(state_path,json.loads(state_path.read_text()),
            deadline=started+report['budget']['timeout']-previous_seconds).start()
        selected=policy.decide(task,report['budget']['profile'],plan=plan,review=review)
        report['policy']=selected
        save()
        note('Policy selected without a classifier model.',**selected)
        common=(task+'\nWork only within this scope. Preserve existing tests and .opencode/configuration. '
                'Do not delegate or alter budgets. Batch relevant reads; do not inspect unrelated files. '
                'The controller runs acceptance checks. Report results concisely.')
        if selected['plan'] and not report['context'].get('plan') and not report['implementation_started']:
            report['context']['plan']=call('plan',common+'\nReturn at most three concrete plan steps and acceptance criteria. No edits.')[-6000:]
            save()
        if not report['implementation_started']:
            report['implementation_started']=True;save()
            answer=call('implement',common+('\nPlan:\n'+report['context']['plan'] if report['context'].get('plan') else '')+
                        '\nImplement the scoped change. Avoid duplicate full test runs.')
            report['context']['summary']=answer[-4000:]
            report['implementation_completed']=True;save()
        while True:
            result=check('acceptance',verify)
            failures=[] if result['exit_code']==0 else [result]
            for name in report.get('required_review_checks',[]):
                extra=check(name,trusted_checks[name])
                if extra['exit_code']!=0:failures.append(extra)
            touched=changed(report['original_snapshot'],report['working_snapshot'])
            selected=policy.decide(task,report['budget']['profile'],plan=plan,review=review,changed_paths=touched)
            report['policy']=selected
            if not failures and selected['review']:
                note('Review requested by the effective policy.',paths=touched[:100])
                answer=call('review',common+'\nInspect only relevant changed source and requirements. Do not invent new requirements or numerical guarantees. '
                    'Passing tests is evidence with limited scope. Return JSON: '
                    '{"verdict":"pass" or "repair","issues":[{"file":"path","problem":"defect",'
                    '"evidence":"concrete evidence","severity":"suggestion" or "important" or "critical",'
                    '"check":"optional existing trusted check name"}],"checked":["requirements checked"]}. '
                    'A suggested command or test cannot authorize repair. Available trusted checks: '+json.dumps(sorted(trusted_checks))+
                    '\nChanged paths: '+json.dumps(touched[:100])+'\nConfigured acceptance checks passed. '
                    'Read source evidence; the implementer summary is not a proof.')
                verdict=evidence.parse(answer)
                report['reviews'].append(verdict)
                new_findings=evidence.findings(verdict,repo,trusted_checks)
                required=set(report.get('required_review_checks',[]))
                checked={}
                for finding in new_findings:
                    name=finding.get('check')
                    if name:
                        if name not in checked:checked[name]=check(name,trusted_checks[name])
                        if checked[name]['exit_code']!=0:
                            finding['state']='confirmed';required.add(name)
                            if checked[name] not in failures:failures.append(checked[name])
                    if not any(f['id']==finding['id'] and f['state']==finding['state'] for f in report['findings']):
                        report['findings'].append(finding)
                report['required_review_checks']=sorted(required)
                if not failures:
                    pending=[f for f in new_findings if f['state']=='unconfirmed']
                    if pending:
                        report['review_state']='pending_evidence'
                        note('Unconfirmed review findings do not authorize automatic repair.',finding_ids=[f['id'] for f in pending])
                        raise Halt('review_pending','unconfirmed_review')
                    report['review_state']='passed_with_notes' if new_findings else 'passed'
            if not failures:
                report.update(status='passed',state='completed')
                note('Configured checks passed; no further phase is required by this policy.')
                break
            used=report['repairs_used']
            if used>=selected['repairs']:raise Halt('incomplete','repair_limit')
            role='repair' if used>=1 and selected['expert'] else 'implement'
            report['repairs_used']+=1
            note('A configured check failed; one bounded repair is authorized.',role=role,checks=[f['name'] for f in failures])
            answer=call(role,common+'\nRepair only these actual configured-check failures. '
                        'Preserve acceptance tests and avoid unrelated changes.\n'+json.dumps(failures,ensure_ascii=False)[-14000:])
            report['context']['summary']=answer[-4000:]
            save()
    except KeyboardInterrupt:
        report.update(status='cancelled',error_code='user_interrupt')
    except Halt as error:
        report.update(status=error.status,error_code=error.code)
    except (ValueError,OSError,TimeoutError,subprocess.SubprocessError) as error:
        report.update(status='failed',error_code=type(error).__name__)
        # Configuration diagnostics are concise; never include host stdout/transcripts.
        report['diagnostic']=str(error)[:500]
        print(str(error),flush=True)
    finally:
        if folder:
            if report.get('status')!='passed':
                report['recovery']={
                    'review_pending':'Review the finding and strengthen configured checks before a new run.',
                    'budget_exhausted':'Inspect shunt usage and the working diff. Start a new explicit run with reviewed limits; resume does not reset consumed budgets.',
                    'protected_files_changed':'Inspect the protected-file diff. Restore the trusted files yourself before resuming, or start a new run after reviewing the new acceptance contract.',
                }.get(report['status'],
                    ('Reconnect OpenAI with opencode auth login, then ' if report.get('error_code')=='authentication' else '')+
                    f"Inspect the working diff and use shunt resume --run {report.get('id')} --verify-current when appropriate.")
            if budget_server:
                budget_server.close()
                records.write(state_path,budget_server.state)
                report['budget_consumption']=dict(budget_server.state)
            try:refresh_usage()
            except (ValueError,OSError):report['usage']={'coverage':'unavailable','total_tokens':0,'estimated_api_cost_usd':None}
            save()
        if owns:
            (repo/'.opencode/shunt-runs/.lock').unlink(missing_ok=True)
        if previous_sigterm is not None:signal.signal(signal.SIGTERM,previous_sigterm)
        if lock_stream:lock_stream.close()
    print(f"Shunt: {report['status']} ({report.get('seconds',time.monotonic()-started):.1f}s)")
    if folder:
        print('Report: '+str(folder/'report.json'))
        usage=report.get('usage',{})
        print(f"Tokens: {usage.get('total_tokens',0):,} | coverage: {usage.get('coverage','unknown')}")
    return 0 if report['status']=='passed' else 130 if report['status']=='cancelled' else 1
