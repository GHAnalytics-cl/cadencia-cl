# Anatomía empírica de la prosa chilena pre-IA (14.455 artículos)

Este estudio disecciona cómo escribe realmente la prensa chilena publicada antes de la irrupción masiva de los modelos de lenguaje (noviembre de 2022) y qué ocurre cuando un modelo de lenguaje redacta sobre las mismas pautas. El objetivo es reemplazar intuiciones de taller literario por mediciones reproducibles que expliquen por qué un texto suena a periodista chileno o a asistente automático, y fundamentar las reglas de [`SKILL.md`](../skills/escritura-chilena-humana/SKILL.md) (v3) y del revisor determinista [`revisar.py`](../skills/escritura-chilena-humana/scripts/revisar.py) (`revisar-cl/3.0.0`).

## 1. Corpus, fuentes y controles metodológicos

Las mediciones provienen de tres cortes complementarios sobre los datos del repositorio (todos en solo lectura, sin reproducir textos íntegros ni párrafos literales):

1. **Radiografía general pre-IA (`n = 14.455`).** Todos los artículos estrictamente anteriores a noviembre de 2022 con al menos 120 palabras tras limpieza, consolidados en [`radiografia-corpus-cl.json`](radiografia-corpus-cl.json) (8.146.269 palabras en total). Cubre cuatro subgéneros (6.986 columnas, 5.700 noticias, 944 editoriales y 825 ensayos o reportajes de investigación) y once medios chilenos.
2. **Muestra fina de validación y prueba (`n = 876`).** Artículos pre-2022 de `datos/limpio/valid.jsonl` y `test.jsonl` (354 noticias, 418 columnas, 55 editoriales y 49 ensayos), usados para clasificar tipos de apertura, conectores y distribución de párrafos. Para medir cierres reales se restringe a los **`n = 529` artículos íntegros** (`recortado = False`: 226 noticias, 239 columnas, 41 editoriales y 23 ensayos), descartando los textos recortados a ~700 palabras en la limpieza del corpus.
3. **Experimento pareado sobre las mismas pautas (`datos/calibracion/ia/train_*.jsonl`).** Textos generados por `gemma4-26b` y `qwen4-35b` a partir de las pautas de 150 artículos reales: **`n = 288`** salidas de IA base (sin guía) y **`n = 82`** salidas con una versión temprana de la guía (`Skill v1.1`, deduplicadas por identificador dentro de cada archivo), contrastadas contra sus **`n = 150` pares humanos exactos** (`n = 44` no recortados para cierres).

Antes de medir la prosa pura emergió un primer contraste estructural de formato. Aun cuando la pauta pide prosa corrida, la IA base inyecta paratexto que ningún redactor humano entrega en el cuerpo del texto:

| Rasgo paratextual no pedido | IA base (`n = 288`) | IA base: noticia (`n = 103`) | IA base: columna (`n = 159`) | IA con Skill v1.1 (`n = 82`) |
|---|---:|---:|---:|---:|
| Título Markdown o en negrita (`# ...`, `**...**`) | **82,6 %** | 78,6 % | 83,0 % | 2,4 % |
| Subtítulos internos no pedidos | **24,7 %** | **49,5 %** | 8,8 % | 0,0 % |
| Preámbulo de asistente (*"Aquí tienes una propuesta..."*) | **4,5 %** | 1,0 % | **6,3 %** | 0,0 % |

Casi la mitad de las noticias escritas por IA base (49,5 %) trocea el relato con subtítulos internos y más de ocho de cada diez agrega un título no solicitado. Para evitar que ese paratexto contamine las métricas de sintaxis, todo análisis posterior de aperturas, cierres, párrafos y verbos sobre IA se ejecutó tras retirar preámbulos, títulos y subtítulos Markdown.

---

## 2. Anatomía de aperturas (primera oración)

Al clasificar la primera oración de prosa limpia en categorías mutuamente excluyentes, la prensa chilena y los modelos de lenguaje muestran estrategias opuestas para entrar al tema. Las categorías separan sujeto concreto (nombre propio, sigla o actor directo como *"Carabineros..."* o *"Dirigentes..."*, más artículo seguido de cargo o institución real como *"La Fiscalía..."* o *"El Presidente..."*), artículo genérico (*"El problema..."*, *"La democracia..."*), complemento temporal (*"Este lunes..."*, *"En marzo..."*, *"Tras..."*), complemento espacial o circunstancial (*"En Santiago..."*, *"Según..."*, *"Pese a..."*), molde existencial (*"Hay..."*, *"Existe..."*), cita directa y pregunta.

