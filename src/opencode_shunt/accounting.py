"""Read-only OpenCode 2 usage, with explicit provenance and coverage gaps."""
from __future__ import annotations

import json
import math
import os
import pathlib
import sqlite3
import subprocess
from datetime import date
from contextlib import closing

TOKEN_KEYS = ('input', 'output', 'reasoning', 'cache_read', 'cache_write')


def empty_tokens():
    return dict.fromkeys(TOKEN_KEYS, 0)


def tokens(value):
    if not isinstance(value, dict) or not any(k in value for k in ('input','output','reasoning')):
        raise ValueError('Missing token record')
    cache = value.get('cache', {})
    result = {k: value.get(k, 0) for k in ('input', 'output', 'reasoning')}
    result.update({f'cache_{k}': cache.get(k, 0) for k in ('read', 'write')})
    if any(type(n) is not int or n < 0 for n in result.values()):
        raise ValueError('Invalid token record')
    return result


def add(target, value):
    for k in TOKEN_KEYS:
        target[k] += value[k]


def database():
    """Honor release channels and OPENCODE_DB; no hardcoded user directory."""
    result = subprocess.run(['opencode', 'debug', 'paths', 'db'], capture_output=True,
                            text=True, timeout=10,
                            env={**os.environ, 'OPENCODE_DISABLE_AUTOUPDATE': '1'})
    value = result.stdout.strip()
    if result.returncode or not value or value == ':memory:' or '\n' in value:
        raise ValueError('OpenCode database location unavailable')
    path = pathlib.Path(value)
    if not path.is_absolute() or not path.is_file():
        raise ValueError('OpenCode database not available on disk')
    return path


def validate_prices(value):
    if value is None:
        return None
    if not isinstance(value, dict) or not isinstance(value.get('rates'), dict):
        raise ValueError('Prices need rates, as_of and source')
    if not all(isinstance(value.get(k), str) and value[k].strip() for k in ('as_of', 'source')):
        raise ValueError('Prices need a dated source')
    try:date.fromisoformat(value['as_of'])
    except ValueError:raise ValueError('Price as_of must be YYYY-MM-DD') from None
    for name, rate in value['rates'].items():
        if not isinstance(name, str) or '/' not in name or not isinstance(rate, dict):
            raise ValueError('Prices must be keyed by provider/model')
        for key in ('input', 'output', 'cache_read', 'cache_write'):
            number = rate.get(key)
            if type(number) not in (int, float) or not math.isfinite(number) or number < 0:
                raise ValueError(f'Invalid {key} price for {name}')
        if type(rate.get('context_limit')) is not int or rate['context_limit'] <= 0:
            raise ValueError('Each price needs an explicit context_limit')
    return value


def estimate(ref, usage, prices):
    rate = (prices or {}).get('rates', {}).get(ref)
    if not rate or usage['input'] + usage['cache_read'] + usage['cache_write'] > rate['context_limit']:
        return None
    return (usage['input'] * rate['input'] + usage['cache_read'] * rate['cache_read'] +
            usage['cache_write'] * rate['cache_write'] +
            (usage['output'] + usage['reasoning']) * rate['output']) / 1_000_000


