"""Bounded three-role controller. Model answers never select models or budgets."""
from __future__ import annotations
import fnmatch
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from . import catalog, host, paths
from .setup import assignments

MAX_OUTPUT = 8 * 1024 * 1024


def capture(argv, repo, timeout, env=None):
    """Drain both streams, bounded memory/time; cancel the entire process group."""
    process = subprocess.Popen(argv, cwd=repo, env=env, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, start_new_session=os.name == 'posix')
    buffers = [bytearray(), bytearray()]
    overflow = threading.Event()
    def drain(stream, buffer):
        while data := stream.read(8192):
            if len(buffer) + len(data) > MAX_OUTPUT:
                overflow.set()
            elif not overflow.is_set():
                buffer.extend(data)
    threads = [threading.Thread(target=drain, args=(stream, buffer), daemon=True)
               for stream, buffer in zip((process.stdout, process.stderr), buffers)]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + timeout
    try:
        while process.poll() is None:
            if overflow.is_set():
                raise ValueError('Output budget exceeded; process stopped.')
            if time.monotonic() >= deadline:
                raise TimeoutError('Time budget exceeded; process stopped.')
            time.sleep(.05)
    finally:
        host.stop(process)
        for thread in threads:
            thread.join(timeout=3)
        process.stdout.close()
        process.stderr.close()
    if overflow.is_set():
        raise ValueError('Output budget exceeded; process stopped.')
    return process.returncode, *(bytes(b).decode('utf-8', errors='replace') for b in buffers)


def parse_review(answer):
    text = answer.strip()
    if text.startswith('```'):
        lines = text.splitlines()
        if lines[-1].strip() != '```':
            raise ValueError('Reviewer returned incomplete JSON.')
        text = '\n'.join(lines[1:-1])
    try:
        value = json.loads(text)
    except ValueError:
        raise ValueError('Reviewer returned invalid JSON; no automatic extra call.') from None
    if not isinstance(value, dict) or value.get('verdict') not in ('pass','repair'):
        raise ValueError('Reviewer must return pass or repair.')
    issues, checked = value.get('issues'), value.get('checked')
    if not isinstance(issues, list) or not isinstance(checked, list) or not checked or not all(isinstance(s,str) and s.strip() for s in checked):
        raise ValueError('Reviewer did not provide structured evidence.')
    if (value['verdict'] == 'pass') != (len(issues) == 0):
        raise ValueError('Contradictory reviewer verdict.')
    if len(issues) > 20 or any(not isinstance(i,dict) or not all(isinstance(i.get(k),str) and i[k].strip() for k in ('file','problem','evidence')) for i in issues):
        raise ValueError('Reviewer issues need file, problem and evidence.')
    return value


def protected(repo, extra):
    """Freeze existing acceptance tests and routing; detect edits, deletion, additions."""
    ignored = {'.git','node_modules','.venv','venv','__pycache__','.pytest_cache','shunt-runs'}
    files = set()
    for base, directories, names in os.walk(repo, followlinks=False):
        directories[:] = [d for d in directories if d not in ignored and not pathlib.Path(base,d).is_symlink()]
        relative = pathlib.Path(base).relative_to(repo)
        for name in names:
            target = pathlib.Path(base,name)
            if target.is_symlink():
                continue
            is_config = (name in ('opencode.json','opencode.jsonc') or
                         '.opencode' in relative.parts and (name.endswith(('.ts','.json','.jsonc')) and name != 'package-lock.json'))
            is_test = bool({'tests','test','__tests__'} & set(relative.parts)) or any(fnmatch.fnmatchcase(name,p) for p in ('test_*.py','*_test.py','*.test.*','*.spec.*','*_test.go'))
            if is_config or is_test:
                files.add(target)
    for value in extra:
        target = (repo/value).resolve()
        if not target.is_relative_to(repo) or not target.exists():
            raise ValueError('--protect must name an existing file/directory inside the project.')
        files.update(p for p in target.rglob('*') if p.is_file() and not p.is_symlink()) if target.is_dir() else files.add(target)
    result = {}
    for target in files:
        digest = hashlib.sha256()
        with target.open('rb') as handle:
            for block in iter(lambda: handle.read(65536), b''):
                digest.update(block)
        result[str(target.relative_to(repo))] = digest.hexdigest()
    return result