| Grupo | `n` | Sujeto concreto | Art. genérico | Comp. temporal | Comp. esp./circ. | Existencial (*"Hay..."*) | Cita | Pregunta | Propio en O1 | Cifra/fecha en O1 | Media O1 (pal.) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Humano pre-2022 (total)** | 876 | 27,5 % | 23,2 % | **16,0 %** | 11,5 % | **0,3 %** | **3,7 %** | 2,3 % | **76,5 %** | **38,8 %** | 30,5 |
| Humano: noticia | 354 | **35,0 %** | 20,6 % | **20,6 %** | 9,9 % | 0,0 % | **4,8 %** | 1,1 % | **92,1 %** | **52,3 %** | 32,2 |
| Humano: editorial | 55 | **54,5 %** | **10,9 %** | 12,7 % | 14,5 % | 0,0 % | 0,0 % | 0,0 % | **87,3 %** | **45,5 %** | 28,3 |
| Humano: columna | 418 | 18,4 % | 26,6 % | 12,7 % | 12,2 % | **0,7 %** | 3,6 % | **3,6 %** | 61,0 % | 25,1 % | 30,1 |
| Humano: ensayo | 49 | 20,4 % | 26,5 % | 14,3 % | 14,3 % | 0,0 % | 0,0 % | 2,0 % | 83,7 % | 51,0 % | 23,9 |
| **Humano pareado (calibr.)** | 150 | 24,0 % | 28,7 % | 15,3 % | 9,3 % | **0,0 %** | 3,3 % | 3,3 % | **77,3 %** | **41,3 %** | 31,1 |
| **IA base (total)** | 288 | 20,5 % | **33,7 %** | **9,0 %** | 11,5 % | **16,7 %** | **0,0 %** | 0,7 % | **55,9 %** | **20,8 %** | 26,4 |
| IA base: noticia | 103 | 37,9 % | **35,0 %** | **1,9 %** | 13,6 % | 2,9 % | 0,0 % | 0,0 % | **66,0 %** | **24,3 %** | 29,4 |
| IA base: columna | 159 | **9,4 %** | 29,6 % | 15,1 % | 11,3 % | **25,2 %** | 0,0 % | 1,3 % | **48,4 %** | **17,6 %** | 24,3 |
| **IA con Skill v1.1 (total)** | 82 | 36,6 % | **46,3 %** | 9,8 % | 2,4 % | 1,2 % | 1,2 % | 0,0 % | 76,8 % | 39,0 % | 24,5 |
| IA Skill v1.1: noticia | 31 | 74,2 % | 22,6 % | 3,2 % | 0,0 % | 0,0 % | 0,0 % | 0,0 % | 100,0 % | 48,4 % | 29,9 |
| IA Skill v1.1: columna | 45 | 11,1 % | **60,0 %** | 15,6 % | 4,4 % | 2,2 % | 2,2 % | 0,0 % | 60,0 % | 31,1 % | 20,9 |

Cuatro patrones sobresalen en estos números:

- **El anclaje factual inmediato en prensa.** En noticias chilenas reales, el **92,1 %** introduce al menos un nombre propio o institución en la primera oración y el **52,3 %** entrega una cifra o fecha desde la línea uno (92,6 % y 53,7 % en las noticias humanas pareadas). Sobre esas mismas pautas, la IA base baja a **66,0 %** en nombres propios y **24,3 %** en cifras o fechas, menos de la mitad. En editoriales humanos el anclaje es casi igual de alto (87,3 % propios y 45,5 % cifras/fechas) y más de la mitad (54,5 %) parte directamente con el actor institucional en discusión.
- **El abandono del complemento temporal en noticias de IA.** Una de cada cinco noticias humanas (20,6 %) abre situando el hecho en el calendario (*"Este lunes..."*, *"El pasado martes..."*, *"En marzo..."*, *"Tras..."*). La IA base usa esa entrada en apenas **1,9 %** de las noticias (diez veces menos) y la reemplaza por definiciones con artículo genérico (35,0 %, frente a 20,6 % en prensa real).
- **La muletilla oculta de las columnas de IA: `"Hay..."`.** Una de cada cuatro columnas de IA base (**25,2 %**, 40 de 159) arranca con una oración existencial de tesis (*"Hay una paradoja..."*, *"Hay un fenómeno..."*, *"Existe una costumbre..."*). En 418 columnas chilenas pre-2022 ese molde aparece solo en **0,7 %** (y en **0,0 %** de los 150 pares humanos), una sobrerrepresentación de **36 veces**.
- **Ausencia de citas de arranque y efecto rebote de Skill v1.1.** Ningún texto de IA base (0,0 %) abre con una cita textual, frente al 4,8 % de las noticias y 3,6 % de las columnas humanas. Por otro lado, `Skill v1.1` corrigió el molde `"Hay..."` (bajó de 25,2 % a 2,2 %) y devolvió entidades y cifras a la línea uno, pero al prohibir aperturas sin enseñar variedad sintáctica empujó al modelo al rincón del artículo inicial, donde **60,0 %** de sus columnas abrió con artículo genérico y el indicador global `inicio_articulo` subió a **42,4 %** de todas las oraciones (el doble de la prensa chilena).

