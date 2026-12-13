"""Explain role activation from saved/proposed settings, without running anything."""
from __future__ import annotations
import pathlib
import shlex
import sys

INTRO = """Los roles eligen QUIÉN trabaja. El perfil decide CUÁNDO en shunt run.
Chat: abre OpenCode y selecciona shunt; empieza el ejecutor.
Ejecución controlada: shunt run --task "…" --profile balanced --auto.
fast: ejecutor + pruebas; una reparación como máximo.
balanced: añade planificación/revisión por petición explícita o señales de riesgo.
thorough: planificación, ejecución, pruebas y revisión siempre.
legacy: conserva el recorrido anterior (revisión siempre).
Los perfiles usan reglas, no un clasificador de pago. No detectan todo el riesgo.
Manual/asistido elige modelos; savings/balanced/speed es la preferencia del selector.
Consulta consumo sin trabajo nuevo: shunt usage --last o shunt usage --chat.
"""


def explain(routing: dict, profile="legacy") -> str:
    models = routing.get('models', {})
    if not isinstance(models, dict):
        raise ValueError('routing.models must be an object')
    def model(role):
        return models.get(role) or '(sin configurar)'
    mode = routing.get('mode', 'off')
    strategy = routing.get('strategy', 'direct')
    executor = routing.get('executor') or models.get('implement') or models.get('light') or '(sin configurar)'
    lines = [INTRO, 'Perfil efectivo: '+profile, 'Asignar tres roles no activa los tres en cada petición.',
             'Elige la forma de trabajar al iniciar cada tarea; no hace falta volver a configurar los modelos.', '']
    if strategy == 'delegated':
        lines += ['1. Chat con coordinador (estrategia avanzada delegated)',
                  f'   Empieza el coordinador: {routing.get("orchestrator") or "(sin configurar)"}.',
                  '   El coordinador decide las delegaciones; no hay una secuencia obligatoria de tres roles.']
    else:
        lines += ['1. Chat directo (estrategia direct)', f'   Empieza el ejecutor: {executor}.',
                  '   Puede completar una tarea sin llamar al planificador ni al revisor.',
                  '   Planificación/revisión: las peticiones y el perfil permiten delegar; no se garantiza ese recorrido.',
                  ('   Reparación fuerte: deshabilitada en fast.' if profile=='fast' else '   Reparación fuerte: una delegación tras dos fallos reales de shunt_check.')]
    lines += ['   Cómo usarlo: abre opencode y selecciona el agente shunt.', '',
              '2. Trabajo con revisión explícita',
              f'   Ejecutor {model("implement")} → pruebas → revisor {model("review")}.',
              '   El revisor interviene si las pruebas pasan.',
              '   shunt run --task "Describe una tarea concreta" --review --auto', '',
              '3. Trabajo con planificación y revisión',
              f'   Planificador {model("plan")} → ejecutor {model("implement")} → pruebas → revisor {model("review")}.',
              '   El planificador interviene al inicio; el revisor, si las pruebas pasan.',
              '   shunt run --task "Describe una tarea concreta" --plan --review --auto', '',
              ('En fast, los fallos permiten como máximo una reparación del ejecutor, sin experto.' if profile=='fast' else f'En 2 y 3, los fallos permiten un arreglo del ejecutor y después uno de {model("repair")}.') ,
              'Solo los fallos de comprobaciones configuradas autorizan reparación; un revisor sin prueba deja revisión pendiente.', '']
    verification = routing.get('verification')
    if verification:
        if not isinstance(verification, list) or not all(isinstance(arg,str) for arg in verification):
            raise ValueError('routing.verification must be an argv array')
        lines += ['Comando de pruebas configurado: ' + shlex.join(verification),
                  'Debe ejecutar pruebas reales; su presencia en la configuración no verifica que funcione.']
    else:
        lines += ['Pruebas: SIN CONFIGURAR.',
                  'Las formas 2 y 3 están bloqueadas; en chat directo tampoco hay escalada por pruebas fallidas.',
                  'En un proyecto vacío puedes comenzar con el chat y crear código y pruebas.',
                  'Cuando existan, configura su comando real con shunt config --verify-command "COMANDO_DE_PRUEBAS".',
                  'Ejemplo para un proyecto que ya tenga ese script: shunt config --verify-command "npm test".',
                  'Ejecutar npm test por tu cuenta no configura shunt_check.']
    if mode == 'off':
        lines += ['Los agentes de Shunt están desactivados (mode=off). Ejecuta shunt setup para configurarlos.']
    elif mode != 'enforce':
        lines += [f'routing.mode={mode}: shunt run requiere mode=enforce; revisa shunt config --mode enforce.']
    if not all(models.get(role) for role in ('plan','implement','review','repair')):
        lines += ['Faltan asignaciones necesarias para shunt run. Completa shunt setup.']
    lines += ['', 'Tras cambiar la configuración, reinicia OpenCode si ya estaba abierto.',
              '--auto permite operaciones autoaprobables de OpenCode; las prohibiciones explícitas siguen vigentes.',
              'shunt run inicia un trabajo nuevo. No es una consulta del coste de un chat anterior.',
              'shunt modes y shunt roles solo informan: no ejecutan modelos ni cambian la configuración.']
    return '\n'.join(lines)


def run(repo: pathlib.Path) -> int:
    from .setup import assignments
    try:
        shared, local, routing = assignments(repo)
        profile={**shared.get('workflow',{}),**local.get('workflow',{})}.get('profile','legacy')
        print(explain(routing,profile))
        return 0
    except (ValueError, OSError) as error:
        print(f'Configuration error: {error}', file=sys.stderr)
        return 1
