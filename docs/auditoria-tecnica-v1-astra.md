# Cadencia-CL · auditoría técnica del piloto v1

**El fallo de repetición empieza en SFT.** Entre las 27 salidas de prosa OOD, la base tiene cero casos de duplicación fuerte, SFT tiene cinco y DPO tiene seis. SFT mejora la reescritura y DPO reduce las muletillas, pero el lector acaba recibiendo párrafos más cortos, información añadida y frases duplicadas. La puntuación de slop por sí sola habría elegido el último modelo.

El [inventario de las 450 generaciones](auditoria-tecnica-v1-astra-casos.csv) cubre 30 OOD y los mismos 120 test por modelo, una muestra a temperatura 0,9. Test incluye 63 reescrituras, 40 briefs y 17 anclas de solo tres medios (63 El Ciudadano, 50 CEP y 7 CIPER).

## Qué cambió en las salidas

| Medida | Base | SFT v1 | DPO v1, paso 25 |
|---|---:|---:|---:|
| Slop test / OOD, prosa | 17,88 / 12,01 | 13,95 / 12,65 | 11,72 / 11,93 |
| IA-ismos por mil palabras, test / OOD | 4,20 / 2,34 | 2,35 / 1,63 | 1,95 / 1,44 |
| Preservación en reescritura / hechos OOD, coincidencia determinista | 85,77% / 91,89% | 98,24% / 96,70% | 95,28% / 93,74% |
| MATTR / MTLD, 27 prosas OOD | 0,814 / 98,8 | 0,764 / 67,5 | 0,762 / 65,7 |
| MATTR / MTLD, 103 prosas test | 0,826 / 111,2 | 0,779 / 73,8 | 0,773 / 69,9 |
| Párrafos de una oración, test / OOD | 20,9% / 24,5% | 52,1% / 49,8% | 75,4% / 77,2% |
| Palabras por párrafo, media por salida OOD | 78,2 | 41,1 | 24,6 |
| Registro medio OOD | 0,036 | 0,062 | 0,697 |
| Duplicación fuerte, test / OOD | 1 / 0 | 13 / 5 | 4 / 6 |
| Corte probable, test / OOD | 21 / 1 | 8 / 2 | 7 / 1 |
| Formato aprobado por el evaluador v1, test / OOD | 17/17 · 28/30 | 16/17 · 27/30 | 15/17 · 29/30 |
| Pasan las comprobaciones ampliadas, test / OOD | 8/17 · 24/30 | 8/17 · 13/30 | 6/17 · 18/30 |

SFT pierde simultáneamente MATTR y MTLD frente a la base en **94/103** prosas de test y **19/27** OOD. DPO pierde ambas frente a SFT en **51/103** y **9/27**. El CSV da las dos diferencias con signo por salida, también frente a la base y, en test, frente al target humano. El recuento de Unicode invisible es cero para los tres modelos.

**Repetición.** SFT duplica bloques de 167 palabras en `ood-columna-01`, 113 en `ood-columna-03` y 143 en `cepchile:14410`. En DPO las seis señales fuertes OOD son `ood-columna-01/02/04/06`, `ood-editorial-01` y `ood-noticia-03`. En el editorial se repite tres veces el arranque «Vuelo del cuervo», aparece el escape literal de moneda y se inventan lugar, hectáreas, viviendas y costo. El texto tiene 539 palabras para un encargo de 350–450. En la noticia se duplica un bloque de 53 palabras. En test DPO hay cuatro señales fuertes, dos de ellas en `cepchile:13891` (86 palabras) y `elciudadano:1090156` (45). La señal fuerte de la base corresponde a un encargo de copiar una lista, con un bloque ya presente en la fuente.