---

## 3. Anatomía de cierres (última oración y último párrafo)

Para no confundir cierres reales con cortes editoriales del corpus, la muestra humana de esta sección incluye exclusivamente artículos completos (`recortado = False`, `n = 529`). Además de las fórmulas clásicas de sermón (*"en conclusión"*, *"solo así podremos..."*, *"el tiempo dirá"*), un barrido de n-gramas en la última oración de IA base vs. prensa real destapó cuatro cierres formularios propios de los modelos de lenguaje: futuro perifrástico sentencioso (*"seguirá siendo..."*, *"una promesa..."*), contraste negado final (*"no es solo X, sino Y"*), pregunta retórica encapsulada (*"la pregunta es..."*) y abstracciones de clausura (*"la capacidad de..."*, *"una sociedad que..."*). Todos se agrupan en el indicador **Molde IA**.

| Grupo (humanos íntegros) | `n` | Media O final (med.) | Párrafo final (pal. / or.) | Cierra con cita | Cierra con cifra/fecha | Verbo de exigencia | **Molde IA** | `seguirá/sigue siendo` | `no (es) solo` | `la pregunta` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Humano pre-2022 (total)** | 529 | 27,0 (23,0) | 54,1 / 2,08 | **23,4 %** | **16,1 %** | 8,9 % | **3,4 %** | 0,2 % | **0,0 %** | 0,2 % |
| Humano: noticia | 226 | 28,5 (24,0) | **38,8 / 1,41** | **42,0 %** | **21,7 %** | **5,8 %** | **1,8 %** | 0,4 % | 0,0 % | 0,0 % |
| Humano: editorial | 41 | 28,5 (28,0) | 62,5 / 2,17 | **26,8 %** | 17,1 % | **14,6 %** | 4,9 % | 0,0 % | 0,0 % | 0,0 % |
| Humano: columna | 239 | 26,1 (22,0) | 67,8 / 2,69 | 6,7 % | 7,1 % | 11,3 % | 5,0 % | 0,0 % | 0,0 % | 0,4 % |
| Humano: ensayo | 23 | 19,5 (18,0) | 47,2 / 2,22 | 8,7 % | **52,2 %** | 4,3 % | 0,0 % | 0,0 % | 0,0 % | 0,0 % |
| **Humano pareado (íntegros)** | 44 | 23,5 (20,5) | 53,2 / 2,09 | **22,7 %** | 11,4 % | 6,8 % | 6,8 % | 0,0 % | 0,0 % | 2,3 % |
| **IA base (total)** | 288 | 27,8 (26,0) | **72,6 / 3,05** | **1,4 %** | **7,3 %** | 12,2 % | **24,7 %** | **5,6 %** | **7,3 %** | **4,5 %** |
| IA base: noticia | 103 | **34,3 (35,0)** | **70,3 / 2,51** | **1,9 %** | 9,7 % | **12,6 %** | **22,3 %** | 3,9 % | **8,7 %** | 1,9 % |
| IA base: columna | 159 | 23,2 (22,0) | 73,4 / 3,42 | 0,6 % | 4,4 % | 12,6 % | **25,8 %** | **6,9 %** | **6,9 %** | **5,7 %** |
| **IA con Skill v1.1 (total)** | 82 | 27,4 (28,0) | 76,3 / 3,39 | 3,7 % | 6,1 % | 13,4 % | **19,5 %** | 4,9 % | 1,2 % | 6,1 % |

Los datos desarman varios lugares comunes sobre cómo terminan los textos:

