"""Three-role project setup. Discovery/recommendations never call a model."""
from __future__ import annotations
import json
import pathlib
import shlex
import subprocess
import sys
from . import catalog, installer, native_config, modes


def choose(label, choices, default=None):
    visible = list(enumerate(choices, 1))
    while True:
        print('\n' + label)
        for i, value in visible[:20]:
            print(f'  {i}. {value}' + (' [actual]' if value == default else ''))
        if len(visible) > 20:
            print(f'  … {len(visible)} opciones; escribe parte del nombre para filtrar.')
        value = input('Número, identificador o filtro (/ = todas)' + (f' [Enter: {default}]' if default else '') + ': ').strip()
        if not value and default in choices:
            return default
        if value in choices:
            return value
        if value.isdigit() and any(i == int(value) for i, _ in visible):
            return choices[int(value)-1]
        if value == '/':
            visible = list(enumerate(choices, 1))
            continue
        matches = [(i, option) for i,option in enumerate(choices,1) if value and value.casefold() in option.casefold()]
        if matches:
            visible = matches
        else:
            print('No hay coincidencias. Selecciona una opción o escribe otro filtro.')



def assignments(repo):
    shared = native_config.read(repo/'.opencode/shunt.json')
    local = native_config.read(repo/'.opencode/shunt.local.json')
    for cfg in (shared,local):
        for key in ('routing','workflow','accounting'):
            if key in cfg and not isinstance(cfg[key],dict):raise ValueError(key+' must be an object')
        if not isinstance(cfg.get('routing',{}).get('models',{}),dict):raise ValueError('routing.models must be an object')
        allowed=cfg.get('allowedProviders')
        if allowed is not None and (not isinstance(allowed,list) or not all(isinstance(p,str) and p for p in allowed)):
            raise ValueError('allowedProviders must be an array of provider IDs')
    routing = {**shared.get('routing', {}), **local.get('routing', {})}
    routing['models'] = {**shared.get('routing', {}).get('models', {}), **local.get('routing', {}).get('models', {})}
    return shared, local, routing


def show(repo):
    try:
        _, _, r = assignments(repo)
        models = r['models']
        print(json.dumps({'planner': models.get('plan'), 'executor': r.get('executor', models.get('implement')),
            'implementation': models.get('implement'), 'reviewer': models.get('review'), 'expert_repair': models.get('repair'),
            'strategy': r.get('strategy', 'direct'), 'verification': r.get('verification'),
            'mode': r.get('mode', 'off')}, indent=2))
        return 0
    except (ValueError, OSError) as error:
        print(f'Configuration error: {error}', file=sys.stderr)
        return 1


def detected_checks(repo):
    """Suggestions only; detecting a script does not prove that tests exist or pass."""
    found=[]
    try:
        test=json.loads((repo/'package.json').read_text()).get('scripts',{}).get('test')
        if isinstance(test,str) and test.strip() and 'no test specified' not in test.lower():found.append('npm test')
    except (OSError,ValueError,AttributeError):pass
    try:
        project=(repo/'pyproject.toml').read_text()
        if 'pytest' in project and ((repo/'tests').is_dir() or list(repo.glob('test_*.py'))):found.append('python3 -m pytest -q')
    except OSError:pass
    return found


