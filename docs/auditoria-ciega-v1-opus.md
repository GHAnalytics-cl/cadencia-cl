# Auditoría ciega A/B/C del Piloto v1

Evaluador: Claude Opus 5.5, como subagente de revisión. La evaluación fue ciega: leí `docs/guia-estilo-chileno.md` y `datos/eval/generaciones/auditoria_v1_ciega.json`, y no abrí `auditoria_v1_clave_secreta.json`. Puntué con la rúbrica de la sección 4 de la guía. El detalle por caso está en [`auditoria-ciega-v1-opus.json`](auditoria-ciega-v1-opus.json).

## Veredicto

| Etiqueta | Victorias | Naturalidad | Cadencia | Registro | Fidelidad | Limpieza | Global |
|---|---|---|---|---|---|---|---|
| A | 9 | 2,67 | 2,78 | 3,67 | 2,56 | 3,11 | 2,96 |
| B | 5 | 2,33 | 2,44 | 3,56 | 2,50 | 2,89 | 2,74 |
| C | 4 | 2,28 | 2,39 | 3,61 | 2,50 | 2,67 | 2,69 |

Las etiquetas están barajadas por caso, así que esta tabla no dice nada sobre los sistemas por sí sola. Hay que cruzarla con la clave.

El dato que sí sirve aparece al leer los 54 textos. En cada caso hay exactamente un candidato con el mismo perfil, que llamo **fluido**: párrafos largos, gramática estable, clichés de IA, títulos en negrita y finales cortados. Los otros dos comparten otro perfil, que llamo **degradado**: bucles, párrafos de una oración, citas inventadas y residuos web. **El perfil fluido ganó 16 de 18 casos.** El degradado ganó solo dos, y en los dos bastaba con ser breve y conservador: el correo de la fumigación y la poda de un texto inflado.

Mi hipótesis, que hay que confirmar con la clave: el perfil fluido es el modelo base y los dos degradados son SFT-v1 y DPO-v1. Si se confirma, el ajuste v1 le quitó al modelo más de lo que le dio. Ganó algo de registro y brevedad, pero perdió coherencia en textos largos y disciplina con los hechos.

Ningún texto alcanza el umbral de la puerta (fidelidad ≥ 4,0 y limpieza ≥ 4,5). El mejor texto de la auditoría (`cepchile:14462` A) casi reproduce la referencia humana porque se limitó a borrar relleno.

## Fallas críticas

1. **Degeneración en bucle.** Hay 11 candidatos con bucle franco en 8 de los 18 casos, todos encargos de 350 palabras o más, y otros 3 con repetición parcial. Hay casos extremos: la columna de transporte se vuelve "¿Por qué? Porque los micros no pueden planificar..." repetido diez veces, y la de Benda repite tres veces los mismos dos párrafos. Esta sola falla decide casi la mitad de los casos.
2. **Invención de personas, citas y firmas.** Incluye a Daniel Jadue como "senador del partido Comunista", un editorial firmado por un "presidente del Colegio de Psicólogos" (el encargo decía "sin firmar"), un "decano de la FEN" inventado como autor, una cita fabricada de Michael Sandel, citas textuales de una alcaldesa alargadas con 80 palabras inventadas y teléfonos falsos. Atribuir dichos a personas reales es un riesgo editorial y legal, no solo de estilo.
3. **Geografía e instituciones chilenas equivocadas.** El volcán Paine aparece en Petorca, Panguipulli en La Araucanía, Talinay en el Biobío, Santiago del Estero en una lista de ciudades chilenas, San Pedro como "patrono de Chile" y Chiguayante con caleta. El modelo suena chileno, pero no sabe dónde queda Chile.
4. **Residuos de scraping.** Aparecen "Lee aquí la crónica completa...", "Sigue leyendo:", titulares relacionados pegados al final y firmas "Por: ...". El modelo los aprendió del corpus. No los inventó.
5. **Restricciones explícitas violadas.** Hay un caso real nombrado (Linares) cuando se pidió no hacerlo, moralejas cuando se prohibieron, frases de efecto en editoriales que las vetaban y un plazo invertido en un correo ("a partir de las 18:00" donde la pauta decía "hasta").

