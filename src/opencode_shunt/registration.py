"""Add the project plugin entry while preserving JSONC comments and other keys."""
from __future__ import annotations
import json
import pathlib


def clean_jsonc(text: str) -> str:
    chars = list(text)
    i = 0
    while i < len(text):
        if text[i] == '"':
            i += 1
            while i < len(text):
                if text[i] == '\\': i += 2; continue
                if text[i] == '"': i += 1; break
                i += 1
        elif text[i:i+2] == '//':
            end = text.find('\n', i)
            if end < 0: end = len(text)
            chars[i:end] = ' ' * (end-i); i = end
        elif text[i:i+2] == '/*':
            end = text.find('*/', i+2)
            if end < 0: raise ValueError('Unterminated JSONC comment')
            end += 2
            chars[i:end] = ['\n' if c == '\n' else ' ' for c in text[i:end]]; i = end
        else: i += 1
    clean = ''.join(chars)
    i = 0
    while i < len(clean):
        if clean[i] == '"':
            _, length = json.JSONDecoder().raw_decode(clean[i:]); i += length; continue
        if clean[i] == ',':
            j = i+1
            while j < len(clean) and clean[j].isspace(): j += 1
            if j < len(clean) and clean[j] in ']}': chars[i] = ' '
        i += 1
    return ''.join(chars)


def entry_plan(directory: pathlib.Path) -> tuple[pathlib.Path, str, bool]:
    target = directory / 'opencode.json'
    if not target.exists() and (directory/'opencode.jsonc').exists(): target = directory/'opencode.jsonc'
    original = target.read_text() if target.exists() else '{}\n'
    clean = clean_jsonc(original)
    data = json.loads(clean)
    if not isinstance(data, dict): raise ValueError(f'{target} must be a JSON object')
    entries = data.get('plugins', [])
    if not isinstance(entries, list): raise ValueError('plugins must be an array')
    ref = './plugins/shunt'
    if any((e if isinstance(e,str) else e.get('package') if isinstance(e,dict) else None) == ref for e in entries):
        return target, original, False
    if 'plugins' not in data:
        start = clean.index('{')+1
        addition = '\n  "plugins": ["./plugins/shunt"]' + (',' if data else '') + '\n'
        return target, original[:start]+addition+original[start:], True
    # Locate the top-level key using the decoder, retaining original character offsets.
    decoder = json.JSONDecoder()
    position = clean.index('{')+1
    while position < len(clean):
        while clean[position].isspace() or clean[position] == ',': position += 1
        key, end = decoder.raw_decode(clean, position)
        position = end
        while clean[position].isspace() or clean[position] == ':': position += 1
        value, end = decoder.raw_decode(clean, position)
        if key == 'plugins':
            start = position+1
            return target, original[:start]+json.dumps(ref)+(',' if value else '')+original[start:], True
        position = end
    raise ValueError('Could not locate plugins array')


def provider_policy_plan(directory: pathlib.Path, providers: list[str]) -> tuple[pathlib.Path, str]:
    """Explicitly replace only provider-use statements, keeping other policy actions."""
    target = directory / 'opencode.json'
    if not target.exists() and (directory/'opencode.jsonc').exists(): target = directory/'opencode.jsonc'
    original = target.read_text() if target.exists() else '{}\n'
    clean = clean_jsonc(original)
    data = json.loads(clean)
    if not isinstance(data, dict): raise ValueError('OpenCode configuration must be an object')
    rules = data.get('policies', [])
    if not isinstance(rules, list): raise ValueError('policies must be an array')
    rules = [r for r in rules if not isinstance(r, dict) or r.get('action') != 'provider.use']
    rules += [{'action': 'provider.use', 'resource': '*', 'effect': 'deny'}]
    rules += [{'action': 'provider.use', 'resource': p, 'effect': 'allow'} for p in providers]
    replacement = json.dumps(rules, indent=2)
    if 'policies' not in data:
        start = clean.index('{') + 1
        return target, original[:start] + '\n  "policies": ' + replacement + (',' if data else '') + '\n' + original[start:]
    decoder = json.JSONDecoder()
    position = clean.index('{') + 1
    while position < len(clean):
        while clean[position].isspace() or clean[position] == ',': position += 1
        key, end = decoder.raw_decode(clean, position)
        position = end
        while clean[position].isspace() or clean[position] == ':': position += 1
        _, end = decoder.raw_decode(clean, position)
        if key == 'policies': return target, original[:position] + replacement + original[end:]
        position = end
    raise ValueError('Could not locate policies array')