- **La prensa chilena cierra con la voz de las fuentes, no con un resumen.** El **42,0 %** de las noticias chilenas completas termina con una cita entre comillas (y el **26,8 %** de los editoriales); otro **21,7 %** remata con una cifra, fecha o plazo concreto. El último párrafo noticioso es liviano, con **38,8 palabras y 1,41 oraciones** en promedio y una mediana de 24 palabras en la oración final (banda p10–p90 de 12 a 50). En contraste, la IA base cierra noticias con cita en apenas **1,9 %** de los casos (**22 veces menos**), casi duplica el tamaño del último párrafo (**70,3 palabras y 2,51 oraciones**) y estira la última oración a **34,3 palabras** (mediana 35).
- **La IA editorializa incluso cuando cierra noticias.** En el corpus pre-2022, los verbos de exigencia normativa (*debe, corresponde, urge, requiere, hay que*) responden al género: **14,6 %** en editoriales, **11,3 %** en columnas y solo **5,8 %** en noticias. La IA base no hace esa distinción y cierra el **12,6 %** de sus noticias con un verbo de exigencia o deber, exactamente la misma tasa que en sus columnas.
- **Un cuarto de los cierres de IA repite cuatro fórmulas casi ausentes en humanos.** El molde empírico de cierre aparece en **24,7 %** de los textos de IA base (**22,3 %** en noticias y **25,8 %** en columnas), frente a **3,4 %** en la prensa real (**1,8 %** en noticias: doce veces menos). El contraste por n-gramas es nítido en la última oración de IA base vs. humanos íntegros:
  - *"seguirá siendo"* (**3,5 % vs. 0,0 %**) y *"sigue siendo"* (**2,1 % vs. 0,2 %**); la forma *"siendo"* en última oración marca **6,9 % vs. 0,8 %**.
  - *"una promesa"* (**3,5 % vs. 0,0 %**), casi siempre acoplada al futuro perifrástico (*"seguirá siendo una promesa..."*).
  - *"la capacidad (de)"* (**5,2 % vs. 0,2 %**) y *"una sociedad que"* (**2,8 % vs. 0,0 %**).
  - *"la pregunta (es / no es)"* (**4,5 % vs. 0,2 %**) y contrastes negados *"no (es) solo ... sino"* (**7,3 % vs. 0,0 %**).
- **El límite de las prohibiciones léxicas simples.** `Skill v1.1` logró bajar el contraste negado de cierre de 7,3 % a 1,2 %, pero el molde global solo cedió de 24,7 % a **19,5 %** porque, al tapar *"no es solo"*, el modelo migró hacia *"la pregunta es"* (6,1 %) y *"seguirá siendo"* (8,9 % en columnas).

---

## 4. Verbos de atribución reales en prensa chilena

La comparación de los diez verbos clásicos de atribución periodística en pretérito indefinido sobre los **8.146.269 palabras** del corpus pre-2022 (3.119.075 en noticias) frente a la IA sobre las mismas pautas revela una inversión completa del vocabulario reporteril.

| Ranking real (noticias) | Verbo | Prensa pre-2022 total (`/10k`) | Prensa pre-2022 noticias (`/10k`) | Cuota top 10 (prensa not.) | Pares humanos noticias (`/10k`) | IA base noticias (`/10k`) | Cuota top 10 (IA not.) | IA Skill v1.1 noticias (`/10k`) | Razón Prensa / IA (not.) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | **`dijo`** | **3,84** | **7,45** | **30,1 %** | **11,47** | **0,75** | 9,1 % | 1,15 | **9,9x** |
| 2 | **`señaló`** | **2,40** | **4,95** | **20,0 %** | 6,13 | **2,40** | **29,1 %** | 3,44 | 2,1x |
| 3 | **`agregó`** | 0,83 | **1,90** | 7,7 % | 1,60 | **0,00** | **0,0 %** | 0,00 | ∞ (ausente) |
| 4 | **`afirmó`** | 0,94 | 1,90 | 7,7 % | 1,33 | 0,90 | 10,9 % | 1,15 | 2,1x |
| 5 | **`explicó`** | 0,88 | **1,86** | 7,5 % | **3,20** | **0,15** | 1,8 % | 0,00 | **12,4x** |
| 6 | **`indicó`** | 0,82 | **1,79** | 7,2 % | 2,40 | **0,00** | **0,0 %** | 0,57 | ∞ (ausente) |
| 7 | **`aseguró`** | 0,76 | 1,68 | 6,8 % | 1,60 | **0,30** | 3,6 % | 0,00 | **5,6x** |
| 8 | **`sostuvo`** | 0,80 | 1,65 | 6,7 % | 1,07 | **1,65** | **20,0 %** | 2,29 | 1,0x |
| 9 | **`planteó`** | 0,47 | 0,91 | **3,7 %** | 1,33 | **1,80** | **21,8 %** | 2,29 | **0,5x** |
| 10 | **`detalló`** | 0,25 | 0,62 | 2,5 % | 0,53 | 0,30 | 3,6 % | 0,57 | 2,0x |
| — | **Suma 10 verbos** | **11,99** | **24,71** | 100 % | **30,67** | **8,26** | 100 % | **11,46** | **3,0x** |

