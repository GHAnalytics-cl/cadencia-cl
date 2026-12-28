# Cadencia-CL v8 · Fidelidad semántica

27 de diciembre de 2026 · Reportajes de investigación y datos

## Qué demostró la verificación

**Usar la segunda lectura también cuando el revisor apruebe.** En la primera evaluación de 36 pares nuevos y breves, las reglas de v8 distinguieron 13 pares frente a 8 de v7.1. Marcaron 15 de las 36 alteraciones y dejaron pasar 21. Entre las paráfrasis fieles, tres necesitaron revisión frente a cuatro con v7.1.

| Pares bien distinguidos | v7.1 | v8 congelada |
|---|---:|---:|
| Unidad | 4/6 | 4/6 |
| Universo | 1/6 | 1/6 |
| Fecha | 1/6 | 3/6 |
| Estado | 0/6 | 1/6 |
| Negación | 1/6 | 0/6 |
| Atribución | 1/6 | 4/6 |

En estas fuentes breves, la ventaja se concentra en atribuciones y fechas. El universo sigue siendo débil y las negaciones retrocedieron en esta muestra pequeña. La primera evaluación usó el revisor de `5b3617e`, con SHA-256 `21a3b996b2a107d58fb594aa6a2aa05f8989406805775fb824364a7200d2f4f5`. La huella permite identificar el código. Por sí sola no prueba la fecha del congelamiento.

### Qué pasó al agregar documentos

Tras abrir el banco, repetimos cada par con dos pautas anteriores y dos posteriores en orden circular. Las tres filas reutilizan los mismos 36 pares. Los resultados de la última columna miden el ajuste posterior a la revisión, sin constituir una validación independiente.

| Pares bien distinguidos | v7.1 | v8 congelada | v8 tras ajustes |
|---|---:|---:|---:|
| Fuente breve | 8 | 13 | 15 |
| Cinco fuentes en párrafos separados | 4 | 7 | 14 |
| Las mismas cinco en texto continuo | 4 | 4 | 13 |

Ahora el revisor busca el pasaje que concentra las palabras y las cifras de la afirmación. Para reasignar una acción entre dos actores exige indicios propios de ambas oraciones o un predicado idéntico ligado a otro sujeto. Antes de alertar, comprueba si la misma acción consta también para el segundo sujeto. Admite que la fecha cambie de posición o que «durante marzo» se escriba «en marzo». Se corrigieron también las perífrasis negadas y las abreviaturas de unidades, incluidas tasas como km/h y m³/s. En la repetición breve, v8 detectó 16 alteraciones, dejó pasar 20 y alertó sobre una paráfrasis fiel. En ambas pruebas largas detectó cuatro de las seis atribuciones cambiadas y dejó pasar las seis atribuciones fieles. Las pruebas largas mantienen breve el texto revisado y solo amplían la fuente.

### Carga de revisión de reportajes completos

En 48 textos ficticios de pruebas anteriores, las alertas totales pasaron de ocho en v7.1 a cuatro en ambas variantes de v8. Se revisó cada cuerpo con su título, bajada, resumen y gráfico. Hay 36 pautas distintas. Sin una clave exhaustiva de errores, este conteo solo mide carga de revisión.

| Textos revisados | Pautas | Alertas v7.1 | Alertas v8 |
|---|---|---:|---:|
| 12 de [v7](../datos/eval/skill/piloto-v71/evidencia.jsonl) | [Piloto de 12](../datos/eval/skill/bench_v71_12.jsonl) | 5 | 1 |
| 12 de [v7.1](../datos/eval/skill/piloto-v71/evidencia.jsonl) | Las mismas 12 | 1 | 1 |
| 24 de [v7, versión final](../datos/eval/skill/piloto-v8/reportajes-v7.jsonl) | [Reserva de 24](../datos/eval/skill/bench_v7_reserva_24.jsonl) | 2 | 2 |

El tercer lote conserva los textos finales de la comparación ciega de v7 con v6.1, SHA-256 `9e0da34e8b101c382b334bbb8042777184e8f82493da0c620dedc4c331cf8715`. El programa cruza cada texto por ID con el campo `user` de su pauta.

### Cómo se separaron los ensayos

