# Empezar con Shunt 4.2

Shunt reparte el trabajo entre tres roles configurables. Puedes usar un modelo
fuerte de OpenAI para planificar, Qwen local para implementar y un modelo económico
de OpenAI para revisar. También puedes usar otros proveedores o repetir el mismo
modelo en varios roles.

## 1. Instalar

Necesitas OpenCode 2.5.1 (compatible >=2.5.1 y <3), Python 3.10+, Node 22.18+, npm,
Git y ripgrep. Esta entrega se ha probado en Linux. Conecta tus proveedores en
OpenCode y comprueba que aparecen en su selector de modelos.

Con el archivo de esta entrega:

```sh
pipx install ./opencode_shunt-4.2.1-py3-none-any.whl
cd tu-proyecto
shunt setup
```

Si prefieres npm, instala el tarball adjunto:
`npm install -g ./opencode-shunt-4.2.1.tgz`. El lanzador también necesita Python.
No hace falta publicar nada en PyPI, npm ni GitHub para compartir estos archivos.

## 2. Elegir quién ocupa cada rol

**Asignar tres roles no significa que los tres intervengan en cada petición.**
Primero eliges los modelos; después eliges cómo trabajar con el comando que uses.
El asistente prepara el chat directo, que empieza con el ejecutor.

El asistente muestra dos opciones:

- **Manual:** seleccionas planificador, ejecutor y revisor del catálogo del proyecto.
- **Asistido:** eliges el modelo fuerte y una prioridad; Shunt propone el resto,
  explica sus motivos y te deja cambiar cada asignación antes de guardar.

El modo equilibrado prefiere ejecución local y revisión económica del proveedor
elegido. Ahorro permite buscar el revisor entre más proveedores. Velocidad evita
preferir una máquina local cuya rapidez no se ha medido. Son reglas orientativas;
no se evalúa la inteligencia de un modelo ni se promete una latencia concreta.
Los modelos se quedan fijados hasta que vuelvas a configurarlos. Estas prioridades
no activan por sí solas planificación ni revisión.

El asistente también pide el comando real de pruebas de tu proyecto, por ejemplo
`python3 -m unittest discover -s tests` o `npm test`. No inventa uno ni lo ejecuta
al guardar. Instala el plugin y sus dependencias en `.opencode`; conserva tus
credenciales y tu agente predeterminado de OpenCode.

```sh
shunt roles
shunt modes
shunt doctor --models
```

`doctor --models` verifica instalación, asignaciones y presencia en el catálogo.
No gasta una llamada para comprobar tu autenticación. Si una ejecución dice que
la sesión ha caducado, reconecta con `opencode auth login`.

## 3. Elegir cómo trabajar

Puedes cambiar de recorrido en cada tarea usando los mismos modelos configurados:

| Forma | Quién interviene | Cómo empezar |
|---|---|---|
| **Chat directo** | Empieza el ejecutor; puede terminar sin planificador ni revisor | Abre `opencode` y selecciona `shunt` |
| **Trabajo con revisión** | Ejecutor → pruebas → revisor si pasan; sin plan inicial | `shunt run --task "…" --auto` |
| **Trabajo con planificación y revisión** | Planificador → ejecutor → pruebas → revisor si pasan | `shunt run --task "…" --plan --auto` |

**Para que el modelo fuerte piense antes de implementar, utiliza la tercera forma.**
Si usas Sol, Qwen y Luna respectivamente, ese recorrido será Sol → Qwen → pruebas
locales → Luna. Se puede detener antes por un error o un presupuesto agotado.

En el chat directo, pedir explícitamente planificación o revisión permite usar ese
rol, pero no obliga a recorrer los tres. No hay un evaluador automático de dificultad
que consulte siempre al modelo fuerte. Dos comprobaciones fallidas reales permiten
una reparación fuerte. Por eso una tarea completada solo con Qwen es un resultado
normal del chat directo.

Consulta la explicación con los modelos y el estado de pruebas de **tu proyecto**:

```sh
shunt modes
```