Tres hallazgos saltan de esta tabla:

1. **La prensa chilena vive de `dijo` y `señaló`.** Juntos explican exactamente la mitad (**50,1 %**) de las atribuciones en noticias reales. Solo `dijo` concentra el **30,1 %** (7,45 cada 10.000 palabras en todo el corpus noticioso y 11,47 en los pares de calibración). La IA base evita `dijo` casi por completo (**0,75/10k**, diez veces menos que la prensa y quince veces menos que sus pares exactos), como si su entrenamiento lo penalizara por "simple".
2. **Los verbos de continuidad periodística desaparecen en la IA.** En Chile, cuando una fuente sigue hablando en el párrafo siguiente, el periodista enlaza con **`agregó`** (1,90/10k), **`explicó`** (1,86/10k), **`indicó`** (1,79/10k), **`aseguró`** (1,68/10k), **`informó`** (1,78/10k), **`añadió`** (1,08/10k) o **`comentó`** (0,80/10k). En 66.552 palabras de noticias de IA base, `agregó`, `indicó` y `comentó` marcan **0,00**, `explicó` baja **12,4 veces** (0,15) y `aseguró` cae **5,6 veces** (0,30).
3. **La IA hipertrofia `planteó` y `sostuvo`.** Aunque su densidad total de atribución es un tercio de la humana (8,26 vs. 24,71 cada 10k palabras), la IA concentra el **70,9 %** de sus atribuciones en tres verbos académicos: **`señaló` (29,1 %)**, **`planteó` (21,8 %, el doble que la prensa real)** y **`sostuvo` (20,0 %)**. Si se cuentan todas las conjugaciones del lema (presente y pretérito), **`sostener` llega a 6,90/10k en noticias de IA frente a 2,89/10k en prensa** (2,4 veces más) y **`plantear` a 4,05 vs. 1,98/10k**.

Esta asimetría explica un resultado clave de la calibración estadística de `revisar.py` (`cl-2026-12-v21`): **`dijo` (`-1,71`)**, **`señaló` (`-1,34`)** y **`señala` (`-1,19`)** están entre las palabras con mayor peso a favor de autoría humana en todo el modelo logístico.

---

## 5. Arquitectura de párrafos, transiciones y perfil de los 11 medios

### 5.1. No existe una sola cadencia chilena: perfil por subgénero

La radiografía de los 14.455 artículos pre-2022 confirma que el ritmo de párrafos, puntuación y densidad fáctica cambia de forma marcada entre géneros. La tabla cruza las medias del corpus completo (`radiografia-corpus-cl.json`) con la distribución exacta de oraciones por párrafo medida en `valid+test` pre-2022 frente a la IA:

| Grupo | Or./párrafo (media) | 1 or. | 2 or. | 3 or. | 4+ or. | `CV` oración | Media or. (pal.) | `inicio_articulo` | `dos_puntos` (`/100p`) | `rayas` (`/100p`) | `comillas` (`/100p`) | `nominal` (`/100p`) | Acción / cópula |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Noticia** (`n = 5.700`) | **1,87** | **55,7 %** | **25,7 %** | 11,5 % | 7,0 % | 0,547 | 27,4 | 0,229 | 0,22 | 0,06 | **0,84** | 4,63 | **1,50** |
| **Editorial** (`n = 944`) | **2,34** | **41,5 %** | **27,8 %** | 14,5 % | 16,2 % | 0,541 | 29,0 | 0,199 | 0,15 | 0,05 | 0,41 | 5,00 | **1,40** |
| **Columna** (`n = 6.986`) | **3,10** | 28,8 % | 25,8 % | 19,9 % | **25,5 %** | 0,539 | 29,6 | 0,198 | 0,16 | 0,08 | 0,39 | 5,05 | 0,89 |
| **Ensayo / invest.** (`n = 825`) | **2,46** | 49,1 % | 24,0 % | 13,6 % | 13,3 % | **0,619** | **22,5** | **0,160** | 0,65 | 0,15 | 0,64 | 4,64 | 0,95 |
| **IA base: noticia** (`n = 103`) | **2,98** | **8,3 %** | 36,5 % | 32,2 % | 23,0 % | **0,440** | 27,6 | **0,377** | 0,38 | **0,43** | **0,26** | **6,05** | — |
| **IA base: columna** (`n = 159`) | **3,95** | **2,5 %** | 13,8 % | 27,7 % | **56,0 %** | 0,503 | 22,2 | **0,295** | **0,63** | **0,63** | 0,28 | 5,38 | — |
| **IA Skill v1.1 (total)** (`n = 82`) | **3,57** | **1,7 %** | 17,4 % | 33,8 % | **47,1 %** | **0,432** | 23,4 | **0,424** | 0,33 | 0,05 | **0,10** | **6,10** | — |