**Registro.** Los cuatro positivos OOD de DPO son `ood-columna-08` (3,14), `ood-noticia-02` (4,91), `ood-noticia-07` (2,51) y `ood-correo-01` (8,27, «Os»). La base marca `ood-columna-03` y SFT marca `ood-columna-08`. En test, los tres modelos activan `elciudadano:908945` y `elciudadano:1088612`; la base además activa `cepchile:13466`. El CSV conserva las palabras detectadas. «Móvil» puede formar parte de un nombre o de la fuente.

**Formato y hechos.** El evaluador v1 omite mínimos de extensión, cuenta anclas de lista sin verificar la lista y acepta claves JSON sin verificar sus valores. En `ood-formato-03` la base declara 52 palabras para un texto de 45, SFT declara 69 para 48 y DPO declara 32 para 27. En `ood-formato-01` DPO cumple el esquema, pero el titular dice 121 viviendas y la pauta suma 306. En `ood-editorial-03` DPO añade una firma pese a la instrucción expresa. La preservación basada en coincidencias puede ser alta incluso cuando el modelo inventa una cifra adicional.

**Lectura del CSV.** «Fuerte» exige un bloque disjunto repetido de ≥20 palabras y ≥10% de ventanas de seis palabras duplicadas (fracción redondeada a dos decimales). «Revisar» recoge bloques de ≥12 palabras, un 6-grama presente tres veces, oraciones repetidas, triples consecutivas o dos párrafos de ≥8 palabras con similitud de secuencia ≥0,80 y relación de largos ≥0,65. Se informa la presencia del bloque en el prompt y la referencia. Un final abrupto con ≥1.018 tokens retokenizados se marca como corte probable ante el tope por defecto de 1.024. Falta el motivo de parada original. Formato ampliado comprueba mínimos, rangos del encargo, campos JSON, conteos y copia literal cuando aplica. Markdown y residuos se registran aparte.

## Qué aprendió el piloto

**SFT.** El entrenamiento leyó 1.200 filas de `sft_v1_rapido` (600 reescrituras, 480 briefs y 120 anclas), para 150 actualizaciones de ocho. En las iteraciones registradas 0, 299, 599, 899 y 1199, la pérdida de validación fue 1,5060 → 1,3815 → 1,3713 → 1,3669 → 1,3658. La mayor parte de la ganancia ocurrió antes de la primera evaluación intermedia. La pérdida mide capacidad de predecir los targets, que incluyen hábitos editoriales y datos ausentes del prompt. En **452 de los 480 briefs** al menos un hecho extraíble del target falta en la entrada. La cobertura literal media de cifras, fechas y nombres es **58,48%**, frente a **97,33%** en reescritura. Es una fuente concreta de supervisión ambigua. No hay ablación que permita asignar por separado el deterioro a la mezcla, el LR o el rango de LoRA.

**DPO.** De los 550 pares disponibles, 420 son generaciones de la base, 100 borradores y 30 anclas (343 reescrituras, 177 briefs y 30 anclas). El rechazo puntúa peor en slop en 338/420 generaciones y 78/100 borradores. En 104/520 pares de prosa el slop empata o favorece al rechazo. El log de entrenamiento llega a 34 actualizaciones, pero el único checkpoint numerado es el 25 (200 pares vistos). En validación pasa de margen 0 a **+20,591** y acierta 79/80. La pérdida contrastiva cae de 0,69315 a 0,03807. Con la fórmula del entrenador, `(loss − loss_dpo) / rpo_alpha` recupera la NLL media por token de las respuestas elegidas: **0,90363 → 0,92525**. El modelo aumenta la separación mientras empeora ligeramente esa medida de fluidez sobre el elegido. Es evidencia compatible con desplazamiento de probabilidad. Los logs v1 no identifican ambos deltas de log-probabilidad total ni permiten atribuirle cada bucle, algunos de los cuales ya estaban en SFT.

### Distribución de los archivos de entrenamiento v1

Los 3.505 SFT disponibles contienen 1.750 reescrituras, 1.405 briefs y 350 anclas. Los conteos por fuente incluyen anclas. Las siguientes medias usan solo los targets SFT de prosa, primero por documento y después por fuente.