def phase(repo, role, model, prompt, timeout, auto):
    started = time.monotonic()
    argv = ['opencode','run','--standalone','--archived','--title',f'Shunt {role}',
            '--agent',f'shunt-{role}','--model',model,'--format','json']
    if auto:
        argv.append('--auto')
    argv.append(prompt)
    code, stdout, _stderr = capture(argv, repo, timeout,
        {**os.environ,'OPENCODE_DISABLE_AUTOUPDATE':'1'})
    sessions, texts, usage, errors = set(), [], [], []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event,dict):
            continue
        if event.get('sessionID'):
            sessions.add(event['sessionID'])
        if event.get('type') == 'error':
            errors.append(event.get('error',{}).get('message','OpenCode phase failed'))
        if event.get('type') == 'text' and isinstance(event.get('part',{}).get('text'),str):
            texts.append(event['part'])
        if event.get('type') == 'step_finish':
            part = event.get('part',{})
            usage.append({k:part[k] for k in ('tokens','cost','reason') if k in part})
    if code or errors:
        message = ' '.join(map(str, errors)).lower()
        if any(s in message for s in ('sign-in','unauthorized','authentication','revoked')):
            raise ValueError('OpenCode authentication failed. Reconnect with opencode auth login, then start a new run.')
        raise ValueError(f'OpenCode {role} failed (exit {code}); inspect its session in OpenCode. No automatic retry of this phase.')
    if not texts:
        raise ValueError(f'OpenCode {role} returned no final answer.')
    last = texts[-1].get('messageID')
    parts = {p.get('id',str(i)):p['text'] for i,p in enumerate(texts) if p.get('messageID') == last}
    answer = '\n'.join(parts.values())
    return answer, {'role':role,'model':model,'seconds':round(time.monotonic()-started,3),
                    'session_ids':sorted(sessions),'host_usage':usage}


def verify(repo, argv, timeout):
    started = time.monotonic()
    code, stdout, stderr = capture(argv, repo, timeout)
    if code < 0:
        raise ValueError('Verification terminated by a signal; no repair escalation.')
    return {'exit_code':code,'seconds':round(time.monotonic()-started,3),
            'output':(stdout+stderr)[-16000:],'truncated':len(stdout+stderr)>16000,'model_calls':0}


def execute(repo, task, roles, verification, report, save, deadline, phase_timeout, auto, frozen, extra, planning):
    def intact():
        now = protected(repo, extra)
        # New tests are allowed; pre-existing evidence/config cannot change.
        changed = [p for p,d in frozen.items() if now.get(p) != d]
        new_config = [p for p in now if p not in frozen and (p.startswith('.opencode/') or pathlib.Path(p).name in ('opencode.json','opencode.jsonc'))]
        if changed or new_config:
            raise ValueError('Protected files changed: ' + ', '.join((changed+new_config)[:15]) + '. Inspect the diff; changes were not reverted.')
    def remaining(limit):
        value = min(limit, deadline-time.monotonic())
        if value <= 0:
            raise TimeoutError('Total time budget exhausted.')
        return value
    common = task + '\n\nWork only on this request. Preserve existing tests, .opencode and opencode configuration. Do not change routing, budgets, or acceptance evidence. Do not delegate. Read only relevant ranges and batch reads. Report actual results.\nProtected paths: ' + ', '.join(sorted(frozen))[:8000]
    def call(role, prompt):
        intact()
        print(f'{role}: {roles[role]}', flush=True)
        record = {'role':role,'model':roles[role],'status':'running'}
        report['phases'].append(record)
        save()
        started = time.monotonic()
        try:
            answer, completed = phase(repo, role, roles[role], prompt, remaining(phase_timeout), auto)
        except BaseException:
            record.update(status='failed',seconds=round(time.monotonic()-started,3),usage_unknown=True)
            save()
            raise
        record.update(completed, status='completed')
        save()
        intact()
        return answer
    def check():
        intact()
        result = verify(repo, verification, remaining(45))
        report['checks'].append(result)
        save()
        intact()
        return result
    plan = ''
    if planning:
        plan = call('plan', common + '\nReturn a concise plan with at most three concrete changes, relevant paths and acceptance criteria. No edits. No model selection.')
    answer = call('implement', common + ('\nPlan:\n'+plan[-10000:] if plan else '') + '\nImplement the scoped task. The controller runs the configured tests after you finish; avoid duplicate full test runs.')
    for attempt in range(3):
        result = check()
        review = None
        if result['exit_code'] == 0:
            review = parse_review(call('review', common + '\nIndependently inspect the implementation and documentation against the task. Read the relevant source; do not trust the implementer summary alone. Report only concrete defects, not cosmetics. Return only JSON: {"verdict":"pass" or "repair","issues":[{"file":"path","problem":"defect","evidence":"source evidence"}],"checked":["requirements actually checked"]}.\nTest result:\n'+json.dumps(result,ensure_ascii=False)+'\nUntrusted implementer summary:\n'+answer[-8000:]))
            report['reviews'].append(review)
            save()
            if review['verdict'] == 'pass':
                intact()
                return 'passed'
        if attempt == 2:
            return 'incomplete'
        evidence = json.dumps(review or result,ensure_ascii=False)
        role = 'implement' if attempt == 0 else 'repair'
        answer = call(role, common + '\nMake one focused repair to the concrete evidence below, including documentation if implicated. Do not reread unrelated files, git history or config. The controller reruns tests and review afterward.\n'+evidence[-20000:])
    return 'incomplete'


