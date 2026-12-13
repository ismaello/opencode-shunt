# Comparativa medida de Shunt 4.3

Fecha: 13 de diciembre de 2026. **216 ejecuciones: 24 ejercicios × 3 alternativas × 3 repeticiones. Las 216 superaron los criterios de aceptación fijados.**

El potente fue `openai/gpt-6.2-sol#high`; el económico, `openai/gpt-6-luna#low`. Shunt usó el perfil `balanced`: planificación y reparación experta con el potente, implementación y revisión con el económico. Configurar dos modelos no obliga a invocar ambos en cada tarea.

## Resultado global

| Alternativa | Correctas | Tiempo mediano por ejecución | p90 de tiempo | Tokens totales | USD equivalentes totales |
|---|---:|---:|---:|---:|---:|
| OpenAI potente directo | 72/72 | 25.79 s | 36.23 s | 2,890,281 | 2.772719 |
| OpenAI económico directo | 72/72 | 14.60 s | 19.53 s | 2,065,165 | 0.091452 |
| Shunt · dos modelos OpenAI | 72/72 | 13.62 s | 26.16 s | 1,415,236 | 0.183641 |

Frente a usar siempre el potente, Shunt redujo el coste total equivalente **93,38 %**, los tokens **51,03 %** y la mediana de tiempo **47,20 %**. El mayor ahorro de coste por ejercicio, comparando medianas, fue **98,19 %** en reparto de dinero; el menor, **50,11 %** en normalización segura de rutas.

**El económico directo fue la alternativa de menor coste total:** 0,091452 USD frente a 0,183641 USD de Shunt. Shunt consumió 31,47 % menos tokens y tuvo una mediana de tiempo 6,71 % menor, pero costó 100,81 % más y tuvo peor p90. Menos tokens no implica menor precio cuando participan modelos con tarifas distintas.

Las dos tareas de seguridad activaron planificación y revisión independientes. En ellas Shunt tardó más que el potente directo. Todos los controles pasaron las mismas pruebas: esta muestra no demuestra una ventaja de calidad que compense esas fases adicionales. Una reparación verificada también añadió trabajo en un ejercicio. No se ocultaron estos casos ni se cambió la política después de medir para mejorar el resultado.

## Los 24 ejercicios: potente directo frente a Shunt

Cada celda usa la mediana de tres repeticiones. Las flechas muestran **potente → Shunt**. Un ahorro negativo significa aumento. Tokens incluyen caché. Los importes son pequeños porque son ejercicios acotados, no aplicaciones completas.