- En los 36 pares históricos usados para desarrollo, el recuento estricto pasó de 11 a 36. En los otros 60 contrastes de desarrollo, la v8 distinguió 59.
- En una primera reserva de 48 pares, la candidata inicial distinguió 14 frente a 8 de v7.1, con once falsas alarmas frente a diez. Se corrigieron la alineación temporal, las unidades compuestas, los cambios de estado y otras señales. Al reutilizar esos 48 pares la v8 distinguió 31 y dejó pasar todos los controles. Este último resultado mide ajuste.
- La tabla principal utiliza [36 pares adicionales](../datos/eval/skill/piloto-v8/verificacion.jsonl) de otra sesión sin acceso al código. Se congeló el revisor antes de abrirlos. Cuatro lectores nuevos de IA trabajaron con 18 frases cada uno y distinguieron los 36 pares, sin abstenciones ni falsas alarmas. En la primera reserva de 48, otros cuatro lectores distinguieron los 48 pares. Ambos resultados corresponden a juicios de IA separados de las reglas. El programa solo validó la trazabilidad de los [dictámenes de la verificación](../datos/eval/skill/piloto-v8/lectura36.jsonl).

## Revisión de cierre

El council revisó tres commits contra v7.1 (`2b97dc8`). Las notas sobre diez corresponden al código de cada ronda.

| Commit | Opus 5.6 | Neon 4 | Astra 6.3 | Dictamen |
|---|---:|---:|---:|---|
| `5b3617e` | 8,6 | 8,5 | 8 | Los tres conformes con observaciones |
| `c4f06ab` | 8,7 | 9,5 | 8,7 | Los tres conformes con observaciones |
| `7d68091` | 8 | 9,5 | 9 | Opus bloqueó el cierre. Neon y Astra dieron conformidad |

La primera ronda motivó la prueba de fuentes largas, el recuento reproducible de reportajes y la corrección de atribuciones, unidades y claves duplicadas en MCP. Tras la segunda se revisaron las tasas abreviadas, los casos con dos sujetos que hicieron lo mismo y la entrada JSON del revisor.

Tras la tercera ronda se reprodujeron las objeciones de Opus y se corrigieron localmente. El revisor admite «m2» y «m²» como equivalentes y distingue «m3/s» de «m3/h». Si el hospital y la universidad registraron la misma cifra, el texto que la atribuye al municipio requiere cotejo. Para identificar el respaldo del propio municipio se admiten conectores y fechas al principio de la oración, con o sin coma. También se corrigieron la omisión del año en una fecha resumida que señaló Astra y los predicados breves con fecha inicial que señaló Neon.

El parche posterior a `7d68091` pasó 555 pruebas, entre ellas 11 nuevas de regresión. Los resultados por caso del experimento se mantuvieron. Se llegó al límite de tres rondas. La verificación del parche es local y las notas anteriores corresponden exclusivamente a los commits de la tabla.

## Qué cambia

Una fecha puede figurar en la fuente y estar mal usada. Por ejemplo, si la comisión aprobó el proyecto en abril y publicó su informe en marzo del año siguiente, buscar «marzo» entre las fuentes no permite concluir que el proyecto se aprobó ese mes. La v8 compara también el hito al que se refiere la fecha.

El control enlaza cifras y unidades, distingue tasas diarias de semanales y revisa cambios de universo. También busca negaciones desplazadas, atribuciones cruzadas y saltos de una propuesta a una medida ya ejecutada. Contrasta verbos y complementos de cada afirmación. Una oración puede combinar el universo de la anterior con una proporción referida a «ellos». En documentos largos se exige más coincidencia para alinear pasajes. Conviene conservar los saltos de línea y verificar las atribuciones manualmente cuando intervienen varios actores.

En `reportaje_datos`, el [revisor](../skills/escritura-chilena-humana/scripts/revisar.py) busca contradicciones en el cuerpo y en cada pieza por separado. Una alerta queda pendiente de comprobación y bloquea la aprobación sin restar puntos de estilo. La falta de alertas permite seguir con la segunda lectura. No autoriza publicar.

