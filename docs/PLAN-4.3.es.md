# Plan de desarrollo y cierre de Shunt 4.3

Estado: implementación y validación cerradas para el alcance descrito en
[el informe de versión](VALIDATION-4.3.md). Se conserva debajo el plan original;
el informe detalla la evidencia, los límites y las diferencias de alcance.
Fecha: 13 de diciembre de 2026. Base: Shunt 4.2.1 / OpenCode 2.

## 1. Resultado que debe entregar esta versión

Shunt debe completar tareas con modelos configurables, reducir el gasto cuando
haya una oportunidad demostrable, mantener una latencia razonable y explicar
cada decisión. El usuario debe poder instalarlo, configurarlo, trabajar y
consultar el consumo sin scripts auxiliares ni conocimiento de su implementación.

La definición de terminado será: **versión fiable para su alcance validado,
sin defectos graves conocidos ni mejoras fundamentales pendientes en ese alcance**.
No se afirmará perfección universal, ausencia de errores futuros ni ahorro en
todas las tareas, proveedores o suscripciones.

Prioridades, en orden: respetar permisos y trabajo del usuario; satisfacer los
requisitos verificables; respetar límites; reducir coste y tiempo; comodidad.

### Evidencia que motiva el trabajo

En la demo OpenAI, ambas implementaciones aprobaron las mismas 28 pruebas:

| Medición | OpenCode directo con Sol high | Shunt con Sol high y Luna low |
| --- | ---: | ---: |
| Tiempo | 113,961 s | 136,569 s |
| Tokens, incluida caché | 55.352 | 173.123 |
| Equivalente Standard API | 0,0758176 USD | 0,05042126 USD |

En Shunt, planificación e implementación inicial sumaron 50,751 s y 57.838
tokens. Las primeras 28 pruebas ya pasaban. Las fases posteriores consumieron
115.285 tokens: el 66,6 % del total. Dos explicaciones del revisor fueron
refutadas ejecutando las expresiones de Python citadas.

También se observó un límite interno de 120 s contradiciendo un límite solicitado
de 240 s. La referencia que ejecutaba todo el flujo con Sol agotó sus reparaciones
y terminó incompleta; no sirve para anunciar un porcentaje de ahorro.

Los datos anteriores son una muestra, con diferente orquestación entre Shunt y
OpenCode directo. El coste es equivalente API, no facturación real. La siguiente
validación incluirá también el modelo económico ejecutando directamente.

## 2. Alcance y compatibilidad

- Soporte prioritario: OpenCode 2 y los entornos Linux que se prueben en CI y en
  instalaciones limpias. Otras plataformas no se anunciarán como verificadas sin
  ejecutar la misma matriz.
- Configuración manual y asistida; uno o varios modelos; solo OpenAI y mezcla de
  proveedor remoto con modelo local. Varios roles pueden compartir un modelo.
- Roles, proveedores permitidos, política de trabajo y presupuestos configurables
  por proyecto. Los modelos nunca amplían estos permisos.
- Chat y CLI usarán el mismo contrato de decisiones. Las diferencias de capacidad
  del host se mostrarán; una garantía del CLI no se atribuirá al chat sin probarla.
- La migración conservará modelos, límites, comandos de pruebas y ajustes locales.
  Los proyectos 4.2 no cambiarán silenciosamente de política. El nuevo perfil será
  una elección explícita al migrar; las instalaciones nuevas tendrán un valor
  predeterminado documentado.
- Se conservarán los comandos existentes cuando sea compatible. Los comandos
  históricos de consumo señalarán su cobertura y conducirán al informe actual.

Quedan fuera de esta versión: panel web, servicio alojado, marketplace de agentes,
entrenamiento de modelos, integración con otros editores y un índice semántico
completo del repositorio. La prioridad es cerrar bien el producto actual.

## 3. Contratos que regirán la implementación

### Decisión de trabajo