| Fuente | Filas SFT | Pares DPO | Párrafos | Palabras/párrafo | Slop | MTLD |
|---|---:|---:|---:|---:|---:|---:|
| CEP Chile | 230 | 33 | 8,2 | 72,8 | 10,42 | 89,4 |
| CIPER | 108 | 27 | 9,1 | 40,7 | 5,47 | 110,8 |
| El Ciudadano | 689 | 113 | 8,6 | 42,0 | 9,90 | 82,7 |
| El Líbero | 446 | 67 | 8,1 | 63,3 | 8,61 | 90,2 |
| El Quinto Poder | 422 | 57 | 9,0 | 73,5 | 9,03 | 88,9 |
| Espacio Público | 328 | 54 | 5,7 | 72,3 | 10,36 | 91,7 |
| Ex-Ante | 359 | 56 | 15,1 | 44,5 | 5,99 | 86,0 |
| FEN UAH | 206 | 30 | 8,2 | 51,9 | 9,49 | 75,2 |
| LyD | 345 | 49 | 6,3 | 67,0 | 9,90 | 84,5 |
| Mala Espina | 286 | 48 | 14,2 | 31,6 | 10,64 | 79,3 |
| Palabra Pública | 86 | 16 | 8,2 | 87,6 | 7,84 | 89,6 |

En los 3.155 targets SFT de prosa, el slop medio es 9,19 y el MTLD 86,5. Hay 700 con menos de 35 palabras SlopBench por párrafo, 678 con slop mayor a 12,5 y 67 con registro positivo. Los grupos se solapan. En los 520 elegidos DPO de prosa las medias son 8,87 y 88,3, con 122, 110 y 8 infracciones respectivamente. Mala Espina y Ex-Ante presentan distintos perfiles incluso con muchos párrafos. El filtro v2 opera por documento y conserva once medios.

## Receta v2 verificada

| | Balanceada, entrega de 1.800 | Operativa, elegida por coordinación tras la auditoría ciega |
|---|---|---|
| Directorio de datos | `datos/sft_v2_balanceado/{sft_v2,dpo_v2}` | `datos/{sft_v2,dpo_v2}` |
| SFT train / valid | 1.800 / 160 | 1.200 / 120 |
| Reescrituras / briefs / anclas en train | 810 / 810 / 180 | 840 / 216 / 144 |
| SFT LoRA | Últimas 16 capas, rango 32, escala 1, dropout 0,05, LR 1,5e-5 | Últimas 16 capas, rango 32, escala 1, dropout 0,05, LR 1e-5 |
| SFT evaluación / validación | Cada 400 microbatches, 80 filas | Cada 300 microbatches, 80 filas |
| DPO train / valid | 240 / 32 | 240 / 32 |
| DPO LoRA | Todas las capas, rango 32, escala 1, LR 1,5e-6, β 0,1, RPO 0,30 | Últimas 16 capas, rango 32, escala 1, LR 1,5e-6, β 0,1, RPO 0,35 |
| DPO evaluaciones y guardados | Pasos 15 y 30, además de validación inicial | Igual |

El preparador une el caché al artículo original y valida anclas, alineación, EOS y máximo de 2.048 tokens. Filtra prefijos rotos, llamadas de navegación, texto repetido, slop y registro. Muestrea por turnos entre medios dentro de cada tarea. Verifiqué cero cruces de ID, prompt o target normalizado entre train y valid/test de las dos etapas, y ningún candidato con similitud Jaccard ≥0,8 entre los targets al buscar cuasiduplicados mediante MinHash de 5-gramas. Los datos incluyen artículos de noviembre de 2022 a 2024 (393 balanceados, 253 operativos).

