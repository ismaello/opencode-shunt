"""Deterministic workflow decisions; shared data contract with the TS runtime."""
from __future__ import annotations
import json
import math
import pathlib
import re
import unicodedata
from . import paths

PROFILES = ('legacy', 'fast', 'balanced', 'thorough')


def spec():
    return json.loads((paths.runtime()/'policy.json').read_text())


def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.lower()) if unicodedata.category(c) != 'Mn')


def decide(task, profile='legacy', *, plan=False, review=False, changed_paths=()):
    if profile not in PROFILES:
        raise ValueError('Unknown workflow profile')
    rules = spec()
    selected = rules['profiles'][profile]
    words = set(re.findall(r'[a-z]+', normalize(task)))
    intent_words = set(re.findall(r'[a-z]+', re.sub(rules['negated_intent'], '', normalize(task))))
    risk = sorted(words & set(rules['risk_terms']))
    sensitive = sorted({p for p in changed_paths if
        set(re.split(r'[/\\.]',normalize(p))) & set(rules['sensitive_components'])})
    risk_present = bool(risk or sensitive)
    planning_requested = plan or bool(intent_words & set(rules['planning_terms']))
    review_requested = review or bool(intent_words & set(rules['review_terms']))
    planning = (planning_requested or selected['planning'] == 'always' or
                selected['planning'] == 'risk' and risk_present)
    reviewing = (review_requested or selected['review'] == 'always' or
                 selected['review'] == 'risk' and risk_present)
    return {'profile': profile, 'plan': bool(planning), 'review': bool(reviewing),
            'repairs': selected['repairs'], 'expert': selected['expert'],
            'risk_terms': risk, 'sensitive_paths': sensitive,
            'reasons': [f'profile:{profile}',
                'planning:requested' if planning_requested else 'planning:policy' if planning else 'planning:omitted',
                'review:requested' if review_requested else 'review:policy' if reviewing else 'review:omitted']}


def settings(value=None):
    value = {} if value is None else value
    if not isinstance(value, dict):
        raise ValueError('workflow must be an object')
    config = {'schema_version': 1, 'profile': 'legacy', 'timeout': 600,
              'phase_timeout': 120, 'max_calls': 48, 'max_output_tokens': 8192,
              'max_tokens': None, 'max_cost_usd': None, **value}
    if config['schema_version'] != 1 or config['profile'] not in PROFILES:
        raise ValueError('Unsupported workflow version or profile')
    for key in ('timeout', 'phase_timeout', 'max_calls', 'max_output_tokens'):
        if type(config[key]) is not int or config[key] <= 0:
            raise ValueError(f'workflow.{key} must be a positive integer')
    if config['max_tokens'] is not None and (type(config['max_tokens']) is not int or config['max_tokens'] <= 0):
        raise ValueError('max_tokens must be a positive integer')
    number = config['max_cost_usd']
    if number is not None and (type(number) not in (int, float) or not math.isfinite(number) or number <= 0):
        raise ValueError('max_cost_usd must be finite and positive')
    return config
