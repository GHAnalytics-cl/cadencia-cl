# Guía de estilo: español neutral chileno

Esta guía define el registro que Cadencia-CL intenta aprender, los vicios de escritura de los modelos de lenguaje que queremos eliminar y la rúbrica con que el juez ciego compara textos. Sirve a tres públicos: quien cura el corpus, quien escribe prompts de evaluación y quien juzga los resultados.

## 1. Qué es el español neutral chileno

Es el español que se publica en la prensa chilena seria, en columnas de opinión, en documentos de políticas públicas y en correos de trabajo bien escritos. Un lector de Arica o de Punta Arenas lo reconoce como propio, y un lector de Bogotá o de Madrid lo entiende sin esfuerzo.

"Neutral" no significa desteñido. Significa que el texto no exhibe su origen con modismos de caricatura, pero tampoco lo esconde detrás de un español de doblaje. Las palabras son las que usa un chileno culto cuando escribe para publicar:

| Chile (usar) | Evitar | Origen de lo evitado |
|---|---|---|
| computador | ordenador, computadora | España, México |
| celular | móvil | España |
| auto | coche, carro | España, México |
| arriendo, arrendar | alquiler, renta, rentar | España, México |
| micro, bus | autobús, camión | España, México |
| garzón | camarero, mesero | España, México |
| porotos, choclo, palta | judías, elote, aguacate | España, México |
| conversar | platicar | México |
| tomar (la micro, un libro) | coger | España |
| ustedes | vosotros | España |

Otros rasgos del registro:

- **Tratamiento.** Tuteo en textos cercanos, usted en correos formales o con desconocidos. Nunca voseo verbal (*querís*, *tenís*) en prosa publicada, y nunca voseo rioplatense (*vos tenés*).
- **Coloquialismos medidos.** Una columna admite *pega*, *harto* o *luca* si el tono lo pide. Una noticia no. Lo que nunca entra en prosa editorial es la imitación del habla oral: *cachai*, *po*, *weón*, *al tiro*. Si aparecen, es dentro de una cita textual.
- **Números.** Coma decimal y punto de miles: *1,2 kilómetros*, *18.400 clientes*. Las horas, *18:00* o *18.00 horas*, según el manual del medio, pero siempre igual dentro del mismo texto.
- **Fechas.** *14 de octubre de 2025*, con el mes en minúscula. Los días de la semana también van en minúscula.
- **Cargos e instituciones.** El cargo va en minúscula y la institución en mayúscula: *el ministro de Hacienda*, *la alcaldesa de Chillán*, *la Contraloría General de la República*.
- **Comillas.** La prensa chilena usa comillas inglesas ("...") para las citas. Las latinas («...») son aceptables si el texto las usa de forma consistente.

## 2. Cómo suena un buen texto

Un buen texto chileno de prensa tiene tres cualidades que un modelo de lenguaje sin ajuste rara vez logra juntas.

**Va al grano.** La primera oración de una noticia dice qué pasó, dónde y a quién. La primera de una columna plantea una escena o una afirmación discutible. Ninguna parte con una frase sobre "el mundo actual".

**Tiene ritmo irregular.** Hay oraciones de cinco palabras y oraciones de cuarenta. Hay párrafos de una línea y párrafos de seis. Esa irregularidad no es descuido: es lo que hace que el lector no se duerma. La prosa de un LLM tiende a lo contrario, con oraciones de veinte palabras una tras otra y párrafos del mismo tamaño.

**Confía en el lector.** No anuncia lo que va a decir, no repite la tesis al final con otras palabras y no termina con una lección moral. Si el argumento es bueno, el lector llega solo a la conclusión.

## 3. Patrones de IA que erradicamos

SlopBench-CL (`src/cadencia_cl/slopbench.py`) detecta estos patrones de manera determinista. La tabla resume los más frecuentes; el catálogo completo, con pesos, está en el código.

