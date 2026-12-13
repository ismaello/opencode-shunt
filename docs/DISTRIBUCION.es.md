# Compartir Shunt 4.2 con amigos

La entrega local incluye el wheel de Python, el tarball de npm, el código fuente,
las sumas SHA-256 y un informe de validación. No contiene credenciales, tu configuración
de modelos, dependencias instaladas ni historiales de conversaciones.

Envía el paquete de distribución y enlaza [TUTORIAL.es.md](../TUTORIAL.es.md).
Cada persona conecta sus propios proveedores en OpenCode y ejecuta:

```sh
pipx install ./opencode_shunt-4.2.1-py3-none-any.whl
cd su-proyecto
shunt setup
shunt doctor --models
```

Alternativa: `npm install -g ./opencode-shunt-4.2.1.tgz`. Sigue necesitando Python
3.10+. El wheel no requiere descargar bibliotecas Python; el setup instala el SDK
de OpenCode mediante npm. Para entornos sin red, prepara las dependencias y usa
`shunt setup --skip-deps`.

Empieza con Linux y OpenCode 2.5.1, que son el entorno validado. Windows y macOS no
se han probado de extremo a extremo. Prueba primero en un proyecto pequeño con tests.
Solicita comentarios sobre la instalación, asignaciones elegidas, trabajo completado,
duración y defectos observados. No pidas credenciales ni historiales completos.

Antes de compartir un informe de ejecución, revisa el texto de pruebas y hallazgos:
puede incluir rutas o contenido del proyecto. Los informes no contienen razonamiento
interno del modelo y dejan el coste desconocido explícito, pero no son una herramienta
de anonimización. No prometas «un 60% de ahorro» ni calidad equivalente en general.

## Construir otra entrega

```sh
pip install -e '.[dev]' build
npm ci
npm run typecheck
pytest -q
python scripts/smoke-opencode.py workflow
python scripts/smoke-opencode.py workflow-repair
python npm/prepare.py --pack
```

`npm/prepare.py` limpia artefactos de compilación antiguos, comprueba los archivos del
wheel y sincroniza la versión del lanzador. Prueba el wheel y el tarball en entornos
limpios antes de distribuirlos. Revisa los cambios e incluye LICENSE.

Esta entrega no publica ni hace push a ningún registro. Publicar en PyPI/npm o
actualizar el repositorio remoto es un paso posterior del propietario.

## Actualizar o dejar de usarlo

Instala el nuevo wheel, ejecuta `shunt update` y después
`npm --prefix .opencode install --ignore-scripts` en cada proyecto. No se sobrescriben
configuraciones; los archivos modificados se conservan y la actualización devuelve
un error claro. `--force` guarda copias `.bak` si decides reemplazarlos.

Para desactivar los agentes, usa `shunt config --mode off` y reinicia OpenCode.
Para quitar el plugin completo, elimina únicamente la entrada `./plugins/shunt` del
array `plugins` en `.opencode/opencode.json` (o JSONC), conservando el resto. Si
habías configurado `--allow-provider`, revisa también esas reglas `provider.use`:
son políticas explícitas del proyecto y no desaparecen al desactivar un plugin.
`pipx uninstall opencode-shunt` elimina la CLI, no las instalaciones por proyecto.