### Si partes de una carpeta vacía

1. Deja vacío el comando de pruebas durante `shunt setup` y empieza con el chat.
2. Pide una primera versión con pruebas reales y su comando de ejecución.
3. Cuando existan, configura ese comando. Por ejemplo, si el proyecto incluye un
   script `npm test`:

```sh
shunt config --verify-command 'npm test'
shunt modes
```

Sin un comando configurado, `shunt run` está bloqueado y el chat directo no puede
escalar por fallos de `shunt_check`. Ejecutar `npm test` manualmente, o que el modelo
diga que las pruebas pasan, no configura ese mecanismo. Reinicia OpenCode si ya
estaba abierto para que el chat use la nueva configuración.

Después puedes iniciar una mejora concreta con planificación y revisión:

```sh
shunt run --task 'Añade la validación descrita en el contrato y actualiza el README' --plan --auto
```

O, si ya tienes claro el cambio, iniciar directamente implementación y revisión:

```sh
shunt run --task 'Corrige la validación del importe y actualiza el README' --auto
```

Ambos flujos permiten una reparación del ejecutor y después una fuerte si persisten
los fallos. Tras cada reparación se comprueba y revisa de nuevo. La revisión se
realiza cuando pasan las pruebas: un resultado favorable del modelo no puede
convertir unas pruebas fallidas en éxito.

**`shunt run` ejecuta trabajo nuevo; no consulta el coste del chat anterior.**
`shunt modes` y `shunt roles` solo informan y no consumen modelos.

`--auto` permite las operaciones que OpenCode considera autoaprobables; las
prohibiciones explícitas del anfitrión siguen vigentes. El comando de pruebas se
ejecuta como tu usuario: usa proyectos cuyo código quieras ejecutar.

Consulta el informe que imprime al terminar. Un resultado `passed` significa que
pasaron el comando configurado y la revisión: no demuestra que no existan errores
fuera de esa cobertura. Un fallo o presupuesto agotado produce salida distinta de
cero y conserva los cambios para inspeccionarlos. No hace commits ni publica nada.

## 4. Operaciones sin modelo

```sh
shunt exact --action diff
shunt exact --action count --path src/app.py
shunt exact --action search --pattern TODO --path src
shunt exact --action list --path src
```

Aquí no se invoca ningún modelo. Pedir «busca esto» dentro de un chat sí consume la
llamada del agente que interpreta tu petición, aunque la búsqueda sea determinista.

## 5. Cambiar configuración y actualizar

```sh
shunt setup                         # volver a elegir roles
shunt config --verify-command 'npm test'
shunt update                        # actualizar runtime tras instalar nueva CLI
npm --prefix .opencode install --ignore-scripts  # refrescar dependencias tras update
shunt doctor --models
```

`shunt setup --dry-run` permite ver la propuesta sin escribir ni instalar.
`shunt setup --skip-deps` sirve si tú gestionas las dependencias.
`shunt config --help` expone las asignaciones avanzadas y políticas de proveedores.
No amplíes una política para saltarte una restricción de tu organización.

Los roles locales viven en `.opencode/shunt.local.json` y se ignoran en Git. La
política compartida está en `.opencode/shunt.json`. Los informes van a
`.opencode/shunt-runs/`; revisa su contenido antes de enviarlos a otra persona.

El límite habitual del flujo es 10 minutos y cada fase tiene su propio límite.
Puedes reducirlos con `--timeout` y `--phase-timeout`. Las pruebas/configuraciones
existentes están protegidas por huellas; `--protect contrato.txt` añade otros
archivos. No edites ese proyecto a la vez que el controlador trabaja. Tras una
interrupción, revisa el diff antes de volver a ejecutar: será un trabajo nuevo.

El coste total no se conoce automáticamente con todas las suscripciones o modelos
locales. Shunt no presenta ese dato desconocido como cero ni garantiza un porcentaje
de ahorro. Consulta el [funcionamiento](docs/COMO_FUNCIONA.es.md) y el
[README](README.md) para conocer los límites exactos.