## El otro lado: qué hace mal el perfil fluido

El perfil fluido gana porque los otros se caen, no por mérito propio. Su prosa es el molde exacto que la guía quiere erradicar:

- contraste negado en casi todos los textos ("no es un recurso, sino una entidad viva", "Esto no es un error administrativo; es una negligencia crónica");
- léxico de folleto ("tejido social", "piedra angular", "cambio de paradigma", "Es imperativo", "transparencia radical");
- cierres sermón ("La tierra no perdonará más a los que la traicionaron");
- párrafos de 130 a 170 palabras, todos iguales, sin una sola oración corta;
- títulos en negrita, `**Título:**` y "Aquí tienes una propuesta...";
- ambiente inventado en las noticias ("bajo el cielo despejado de la tarde del martes") y léxico ajeno ("renta", "home sharing", "enforceable", "centavo").

Las referencias humanas del held-out muestran lo que falta. Alternan oraciones de cuatro palabras con oraciones de cuarenta. Arman escenas concretas, como el notero del matinal que le pone el micrófono al intelectual. Tienen ironía seca ("Pobre intelectual.") y cierran con un dato o una exigencia. Ningún candidato hizo eso.

## Recomendaciones para v2

Ordenadas por impacto en la puerta de juicio ciego.

1. **Cortar la degeneración en textos largos.**
   - Filtrar del corpus SFT los textos con oraciones duplicadas o con más del 40 % de párrafos de una oración.
   - Incluir suficientes ejemplos de 550 a 800 palabras.
   - Usar como `rejected` en DPO las salidas propias del modelo con bucles.
   - Agregar a SlopBench una puerta dura: cero oraciones duplicadas y menos de 5 % de n-gramas de 8 repetidos.

2. **No perder al modelo base.** Si la hipótesis se confirma, v1 hizo olvidar más de lo que enseñó.
   - Usar una LoRA más conservadora (menor rango y menor learning rate, o menos épocas).
   - Mezclar un 20 a 30 % de datos de instrucción generales (replay).
   - Dar más peso a DPO. Los pares deben ser `chosen` = texto humano o editado y `rejected` = salida cliché del propio base. Así se ataca el molde del perfil fluido sin destruir su coherencia.

3. **Disciplina factual por construcción.**
   - Pares DPO donde `rejected` sea la misma nota con una cita alargada, un cargo cambiado, un lugar inventado o una firma agregada.
   - En los encargos de pauta cerrada, enseñar con ejemplos que una nota de 280 palabras puede quedar en 240 si no hay más datos.
   - Agregar un verificador de entidades (comunas, regiones, cargos) contra un gazetteer chileno y un detector de firmas o bylines en la salida.

4. **Limpiar el corpus y controlar el formato.**
   - Eliminar los residuos web ("Lee aquí", "Sigue leyendo", "Por:", "Esta columna fue escrita por", teléfonos, titulares relacionados).
   - Entrenar con el largo pedido explícito en el prompt y penalizar desviaciones de más del 15 %.
   - Usar como `rejected` las salidas con títulos en negrita, viñetas en prosa o preámbulos de asistente.

Higiene de la evaluación, aparte:
- Subir `max_new_tokens` a por lo menos 2.048 para encargos de 800 palabras. Tres textos se cortaron y eso castiga al sistema por la configuración, no por el modelo.
- Corregir la pauta de `cepchile:14490`: "crecimiento trimestral del covid-19 alcanzó el 18,1 %" es ambiguo. En la referencia es crecimiento económico, y los tres candidatos lo leyeron como dato epidemiológico.