| Ejercicio | Tiempo (s) | Tokens | USD equivalentes | Ahorro de tiempo | Ahorro de tokens | Ahorro de coste |
|---|---:|---:|---:|---:|---:|---:|
| config_merge | 31.30 → 13.12 | 47,453 → 18,093 | 0.042285 → 0.001284 | 58.09 % | 61.87 % | 96.96 % |
| csv_totals | 36.23 → 14.66 | 48,502 → 14,947 | 0.051612 → 0.001093 | 59.53 % | 69.18 % | 97.88 % |
| date_range | 26.03 → 11.94 | 37,639 → 18,174 | 0.041660 → 0.000760 | 54.13 % | 51.71 % | 98.18 % |
| deduplicate | 32.10 → 15.53 | 47,134 → 18,159 | 0.047121 → 0.001093 | 51.62 % | 61.47 % | 97.68 % |
| duration | 35.53 → 26.16 | 46,958 → 40,247 | 0.048745 → 0.002055 | 26.36 % | 14.29 % | 95.78 % |
| env_parser | 25.56 → 14.85 | 37,442 → 18,510 | 0.038060 → 0.001115 | 41.90 % | 50.56 % | 97.07 % |
| flatten | 29.95 → 14.09 | 47,261 → 19,434 | 0.047807 → 0.001156 | 52.96 % | 58.88 % | 97.58 % |
| group_transactions | 20.03 → 9.97 | 30,031 → 13,294 | 0.029347 → 0.000654 | 50.20 % | 55.73 % | 97.77 % |
| histogram | 27.98 → 13.34 | 46,437 → 18,248 | 0.044403 → 0.001073 | 52.31 % | 60.70 % | 97.58 % |
| inventory | 17.17 → 11.97 | 35,696 → 18,079 | 0.040592 → 0.001069 | 30.28 % | 49.35 % | 97.37 % |
| log_report | 57.90 → 12.98 | 46,628 → 18,383 | 0.046720 → 0.001393 | 77.58 % | 60.58 % | 97.02 % |
| merge_intervals | 20.25 → 11.69 | 37,300 → 14,215 | 0.039593 → 0.000860 | 42.28 % | 61.89 % | 97.83 % |
| money_split | 22.81 → 12.50 | 37,834 → 18,209 | 0.047266 → 0.000856 | 45.20 % | 51.87 % | 98.19 % |
| moving_average | 27.14 → 13.53 | 36,648 → 18,129 | 0.037474 → 0.001352 | 50.15 % | 50.53 % | 96.39 % |
| paginate | 26.79 → 12.27 | 37,834 → 13,597 | 0.041884 → 0.000941 | 54.19 % | 64.06 % | 97.75 % |
| query_params | 18.66 → 15.63 | 36,852 → 25,957 | 0.035060 → 0.001206 | 16.24 % | 29.56 % | 96.56 % |
| range_filter | 16.63 → 11.21 | 29,548 → 14,211 | 0.030928 → 0.000990 | 32.60 % | 51.91 % | 96.80 % |
| redact | 24.65 → 28.98 | 36,764 → 33,649 | 0.035186 → 0.015495 | -17.59 % | 8.47 % | 55.96 % |
| relative_paths | 21.65 → 34.77 | 37,207 → 37,969 | 0.039318 → 0.019615 | -60.64 % | -2.05 % | 50.11 % |
| rle | 15.23 → 11.03 | 35,451 → 13,325 | 0.037296 → 0.001177 | 27.56 % | 62.41 % | 96.84 % |
| slugify | 16.50 → 12.09 | 37,049 → 14,505 | 0.024214 → 0.000973 | 26.74 % | 60.85 % | 95.98 % |
| task_board | 26.57 → 14.41 | 46,525 → 22,250 | 0.029696 → 0.001173 | 45.74 % | 52.18 % | 96.05 % |
| topological | 24.50 → 15.73 | 37,773 → 18,390 | 0.026852 → 0.001410 | 35.81 % | 51.31 % | 94.75 % |
| versions | 30.29 → 13.71 | 47,099 → 13,907 | 0.032255 → 0.001044 | 54.74 % | 70.47 % | 96.76 % |

## Control con el económico directo

