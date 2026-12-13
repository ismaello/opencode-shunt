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
import queue
from datetime import datetime, timezone
from . import catalog, host, paths
from .setup import assignments

MAX_OUTPUT = 8 * 1024 * 1024


def capture(argv, repo, timeout, env=None, observer=None):
    """Drain both streams, bounded memory/time; cancel the entire process group."""
    process = subprocess.Popen(argv, cwd=repo, env=env, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, start_new_session=os.name == 'posix')
    buffers = [bytearray(), bytearray()]
    overflow = threading.Event()
    events = queue.Queue()
    def drain(stream, buffer):
        while data := stream.readline(MAX_OUTPUT + 1):
            if len(buffer) + len(data) > MAX_OUTPUT:
                overflow.set()
            elif not overflow.is_set():
                buffer.extend(data)
                if observer and stream is process.stdout:
                    events.put(data)
    threads = [threading.Thread(target=drain, args=(stream, buffer), daemon=True)
               for stream, buffer in zip((process.stdout, process.stderr), buffers)]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + timeout
    try:
        while process.poll() is None:
            while not events.empty():
                observer(events.get_nowait().decode("utf-8", errors="replace"))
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
        while not events.empty():
            observer(events.get_nowait().decode("utf-8", errors="replace"))
    if overflow.is_set():
        raise ValueError('Output budget exceeded; process stopped.')
    return process.returncode, *(bytes(b).decode('utf-8', errors='replace') for b in buffers)


def parse_review(answer):
    from .evidence import parse
    return parse(answer)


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


class PhaseError(ValueError):
    def __init__(self, code, record):
        super().__init__(code)
        self.code, self.record = code, record


def phase(repo, role, model, prompt, timeout, auto, *, progress=None, env=None, session_id=None):
    started = time.monotonic()
    record = {'role': role, 'model': model, 'session_ids': [], 'host_usage': [], 'requests': 0}
    texts, sessions, errors, seen = [], set(), [], set()
    def observe(line):
        try: event = json.loads(line)
        except ValueError: return
        if not isinstance(event, dict): return
        if event.get('sessionID'): sessions.add(event['sessionID'])
        record['session_ids'] = sorted(sessions)
        if event.get('type') == 'error':
            value = str(event.get('error', {}).get('message', '')).lower()
            errors.append('authentication' if any(s in value for s in ('sign-in', 'unauthorized', 'authentication', 'revoked')) else 'provider_error')
        if event.get('type') == 'text' and isinstance(event.get('part', {}).get('text'), str):
            texts.append(event['part'])
        if event.get('type') == 'step_finish':
            part = event.get('part', {})
            key = part.get('id', json.dumps(part, sort_keys=True))
            if key not in seen:
                seen.add(key)
                record['host_usage'].append({k: part[k] for k in ('tokens', 'cost', 'reason') if k in part})
                record['requests'] += 1
        record['seconds'] = round(time.monotonic() - started, 3)
        if progress: progress(record)
    argv = ['opencode', 'run', '--standalone', '--archived', '--title', f'Shunt {role}',
            '--agent', f'shunt-{role}', '--model', model, '--format', 'json']
    if session_id: argv += ['--session', session_id]
    if auto: argv.append('--auto')
    argv.append(prompt)
    try:
        code, stdout, _stderr = capture(argv, repo, timeout,
            {**os.environ, 'OPENCODE_DISABLE_AUTOUPDATE': '1', **(env or {})}, observer=observe)
        # Also supports hosts/test adapters that return events as a batch.
        if not sessions and not texts:
            for line in stdout.splitlines(): observe(line)
        if code or errors: raise PhaseError(errors[0] if errors else 'host_failed', record)
        if not texts: raise PhaseError('missing_final_answer', record)
        last = texts[-1].get('messageID')
        answer = '\n'.join({p.get('id', str(i)):p['text'] for i,p in enumerate(texts) if p.get('messageID') == last}.values())
        return answer, record
    except (TimeoutError, OSError, subprocess.SubprocessError) as error:
        raise PhaseError('timeout' if isinstance(error, TimeoutError) else 'host_unavailable', record) from None
    finally:
        record['seconds'] = round(time.monotonic() - started, 3)
        if progress: progress(record)


def verify(repo, argv, timeout):
    started = time.monotonic()
    code, stdout, stderr = capture(argv, repo, timeout)
    if code < 0:
        raise ValueError('Verification terminated by a signal; no repair escalation.')
    return {'exit_code':code,'seconds':round(time.monotonic()-started,3),
            'output':(stdout+stderr)[-16000:],'truncated':len(stdout+stderr)>16000,'model_calls':0}


def run(repo, **kwargs):
    from .controller import run as controlled_run
    return controlled_run(repo, **kwargs)