def run(repo: pathlib.Path, *, method=None, strong=None, executor=None, reviewer=None,
        preference='balanced', verify_command=None, dry_run=False, assume_yes=False,
        skip_deps=False,profile=None,single_model=False):
    try:
        shared, local, previous = assignments(repo)
        interactive = sys.stdin.isatty() and not assume_yes
        if single_model and not method:method='manual'
        if not interactive and not method:
            raise ValueError('Use --assisted --strong provider/model or --manual with all three role flags.')
        print(modes.INTRO)
        if not method:
            method = {'Asistido': 'assisted', 'Manual': 'manual'}[choose('Cómo elegir los modelos (no cambia cuándo intervienen)', ['Asistido','Manual'], 'Asistido')]
        print('Consultando modelos de OpenCode para este proyecto…', file=sys.stderr)
        models = catalog.discover(repo)
        refs = [m.ref for m in models]
        previous_roles = previous.get('models', {})
        if strong is None and interactive:
            strong = choose('Modelo fuerte: planificación y reparaciones difíciles', refs, previous_roles.get('plan'))
        if not strong:
            raise ValueError('--strong is required without an interactive terminal.')
        if single_model:
            executor=reviewer=strong
        if method == 'assisted':
            if interactive:
                preference = choose('Prioridad: savings = ahorro; balanced = equilibrio; speed = evitar latencia local desconocida',
                                    ['balanced','savings','speed'], preference)
            proposal = catalog.suggest(models, strong, preference)
            executor = executor or proposal['executor']
            reviewer = reviewer or proposal['reviewer']
        else:
            proposal = {'reasons': {}, 'notes': ['Selección manual; no se ha ejecutado ningún modelo.']}
            if interactive:
                executor = executor or choose('Ejecución: cambios cotidianos', refs, previous.get('executor'))
                reviewer = reviewer or choose('Revisión: comprobación independiente', refs, previous_roles.get('review'))
        if interactive and method == 'assisted':
            print('\nPropuesta y motivos:\n' + json.dumps(proposal, indent=2, ensure_ascii=False))
            executor = choose('Ejecutor (puedes cambiar la propuesta)', refs, executor)
            reviewer = choose('Revisor (puedes cambiar la propuesta)', refs, reviewer)
        for role, ref in [('planner', strong), ('executor', executor), ('reviewer', reviewer)]:
            if ref not in refs:
                raise ValueError(f'{role}: choose an available model from shunt models: {ref}')
        if interactive and profile is None:
            current={**shared.get('workflow',{}),**local.get('workflow',{})}.get('profile','legacy' if previous.get('models') else 'balanced')
            profile=choose('Perfil de trabajo: fast / balanced / thorough / legacy',['balanced','fast','thorough','legacy'],current)
        if verify_command is None and interactive:
            suggestions=detected_checks(repo)
            if suggestions:print('Comandos detectados (sin ejecutar ni verificar cobertura): '+', '.join(suggestions))
            default = shlex.join(previous.get('verification', [])) or (suggestions[0] if suggestions else '')
            print('Las formas con revisión necesitan este comando. En una carpeta vacía puedes dejarlo sin definir y empezar con el chat.')
            response = input(f'Comando de pruebas [Enter: {default or "sin definir"}; - para desactivar]: ').strip()
            verify_command = '' if response == '-' else response or default
        context = min(m.context for m in models if m.ref in (executor,))
        providers = sorted({m.provider for m in models if m.local})
        shared, local = native_config.build(shared, local, orchestrator=strong, planner=strong,
            light=executor, writer=executor, executor=executor, reviewer=reviewer, repairer=strong,
            strategy='direct', mode='enforce', local_providers=providers, context_tokens=context,
            verify_command=verify_command,profile=profile or ('balanced' if not previous.get('models') else None))
        local['setup'] = {'method': method, 'preference': preference, 'version': 1}
        summary = {'planner': strong, 'executor': executor, 'reviewer': reviewer,
                   'expert_repair': strong, 'verification': local['routing'].get('verification', shared['routing'].get('verification')),
                   'reasons': proposal['reasons'], 'notes': proposal['notes']}
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        print('\nAsí funcionará esta configuración al guardarla:\n')
        print(modes.explain({**shared.get('routing', {}), **local.get('routing', {}), 'models': local['routing']['models']},shared.get('workflow',{}).get('profile',local.get('workflow',{}).get('profile','legacy'))))
        if dry_run:
            print('Vista previa: no se ha escrito ningún archivo ni instalado dependencias.')
            return 0
        if interactive and input('Guardar en este proyecto [S/n]: ').strip().lower() not in ('','s','si','sí','y','yes'):
            print('Cancelado; configuración sin cambios.')
            return 0
        if installer.install(repo, quiet=True):
            raise ValueError('Runtime update needs attention. Run shunt update; local edits were preserved.')
        if not skip_deps:
            result = subprocess.run(['npm','install','--ignore-scripts','--no-audit','--no-fund'],
                cwd=repo/'.opencode', timeout=120)
            if result.returncode:
                raise ValueError('Dependency installation failed. Retry npm install --ignore-scripts in .opencode, then shunt setup.')
        native_config.save(repo, shared, local)
        print('Roles guardados. Elige cómo empezar con las instrucciones anteriores.\nFormas de trabajar: shunt modes. Modelos asignados: shunt roles. Diagnóstico: shunt doctor.')
        return 0
    except (EOFError, KeyboardInterrupt):
        print('\nCancelado; no se guardaron nuevas asignaciones.', file=sys.stderr)
        return 130
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f'Setup error: {error}', file=sys.stderr)
        return 1