| Ejercicio | Tiempo económico → Shunt (s) | Tokens económico → Shunt | USD económico → Shunt | Ahorro de coste con Shunt |
|---|---:|---:|---:|---:|
| config_merge | 12.06 → 13.12 | 20,267 → 18,093 | 0.000964 → 0.001284 | -33.17 % |
| csv_totals | 15.65 → 14.66 | 20,522 → 14,947 | 0.001318 → 0.001093 | 17.07 % |
| date_range | 16.30 → 11.94 | 30,075 → 18,174 | 0.001256 → 0.000760 | 39.46 % |
| deduplicate | 15.85 → 15.53 | 30,776 → 18,159 | 0.001298 → 0.001093 | 15.83 % |
| duration | 17.79 → 26.16 | 25,294 → 40,247 | 0.001364 → 0.002055 | -50.62 % |
| env_parser | 16.13 → 14.85 | 35,298 → 18,510 | 0.001192 → 0.001115 | 6.44 % |
| flatten | 14.43 → 14.09 | 30,881 → 19,434 | 0.001307 → 0.001156 | 11.53 % |
| group_transactions | 14.47 → 9.97 | 29,776 → 13,294 | 0.001123 → 0.000654 | 41.80 % |
| histogram | 13.32 → 13.34 | 29,701 → 18,248 | 0.001035 → 0.001073 | -3.72 % |
| inventory | 11.78 → 11.97 | 20,056 → 18,079 | 0.000837 → 0.001069 | -27.65 % |
| log_report | 15.94 → 12.98 | 29,506 → 18,383 | 0.001405 → 0.001393 | 0.88 % |
| merge_intervals | 12.14 → 11.69 | 19,893 → 14,215 | 0.001314 → 0.000860 | 34.56 % |
| money_split | 15.01 → 12.50 | 30,014 → 18,209 | 0.001130 → 0.000856 | 24.23 % |
| moving_average | 13.37 → 13.53 | 29,384 → 18,129 | 0.001262 → 0.001352 | -7.08 % |
| paginate | 17.97 → 12.27 | 30,368 → 13,597 | 0.001417 → 0.000941 | 33.60 % |
| query_params | 15.21 → 15.63 | 30,880 → 25,957 | 0.001461 → 0.001206 | 17.41 % |
| range_filter | 13.20 → 11.21 | 29,575 → 14,211 | 0.001056 → 0.000990 | 6.24 % |
| redact | 12.38 → 28.98 | 24,326 → 33,649 | 0.001595 → 0.015495 | -871.56 % |
| relative_paths | 14.49 → 34.77 | 29,855 → 37,969 | 0.001454 → 0.019615 | -1248.73 % |
| rle | 13.71 → 11.03 | 29,755 → 13,325 | 0.001049 → 0.001177 | -12.23 % |
| slugify | 14.10 → 12.09 | 24,497 → 14,505 | 0.001288 → 0.000973 | 24.43 % |
| task_board | 15.85 → 14.41 | 20,059 → 22,250 | 0.000925 → 0.001173 | -26.82 % |
| topological | 18.39 → 15.73 | 30,408 → 18,390 | 0.001208 → 0.001410 | -16.80 % |
| versions | 19.19 → 13.71 | 36,486 → 13,907 | 0.001734 → 0.001044 | 39.76 % |

## Método y alcance

- Proyectos independientes con el mismo código inicial, contrato y pruebas públicas. Las pruebas y configuración se congelaron antes; un comprobador externo repitió la aceptación. Ninguna prueba protegida cambió.
- 16 ejercicios de desarrollo y 8 reservados. Funciones pequeñas de Python para mantenimiento, transformación de datos y utilidades; no es una muestra representativa de grandes repositorios ni aplicaciones completas.
- Tres repeticiones, orden rotatorio y un máximo de dos experimentos simultáneos en la matriz principal. Tiempo desde después de preparar el proyecto hasta terminar ejecución y contabilidad; incluye arranque de OpenCode y las comprobaciones internas de Shunt. La aceptación externa queda fuera del cronómetro.
- Los controles nativos usan el agente `build` de OpenCode con instrumentación de presupuesto, sin el plugin Shunt. La diferencia de agente y contexto forma parte de lo medido; no puede atribuirse todo el ahorro de tokens al enrutamiento.
- Contabilidad nativa conciliada por petición y sesión, con entrada, salida, razonamiento y caché separados. Los tokens mostrados suman esas categorías sin cobrar dos veces la salida de razonamiento.
- Linux, OpenCode 2.5.1, Python 3.14.4, Node 22.23.5. Límite por ejecución: 240 s; salida máxima: 4096 tokens. Solo este par de modelos y `balanced` tienen evidencia de rendimiento en esta versión.

**Precio equivalente API, no factura ni coste adicional de ChatGPT.** Tarifas Standard fechadas el 13-12-2026: Sol, entrada 2 / salida 10 / caché leída 0,10 USD por millón; Luna, entrada 0,10 / salida 0,50 / caché leída 0,01. El archivo de precios incluye escritura de caché y ámbito de contexto. Fuentes: [Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol), [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna).

El resultado permite afirmar que este recorrido ahorra frente a usar siempre el potente **en esta batería**. No permite prometer que cualquier proyecto de 12 USD pase a costar 4 USD, ni que Shunt sea siempre más económico que ejecutar directamente con el modelo barato.

Los JSON y CSV completos, protocolos, intentos preliminares y aplicaciones generadas se adjuntan en el directorio `validation` del paquete de distribución. Consulta [el informe de validación](VALIDATION-4.3.md) para los controles, límites y trazabilidad.