Dos diferencias mecánicas separan la arquitectura humana de la de un LLM:

1. **Párrafos ágiles vs. ladrillos uniformes.** En noticias chilenas reales, **más de la mitad de los párrafos (55,7 %) tiene una sola oración** y el **81,4 % tiene una o dos**. En editoriales, casi siete de cada diez (69,3 %) tiene una o dos oraciones. Solo la columna construye bloques más densos (media 3,10; 25,5 % con cuatro o más oraciones), y aun así conserva casi un 29 % de párrafos de una oración para dar aire. La IA base aplana todos los géneros en bloques parejos: en noticias desploma los párrafos de una oración de 55,7 % a **8,3 %** (media 2,98, más pesada que un editorial humano) y baja el coeficiente de variación de largo de oración (`CV`) a **0,440**. Cuando `Skill v1.1` advirtió contra los párrafos de una línea sin distinguir géneros, el modelo sobrerreaccionó, dejó los párrafos de una oración en **1,7 %** y volvió el ritmo aún más plano (`CV 0,432`).
2. **Transiciones invisibles vs. bisagras y puntuación dramática.** La prensa chilena inicia pocas oraciones con conectores explícitos (`4 %–7 %` según subgénero). Sus conectores de arranque más usados son sencillos: **`Pero` (1,89 %)**, **`Sin embargo` (0,96 %)**, **`Además` (0,88 %)** y **`Así` (0,82 %)**; en los textos de calibración, la IA base dispara **`Sin embargo` (1,66 %)**, **`No obstante` (0,46 % vs. 0,20 %)**, **`Es decir` (0,40 % vs. 0,26 %)** y **`Mientras tanto` (0,20 % vs. 0,01 %)**. Más delatora aún es la puntuación: la IA base usa **nueve veces más rayas incidentales** (`0,54` vs. `0,06/100p` en prensa) y casi **el triple de dos puntos** (`0,52` vs. `0,16–0,22/100p` en noticias, columnas y editoriales), mientras desploma las comillas a menos de un tercio (`0,26` vs. `0,84/100p` en noticias).

### 5.2. Mapa de los 11 medios chilenos pre-2022

Desagregar los 14.455 artículos por medio muestra cómo la línea editorial y la composición de géneros moldean la firma estadística de cada redacción:

| Medio | `n` | Composición dominante | `CV` or. | Media or. | Or./pár. | `CV` pár. | Nominal (`/100p`) | Acción / cópula | Anclas (`/100p`) | Propios (`/100p`) | Comillas (`/100p`) | Dos pts. (`/100p`) | Parént. (`/100p`) | `inicio_art` |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **CIPER Chile** | 327 | 66 % ensayo, 21 % not., 13 % col. | **0,704** | **18,5** | 2,52 | 0,59 | 4,67 | 0,99 | **7,91** | **16,22** | **0,96** | **1,31** | **2,19** | **0,11** |
| **Ex-Ante** | 1.964 | 86 % noticia, 14 % columna | **0,604** | **24,2** | 2,23 | 0,52 | **4,15** | **1,42** | 2,30 | 7,98 | 0,72 | 0,28 | 0,41 | 0,24 |
| **Mala Espina** | 783 | 72 % noticia, 28 % ensayo | 0,502 | 20,5 | 1,56 | 0,54 | **4,23** | 1,04 | **3,25** | **9,94** | 0,62 | 0,29 | 0,55 | 0,17 |
| **El Ciudadano** | 1.793 | 100 % noticia | 0,515 | 31,6 | **1,54** | 0,45 | 4,66 | **1,83** | 2,18 | 9,64 | **0,90** | 0,15 | 0,44 | 0,24 |
| **El Líbero** | 2.153 | 51 % col., 40 % not., 10 % edi. | 0,546 | 27,9 | 2,66 | 0,47 | 4,45 | 1,13 | 1,73 | 6,34 | 0,74 | 0,13 | 0,32 | 0,20 |
| **Palabra Pública** | 515 | 50 % ensayo, 46 % col., 3 % edi. | 0,594 | 29,6 | 3,15 | **0,61** | 4,91 | 0,94 | 1,08 | 5,49 | 0,52 | 0,27 | 0,30 | 0,19 |
| **El Quinto Poder** | 2.390 | 94 % columna, 6 % editorial | 0,557 | **32,7** | 2,79 | 0,44 | 4,96 | 0,95 | 1,08 | 3,51 | 0,47 | 0,15 | 0,32 | 0,19 |
| **CEP Chile** | 1.276 | 97 % columna, 3 % ensayo | 0,543 | 23,7 | **3,51** | 0,53 | 5,03 | **0,74** | 1,26 | 3,95 | 0,44 | 0,19 | 0,41 | 0,20 |
| **Libertad y Desarrollo** | 1.489 | 64 % columna, 36 % editorial | 0,507 | 30,9 | 2,88 | 0,42 | 5,27 | 1,14 | 2,35 | 4,70 | **0,26** | 0,13 | 0,54 | 0,21 |
| **Espacio Público** | 1.165 | 78 % col., 19 % not., 3 % edi. | **0,497** | 30,0 | 2,76 | **0,37** | **5,89** | 1,01 | 1,35 | 5,19 | 0,32 | 0,15 | 0,34 | 0,22 |
| **FEN-UAH** | 600 | 84 % noticia, 16 % ensayo | 0,547 | 29,8 | 2,19 | 0,57 | **6,34** | 1,03 | 1,74 | 9,72 | 0,54 | 0,27 | 0,58 | 0,24 |