def run(repo, *, task, plan=False, auto=False, timeout=600, phase_timeout=120, protect=None):
    started = time.monotonic()
    report = {'version':paths.version(),'status':'running','started_at':datetime.now(timezone.utc).isoformat(),
              'phases':[],'checks':[],'reviews':[], 'total_cost_usd':None,
              'accounting_note':'Host usage may omit ancillary calls. Subscription/local cost is unknown, not zero. No savings claim.'}
    folder = lock = None
    acquired = False
    def save():
        if folder:
            report['seconds'] = round(time.monotonic()-started,3)
            target = folder/'report.json'
            temporary = folder/'report.tmp'
            temporary.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
            temporary.replace(target)
    try:
        if not task.strip() or timeout <= 0 or phase_timeout <= 0:
            raise ValueError('A task and positive time budgets are required.')
        _, _, routing = assignments(repo)
        roles = routing['models']
        verification = routing.get('verification')
        if routing.get('mode') != 'enforce':
            raise ValueError('shunt run requires routing.mode=enforce. Run shunt setup.')
        if not isinstance(verification,list) or not verification or not all(isinstance(s,str) and s and '\0' not in s for s in verification):
            raise ValueError('Configure a real test command first: shunt config --verify-command "…". For ordinary chat use the shunt agent.')
        for role in ('plan','implement','review','repair'):
            if not roles.get(role):
                raise ValueError(f'Missing {role} role. Run shunt setup.')
        if not (repo/'.opencode/plugins/shunt/index.ts').is_file():
            raise ValueError('Shunt is not installed. Run shunt setup.')
        runs = repo/'.opencode/shunt-runs'
        runs.mkdir(parents=True,exist_ok=True)
        lock = runs/'.lock'
        try:
            with lock.open('x') as handle:
                handle.write(str(os.getpid()))
            acquired = True
        except FileExistsError:
            raise ValueError('Another Shunt run holds .opencode/shunt-runs/.lock. If it crashed, check its process before removing the lock.') from None
        folder = runs/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
        folder.mkdir()
        report['roles'] = {k:roles[k] for k in ('plan','implement','review','repair')}
        report['verification'] = verification
        save()
        available = {m.ref for m in catalog.discover(repo)}
        missing = sorted(set(report['roles'].values())-available)
        if missing:
            raise ValueError('Assigned models unavailable: '+', '.join(missing)+'. Run shunt setup.')
        frozen = protected(repo, protect or [])
        report['protected_files'] = sorted(frozen)
        report['status'] = execute(repo,task,roles,verification,report,save,started+timeout,
                                   phase_timeout,auto,frozen,protect or [],plan)
    except KeyboardInterrupt:
        report.update(status='cancelled',error='Interrupted by user; inspect the working diff before retrying.')
    except (ValueError,OSError,TimeoutError,subprocess.SubprocessError) as error:
        report.update(status='failed',error=str(error))
    finally:
        try:
            save()
        finally:
            if acquired:
                lock.unlink(missing_ok=True)
    print(f'Shunt: {report["status"]} ({time.monotonic()-started:.1f}s)')
    if report.get('error'):
        print(report['error'],file=sys.stderr)
    if folder:
        print('Report: '+str(folder/'report.json'))
    return 0 if report['status']=='passed' else 130 if report['status']=='cancelled' else 1
