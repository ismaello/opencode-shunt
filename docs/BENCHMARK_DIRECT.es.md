> Historical document: describes an earlier release. For 4.3 behavior, use the current README and tutorials.

# Medición del ejecutor directo — 12 de diciembre de 2026

Se construyó un tres en raya de terminal con Python, PvP y CPU minimax. El encargo y las 30 pruebas independientes se mantuvieron idénticos. Las pruebas incluyen recorrer todas las respuestas humanas posibles contra la política de CPU para ambos jugadores. Los archivos generados se comprobaron también fuera del agente.

| Configuración | Tiempo observado | Pruebas | Solicitudes OpenAI con uso | Equivalente API OpenAI |
|---|---:|---:|---:|---:|
| Solo OpenAI | 103,197 s | 30/30 | 6 | 0,0558252 USD |
| Shunt anterior: coordinador OpenAI + Qwen razonador | 206,525 s | 30/30 | 15 | 0,0996700 USD |
| Prototipo directo con reparación experta | 57,433 s | 30/30 | 7 | 0,0466664 USD |
| Versión final 4.1: Qwen rápido directo | 27,774 s | 30/30 | 0 | Sin uso de OpenAI |

La versión final completó 22 solicitudes Qwen, 9.690 tokens de entrada sin caché, 314.902 de caché, 8.224 de salida y 0 de razonamiento. Ejecutó dos verificaciones configuradas, ambas correctas. No hubo workers nativos sin medición. La ejecución con reparación experta tuvo dos fallos locales, una sola delegación a OpenAI y una verificación posterior correcta. No equivalen una delegación y una solicitud: ese experto necesitó siete solicitudes.

También se conservaron los intentos intermedios: el primero terminó en 26,054 s con 26/30 pruebas y sin README; otro pasó 30/30 en 41,279 s sin OpenAI. Son iteraciones de desarrollo, no repeticiones aleatorias de una versión congelada. No debe calcularse una media de ellos ni presentar el intento fallido como un ahorro útil. La versión anterior tuvo además un primer intento interrumpido por saturación del proveedor; su ventana completa con espera fue aproximadamente 574 s. El baseline tuvo dos reintentos de saturación, incluidos en sus 103 s.

Los importes son estimaciones al aplicar tarifas API Standard a los tokens registrados por OpenCode, incluyendo caché y razonamiento. La conexión usada era de suscripción y el coste facturado por tarea no estaba disponible. No se ha medido electricidad, amortización o coste de oportunidad de la RTX 4090 local. Tampoco se ha probado Flash/Qwen de pago; sus tokens de entrada y caché podrían cambiar mucho la comparación.

Tarifas verificadas: entrada 2 USD/M, caché leída 0,10 USD/M, escritura de caché 2,50 USD/M y salida 10 USD/M, todas las peticiones por debajo de 272k de entrada. Fuente: https://developers.openai.com/api/docs/models/gpt-6.2-sol

Conclusión limitada: para este encargo y este equipo, eliminar la coordinación de pago y usar el ejecutor rápido redujo tiempo y consumo de OpenAI. No demuestra que todos los proyectos de 12 USD vayan a costar 4 USD. La reparación experta fue más rápida que el baseline, pero su ahorro API fue aproximadamente un 16,4 %, no un 60 %.

Configuración de ejemplo:

```sh
shunt config /ruta/al/proyecto --strategy direct \
  --orchestrator openai/gpt-6.2-sol \
  --light qengine/qwen4#rapido --writer qengine/qwen4#rapido \
  --executor qengine/qwen4#rapido \
  --verify-command 'python3 acceptance_test.py' --context-tokens 131072
opencode --agent shunt
```

El comando de verificación debe corresponder al proyecto real. Modelos, estrategia y límites se configuran por proyecto. `shunt exact` sigue resolviendo diff, búsquedas, listados y recuentos sin abrir una conversación con un modelo.
