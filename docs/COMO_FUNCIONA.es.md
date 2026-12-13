# Cómo funciona Shunt 4.2

Hay dos decisiones distintas: **qué modelo ocupa cada rol** y **cuándo actúa ese
rol**. El asistente resuelve la primera y prepara el chat directo. La segunda se
elige al iniciar cada trabajo: chat `shunt`, `shunt run` (sin plan inicial) o
`shunt run --plan` (con planificación al principio). Manual/asistido y
ahorro/equilibrio/velocidad son opciones de selección de modelos, no recorridos.
`shunt modes` explica los recorridos con las asignaciones del proyecto y señala
si faltan pruebas configuradas, sin ejecutar modelos ni escribir configuración.

## Selección

El catálogo se consulta a un servidor temporal de OpenCode en loopback, con puerto
y contraseña efímeros. Se leen metadatos de modelos/proveedores y las políticas de
configuración; no se leen archivos de credenciales. Solo se conserva una selección
de campos: identificador, capacidades, contexto, localidad y precios disponibles.
No se guardan cabeceras, claves ni cuerpos de configuración de los proveedores.

Se filtran modelos deshabilitados, retirados, sin texto/herramientas, contexto menor
de 4096 y proveedores bloqueados. Las variantes deben existir en el catálogo.
Los precios cero/ausentes se consideran desconocidos. Una familia económica
reconocible por su nombre es una pista explícitamente etiquetada, no una prueba de
capacidad o coste. Un endpoint loopback tampoco demuestra que el servidor responda
ni que la GPU sea rápida. Las políticas del anfitrión se vuelven a aplicar al usarlo.

## Ejecución

En el chat `shunt`, las tareas normales van al ejecutor. Las herramientas exactas
no delegan en otro modelo. El código limita la delegación a una intervención fuerte
por turno directo, con requisitos explícitos o dos comprobaciones fallidas reales.
Una petición normal puede resolverse por completo con el ejecutor. Solicitar un
plan o revisión permite esa delegación, pero no garantiza una secuencia completa.
Sin comando de pruebas configurado no hay escalada por fallos de `shunt_check`.
La clasificación de intención usa reglas sencillas; para un flujo predecible de
implementación/pruebas/revisión se usa `shunt run`.

En `shunt run`, el código fija roles, orden y presupuestos. Cada fase usa una sesión
separada, con el modelo de su rol y herramientas acotadas. Planificador y revisor
no pueden editar, ejecutar una shell general ni crear más agentes. El ejecutor y
el reparador sí pueden modificar, sujetos a los permisos de OpenCode. La revisión
no decide qué modelo comprar a continuación.

```text
[plan fuerte opcional]
        ↓
ejecución económica → pruebas locales → revisión económica → terminado
        ↑                  │                   │
        └── un arreglo ────┴────── fallo ──────┘
                   si persiste: un arreglo fuerte
                         ↓
                 pruebas + revisión final
```

Las pruebas fallidas saltan la revisión para evitar una llamada que ya sabemos que
no puede aprobar el resultado. Una contradicción documental puede activar reparación
aunque las pruebas pasen. El resultado final exige pruebas con salida cero y revisión
estructurada favorable. Un JSON inválido o una autenticación caducada detienen el
flujo; no se «arreglan» añadiendo llamadas ilimitadas.

Los archivos de pruebas existentes y la configuración se comparan por contenido.
Si cambian, se detiene el trabajo y se conserva el diff. Esta protección es detección
posterior, no aislamiento del sistema operativo. La calidad también depende de la
cobertura del comando configurado y de lo que compruebe el revisor.

## Coste, tiempo y límites

Por defecto: 600 s totales, 120 s por fase del controlador, 45 s por comprobación;
2 fases de implementación, 1 reparación fuerte, hasta 3 revisiones y 1 plan opcional.
Los agentes añaden límites de pasos y de tiempo propios. No hay un límite monetario
duro. Cada revisión adicional cuesta tiempo; activar siempre planificación fuerte
puede empeorar un trabajo pequeño.

El informe guarda fases, modelos, duración, pruebas y revisiones. El uso del anfitrión
puede omitir llamadas auxiliares. Las suscripciones y el hardware local no aportan
un precio por tarea verificable, por lo que el coste total queda desconocido.
Los informes históricos de versiones anteriores tampoco son facturas completas de
OpenCode 2. No se debe deducir ahorro real a partir de un cero del catálogo.

Consulta [README](../README.md) para comandos y [las pruebas anteriores](BENCHMARK_DIRECT.es.md)
para resultados medidos y sus limitaciones.