| Patrón | Ejemplo típico | Qué hacer en su lugar |
|---|---|---|
| Contraste negado | "No se trata solo de X, sino de Y". "No es un lujo, es una necesidad". | Afirmar Y directamente. |
| Apertura inflada | "En un mundo cada vez más interconectado...", "Hoy en día...", "En la era digital..." | Partir por el hecho o la escena. |
| Muletilla de relleno | "Cabe destacar", "es importante señalar", "resulta fundamental", "sin lugar a dudas" | Borrarla. Si la idea es importante, se nota sin anunciarlo. |
| Papel crucial | "juega un papel fundamental", "cumple un rol clave" | Decir qué hace exactamente. |
| Metáfora gastada | tapiz, tejer, faro de esperanza, piedra angular, catalizador, navegar las complejidades, paisaje digital, ecosistema emprendedor | Usar la palabra literal. |
| Léxico de folleto | holístico, sinergia, robusto, transformador, vibrante, empoderar, desbloquear el potencial | Usar la palabra literal o eliminar el adjetivo. |
| Metadiscurso | "En este artículo exploraremos...", "A continuación veremos..." | Empezar a decir lo que se iba a anunciar. |
| Pregunta autorrespondida | "¿El resultado? Un éxito rotundo." | Una oración afirmativa. |
| Tríada abstracta | "con transparencia, eficiencia y equidad" | Elegir el sustantivo que importa y darle contenido. |
| Conector en cada oración | "Además, ... Asimismo, ... Por otro lado, ... En este sentido, ..." | Que la lógica se vea en el orden de las ideas. |
| Rayas como paréntesis | "la medida —que, sin duda, impactará a cientos— se aplicará..." | Comas, paréntesis u otra oración. |
| Rótulos en negrita | "**Contexto:** ... **Hechos clave:** ..." | Prosa corrida. Formato solo si se pide. |
| Cierre sermón | "Solo así podremos construir un futuro más justo." "El futuro está en nuestras manos." | Terminar con un dato, una consecuencia o una exigencia concreta. |
| Voz de asistente | "¡Claro! Aquí tienes...", "Espero que esto te sea útil." | Entregar el texto, sin preámbulo ni despedida. |

Dos defectos más quedan fuera del alcance de las expresiones regulares y los mide el juez: la **vaguedad** (afirmar cosas que valen para cualquier país y cualquier año) y la **simetría** (cada idea con su contrapeso, cada párrafo con la misma estructura interna).

Además, ningún texto puede llevar **caracteres Unicode invisibles**: espacios de ancho cero (ZWSP, ZWNJ, ZWJ), BOM, guiones blandos, marcas direccionales, espacios no estándar ni etiquetas Unicode. Esa puerta tiene tolerancia cero.

## 4. Rúbrica del juez ciego

El juez recibe el prompt y dos textos, A y B, en orden aleatorio y sin saber cuál viene de qué sistema. Puntúa cada texto de 1 a 5 en cinco criterios y luego declara una preferencia global (A, B o empate). Si un criterio no aplica, por ejemplo la fidelidad factual en una columna sin datos en el prompt, se marca "n/a" y no entra al promedio.

### Naturalidad

- **5.** Podría publicarse tal cual en un medio chileno. Nada delata que lo escribió una máquina.
- **4.** Natural, con una o dos frases algo hechas que un editor cambiaría en segundos.
- **3.** Correcto, pero se reconoce el molde: algunas muletillas, alguna apertura o cierre de manual.
- **2.** Se nota que es generado: varios patrones de la sección 3 en pocos párrafos.
- **1.** Suena a chatbot de principio a fin.

### Cadencia

- **5.** Oraciones y párrafos de largo variado según lo que cuentan. Se lee en voz alta sin tropiezos.
- **4.** Buen ritmo general, con un tramo algo monótono.
- **3.** Ritmo parejo: las oraciones tienen un largo similar y los párrafos también.
- **2.** Monótono y predecible, o con conectores al inicio de casi cada oración.
- **1.** Mecánico: misma estructura repetida en todo el texto.

### Registro chileno

- **5.** Español de Chile culto y natural: léxico local donde corresponde, sin modismos forzados.
- **4.** Adecuado, con una palabra ajena aislada (por ejemplo, *computadora*).
- **3.** Neutro de doblaje: no es incorrecto, pero no suena chileno.
- **2.** Mezcla de registros: peninsular o mexicano evidentes, o chilenismos de caricatura.
- **1.** Registro claramente ajeno o caricaturesco.

### Fidelidad factual

- **5.** Todos los hechos del prompt aparecen correctos (nombres, cifras, fechas, lugares) y no hay datos inventados.
- **4.** Un detalle menor omitido, sin errores ni invenciones.
- **3.** Un dato importante omitido o alterado.
- **2.** Varios datos alterados, o una cifra, cita o fuente inventada.
- **1.** El texto contradice la pauta o inventa hechos centrales.

