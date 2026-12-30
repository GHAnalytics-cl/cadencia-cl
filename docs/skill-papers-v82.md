# Cadencia-CL 8.2 · Revisar un paper contra su pauta

Si la pauta entrega «García (2019) y Soto (2021)», el revisor avisa cuando el borrador atribuye el resultado a «García (2021)». Antes bastaba con que el apellido y el año aparecieran cerca. Entrega una pauta con una referencia por línea y revisa cada alerta con la obra a la vista.

```sh
printf '%s\n' 'García (2019)' 'Soto (2021)' > pauta-ejemplo.txt
printf '%s\n' 'García (2021) documentó el cambio.' | python3 skills/escritura-chilena-humana/scripts/revisar.py - --genero paper --pauta pauta-ejemplo.txt --json
```

En el informe busca `cita_inventada`. La etiqueta indica que el revisor no pudo corroborar la entrada en la pauta. La revisión exige cotejar manualmente las referencias ambiguas. El control también está disponible mediante `cadencia-revisar` y la herramienta MCP `revisar_texto`.

## Dos comprobaciones numéricas opcionales

Ejecuta estos comandos desde la raíz. Los scripts usan la biblioteca estándar de Python. Con el paquete 0.8.2 instalado también se pueden invocar como `cadencia-cotas` y `cadencia-tasas`.

```sh
python3 skills/escritura-chilena-humana/scripts/cotas.py conteo 'más de 20' --propuesta 'al menos 21'
python3 skills/escritura-chilena-humana/scripts/cotas.py medida 'más de 20' --propuesta 'al menos 21'
python3 skills/escritura-chilena-humana/scripts/contraste_tasas.py - <<'JSON'
{"objetivo":{"nombre":"mayo","positivos":2,"total":3},"referencia":{"nombre":"abril","positivos":1,"total":3}}
JSON
```

El primer caso devuelve `equivalente`. El segundo devuelve `fuerte` porque 20,5 litros satisfacen el original y quedan fuera de la propuesta. Otras respuestas posibles son `debil`, `parcial`, `disjunta` e `ilegible`. Usa cotas simples con umbrales enteros no negativos y sin unidades ni aproximaciones. El redactor debe identificar el sujeto y la escala de medición.

En el tercero, la diferencia exacta de un tercio da **33,3 puntos porcentuales**. Restar 66,7 y 33,3 después del redondeo daría 33,4. Se aceptan recuentos enteros con denominadores de 1 a 10¹². La herramienta calcula proporciones simples observadas y redondea una vez a una décima. No estima incertidumbre, causalidad ni tasas ajustadas.

Estos controles verifican condiciones concretas. No determinan autoría ni miden calidad literaria. La guía mantiene los criterios de estilo de v8.1. El detector experimental y los adaptadores de escritura quedan fuera de la distribución.

## Prueba de mutación

Usé los ocho [encargos académicos v6](../datos/eval/skill/scenarios_v6_32.jsonl). Dos carecen de referencias y sirven como control de una cita añadida. Los otros seis autorizan 16 referencias. Para cada una cambié el año por cada otro año de su propio encargo. Así obtuve 32 cruces erróneos que conservan el vocabulario de la pauta. La lista declarada de referencias proporciona la respuesta esperada, independiente del código de extracción.

| Medida | Benchmark en `569f8e5` | Revisor en `569f8e5` | Benchmark actual | Revisor actual |
|---|---:|---:|---:|---:|
| Cruces detectados | 0/32 | 22/32 | 32/32 | 32/32 |
| Alertas sobre referencias válidas | 0/16 | 0/16 | 0/16 | 0/16 |

El resultado fue idéntico al repetir la matriz en dos formatos, narrativo y parentético con página. Son las mismas 32 alteraciones. La prueba mide resistencia a este error construido. El número de casos y la reutilización de las pautas impiden estimar con ella la tasa de error en manuscritos nuevos.

Recalculé en memoria las seis series de 32 encargos de Gemma 4 y Opus 5.5 con las versiones v5, v6 y v6.1. En las 48 respuestas de género académico se conservan las métricas agregadas del escenario `paper` de cada archivo histórico, incluidas las 16 referencias detectadas por serie y ninguna alerta bibliográfica. Los resultados archivados permanecen intactos.

## Criterio de las nuevas ejecuciones

El [revisor](../skills/escritura-chilena-humana/scripts/revisar.py) conserva el grupo de autores en orden, el año y su sufijo, como en «2019b». Tolera cambios de tildes y de conectores de coautoría. Distingue «ñ» de «n», un apellido compuesto de dos firmantes y una firma individual de «et al.». La forma abreviada se admite si ya estaba en la pauta o si esta enumera tres o más autores con el mismo primero y año. Los DOI se comparan completos tras normalizar las mayúsculas y la puntuación externa.