Cada decisión guardará: tarea y alcance, política efectiva, rol/modelo elegido,
motivo, comprobaciones disponibles, presupuesto restante y siguiente acción.
Los motivos procederán de reglas y evidencias registradas, sin contratar un modelo
clasificador para cada decisión. Las recomendaciones iniciales no cambiarán los
modelos durante una ejecución sin estar autorizadas por la configuración.

### Evidencia de revisión

Un hallazgo incluirá requisito afectado, ubicación, evidencia, gravedad, estado
de verificación y comprobación propuesta. Una afirmación del modelo no equivale
a una prueba. Una prueba nueva generada por el revisor tampoco se convierte
automáticamente en un criterio de aceptación legítimo.

Se distinguirán: fallo confirmado, observación no confirmada, sugerencia y
hallazgo relevante que necesita evaluación. Una observación no confirmada no
activará por sí sola una reparación automática. Un hallazgo relevante sin resolver
se mostrará expresamente; no se convertirá en éxito silencioso.

### Estado final

El informe distinguirá trabajo completado con las comprobaciones previstas,
comprobaciones insuficientes, revisión pendiente, presupuesto agotado, cancelación
y error de proveedor. Pasar una batería de pruebas no se presentará como garantía
de corrección exhaustiva.

### Contabilidad

Se conservará un registro por ejecución, fase, sesión y petición, con deduplicación
y procedencia. Incluirá modelo y variante, tokens de entrada, salida, razonamiento,
caché, duración, reintentos y cobertura de uso disponible. No guardará razonamiento
interno ni credenciales.

El coste será facturado si existe evidencia del proveedor, estimado si hay una
tarifa identificada y fechada, o desconocido. Una suscripción o un proveedor local
sin precio verificable no se interpretará como coste cero. El ahorro medido, las
simulaciones de precio y el consumo observado se presentarán por separado.

## 4. Secuencia de desarrollo

Cada bloque termina con pruebas relevantes y un resultado revisable. No se
acumularán todos los cambios para intentar validarlos al final.

### Bloque 0 — Congelar la base y las regresiones

Trabajo:
- Registrar estado de código, versiones y paquetes de 4.2.1.
- Preservar los cambios locales existentes en CI y .gitignore.
- Convertir los fallos de la demo en casos reproducibles del controlador: revisiones
  falsas, alcance creciente, límite contradictorio y pérdida de metadatos al fallar.
- Revisar las pruebas actuales que dan por bueno el ciclo automático de reparaciones;
  sustituir esa expectativa por el contrato de evidencia y presupuestos.

Salida: regresiones que demuestren los problemas y criterios de aceptación fijados
antes de modificar el controlador. Las pruebas del producto siguen separadas de
las pruebas de las aplicaciones generadas.

### Bloque 1 — Contabilidad integrada y diagnóstico

Trabajo:
- Implementar el registro de uso y un adaptador versionado de OpenCode 2.
- Preferir eventos/API estables del host. Para lectura de base local, descubrir la
  ruta con OpenCode, abrir en modo lectura y validar el esquema; no fijar una ruta
  particular del desarrollador.
- Incluir sesiones hijas, llamadas auxiliares, reintentos y peticiones interrumpidas
  cuando el host ofrezca datos. Declarar los huecos explícitamente.
- Conservar identificadores y uso conocido incluso si una fase falla antes de
  devolver su respuesta. No perder esos datos por una excepción.
- Añadir `shunt status`, `shunt usage --last` y `shunt explain --last`, con salida
  legible y JSON. Estos comandos serán de consulta, sin llamadas a modelos.
- Mostrar fase, modelo, motivo, tiempo y consumo acumulado durante `run`.

Aceptación:
- Sumas reconciliadas con las fuentes del host en todos los casos soportados.
- Sin doble conteo de tokens, caché, reintentos ni sesiones retomadas.
- Huecos de uso reproducidos por pruebas y mostrados como desconocidos/parciales.
- Consultar consumo no modifica proyectos ni ejecuta inferencia.

Áreas: host.py, paths.py, CLI, captura de fases y telemetría del runtime; nuevos
módulos de contabilidad y adaptadores, sin introducir una infraestructura externa.

