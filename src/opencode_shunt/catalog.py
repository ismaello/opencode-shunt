"""Sanitized project catalog and transparent, deterministic role suggestions."""
from __future__ import annotations
from dataclasses import asdict, dataclass
import ipaddress
import json
import pathlib
import re
import time
from urllib.parse import urlparse
from . import native_config
from .host import server


@dataclass(frozen=True)
class Model:
    ref: str
    name: str
    local: bool
    context: int
    input_price: float | None = None
    output_price: float | None = None
    economy_hint: bool = False
    released: float = 0
    fast_variant: bool = False

    @property
    def provider(self):
        return self.ref.split('/', 1)[0]


def loopback(url: str) -> bool:
    try:
        host = urlparse(url).hostname
        return host == 'localhost' or bool(host and ipaddress.ip_address(host).is_loopback)
    except ValueError:
        return False


def allowed_by_documents(provider: str, documents: list[dict]) -> bool:
    # Last match within a document; a deny in any source cannot be relaxed by
    # a lower-trust project. Deliberately only the host's '*' glob, not fnmatch [].
    for document in documents:
        decision = None
        for rule in document.get('info', {}).get('policies', []):
            if rule.get('action') != 'provider.use':
                continue
            pattern = '^' + re.escape(rule.get('resource', '')).replace(r'\*', '.*') + '$'
            if re.match(pattern, provider):
                decision = rule.get('effect')
        if decision == 'deny':
            return False
    return True


def normalize(models: list[dict], providers: list[dict], documents: list[dict], allowed=None) -> list[Model]:
    local = {p['id']: loopback(p.get('settings', {}).get('baseURL', '')) for p in providers}
    result = []
    for m in models:
        provider, mid = m.get('providerID'), m.get('id')
        caps = m.get('capabilities', {})
        if (not provider or not mid or not m.get('enabled', False) or provider not in local
            or m.get('status') == 'deprecated' or caps.get('tools') is not True
            or 'text' not in caps.get('input', []) or 'text' not in caps.get('output', [])
            or allowed is not None and provider not in allowed
            or not allowed_by_documents(provider, documents)):
            continue
        context = m.get('limit', {}).get('context', 0)
        if not isinstance(context, int) or context < 4096:
            continue
        cost = next((c for c in m.get('cost', []) if not c.get('tier')), {})
        # Zero/absent rates are unknown, not a promise of free inference.
        prices = [cost.get(k) for k in ('input', 'output')]
        if not all(isinstance(p, (int,float)) and p >= 0 for p in prices) or not any(prices):
            prices = [None, None]
        hint = bool(re.search(r'(?:^|[- /])(luna|mini|nano|flash|haiku)(?:$|[- . /])',
                             (m.get('family','') + ' ' + mid).lower()))
        variants = [('', {})] + [(v['id'], v) for v in m.get('variants', []) if isinstance(v.get('id'), str)]
        for variant, v in variants:
            ref = f'{provider}/{mid}' + ('#' + variant if variant else '')
            if not native_config.MODEL.fullmatch(ref):
                continue
            # Only inspect reasoning controls, never copy headers/body/secrets.
            settings = v.get('settings', {})
            body = v.get('body', {})
            fast = bool(variant and (settings.get('reasoningEffort') in ('none','low')
                         or body.get('chat_template_kwargs', {}).get('enable_thinking') is False
                         or variant.lower() in ('fast','rapido')))
            result.append(Model(ref, m.get('name', mid), local[provider], context,
                                *prices, hint, m.get('time', {}).get('released', 0), fast))
    return sorted(result, key=lambda m: m.ref)


def policy(repo):
    shared = native_config.read(repo/'.opencode/shunt.json')
    local = native_config.read(repo/'.opencode/shunt.local.json')
    allowed = shared.get('allowedProviders')
    if local.get('allowedProviders') is not None:
        allowed = [p for p in local['allowedProviders'] if allowed is None or p in allowed]
    return allowed


def discover(repo: pathlib.Path) -> list[Model]:
    with server(repo) as get:
        documents = get('config')
        if not isinstance(documents, list):
            raise ValueError('Unsupported OpenCode configuration API; requires OpenCode 2.5.1.')
        # Host snapshots may precede plugin initialization. Require a stable,
        # nonempty catalog over several polls; provider policies also filter here.
        previous = None
        stable = 0
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            models, providers = get('model').get('data', []), get('provider').get('data', [])
            plugins = get('plugin').get('data', [])
            if any(p.get('state', {}).get('status') == 'failed' for p in plugins):
                raise ValueError('An OpenCode plugin failed to load; resolve it before choosing roles.')
            current = normalize(models, providers, documents, policy(repo))
            stable = stable + 1 if current and current == previous else 0
            if stable >= 4:
                return current
            previous = current
            time.sleep(.25)
    raise ValueError('No available text/tool models. Connect a provider in OpenCode and check project policies.')


def suggest(catalog: list[Model], strong: str, preference: str = 'balanced') -> dict:
    if preference not in ('savings', 'balanced', 'speed'):
        raise ValueError('Unknown preference')
    by_ref = {m.ref: m for m in catalog}
    if strong not in by_ref:
        raise ValueError(f'Model not available for this project: {strong}')
    planner = by_ref[strong]
    # Base models and their genuinely advertised quick variants only. Never
    # invent #fast or assume more expensive means more capable.
    candidates = [m for m in catalog if '#' not in m.ref or m.fast_variant]
    def rank(m):
        price = (m.input_price + 3*m.output_price) if m.input_price is not None else float('inf')
        return (price, not m.economy_hint, not m.fast_variant, -m.released, m.ref)
    cloud = [m for m in candidates if not m.local and (m.economy_hint or m.input_price is not None)]
    # Prefer the selected provider to avoid an unexpected change of data destination.
    same = [m for m in cloud if m.provider == planner.provider]
    pool = cloud if preference == 'savings' else same or cloud
    reviewer = min(pool, key=rank) if pool else planner
    local = [m for m in candidates if m.local]
    executor = min(local, key=lambda m:(not m.fast_variant, -m.context, m.ref)) if local and preference != 'speed' else reviewer
    reasons = {
        'planner': 'Selected by you; also handles the final repair escalation.',
        'executor': 'Loopback endpoint with tools; quick variant preferred. Local speed has not been measured.' if executor.local else 'Uses the economical reviewer candidate; no measured latency guarantee.',
        'reviewer': 'Lowest catalog price in the candidate pool; balanced/speed prefer the selected provider.' if reviewer.input_price is not None else ('Economical-family name hint; price and quality are unverified.' if reviewer.economy_hint else 'No priced economical alternative; reuses your strong model.'),
    }
    return {'planner': planner.ref, 'executor': executor.ref, 'reviewer': reviewer.ref,
            'preference': preference, 'reasons': reasons,
            'notes': ['Catalog availability does not verify authentication or inference.',
                      'Suggestions are heuristics, not quality or speed benchmarks. No model was called.',
                      'Assignments stay fixed until you change them.']}


def run(repo, json_output=False):
    try:
        models = discover(repo)
    except (ValueError, OSError) as error:
        print(f'Catalog error: {error}')
        return 1
    if json_output:
        print(json.dumps([asdict(m) for m in models], indent=2))
    else:
        for m in models:
            price = f'${m.input_price:g}/${m.output_price:g} per million in/out' if m.input_price is not None else 'price unknown'
            print(f'{m.ref}  [{"local endpoint" if m.local else "remote"}; {m.context} context; {price}]')
    return 0