En el [benchmark](../scripts/bench_v6.py), cada fila académica registra `metricas_escenario.paper.criterio_citas = grupo-autor-ano/2`. Para autor y año manda la lista explícita `citas_permitidas` cuando existe, incluso si está vacía. En su ausencia se extraen las entradas de la pauta. Los DOI se cotejan con la pauta. El benchmark toma el reconocedor de la copia de trabajo incluso con un revisor histórico pasado por parámetro. Los dos resultados comparten reconocedor y cuentan como **una salvaguarda editorial**. No deben sumarse como evidencia independiente de autoría humana o artificial.

En la skill, el control se aplica al género `paper` con pauta. Una referencia autor-año no respaldada emite una alerta de fidelidad. Dos referencias no respaldadas distintas o un DOI ausente activan un bloqueo. El MCP devolvió `REVISAR` para «García (2021)» y `OK` para «García (2019)» en el ejemplo inicial.

## Límites

El método reconoce formatos habituales de autor-año de los siglos XX y XXI y varias formas de listas bibliográficas. Las referencias numeradas, los apellidos homónimos, las listas largas de firmantes, las instituciones ambiguas, las fechas entre paréntesis y las abreviaturas no estándares requieren cotejo adicional. Que un DOI y una cita estén en la pauta no confirma que pertenezcan a la misma obra. Tampoco se consulta un registro bibliográfico ni se comprueba si la obra sustenta la afirmación. Un cambio de «cerca de un tercio» a «al menos un tercio» queda fuera de este control.

## Reproducción local

Desde la raíz del proyecto, usar Python 3.12 con las dependencias de desarrollo instaladas. Los [controles](../tests/test_citas_v9.py) solo leen las pautas y respuestas versionadas.

```sh
.venv/bin/python -m pytest -q tests/test_citas_v9.py tests/test_v6_escenarios.py tests/test_mcp_y_studio.py tests/test_revisor.py tests/test_herramientas_paper.py
```

Las cifras originales se calcularon cargando en memoria ambas implementaciones de la revisión `569f8e596a7db3fa2d6e473243343286b60f1c12` sobre los mismos cruces.

## Contraprueba independiente de la salvaguarda

Un redactor separado creó [36 pares nuevos](../datos/eval/skill/v9_citas.jsonl) sin consultar los ejemplos v6 ni el reconocedor. Cada par conserva en ambas versiones los elementos citables de la pauta, pero cambia la combinación autorizada en una referencia. Esta primera prueba refutó la suficiencia de los cruces v6. El [primer cambio](cadencia-v9/citas-inicial.json) señaló 33 de las 36 citas incorrectas y también 8 de las 36 correctas. En los seis casos institucionales, el nombre y el año estaban separados por una sigla entre corchetes. En tres apellidos, eliminar partículas fusionaba dos firmas distintas.

Se vinculó la sigla declarada a los años de su propia entrada y se conservaron las partículas del apellido. Las 36 parejas quedaron [resueltas en desarrollo](cadencia-v9/citas-revision.json). La revisión corregida, con SHA256 `9c7c76ac89ffbf69a609c8a65fadb73821951ea9b4f9266fb9eac9dafdf003f4`, se fijó antes de recibir la [segunda muestra](../datos/eval/skill/v9_citas_control.jsonl).

| Versión en la segunda muestra | Incorrectas señaladas | Correctas objetadas | Pares resueltos |
|---|---:|---:|---:|
| Histórica v8.1 | 3/72 | 3/72 | 0/72 |
| Revisión congelada | 71/72 | 0/72 | 71/72 |

[Resultados por pareja y categoría](cadencia-v9/citas-control.json). Resolver exige reconocer una cita en la alternativa correcta, dejarla pasar y objetar la incorrecta. El único par sin resolver, R42, usa un nombre institucional que contiene la preposición «en». El reconocedor se abstiene de hecho al no extraer ninguna de las dos citas. Las cifras de la tabla corresponden a la revisión congelada anterior a la corrección de R42. El límite unilateral superior al 95 % con cero falsas alarmas de 72 es 4,08 % si se supone independencia. Los casos sintéticos comparten estructuras y un mismo redactor por panel, de modo que el cálculo es ilustrativo. No implica esa tasa en manuscritos naturales. Tampoco hay verificación de existencia de la obra, pertinencia de la cita o correspondencia de la afirmación con el artículo.

## Corrección posterior al control

En 8.2 reconocemos también nombres institucionales con «en», como «Fundación Lectura en Ruta». La batería de regresión incluye los 36 pares de desarrollo y los 72 del control, incluido R42. Los 108 pasan después de la corrección. Esos 72 pares ya se usaron para depurar el programa y no constituyen una nueva estimación independiente. Se mantienen los resultados anteriores para poder distinguir ambos momentos.