### Bloque 2 — Controlador, límites y recuperación

Trabajo:
- Expresar el flujo como estados y transiciones explícitos, con motivos registrados.
- Centralizar el presupuesto de toda la tarea. Cada fase, reparación, comprobación
  y reintento recibe únicamente el tiempo y los recursos restantes.
- Eliminar la contradicción entre temporizadores del CLI y del plugin.
- Aplicar límites de llamadas, reparaciones, pasos, tiempo y salida donde el host
  lo permita. Comprobar el presupuesto antes de iniciar una nueva fase.
- Tratar el límite monetario como preventivo y estimado cuando corresponda: declarar
  el posible consumo de una petición en curso y las capacidades del proveedor.
  No prometer un tope de factura exacto sin poder garantizarlo.
- Añadir cancelación y recuperación mediante estado persistido. Una reanudación
  revalidará configuración, archivos y pruebas; no repetirá escrituras a ciegas.
- Mantener exclusión de escritores, protección de pruebas/configuración y respeto
  a los cambios del usuario. No revertir automáticamente trabajo ajeno.

Aceptación:
- Un único límite efectivo verificable de extremo a extremo.
- Cero fases nuevas después de agotar presupuesto o cancelar.
- Pruebas de caída del proceso, fallo de autenticación, salida excesiva, bloqueo
  concurrente y cambios de archivos entre parada y reanudación.
- Errores que expliquen causa y recuperación sin exigir inspeccionar la base de datos.

### Bloque 3 — Revisión con evidencia y finalización

Trabajo:
- Priorizar comprobaciones deterministas configuradas: pruebas, tipos, lint,
  formatos y validaciones específicas del proyecto.
- Pedir revisión del cambio y de requisitos concretos, con una salida estructurada
  y acotada. Las mejoras cosméticas o requisitos inventados no abrirán reparaciones.
- Validar reproducciones propuestas contra el alcance fijado. Las nuevas pruebas
  no podrán debilitar o sustituir los criterios existentes.
- Ejecutar reproducciones generadas únicamente bajo permisos y aislamiento
  verificables. Si no se puede aislar su ejecución, conservar el hallazgo como no
  confirmado en vez de ejecutar código arbitrario con acceso al entorno completo.
- Separar defectos confirmados de observaciones; deduplicar hallazgos por requisito,
  ubicación y versión del archivo. Evitar debatir repetidamente el mismo punto.
- Presupuestar como máximo una evaluación experta de un hallazgo relevante no
  resuelto cuando la política lo permita. El modelo no desbloqueará más rondas.
- Finalizar cuando se cumplan los criterios previstos para esa tarea y perfil.

Aceptación:
- Las dos explicaciones falsas de la demo no activan reparaciones automáticas.
- Una prueba fallida real no puede ser anulada por un revisor que diga `pass`.
- Un test inventado con una expectativa ajena al contrato no impone un requisito.
- La falta de pruebas y los hallazgos relevantes pendientes aparecen en el resultado.
- Los ciclos de revisiones quedan limitados y contabilizados.

### Bloque 4 — Políticas de trabajo y selección de modelos

Trabajo:
- Introducir perfiles rápido, equilibrado y exigente que cambien las fases y sus
  presupuestos, además de la elección de modelos.
- Operaciones mecánicas: herramientas exactas. Cambios acotados con comprobaciones
  suficientes: ejecutor económico, comprobaciones y cierre. Planificación y revisión
  adicionales: cuando se soliciten o existan señales concretas que las justifiquen.
- Usar señales configurables: alcance, archivos afectados, comprobaciones disponibles,
  zonas sensibles y fallos observados. No confundir número de líneas con dificultad.
- Hacer visibles las incertidumbres y permitir selección manual. No cambiar
  silenciosamente de proveedor ni enviar trabajo fuera de los proveedores permitidos.
