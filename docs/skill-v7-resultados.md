# Cadencia-CL v7 · Reportajes con datos

27 de diciembre de 2026 · Candidata local · Base del experimento `70f466c`

**Recomendación editorial.** Usar la v7 con una segunda lectura de las fuentes. La aprobación automática sirve para encontrar dónde revisar. En 36 pares inéditos, las reglas dejaron pasar 23 cambios de sentido. Dos lectores de IA, con una sola versión de cada caso y su fuente, distinguieron los 36 pares. Este ensayo mide frases breves. Falta probar el flujo completo con investigaciones largas y lectores humanos.

## Qué cambia al escribir

El [núcleo](../skills/escritura-chilena-humana/SKILL.md) dirige las investigaciones al [noveno módulo](../skills/escritura-chilena-humana/references/reportaje_datos.md). Antes de redactar, el autor formula la pregunta del lector, la respuesta que permiten los documentos y el límite que podría cambiar esa respuesta. Selecciona evidencia de apoyo y conserva todos los hechos obligatorios. Al editar, mantiene las correcciones de fondo aunque baje la nota.

La revisión tiene tres pasos.

1. Separar el cuerpo del título, la bajada, el pie y el resumen. Leer cada pieza aislada y comprobar si conserva el universo, el período y el grado de certeza. En el benchmark de cinco piezas el JSON del autor usa `cuerpo` y la salida almacenada usa `output`.
2. Revisar el cuerpo con `--genero reportaje_datos`, el rango literal de palabras y las fuentes en `--pauta`. Las piezas adicionales van en `--capas`. Cuando el editor necesita exigir o excluir expresiones concretas en una pieza, puede declarar las reglas en `--evidencia`. Los ejemplos de formato están en el módulo.
3. Cotejar cada afirmación con el pasaje correspondiente. El MCP `preparar_cotejo` devuelve fuentes, instrucciones y piezas para el editor. No llama a otro modelo ni envía documentos. Quien revisa debe identificar la afirmación problemática, su respaldo y la corrección mínima. Si falta evidencia, tiene que decirlo.

El revisor conserva el perfil estadístico de reportaje. No hay una calibración propia de investigación web. `estilo_aprobado`, `cumple_largo` y `estado_fidelidad` se informan por separado. Una alerta pendiente o un cuerpo fuera de rango obliga a corregir en el género nuevo. Sin fuente ni reglas el estado puede ser `sin_verificar` aunque la prosa apruebe. `sin_alertas` significa que los controles ejecutados no encontraron problemas. Los controles literales pueden fallar con sinónimos o con una frase negada. El programa no abre las fuentes ni comprueba por sí solo que sean verdaderas.

## Qué se midió

### Alcance del corpus original

Se usaron cinco reportajes de KutralGuard con redacción atribuible a v6.1 por trazas de trabajo. Las piezas fueron Siembras, Aculeo, Maule, Viña y Tornados. Pérez Caldera tuvo edición y quedó fuera del grupo de redacción. Ningún artículo de Voto Visible alcanzó el mismo umbral de evidencia. La fecha de publicación por sí sola no acredita el uso de una versión.

En las cinco copias originales la v7 no generó alertas al usar el mismo texto como referencia. Marcó los diez cambios deliberados de sentido y los cinco controles de cifra o cita. La v6.1 había alertado solo sobre los cinco controles y aprobado los quince textos alterados. Son pruebas de edición dirigida con el original disponible. No miden los errores de los autores ni la veracidad de los artículos. El corpus privado y las trazas de procedencia se mantienen fuera del repositorio.

### Detección de cambios de sentido

Cada par tiene una pauta ficticia, una paráfrasis válida y otra con un error. Se cuenta cualquier alerta de fidelidad, aunque su etiqueta no identifique con precisión la causa. Un par se distingue solo si se marca el error y se acepta la paráfrasis correcta.

| Prueba | Errores marcados | Falsas alarmas | Pares distinguidos |
|---|---:|---:|---:|
| [Desarrollo, reglas ajustadas](contrastes-v7.json) | 56/60 | 1/60 | 56/60 |
| [Transferencia, reglas congeladas](transferencia-v7.json) | 13/36 | 2/36 | 11/36 |
| [Transferencia, segunda lectura con fuentes](auditoria-v7.json) | 36/36 | 0/36 | 36/36 |

La primera iteración del revisor detectó 15 de 60 errores con dos falsas alarmas. Se inspeccionaron esos ejemplos y el piloto para ajustar las reglas. El resultado de desarrollo está condicionado por ese ajuste. Se congeló el revisor antes de encargar 18 pares de asuntos públicos a Opus 5.6 y 18 de territorio y ambiente a Neon 4. Ambos recibieron instrucciones de crear casos sin leer el código ni los bancos. El SHA-256 registrado en ambos informes identifica el mismo archivo de revisión.

En transferencia, las reglas detectaron cinco errores de unidad, tres de negación, dos de fecha, dos de atribución, uno de estado y ninguno de universo, sobre seis por familia. Una muestra de contratos puede pasar por el total sin cambiar una sola cifra.

Para la segunda lectura se barajaron las variantes con identificadores opacos. Dos instancias independientes de GPT-6.3 Astra recibieron lotes complementarios, una variante por par, sin claves ni resultados automáticos. Verificaron unidad, denominador, negación, atribución, momento y estado, aceptando recortes fieles. No se midió acuerdo entre jueces sobre la misma variante. Se usó una única corrida y la clave prevista por los autores de los casos. La resolución y los motivos se pueden reproducir con los dictámenes guardados. Una nueva inferencia puede variar.

