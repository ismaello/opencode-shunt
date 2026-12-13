# Contrato de ejecución de Shunt 4.3

Consulta [el tutorial actual](../TUTORIAL.es.md) para instalar, configurar roles,
elegir perfiles, lanzar tareas y consultar consumo.

Python y TypeScript comparten las reglas de `runtime/policy.json`. No se paga un
modelo para clasificar tareas. Los roles asignados pueden compartir modelo y los
perfiles deciden cuándo se permiten planificación, revisión y reparación experta.

La detección de intención usa palabras clave en español e inglés y negaciones
comunes; es una heurística visible, no comprensión del lenguaje. `--plan` y
`--review` solicitan esas fases explícitamente. Las obligaciones por riesgo de
`balanced` y las fases obligatorias de `thorough` se mantienen aunque el texto
pida omitirlas. `explain` muestra la decisión efectiva. `fast` añade revisión
independiente solo cuando se solicita.

En `shunt run`, el controlador guarda un diario antes de cada fase, protege las
pruebas y configuración existentes, ejecuta las comprobaciones configuradas y
limita reparaciones, tiempo y peticiones. Solo un fallo real de comprobaciones
puede justificar una reparación. Una afirmación no verificada del revisor deja
`review_pending`; un comando sugerido por un modelo no se vuelve fiable por aparecer
en un JSON. Las pruebas tienen alcance limitado y no garantizan corrección universal.

El presupuesto vive en el controlador. Se reserva antes de enviar peticiones HTTP
o WebSocket, no cada vez que OpenCode prepara el contexto. Las reservas usan tamaño
UTF-8 y salida máxima; cada reintento necesita nueva admisión; pueden superar mucho el consumo real.
La configuración del límite se conserva al continuar. Los límites son controles
operativos, no una barrera frente a un proceso malicioso con permisos de tu usuario.

Cancelar detiene el grupo de procesos de la fase. Continuar vuelve a comprobar los
archivos; no repite automáticamente una implementación iniciada ni revierte cambios.
Se necesita `--verify-current` si cambió el contenido desde el punto guardado.
Las pruebas protegidas modificadas requieren inspección y una ejecución nueva.
El alcance soportado usa Linux y proyectos de hasta 128 MiB / aproximadamente
20.000 archivos tras excluir directorios generados.

La contabilidad consulta metadatos de OpenCode, incluye sesiones hijas una vez y
contrasta sus totales. No exporta razonamiento privado. Cobertura completa se
refiere a los datos registrados por el host, no a una factura. Los workers nativos
sin contabilidad disponible se señalan como parciales. Los precios necesitan fecha,
fuente y ámbito de contexto; salida y razonamiento se cobran una sola vez.

El chat mantiene límites de delegación y permisos, pero su orden depende del modelo.
El diario, los límites globales, la protección de pruebas y la recuperación pertenecen
a `shunt run`. Para tareas puramente mecánicas usa `shunt exact`: no hay inferencia.
Los comandos históricos `stats/report/costs` no representan todo el consumo de
OpenCode 2; usa `usage/status/explain` en esta versión.