- Permitir comenzar con un modelo, dos modelos OpenAI o una combinación con local.
  Si el económico ya resuelve la tarea, el potente no debe participar por obligación.
- Compartir el contrato de decisiones entre chat y CLI y probar su equivalencia
  con los mismos casos. No anunciar capacidades que un modo todavía no garantice.

Aceptación:
- Una tarea trivial no provoca planificación/revisión innecesarias.
- Los fallos confirmados escalan con la evidencia y dentro del presupuesto.
- Misma entrada y configuración producen la misma decisión del controlador.
- Solo se utilizan modelos disponibles y permitidos. Configuración de roles visible
  antes de ejecutar; motivo verificable después.

### Bloque 5 — Contexto y latencia

Trabajo:
- Enviar a cada fase los requisitos, cambios, archivos y resultados necesarios.
- Evitar repetir grandes listas de configuración, lecturas completas y explicaciones
  que no afectan a la decisión. Acotar salida y transferencia entre fases.
- Evaluar continuidad del implementador entre reparaciones, manteniendo el límite
  total, aislamiento de roles y trazabilidad.
- Mantener estables los prefijos aprovechables por la caché del proveedor.
- Reutilizar resultados exactos solo con invalidación suficiente: contenido,
  configuración, comando y entorno relevante. No reutilizar pruebas obsoletas.

Aceptación:
- Medición antes/después del consumo y latencia con calidad igual bajo las pruebas.
- Si una optimización no mejora el resultado o oculta evidencia, no se incorpora.
- Los informes atribuyen el coste de coordinación y revisión, no solo el del ejecutor.

### Bloque 6 — Instalación, configuración y documentación

Trabajo:
- Asistente corto: detectar OpenCode/modelos, seleccionar perfil y roles, identificar
  comprobaciones y mostrar el comportamiento previsto antes de guardar.
- Detectar comandos de pruebas existentes sin inventar cobertura. Una carpeta nueva
  recibe un estado de verificación explícito hasta disponer de comprobaciones.
- Diagnóstico previo de versiones, modelos, configuración, dependencias y políticas.
  Distinguir catálogo disponible de autenticación de inferencia comprobada.
- Migración versionada e idempotente, con respaldo; actualizaciones y desinstalación
  que preserven configuración, credenciales del host y archivos del usuario.
- Guías claras para chat, ejecución controlada, consulta de consumo y recuperación.
  Separar documentación histórica de la que describe la versión actual.
- Reducir fricción de empaquetado manteniendo wheel y npm coherentes. Documentar
  requisitos reales y probar ambos paquetes desde un entorno limpio.

Aceptación:
- Instalación, configuración, primera tarea y consulta del consumo reproducibles
  siguiendo únicamente el tutorial distribuido.
- Actualización desde 4.2.1 sin pérdida de ajustes ni cambio silencioso de política.
- Ejemplos y comandos de la documentación ejecutados en las pruebas de distribución.
- Exportaciones sin credenciales ni razonamiento interno.

### Bloque 7 — Validación real y cierre de versión

Trabajo:
- Ejecutar primero pruebas deterministas del controlador y pruebas de integración
  con proveedor simulado. Las llamadas reales se reservan para hipótesis que lo exijan.
- Preparar 24 tareas realistas: correcciones, cambios pequeños, pruebas, refactorización,
  proyectos nuevos y tareas con requisitos incompletos o fallos de proveedor.
- Separar 16 tareas de desarrollo de 8 reservadas para validación final. Los contratos
  tendrán límites de entrada realistas y criterios de aceptación independientes.
- Comparar modelo potente directo, económico directo y Shunt; misma tarea, código
  inicial, entorno y criterios. Varias repeticiones y orden equilibrado, registrando caché.
- Guardar fallos e intentos. No cambiar las pruebas o elegir otra muestra para convertir
  un resultado negativo en un supuesto ahorro.
- Microprueba inicial: 4 tareas por 3 alternativas por 2 repeticiones. Ampliar a
  3 repeticiones por tarea solo cuando los fallos funcionales estén resueltos.