La [segunda lectura](../skills/escritura-chilena-humana/scripts/cotejo.py) permite documentar un dictamen por oración. El editor contrasta todas las afirmaciones de cada unidad, cita los pasajes literales e indica una corrección cuando encuentra un error. Si la fuente no alcanza, puede abstenerse. El validador rechaza dictámenes incompletos, repetidos, con citas ajenas a la fuente o correspondientes a otros insumos. Una sola objeción o abstención deja el conjunto pendiente.

El programa trabaja localmente. No llama a modelos ni consulta fuentes externas. El editor decide si la cita es pertinente. La huella identifica una versión del material, sin autenticar al autor del dictamen. Quien redacta puede hacer la segunda lectura si trabaja solo. Para una revisión independiente, entregar a otro lector autorizado el texto y la fuente sin la nota ni las alertas automáticas.

## Uso local

Desde la raíz del repositorio, con el paquete instalado, entrega las fuentes en UTF-8 y las piezas adicionales en un objeto JSON con las claves que procedan entre `titulo`, `bajada`, `grafico` y `resumen`. Si solo tienes el cuerpo, omite `--capas piezas.json`. El revisor rechaza claves JSON duplicadas para evitar que una versión de un título o una regla oculte otra.

```sh
cadencia-revisar cuerpo.md --genero reportaje_datos --pauta fuentes.txt --capas piezas.json --json
cadencia-cotejo cuerpo.md --pauta fuentes.txt --capas piezas.json > lectura.json
# El editor completa modelo_dictamen y guarda solo ese objeto en dictamen.json.
cadencia-cotejo cuerpo.md --pauta fuentes.txt --capas piezas.json --dictamen dictamen.json
```

En el ZIP usa `python3 scripts/revisar.py` y `python3 scripts/cotejo.py` desde la carpeta de la skill. En MCP usa `preparar_cotejo` y `validar_cotejo`. El cotejo devuelve 0 al preparar o si el editor no presenta objeciones, 1 cuando hay pendientes y 2 ante una entrada inválida. Tras editar una pieza hay que regenerar la lectura. Un resultado favorable del editor no borra las alertas automáticas.

## Cómo se midió

Los 36 pares usados para evaluar v7.1 pasaron a ser material de desarrollo. Se congelaron otras 48 fuentes ficticias, ocho por familia, redactadas en dos sesiones independientes sin acceso al código. Cada par contiene una paráfrasis fiel y otra alterada. Se conserva el par aunque falle el revisor. Un acierto estricto exige marcar la alteración y dejar pasar su control. Contar cualquier alerta en la variante incorrecta puede sobrestimar la capacidad de detectar el error concreto.

En la primera reserva, cuatro sesiones de GPT-6.3 Astra recibieron 24 textos cada una, una sola variante por fuente, con identificadores aleatorios y sin la clave. Se alternaron los dos lados tras barajar las fuentes. Cada lector obtuvo doce paráfrasis fieles y doce alteraciones. Se pidieron veredicto, razón, citas literales y corrección. El programa incorporó sus respuestas a la plantilla de cada oración con la huella de los insumos correspondientes y validó los 96 dictámenes. El resultado de esa lectura se reporta aparte. Abstenerse no cuenta como detectar el error. En un control fiel, una abstención también exige revisión. Los propios casos y sus evaluaciones proceden de IA. Las frases son breves y no representan la complejidad de un artículo completo.

Para repetir el escrutinio desde el repositorio, usa Python 3.11 o 3.12. Cada ejecución incluye los bancos breves, la extensión de fuentes y los reportajes. Las dos últimas ejecuciones recuperan los revisores de v7.1 y de la v8 congelada. La validación de dictámenes usa siempre la herramienta de v8.

```sh
python3 scripts/bench_v8.py
T=$(mktemp -d)
git show 2b97dc8:skills/escritura-chilena-humana/scripts/revisar.py > "$T/revisor71.py"
python3 scripts/bench_v8.py --revisor "$T/revisor71.py"
git show 5b3617e:skills/escritura-chilena-humana/scripts/revisar.py > "$T/congelado.py"
python3 scripts/bench_v8.py --revisor "$T/congelado.py"
```

[Fuentes y variantes](../datos/eval/skill/piloto-v8/pares.jsonl) · [Dictámenes](../datos/eval/skill/piloto-v8/dictamenes.jsonl)