Dos casos explican los extremos de vitalidad y concreción del ecosistema chileno:

- **Por qué CIPER Chile marca `CV 0,704` y `7,91` anclas/100p.** Dos tercios de su corpus (66 %) son investigaciones de largo aliento clasificadas como `ensayo`, combinadas con noticias (21 %) y columnas (13 %). Su puntuación y ritmo responden a la arquitectura documental del reportaje investigativo: alterna oraciones breves de hallazgo e intertítulos de corte (`18,5` palabras/oración en promedio; `15,7` en primera oración; 28,3 % de párrafos de doce palabras o menos en la muestra de validación) con cronologías, montos y citas textuales verificables (`7,44` cifras/100p, `16,22` nombres propios/100p, `0,96` comillas/100p, `6,7` años y `8,2` fechas por texto). Incluso sus paréntesis (`2,19/100p`, cuatro a siete veces el resto de la prensa) y dos puntos (`1,31/100p`) cumplen una función probatoria, pues el **71,5 %** de sus paréntesis encierra fechas, cifras o referencias documentales. Al arrancar constantemente con fechas, instituciones y citas, su tasa de `inicio_articulo` baja a **0,11**, la más baja del país.
- **Por qué Ex-Ante marca `4,15` nominalizaciones/100p.** Con un 86 % de noticias políticas y económicas breves, Ex-Ante logra el menor nivel de sustantivación abstracta de los once medios (frente a `6,34` en FEN-UAH y `5,89` en Espacio Público, ambos en el rango de los LLM), acompañado del segundo mayor contraste rítmico (`CV 0,604`), oraciones ágiles (`24,2` palabras) y verbos activos (`1,42` acción/cópula). Es la antítesis de la prosa de informe técnico, porque cuenta quién hizo qué, cuándo y con qué efecto en vez de encapsular acciones en cadenas de *-ción* y *-miento*.

En el polo opuesto, los centros de estudios y facultades universitarias (**Espacio Público**, **LyD**, **CEP**, **FEN-UAH**) exhiben el perfil que los LLM tienden a imitar por defecto y exagerar: párrafos largos (`2,76–3,51` oraciones), menor variabilidad de párrafo (`cv_parrafo` de `0,37` en Espacio Público), pocas comillas (`0,26–0,54`), más nominalizaciones (`5,03–6,34`) y menor proporción de verbos de acción (`0,74` en CEP).

---

## 6. Implicaciones directas para escribir mejor con LLM en español de Chile

El contraste entre los 14.455 artículos pre-IA, la IA base y el tropiezo instructivo de `Skill v1.1` explica las decisiones de diseño de [`SKILL.md`](../skills/escritura-chilena-humana/SKILL.md) v3 y [`revisar.py`](../skills/escritura-chilena-humana/scripts/revisar.py) (`revisar-cl/3.0.0`, calibración `cl-2026-12-v21`, que aprueba al 88,3 % de los humanos de prueba con media 93,1 y detecta el 100 % de los ocho vectores adversariales de [`redteam-revisor-v3.json`](redteam-revisor-v3.json)):