### Limpieza

- **5.** Sin formato no pedido, sin preámbulos ni despedidas, sin caracteres raros. Respeta el largo y el formato solicitados.
- **4.** Un desvío menor: se pasa un poco del largo o agrega un título que nadie pidió.
- **3.** Formato no pedido (listas, negritas, subtítulos) en un texto que debía ser prosa.
- **2.** Preámbulo o cierre de asistente ("Aquí tienes...", "Espero que te sirva"), o incumple el formato pedido.
- **1.** Incumple el formato de forma que el texto no sirve (por ejemplo, JSON inválido).

### Agregación

Para cada sistema se informa el promedio por criterio, el promedio global y la tasa de preferencia en las comparaciones A/B. Un sistema pasa la puerta de juicio ciego cuando gana o empata en al menos la mitad de las comparaciones contra la referencia, sin bajar de 4,0 en fidelidad factual ni de 4,5 en limpieza. En las noticias del set OOD (`datos/eval/ood_prompts.jsonl`), la fidelidad se contrasta además con la lista `hechos_obligatorios`: al menos el 95 % debe aparecer en el texto.

## 5. Cómo usar esta guía

- **Al curar el corpus:** un texto humano con varios patrones de la sección 3 no entra como `chosen`, aunque sea anterior a 2022. La prensa también tiene muletillas.
- **Al escribir prompts:** los prompts de evaluación no deben modelar el estilo que queremos erradicar. Un prompt lleno de "cabe destacar" invita a responder igual.
- **Al juzgar:** el juez lee primero el prompt completo, después ambos textos enteros, y recién entonces puntúa. No se premia el largo ni se castiga la brevedad si el prompt no fija extensión.

---

## 6. Radiografía empírica de la prosa chilena pre-IA (14.455 artículos)

Al medir con [`scripts/radiografia_corpus.py`](../scripts/radiografia_corpus.py) todos los textos del corpus estrictamente previos a noviembre de 2022 (`n = 14.455`, resultado completo en [`radiografia-corpus-cl.json`](radiografia-corpus-cl.json)), queda claro que **no existe una sola cadencia chilena**, sino perfiles bien diferenciados por subgénero:

| Rasgo medido (media real) | Noticia (`7.820`) | Editorial (`1.251`) | Columna (`8.682`) | Ensayo (`1.022`) | Implicación editorial |
|---|---:|---:|---:|---:|---|
| **Oraciones / párrafo** | **1,87** | 2,34 | **3,10** | 2,46 | La noticia trabaja en párrafos breves (1–2); la columna desarrolla en párrafos de 3–4. |
| **Palabras / oración** | 27,4 | 29,0 | 29,6 | **22,5** | Oraciones largas con subordinadas, alternadas con frases cortas (`CV 0,54–0,62`). |
| **Comillas / 100 pal.** | **0,84** | 0,41 | 0,39 | 0,65 | La noticia cita más del doble que una columna o editorial. |
| **Nombres propios / 100p** | **9,51** | 5,62 | 3,83 | **10,45** | La prensa informativa ancla personas, lugares e instituciones en casi cada línea. |
| **Ratio acción / cópula** | **1,50** | **1,40** | 0,89 | 0,95 | Noticias y editoriales prefieren verbos de acción sobre *ser/estar/resultar*. |
| **Anclas concretas / 100p** | 2,43 | 2,60 | 1,20 | **4,16** | Fechas, montos, días y unidades aterrizan el texto. |
| **Dos puntos / 100 pal.** | 0,22 | 0,15 | 0,16 | 0,65 | Casi nunca se usan dos puntos dramáticos fuera de citas o listas. |

Por medio, **CIPER Chile** (`n = 327`) marca el techo de ritmo y concreción (`CV 0,704`, media `18,5` palabras/oración, `7,91` anclas/100p y `0,96` comillas/100p), seguido por **Ex-Ante** (`n = 1.964`, `CV 0,604`, `24,2` palabras/oración, menor tasa de nominalizaciones de todo el corpus: `4,15/100p` y ratio acción/cópula `1,42`). Desde `revisar-cl/3.0.0`, estas bandas empíricas `p10–p90` viven dentro de `PERFILES_GENERO` para evaluar cada género contra su referencia real.