- Presupuesto propuesto para llamadas de validación: hasta 3 USD equivalentes API en
  la microprueba y hasta 15 USD equivalentes adicionales en la matriz ampliada. Son
  límites de experimento, no una previsión de factura. Cuando falte precio, aplicar
  cuotas de peticiones/tokens y tiempo y declarar esa limitación. No gastar más en
  automático al agotarlos ni dar por probado lo que haya quedado sin medir.
- Un máximo de 240 s por ejecución real de la matriz; las ejecuciones que agoten
  ese límite cuentan como tales. Pruebas locales más extensas usarán simulación.

Criterios de rendimiento propuestos, fijados antes de medir:
- Perfil equilibrado: objetivo de al menos 25 % de reducción de coste mediano frente
  al potente directo en las tareas donde ambos alcancen la aceptación requerida.
- Penalización mediana de tiempo de como máximo 10 %, y de como máximo 20 % en el
  percentil 90. Se publicarán tamaños de muestra y dispersión, no solo un promedio.
- En tareas que el económico directo resuelva por sí solo, Shunt debe seleccionar
  ese recorrido y mantener un sobrecoste de coordinación pequeño y medido; objetivo
  de como máximo 10 % de coste/tiempo mediano adicional para tareas no mecánicas.
- Las mecánicas puras deben completar sin inferencia y sin coste de tokens de modelo.
- No se compensa una tasa de éxito inferior mostrando únicamente los casos baratos.
  Se publican tasas de éxito de todos los intentos y coste por tarea completada.
- Las comprobaciones independientes no deben detectar regresiones introducidas por
  las decisiones de Shunt respecto a los controles aceptados.

Si una combinación de modelos, perfil o entorno no demuestra esos objetivos,
se conserva como experimental o se revisa. No se anunciará como ahorro validado.

## 5. Condiciones de salida obligatorias

La versión no se dará por cerrada hasta comprobar:

1. Cero defectos críticos o graves conocidos en el alcance anunciado.
2. Ninguna regresión pendiente que pueda perder trabajo, eludir permisos, modificar
   pruebas protegidas o permitir ciclos de gasto no acotados.
3. Las regresiones de la demo cubiertas por pruebas del producto.
4. Límites efectivos y recuperación verificados con el host real y con fallos simulados.
5. Contabilidad correcta y cobertura desconocida visible; ninguna afirmación de ahorro
   basada en una referencia incompleta o en precios inventados.
6. Recorridos de chat/CLI y migración coherentes, con diferencias documentadas y probadas.
7. Evidencia de rendimiento suficiente para cada perfil/modelos anunciados como validados.
8. Wheel y npm instalados desde cero, actualizados desde 4.2.1 y probados con el tutorial.
9. Documentación, ejemplos, configuración, versiones y notas de release consistentes.
10. Paquete candidato, informe de pruebas, limitaciones y resultados completos preparados
    para revisión. Publicación de registros/releases como paso separado y explícito.

Una mejora cosmética futura no impide cerrar una versión. Una carencia importante
de fiabilidad, contabilidad, control del gasto o experiencia básica sí la impide.

## 6. Entregables y seguimiento

- Código y pruebas por bloques, con cambios pequeños y revisables.
- Configuración versionada, migración y políticas documentadas.
- Consulta de estado, consumo y decisiones integrada en Shunt.
- Corpus de validación, protocolo congelado y resultados íntegros por alternativa.
- Paquetes de distribución, checksums, tutoriales y notas de release.
- Informe de cierre: qué está demostrado, en qué entornos, qué no se conoce y qué
  limitaciones siguen siendo propias de los modelos o de los proveedores.

Cada bloque se registrará como pendiente, en curso, validado o bloqueado, con la
evidencia correspondiente. No se declarará terminado porque una demostración
funcione ni porque la suite tenga un número elevado de pruebas.

La frase de cierre buscada será: **«Esta versión está lista para el uso anunciado;
no tiene ninguna mejora imprescindible pendiente dentro del alcance validado».**