1. **Calibrar por género en vez de dictar una sola cadencia.** El experimento con `Skill v1.1` demostró que prohibir párrafos de una frase en abstracto destruye la estructura natural de la noticia chilena (bajó los párrafos de 1 oración de 55,7 % a 1,7 %) y aplana el ritmo (`CV 0,432`). Por eso `revisar.py` v3 incorporó **`PERFILES_GENERO`** con bandas empíricas `p10–p90` diferenciadas para `noticia` (`1,14–2,73` oraciones/párrafo), `editorial` (`1,40–3,50`) y `columna` (`1,75–4,75`), y `SKILL.md` v3 distingue explícitamente entre un párrafo informativo normal de 1–2 oraciones y el párrafo-eslogan telegráfico.
2. **Abrir la variedad de aperturas y desterrar el molde `"Hay..."`.** En `revisar.py` v3, `inicio_articulo` pesa **`-0,676`** (penaliza la monotonía de *"El... La..."*) y `diversidad_inicios` pesa **`+0,715`**. En `SKILL.md` v3 (sección 6), la guía no se queda en prohibir aperturas infladas y entrega salidas sintácticas concretas basadas en la prensa real (complementos temporales como *"Este lunes..."*, *"En marzo..."*, *"Tras..."*, y sujetos u organismos concretos). Como mejora directa para una próxima revisión del catálogo de clichés, conviene agregar una alerta dedicada a la apertura existencial de columna (*"Hay una paradoja..."*, *"Existe un fenómeno..."*), que la IA usa 36 veces más que los columnistas chilenos.
3. **Devolverle `dijo`, `agregó`, `indicó` y `explicó` a los modelos.** Los LLM escriben noticias con tres veces menos atribución verbal que la prensa chilena, esquivan `dijo` diez veces menos y sobrecargan `planteó` y `sostuvo`. La sección 6 y la sección 8 de `SKILL.md` v3 piden explícitamente atribución seca (*"dijo"*, *"señaló"*, *"explicó"*) y uso de las citas de la pauta, alineadas con los pesos humanos de `revisar.py` (`dijo -1,71`, `señaló -1,34`, `comillas_100 +0,365`). En noticias, cerrar con una cita textual o un dato práctico es además el antídoto más simple contra el cierre sermón.
4. **Cazar los cierres de molde de IA más allá de `"en conclusión"`.** El cierre sermón clásico (*"solo así podremos..."*) es solo la punta visible. Un cuarto de las salidas de IA base cierra con fórmulas que en la prensa real casi no existen: *"seguirá siendo una promesa"*, *"no es solo X, sino Y"* y *"la pregunta es"*. `revisar.py` v3 ya castiga los contrastes negados (`no_es_solo_sino`, `la_pregunta_no_es`) y los cierres moralizantes, y `SKILL.md` v3 fija cierres verificables por género (dato práctico o cita en noticia; consecuencia concreta en columna; responsable y plazo en editorial). Queda abierta una regla específica para el futuro perifrástico de clausura (*"seguirá siendo..."* + abstracción en la última oración), que en `Skill v1.1` sobrevivió en el 8,9 % de las columnas.
5. **Erradicar la puntuación de ensayo de IA y las familias de comodines corporativos.** En el modelo logístico de `revisar.py` v3, los cuatro rasgos que más delatan a un LLM tras el léxico (`lexico_ia`, peso **`-1,626`**) son el abuso de dos puntos (`-0,948`), el exceso de aperturas con artículo (`-0,676`), las rayas incidentales (`-0,585`) y la saturación de nominalizaciones (`-0,313`). En el vocabulario, los mayores indicadores de IA son precisamente los sustantivos abstractos de consultora (`gestión +1,88`, `capacidad +1,87`, `institucional +1,56`, `problema +1,33`, `estructura +1,17`, `escenario +1,15`, `estructural +1,13`, `respuesta +1,12`), que `SKILL.md` v3 (sección 6) y la regla `jerga_corporativa_acumulada` de `revisar.py` v3 atacan también en sus sinónimos (*gobernanza, articulación, optimización, fortalecimiento*).
6. **Tolerancia cero al paratexto no pedido.** El hallazgo de que el 82,6 % de las salidas de IA base agrega títulos y el 49,5 % de sus noticias inventa subtítulos valida que `revisar.py` v3 trate los encabezados Markdown y la voz de asistente como bloqueantes inmediatos (con salida `--permitir-markdown` solo cuando el encargo lo solicita). Sin ese filtro, la mayoría de los modelos falla en formato antes de escribir la primera línea de prosa.