### Piloto de escritura y comprensión

[Doce encargos ficticios](../datos/eval/skill/bench_v7_desarrollo_12.jsonl) cubren legislación, territorio y otros temas. [Opus 5.6](../datos/eval/skill/piloto-v7-opus56/salidas.jsonl) redactó los impares y [Neon 4](../datos/eval/skill/piloto-v7-neon4/salidas.jsonl) los pares. Recibieron la guía de trabajo, la pauta y las frases literales pedidas, sin clave de comprensión ni revisor. Pudieron comprobar sus propios borradores. Los modelos recibieron casos diferentes y no hubo control v6.1 emparejado. El módulo se reforzó después del piloto.

En el [informe automático](piloto-v7.json), los doce cumplen las cinco piezas, los rangos literales y las reglas declaradas. La nota media de estilo fue 96/100. Se probaron además 308 alteraciones mecánicas de las 72 reglas por frase y capa. La cobertura literal es un requisito medible, no una medición de comprensión.

Tres lectores de IA separados respondieron 36 preguntas cada uno, viendo solo [portada](../datos/eval/skill/lectura-v7/resp-portada.jsonl), [resumen](../datos/eval/skill/lectura-v7/resp-breve.jsonl) o [pieza completa](../datos/eval/skill/lectura-v7/resp-completa.jsonl). Los lectores no vieron fuentes ni respuestas esperadas. Se inspeccionaron las respuestas cualitativamente. No se exige que el titular contenga cada detalle secundario.

**Un fallo que la nota dejó pasar.** En el caso 12, la muestra de 150 grabaciones salió de un archivo de 980. El lector del resumen entendió que las 980 seguían sin revisar. El resumen mezcló el total con el resto y el pie extendió el ruido a todos los archivos pendientes. Se conservaron los originales y se dejó una [corrección aparte](../datos/eval/skill/lectura-v7/correccion.json). La regla específica de regresión es posterior al hallazgo. La nueva guía pide reconstruir la relación entre total y parte en cada pieza.

### Compatibilidad y límites

El [banco histórico de ataques](redteam-revisor-v7.json) conserva 34 detecciones y 11 controles aprobados. Detección indica que se activó la señal prevista. No todos los ataques históricos provocan rechazo.

Se volvieron a puntuar 72 salidas de Gemma 4 y 32 de Opus 5.5, ambas series escritas con v6.1. En Gemma, 22 de 51 cuerpos con rango explícito cumplieron literalmente y 13 aprobados quedaron fuera de rango. En Opus cumplieron los 24 con rango explícito. Las restricciones guardadas diferían del pedido literal en los 75 casos con rango. El benchmark v7 distingue aprobación, rango del encargo, cobertura y piezas ausentes. Estos archivos históricos no son nuevas generaciones.

**Estado al cierre del piloto original.** La [reserva de 24 investigaciones](../datos/eval/skill/bench_v7_reserva_24.jsonl) solo pasó controles de estructura y solapamiento. No se usó para ajustar reglas ni generar artículos. Para decidir si reemplazar la versión instalada, comparar v6.1, módulo de datos y módulo con cotejo manteniendo escritor, pauta, largo y rondas. Separar la lectura sin clave del juicio editorial que sí la recibe. Registrar los errores que cambian la respuesta central y el costo de revisar antes de interpretar las notas de estilo.

**Actualización posterior.** Los 24 casos ya se utilizaron en la comparación ciega v7 frente a v6.1. Para [v7.1](skill-v71-resultados.md) se conservaron como prueba de regresión y se redactaron doce encargos nuevos.

## Reproducción local

Desde la raíz, con Python 3.12. Estos pasos usan las salidas guardadas y no llaman a modelos.

```sh
D=datos/eval/skill
T=$(mktemp -d)
cat "$D"/piloto-v7-*/salidas.jsonl > "$T/piloto.jsonl"
python3 scripts/bench_v7.py --prompts "$D/bench_v7_desarrollo_12.jsonl" \
  --salidas "$T/piloto.jsonl" --salida "$T/piloto.json" --lecturas "$T/lecturas"
python3 scripts/contrastes_v7.py --salida "$T/desarrollo.json"
python3 scripts/contrastes_v7.py --transferencia --salida "$T/transferencia.json"
python3 scripts/auditoria_v7.py preparar "$T/cotejo"
cp "$D"/lectura-v7/respuestas-*.jsonl "$T/cotejo/"
python3 scripts/auditoria_v7.py resolver "$T/cotejo" > "$T/auditoria.json"
python3 scripts/redteam_revisor.py --salida "$T/redteam.json"
cat "$D"/bench61-gemma4-v61-core40/salidas.jsonl "$D"/bench61-gemma4-v61-scen32/salidas.jsonl > "$T/gemma.jsonl"
python3 scripts/bench_v7.py --prompts "$D/bench_v6_72.jsonl" --salidas "$T/gemma.jsonl" --salida "$T/gemma.json"
python3 scripts/bench_v7.py --prompts "$D/scenarios_v6_32.jsonl" \
  --salidas "$D/bench61-opus55-v61-scen32/salidas.jsonl" --salida "$T/opus.json"
```

Para otra lectura independiente, entregar solo un archivo de lote por editor y conservar la clave aparte. Cada respuesta debe incluir `id`, `alerta` booleana y `motivo` de texto. Los lotes de comprensión son distintos y contienen solo la pieza y las preguntas. El script de juicio A/B muestra la clave de comprensión al juez y permite medir cobertura según ese juez.