def collect(repo, *, session_ids=None, since_ms=None, db=None, prices=None,
            unmetered=False, latest=False):
    """Only metadata is selected: never transcript bodies, credentials or reasoning."""
    prices = validate_prices(prices)
    result = {'schema_version': 1, 'source': 'OpenCode 2 session_v2/session_message',
              'coverage': 'unavailable', 'gaps': [], 'sessions': [], 'requests': [],
              'by_model': {}, 'tokens': empty_tokens(), 'total_tokens': 0,
              'estimated_api_cost_usd': None, 'known_api_cost_usd': 0,
              'host_reported_cost_usd': None, 'actual_billed_usd': None,
              'pricing': prices, 'note': 'Tokens include cache reads. API estimates are not subscription invoices.'}
    try:
        path = pathlib.Path(db) if db is not None else database()
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=2)) as c:
            c.row_factory = sqlite3.Row
            needed = {'session_v2': {'id', 'parent_id', 'directory', 'time_created', 'cost',
                                    *('tokens_' + k for k in TOKEN_KEYS)},
                      'session_message': {'id', 'session_id', 'type', 'seq', 'data'}}
            for table, columns in needed.items():
                if not columns <= {r[1] for r in c.execute(f'PRAGMA table_info({table})')}:
                    raise ValueError('Unsupported OpenCode accounting schema')
            roots = list(c.execute('SELECT * FROM session_v2 WHERE directory=? ORDER BY time_created',
                                   (str(pathlib.Path(repo).resolve()),)))
            if session_ids is not None:
                wanted = set(session_ids)
                roots = [r for r in roots if r['id'] in wanted]
                missing = wanted - {r['id'] for r in roots}
                if missing:
                    result['gaps'].append('missing_requested_sessions')
            elif since_ms is not None:
                roots = [r for r in roots if r['time_created'] >= since_ms]
            elif latest:
                roots = [r for r in roots if not r['parent_id']][-1:]
            all_sessions = {r['id']: r for r in roots}
            frontier = list(all_sessions)
            while frontier:
                children = []
                for parent in frontier:
                    for row in c.execute('SELECT * FROM session_v2 WHERE parent_id=?', (parent,)):
                        if row['id'] not in all_sessions:
                            all_sessions[row['id']] = row
                            children.append(row['id'])
                frontier = children
            session_tokens = empty_tokens()
            host_cost = 0
            for sid, row in all_sessions.items():
                result['sessions'].append({'id': sid, 'parent_id': row['parent_id'],
                                           'created_ms': row['time_created']})
                totals = {k: row['tokens_' + k] or 0 for k in TOKEN_KEYS}
                if any(type(v) is not int or v < 0 for v in totals.values()):
                    raise ValueError('Invalid session token totals')
                add(session_tokens, totals)
                host_cost += row['cost'] or 0
                query = """SELECT id,session_id,type,json_extract(data,'$.model') model,
                    json_extract(data,'$.tokens') tokens,json_extract(data,'$.finish') finish,
                    json_extract(data,'$.error.type') error_type FROM session_message
                    WHERE session_id=? AND (type IN ('assistant','compaction') OR
                    json_extract(data,'$.tokens') IS NOT NULL) ORDER BY seq"""
                for raw in c.execute(query, (sid,)):
                    request = {k: raw[k] for k in ('id', 'session_id', 'type', 'finish', 'error_type')}
                    model = json.loads(raw['model']) if raw['model'] else {}
                    ref = f"{model.get('providerID', 'unknown')}/{model.get('id', 'unknown')}"
                    request.update(model=ref, variant=model.get('variant'))
                    try:
                        usage = tokens(json.loads(raw['tokens']) if raw['tokens'] else None)
                    except (ValueError, TypeError, AttributeError):
                        result['gaps'].append('request_usage_missing')
                        request.update(tokens=None, estimated_api_cost_usd=None)
                    else:
                        price = estimate(ref, usage, prices)
                        request.update(tokens=usage, estimated_api_cost_usd=price)
                        add(result['tokens'], usage)
                        group = result['by_model'].setdefault(ref, {'tokens': empty_tokens(),
                            'requests': 0, 'estimated_api_cost_usd': 0, 'priced': True, 'variants': []})
                        add(group['tokens'], usage)
                        group['requests'] += 1
                        if model.get('variant') not in group['variants']:
                            group['variants'].append(model.get('variant'))
                        group['priced'] = group['priced'] and price is not None
                        group['estimated_api_cost_usd'] += price or 0
                        result['known_api_cost_usd'] += price or 0
                    if raw['type']=='assistant' and not raw['finish']:
                        result['gaps'].append('request_not_finished')
                    if raw['error_type']:
                        result['gaps'].append('interrupted_or_failed_request')
                    result['requests'].append(request)
            result['session_tokens'] = session_tokens
            if session_tokens != result['tokens']:
                result['gaps'].append('session_message_totals_differ')
            if all_sessions and not result['requests']:
                result['gaps'].append('sessions_without_usage')
            unmetered = unmetered or native_gap(repo, all_sessions)
            result['unmetered']=unmetered
            if unmetered:
                result['gaps'].append('unmetered_native_worker')
            for group in result['by_model'].values():
                group['total_tokens'] = sum(group['tokens'].values())
                if not group.pop('priced'):
                    group['estimated_api_cost_usd'] = None
            result['host_reported_cost_usd'] = host_cost
            result['total_tokens'] = sum(result['tokens'].values())
            result['coverage'] = 'partial' if result['gaps'] else 'complete' if result['requests'] else 'empty'
            if result['coverage'] == 'complete' and all(v['estimated_api_cost_usd'] is not None for v in result['by_model'].values()):
                result['estimated_api_cost_usd'] = result['known_api_cost_usd']
    except (OSError, sqlite3.Error, ValueError, TypeError, subprocess.SubprocessError):
        result['gaps'].append('host_accounting_unavailable_or_unsupported')
    result['gaps'] = sorted(set(result['gaps']))
    return result


def native_gap(repo, session_ids):
    from . import paths
    candidates=[paths.telemetry_file(), *pathlib.Path(repo).glob('.opencode/shunt-runs/*/telemetry/telemetry.jsonl')]
    for path in candidates:
        try:
            with path.open() as stream:
                for line in stream:
                    try:event=json.loads(line)
                    except ValueError:continue
                    if event.get('sessionID') in session_ids and event.get('event')=='native-worker':return True
        except OSError:continue
    return False
