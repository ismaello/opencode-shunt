# Shunt 4.3: instalación y primera tarea

1. Requisitos: Linux, OpenCode >=2.5.1,<3, Python 3.10+, Node 22.18+, npm, Git y
   ripgrep. Conecta tus proveedores en OpenCode.
2. Instala el paquete de la release:
   `pipx install ./opencode_shunt-4.3.0-py3-none-any.whl`.
   Alternativa: `npm install -g ./opencode-shunt-4.3.0.tgz`.
3. Entra en tu proyecto y ejecuta `shunt setup`. Elige roles de forma manual o
   asistida, perfil y comando real de pruebas. El asistente detecta modelos y
   sugiere comandos existentes; no ejecuta inferencias ni demuestra su calidad.
4. Comprueba `shunt doctor --models`, `shunt roles` y `shunt modes`. Que el catálogo
   muestre un modelo no demuestra que su autenticación siga vigente.
5. Si partes de cero, deja las pruebas sin configurar. Abre `opencode`, selecciona
   el agente `shunt` y crea código y pruebas. Después configura su comando real:
   `shunt config --verify-command 'npm test' --profile balanced`.
6. Lanza una tarea: `shunt run --task 'Corrige el parser de importes' --auto`.
   Añade `--plan --review` para exigir planificación y revisión independientes.
7. Consulta sin nuevas llamadas: `shunt status`, `shunt explain`,
   `shunt usage --last`. Para el último chat: `shunt usage --chat`.

Los roles deciden quién trabaja; el perfil decide cuándo en la ejecución controlada:

| Perfil | Recorrido |
|---|---|
| fast | Ejecutor y pruebas; plan/revisión solo si se solicitan; hasta una reparación barata |
| balanced | Añade plan/revisión por petición o señales de riesgo; hasta dos reparaciones |
| thorough | Siempre plan, ejecución, pruebas y revisión |
| legacy | Conserva la revisión obligatoria de 4.2 |

El planificador y el reparador experto suelen compartir el modelo fuerte; ejecutor
 y revisor pueden compartir el económico. Se pueden usar proveedores distintos,
modelos locales o un único modelo con `shunt setup --manual --strong proveedor/modelo --single-model`.
Las instalaciones existentes conservan legacy hasta que cambies el perfil.
Las reglas de riesgo no detectan todos los riesgos; usa thorough cuando quieras
revisión obligatoria. Ningún perfil garantiza por sí solo un porcentaje de ahorro.

En el chat empieza el ejecutor y las delegaciones dependen del modelo y la política.
Solo `shunt run` garantiza el orden, la protección de pruebas existentes, los
límites globales y la recuperación. `run` inicia trabajo nuevo: no sirve para
consultar cuánto costó el chat anterior.

La contabilidad muestra tokens de entrada, salida, razonamiento y caché por modelo.
La caché cuenta como tokens aunque tenga otro precio. Los datos ausentes son
**desconocidos**, no cero. La cobertura puede ser completa, parcial o no disponible.
Los workers nativos sin sesión de OpenCode tienen una limitación conocida y se
marcan como parciales. El equivalente API no es la factura de una suscripción.

Para cargar precios: `shunt config --price-file precios.json`. El formato exige
`as_of`, `source` y `rates` por `proveedor/modelo`, con precios por millón `input`,
`output`, `cache_read`, `cache_write` y límite `context_limit`. Consulta el tutorial
inglés para los detalles. Después puedes usar `--max-cost-usd 1`.

Los límites por defecto son 600 s totales activos, 120 s por fase, 48 intentos
reservados y 8192 tokens máximos de salida. Se pueden configurar con `shunt config`
y sobrescribir por ejecución. Las reservas de tokens/coste son conservadoras,
admiten cada reintento por separado y pueden cortar antes del consumo medido. No son
una factura. Usa `shunt usage` para el consumo observado.

Solo un fallo de comprobaciones configuradas autoriza reparación automática.
Una afirmación del revisor sin evidencia verificable deja `review_pending`.
Puedes registrar comprobaciones de confianza antes de trabajar:
`shunt config --review-check 'numeros=python3 test_numbers.py'`.
No se ejecutan comandos inventados por el revisor para justificar una reparación.

Para parar: `shunt cancel`. Inspecciona el diff; después puedes usar
`shunt resume --run last --verify-current --auto`. Se vuelve a comprobar el estado
actual y se conserva el presupuesto consumido. No se repite a ciegas la implementación.
Una configuración cambiada o un presupuesto agotado requiere una ejecución nueva.
Los cambios en pruebas protegidas detienen la ejecución; los archivos se conservan,
sin revertirlos automáticamente. Los comandos de pruebas se ejecutan como tu usuario;
`--auto` respeta las prohibiciones explícitas de OpenCode.

Actualiza con `shunt update`. Previsualiza la retirada con `shunt uninstall --check`.
Se conservan configuración, informes y cambios del usuario. Para compartir consumo,
exporta `shunt status --json`; el diario privado puede contener requisitos y salidas
de pruebas. `shunt exact --action diff` hace trabajo mecánico sin ninguna inferencia.

El código fuente de la release incluye `examples/prices.openai-2026-12-13.json`
para los dos modelos OpenAI usados en la validación. Cárgalo con
`shunt config --price-file RUTA_AL_ARCHIVO` si usas esos mismos identificadores.
Revisa la fecha y las tarifas antes de reutilizarlas en el futuro.