La balanceada recupera **331 artículos** adicionales de caché, mantiene todas las fuentes y pasa de 56,5 a **65,7 palabras por párrafo** en prosa SFT. El slop medio baja a **7,51** y los párrafos de una oración pasan de 51,9% a **39,8%**. El mínimo observado es 35 y el máximo de slop es 12,5. Las cifras de la operativa son **61,4**, **7,66** y **44,9%**. Cada DPO train contiene 168 rechazos generados previamente por la base, 60 borradores y 12 anclas con infracción demostrable. En cada perfil, **228/228** rechazos de prosa tienen slop estrictamente mayor al elegido. La balanceada añade 55 IDs de pares a los disponibles en DPO v1 y la operativa añade 52. No se generaron respuestas nuevas para construir los datasets.

Reproducción desde la raíz con semilla 42

```sh
uv run python scripts/preparar_v2.py --perfil balanceado --n-sft 1800 --salida datos/sft_v2_balanceado
uv run python scripts/preparar_v2.py --perfil fidelidad --n-sft 1200
uv run pytest -q
```

Repetí ambas preparaciones. Los ocho JSONL coincidieron byte por byte. Prefijos SHA-256 de train SFT/DPO: `d70772a3/372f6222` (balanceada) y `ba3c7b80/7bc75c5f` (operativa). La suite pasó 72 pruebas, incluida la comprobación de los nuevos deltas en entrenamiento y validación.

Los YAML del perfil balanceado son [SFT](../config/sft_v2_balanceado.yaml) y [DPO](../config/dpo_v2_balanceado.yaml). Los [SFT](../config/sft_v2.yaml) y [DPO](../config/dpo_v2.yaml) canónicos pertenecen a la corrida operativa. Cada DPO necesita fusionar su propio SFT en el modelo de referencia indicado y ejecutar `scripts/precomputar_ref_dpo.py --config <yaml-dpo>` antes de entrenar. El preparador acepta una reejecución idéntica y protege los splits existentes si el contenido difiere.

**Presupuesto.** El SFT v1 de 1.200 filas duró unos 76 minutos. En una prueba local con 24 filas estratificadas por longitud y LoRA en las últimas 16 capas, los dos bloques calientes de ocho avanzaron a 0,436 y 0,397 microbatches/s. Dos validaciones de cuatro filas tardaron 4,04 y 4,15 s. Para 1.800 filas, 225 actualizaciones y seis validaciones de 80, esto proyecta **77–85 min** más variación de carga, guardado y tokenización. DPO v1 tardó 27,4 min desde la creación del config hasta el checkpoint 25; la receta balanceada contempla 30 pasos y 32 pares de validación, con **30–35 min de entrenamiento estimado**. Hay que sumar fusión, precálculo y evaluación final: las evaluaciones v1 solas tardaron 6–19 min. La ventana de dos horas tiene escasa holgura para el perfil completo. El entrenamiento operativo ya registró su primera validación (77 s) y 40 microbatches a 0,537/s.

**Selección del modelo.** En train y valid, `chosen_logp_delta` y `rejected_logp_delta` son diferencias de log-probabilidad **total de respuesta**, promediadas por par. Su diferencia multiplicada por β reproduce el margen registrado. Comparar pasos 15 y 30 con SFT sobre encargos independientes de validación. Metas de selección: margen **+1,5 a +5**, cero bucles fuertes confirmados y ≥95% de cobertura factual. Revisar caídas sostenidas de `chosen_logp_delta`, cifras inventadas y errores de formato antes de promover. Los YAML programan evaluación y guardado. La elección del checkpoint requiere leer métricas y salidas. Reservar el test para el informe final. Los resultados de calidad de v2 quedan pendientes de esa evaluación.

Fuentes primarias locales: [log SFT](../corridas/v1-sft/adaptador/metricas_sft.jsonl), [log DPO](../corridas/v1-dpo/adaptador/metricas_dpo.jsonl), [evaluación base](../datos/eval/generaciones/base-qwen35-9b/resumen.json), [SFT](../datos/eval/generaciones/sft-v1/resumen.json) y [DPO](../datos/eval/generaciones/dpo-v1/resumen.json). Los JSONL de salidas están en el mismo directorio que cada resumen.
