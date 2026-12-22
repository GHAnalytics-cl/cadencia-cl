# Anatomía empírica de la prosa académica chilena pre-2023 (353 artículos)

Este estudio caracteriza cómo escriben realmente las revistas académicas chilenas en español publicadas antes de la irrupción de ChatGPT (`<= 2022-10-31`) y contrasta esa firma estadística contra la prensa chilena pre-IA medida en [`radiografia-corpus-cl.json`](radiografia-corpus-cl.json) y [`anatomia-prosa-chilena.md`](anatomia-prosa-chilena.md). El propósito es fundamentar empíricamente el escenario `paper` de Cadencia-CL v6 —tanto las bandas `PERFILES_GENERO["paper"]` en [`revisar.py`](../skills/escritura-chilena-humana/scripts/revisar.py) como la guía operativa de [`references/paper.md`](../skills/escritura-chilena-humana/references/paper.md)— con datos reproducibles consolidados en [`radiografia-papers-cl.json`](radiografia-papers-cl.json).

---

## 1. Corpus, fuentes y controles metodológicos

El corpus fue recolectado mediante [`scripts/recolectar_papers_cl.py`](../scripts/recolectar_papers_cl.py) directamente desde portales OJS (*Open Journal Systems*) de acceso abierto de universidades y sociedades científicas chilenas, respetando un corte temporal estricto anterior a noviembre de 2022 y almacenando los textos crudos localmente en `datos/papers_cl/` (excluido de Git en `.gitignore`).

| Parámetro del corpus | Valor verificado |
|---|---|
| Artículos de investigación completos (`cuerpo`) | **353** (`1.768.282` palabras; mediana `4.503` pal., `p10–p90: 1.741–9.121`) |
| Resúmenes en español (`abstract`) | **229** (mediana `165` pal., `p10–p90: 109–249`) |
| Ventanas equiparables a prensa (`cuerpo_ventana_600p`) | **353** (mediana `627` pal., `p10–p90: 561–771`) |
| Revistas académicas chilenas | **11** (8 indexadas en SciELO Chile / WoS / Scopus; 3 en Latindex / DOAJ) |
| Disciplinas representadas | **9** (ingeniería, medicina, economía, urbanismo, cs. políticas, cs. sociales, cs. naturales, humanidades, derecho) |
| Rango de fechas observado | **`2016-12-31` a `2022-10-28`** (estrictamente pre-ChatGPT) |

### Controles de limpieza y control del sesgo de largo

1. **Exclusión de paratexto y no-artículos.** Se filtraron editoriales, reseñas bibliográficas, cartas al editor, fe de erratas, entrevistas, obituarios y artículos en inglés o portugués (verificados por metadatos OJS y proporción de palabras funcionales españolas).
2. **Limpieza quirúrgica de PDF.** Cada PDF nacido digital se extrajo con `pdftotext -nopgbrk`, uniendo cortes de palabra con guion, eliminando encabezados y pies de página repetidos (`>= 3` apariciones), cortando referencias bibliográficas, agradecimientos y anexos al final, separando `Resumen` (`abstract`) del cuerpo principal (`cuerpo`), y descartando tablas rotas, fórmulas aisladas y pies de figura.
3. **Ventanas de ~600 palabras para calibración justa.** Los artículos completos tienen una mediana de `4.503` palabras (~145 oraciones), casi diez veces más que una noticia (`439` pal.) o una columna (`642` pal.) de [`radiografia-corpus-cl.json`](radiografia-corpus-cl.json). Una métrica tipo *Type-Token Ratio* como `diversidad_inicios` (`inicios únicos / total de oraciones`) cae mecánicamente con el largo: marca `0,34–0,61` (mediana `0,438`) en el artículo completo, pero **`0,59–0,90` (mediana `0,739`)** al medirse sobre una ventana contigua de ~600 palabras del mismo paper. Como `revisar.py` evalúa habitualmente borradores o secciones de 300 a 1.000 palabras, **`perfil_genero_paper`** adopta las bandas `p10–p90` de las ventanas de ~600 palabras (`n = 353`), mientras `perfil_genero_paper_completo` conserva las bandas del texto íntegro.

---

## 2. Paper chileno vs. prensa chilena pre-IA

Al cruzar los 353 papers chilenos contra los 26.980 artículos de prensa chilena pre-2022 (`radiografia-corpus-cl.json`), la prosa académica revela una arquitectura propia que difiere de cualquier subgénero periodístico —incluso de la columna y el ensayo— en seis ejes medibles:

| Rasgo | Paper cuerpo (`n=353`, med. / media) | Paper ventana 600p (`p10–p90`) | Paper abstract (`n=229`, media) | Noticia (`n=13.376`) | Columna (`n=10.363`) | Editorial (`n=1.305`) | Ensayo (`n=1.597`) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`oraciones_parrafo`** | **4,00 / 4,13** | **2,33–7,50** | **5,41** | 1,72 | 3,06 | 2,18 | 3,08 |
| **`media_oracion` (pal.)** | **31,0 / 31,4** | **22,6–42,0** | **35,6** | 30,0 | 29,1 | 30,4 | 24,2 |
| **`cv_oracion`** | 0,576 / 0,603 | 0,415–0,740 | **0,417** | 0,526 | 0,547 | 0,531 | 0,615 |
| **`comas_oracion`** | **2,13 / 2,24** | 1,26–3,54 | 1,89 | 1,98 | 1,87 | 2,08 | 1,68 |
| **`nominal_100`** | **6,41 / 6,37** | **3,63–8,73** | **7,15** | 4,63 | 4,81 | 5,00 | 4,22 |
| **`parentesis_100`** | **1,33 / 1,55** | **0,36–3,63** | 0,70 | 0,39 | 0,32 | 0,58 | 0,73 |
| **`punto_coma_100`** | **0,28 / 0,38** | **0,00–1,20** | **0,67** | 0,14 | 0,16 | 0,12 | 0,17 |
| **`dos_puntos_100`** | 0,19 / 0,25 | 0,00–0,78 | 0,10 | 0,17 | 0,18 | 0,13 | 0,50 |
| **`rayas_100`** | **0,00 / 0,03** | **0,00–0,00** | **0,01** | 0,05 | 0,10 | 0,04 | 0,17 |
| **`comillas_100`** | **0,15 / 0,27** | 0,00–0,95 | **0,13** | 0,75 | 0,46 | 0,37 | 0,67 |
| **`preguntas_100`** | **0,00 / 0,03** | 0,00–0,13 | 0,05 | 0,08 | 0,18 | 0,11 | 0,19 |
| **`cifras_100`** | **2,82 / 3,42** | 0,77–8,20 | 1,32 | 1,79 | 0,95 | 1,79 | 2,33 |
| **`propios_100`** | 4,52 / 4,98 | 1,70–9,49 | 3,66 | **9,40** | 4,30 | 5,08 | 8,01 |
| **`mattr`** | 0,789 / 0,787 | 0,745–0,817 | 0,776 | 0,792 | 0,805 | 0,796 | 0,804 |
| **`gerundio_100`** | **0,38 / 0,42** | 0,00–0,83 | 0,47 | 0,51 | 0,52 | 0,55 | 0,37 |
| **`mente_100`** | 0,56 / 0,59 | 0,14–1,10 | 0,58 | 0,42 | 0,65 | 0,63 | 0,51 |
| **`inicio_articulo`** | 0,204 / 0,209 | 0,07–0,40 | **0,347** | 0,238 | 0,196 | 0,197 | 0,170 |
| **`diversidad_inicios`** | 0,438* / 0,456* | **0,59–0,90** | 0,882 | 0,798 | 0,767 | 0,804 | 0,736 |
| **`ratio_accion_copula`** | **0,74 / 0,84** | 0,25–2,22 | 1,39 | **1,62** | 0,89 | 1,25 | 0,86 |
| **`anclas_100`** | **2,66 / 3,21** | 0,68–8,33 | 1,33 | 2,51 | 1,19 | 2,23 | 2,59 |
| **`primera_persona_100`** | **0,04 / 0,13** | 0,00–0,40 | **0,03** | 0,35 | 0,43 | 0,45 | 0,49 |
| **`lexico_ia` (log-odds)** | **+0,01 / +0,02** | -1,47 a +1,42 | **+0,29** | -0,86 | -0,46 | -0,86 | -0,52 |
| **`citas_autor_ano_100`** | **0,60 / 0,69** | 0,00–1,49 | **0,01** | — | — | — | — |
| **`anglicismos_tecnicos_100`** | **0,015 / 0,055** | 0,00–0,18 | 0,055 | — | — | — | — |

*\*Nota: en cuerpo completo (`~4.500` palabras), `diversidad_inicios` desciende mecánicamente por efecto TTR; en ventanas comparables de ~600 palabras su mediana es `0,739` (`p10–p90: 0,59–0,90`), muy próxima a la columna (`0,767`).*

Seis diferencias estructurales emergen con nitidez:

1. **Párrafos largos y argumentativos.** La prosa académica chilena construye bloques de **4,0 oraciones por párrafo** en mediana (`4,13` media; `p10–p90: 2,33–7,50` en ventanas de 600 palabras), más del doble que la noticia (`1,72`) y un tercio por encima de la columna (`3,06`). Los párrafos telegráficos de una línea son prácticamente ajenos al género.
2. **Explosión de paréntesis (×3,4–4,9) y punto y coma (×2,5).** Los papers registran `1,55` paréntesis por 100 palabras (hasta `3,63` en `p90` de ventana), frente a `0,32` en columna y `0,39` en noticia, impulsados por citas autor-año, siglas metodológicas, intervalos de confianza y pruebas estadísticas `(p < 0,05; n = 142)`. A la vez, el punto y coma sube a `0,38/100p` (`p90 = 0,82` en cuerpo completo, `1,20` en ventanas y `1,51` en abstracts) por citas múltiples separadas por `;` —como `(Pérez, 2018; Soto, 2020)`— y enumeraciones complejas.
3. **Nominalización estructural más alta (+35 %), pero con techo real.** El paper chileno promedia **`6,37` nominalizaciones por 100 palabras** (mediana `6,41`, `p90 = 8,73`), frente a `4,63` en noticia y `4,81` en columna. La sustantivación disciplinar (*implementación, distribución, significación, estimación, correlación*) es parte del registro, pero rara vez rebasa `8,7/100p` en el cuerpo.
4. **Casi cero rayas, pocas comillas y bajísima primera persona.** A diferencia de los LLM —que inyectan rayas incidentales (`0,54/100p`)— la academia chilena casi no usa rayas (`0,03/100p`, mediana `0,00`, `p90 = 0,00` en ventanas). Tampoco abusa de comillas (`0,27/100p`, frente a `0,75` en noticia: prefiere la paráfrasis con cita) ni de preguntas retóricas (`0,03/100p`). Y su voz es marcadamente impersonal: `primera_persona_100` marca mediana **`0,04`** (`0,13` media), tres a cuatro veces por debajo de la prensa, privilegiando la pasiva refleja (*se observa, se analiza, se estima*) y el sujeto inanimado (*los resultados muestran, el estudio identifica*).
5. **Menos gerundios que la prensa, no más.** Contra el mito de que el español académico abusa del gerundio, los papers pre-2023 marcan **`0,42` gerundios/100p** (mediana `0,38`), menos que noticias (`0,51`), columnas (`0,52`) y editoriales (`0,55`).
6. **El desplazamiento de `lexico_ia` explica por qué la firma de prensa no sirve sin perfil.** En prensa chilena pre-2022, `lexico_ia` es marcadamente negativo (`-0,86` en noticias y editoriales; `-0,46` en columnas). En los 353 papers humanos pre-2023 sube a **`+0,022`** en cuerpo y **`+0,288`** en abstracts: muchas palabras que el modelo logístico de prensa castiga como "sabor a LLM" (*modelo, resultado, capacidad, gestión, estructura, fenómeno, técnica, análisis*) pertenecen en realidad al léxico académico genuino que los modelos de lenguaje trasplantan indebidamente al periodismo.

---

## 3. Anatomía de `abstract` vs. `cuerpo`

Separar los `229` resúmenes en español (`mediana 165 palabras`) del cuerpo completo (`353` artículos) expone un contraste interno tan grande como el que existe entre géneros periodísticos:

| Dimensión | `cuerpo` (`n=353`, med. / `p10–p90`) | `abstract` (`n=229`, med. / `p10–p90`) | Lectura práctica |
|---|---:|---:|---|
| Extensión (palabras) | `4.503` (`1.741–9.121`) | `165` (`109–249`) | El resumen chileno típico cabe en 150–250 palabras. |
| `oraciones_parrafo` | `4,00` (`2,59–5,82`) | **`5,00` (`3,00–9,00`)** | Casi siempre un único bloque continuo de 4–7 oraciones. |
| `media_oracion` | `31,0` (`23,3–39,4`) | **`32,8` (`23,4–50,3`)** | Oraciones largas y condensadas; media `35,6` palabras. |
| `cv_oracion` | `0,576` (`0,483–0,765`) | **`0,406` (`0,324–0,511`)** | Ritmo mucho más parejo: en 5 oraciones no hay espacio para golpe telegráfico. |
| `nominal_100` | `6,41` (`4,36–8,26`) | **`7,19` (`3,48–10,71`)** | Máxima densidad conceptual y nominal del paper. |
| `inicio_articulo` | `0,204` (`0,125–0,311`) | **`0,333` (`0,000–0,667`)** | Abundan aperturas de sujeto directo (*"El presente estudio..."*, *"Los resultados..."*). |
| `punto_coma_100` | `0,277` (`0,072–0,823`) | **`0,000` (media `0,668`, `p90 1,513`)** | Fuerte bimodalidad: los resúmenes estructurados y médicos concentran `;`. |
| `citas_autor_ano_100` | `0,599` (`0,000–1,541`) | **`0,000` (`0,000–0,000`)** | Regla casi absoluta: el abstract chileno no incluye citas bibliográficas. |
| `primera_persona_100` | `0,042` (`0,000–0,383`) | **`0,000` (`0,000–0,000`)** | Impersonalidad casi total en resúmenes (`media 0,029`). |
| `cifras_100` | `2,82` (`1,26–6,91`) | `0,65` (`0,00–3,05`) | Solo entran el tamaño muestral y el resultado central. |

---

## 4. Mapa de las 11 revistas y 9 disciplinas chilenas

La prosa académica chilena no es monolítica: se bifurca claramente entre el polo **empírico-cuantitativo** (Medicina, Biología Marina, Ingeniería) —artículos más breves, más cifras, más paréntesis estadísticos y mayor densidad de términos técnicos en inglés— y el polo **analítico-argumentativo** (Ciencias Sociales, Urbanismo, Ciencia Política, Humanidades, Derecho) —artículos más extensos, oraciones más largas y mayor subordinación con comas—.

### 4.1. Perfil por disciplina

| Disciplina | `n` | Palabras (med.) | `CV` or. | Media or. | Or./pár. | Comas/or. | Nominal (`/100p`) | Parént. (`/100p`) | `;` (`/100p`) | Cifras (`/100p`) | Citas autor-año (`/100p`) | Acción / cópula | Anglic. (`/100p`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Ciencias naturales** | 36 | 2.888 | **0,740** | **24,2** | **5,22** | 1,80 | **4,65** | **3,52** | 0,34 | **7,46** | **1,47** | 0,97 | 0,045 |
| **Medicina** | 36 | **2.125** | **0,517** | **26,3** | 3,45 | 1,88 | 6,54 | 1,44 | 0,25 | **5,61** | 0,01* | 0,97 | **0,098** |
| **Ingeniería** | 72 | 3.550 | 0,601 | 31,5 | **2,93** | 2,18 | **7,14** | 1,67 | 0,49 | 3,16 | 0,89 | 0,74 | 0,076 |
| **Economía** | 36 | 4.738 | 0,634 | **34,9** | 4,29 | 2,32 | 5,95 | 0,91 | 0,31 | 2,35 | 0,37 | **0,99** | 0,062 |
| **Urbanismo** | 36 | 6.602 | 0,535 | 33,2 | 4,50 | 2,40 | **7,28** | 1,50 | **0,61** | 2,62 | 0,92 | 0,80 | 0,033 |
| **Ciencia política** | 36 | **7.420** | 0,557 | 33,3 | 4,10 | 2,10 | 6,94 | 1,16 | 0,23 | 2,36 | 0,57 | 0,83 | **0,098** |
| **Ciencias sociales** | 36 | 7.126 | 0,613 | 33,0 | 4,77 | 2,39 | 6,69 | 1,25 | 0,43 | 2,27 | 0,89 | 0,83 | 0,017 |
| **Humanidades** | 36 | 6.263 | 0,609 | 32,9 | 4,49 | 2,43 | 5,77 | 1,35 | 0,33 | 2,27 | 0,63 | 0,81 | 0,026 |
| **Derecho** | 29 | 7.330 | 0,626 | 33,4 | 4,71 | **2,80** | 5,47 | 0,91 | 0,26 | 2,85 | 0,15* | **0,68** | **0,009** |

*\*Nota: Medicina utiliza citación numérica Vancouver en superíndice (que `pdftotext` fusiona en línea) y Derecho utiliza notas al pie, por lo que su conteo de citas autor-año APA/Harvard es cercano a cero.*

### 4.2. Perfil de las 11 revistas recolectadas

| Revista | Institución | Indexación | Disciplina | `n` | Pal. (med.) | Media or. | Or./pár. | Nominal (`/100p`) | Parént. (`/100p`) | Citas (`/100p`) |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| *Revista Médica de Chile* | Soc. Médica de Santiago | SciELO / WoS / PubMed | Medicina | 36 | 2.125 | 26,3 | 3,45 | 6,54 | 1,44 | 0,01* |
| *EURE* | PUC Chile | SciELO / WoS | Urbanismo | 36 | 6.602 | 33,2 | 4,50 | 7,28 | 1,50 | 0,92 |
| *Universum* | U. de Talca | SciELO / WoS | Humanidades | 36 | 6.263 | 32,9 | 4,49 | 5,77 | 1,35 | 0,63 |
| *CUHSO* | U. Católica de Temuco | SciELO | Cs. sociales | 36 | 7.126 | 33,0 | 4,77 | 6,69 | 1,25 | 0,89 |
| *Rev. Biología Marina y Oceanografía* | U. de Valparaíso | SciELO / WoS | Cs. naturales | 36 | 2.888 | 24,2 | 5,22 | 4,65 | 3,52 | 1,47 |
| *Revista Hábitat Sustentable* | U. del Bío-Bío | SciELO / Scopus | Ingeniería / Arq. | 36 | 3.686 | 29,9 | 3,08 | 6,80 | 1,82 | 0,83 |
| *Revista Ingeniería Industrial* | U. del Bío-Bío | Latindex / DOAJ | Ingeniería | 36 | 3.106 | 33,2 | 2,78 | 7,47 | 1,52 | 0,95 |
| *Perfiles Económicos* | U. de Valparaíso | Latindex / DOAJ | Economía | 36 | 4.738 | 34,9 | 4,29 | 5,95 | 0,91 | 0,37 |
| *Revista de Gestión Pública* | U. de Valparaíso | Latindex / DOAJ | Ciencia política | 36 | 7.420 | 33,3 | 4,10 | 6,94 | 1,16 | 0,57 |
| *Rev. Estudios Histórico-Jurídicos* | PUCV | SciELO / WoS | Derecho | 22 | 3.512 | 31,7 | 4,93 | 5,06 | 0,84 | 0,14* |
| *Revista de Derecho de la PUCV* | PUCV | SciELO / Scopus | Derecho | 7 | 10.392 | 38,8 | 4,04 | 6,74 | 1,12 | 0,19* |

---

## 5. Citación, verbos académicos, conectores y anglicismos técnicos reales

### 5.1. Densidad de citas autor-año (APA / Harvard)

Excluyendo Medicina (Vancouver numérico) y Derecho (notas al pie), en las **`n = 288`** publicaciones chilenas que citan en formato autor-año la densidad observada en cuerpo es:

- **Media:** `0,83` citas por 100 palabras (`~1` cita cada `120` palabras)
- **Mediana:** `0,74` citas por 100 palabras
- **Banda `p10–p90`:** **`0,09` a `1,62` citas por 100 palabras** (con máximos disciplinares en Ciencias Naturales `1,47`, Ingeniería Industrial `0,95`, EURE `0,92` y CUHSO `0,89`).

### 5.2. Verbos académicos y conectores reales (sobre 1.768.282 palabras)

Mientras la prensa chilena vive de `dijo` (`7,45/10k` en noticias) y `señaló` (`4,95/10k`), la prosa académica chilena invierte por completo el repertorio verbal hacia el presente de indicativo expositivo y evidencial (`dijo` prácticamente desaparece):

| Ranking | Verbo académico (forma) | Ocurrencias | Frec. (`/10k`) | | Ranking | Conector académico | Ocurrencias | Frec. (`/10k`) |
|---:|---|---:|---:|---|---:|---|---:|---:|
| 1 | `muestra` (+ `muestran`) | 866 | **4,90** | | 1 | `además` | 1.284 | **7,26** |
| 2 | `encuentra` (+ `encuentran`) | 809 | **4,57** | | 2 | `sin embargo` | 1.103 | **6,24** |
| 3 | `señala` (+ `señalan`) | 447 | **2,53** | | 3 | `a partir de` | 1.019 | **5,76** |
| 4 | `evidencia` | 409 | **2,31** | | 4 | `es decir` | 570 | **3,22** |
| 5 | `indica` (+ `indican`) | 368 | **2,08** | | 5 | `en este sentido` | 491 | **2,78** |
| 6 | `plantea` | 288 | **1,63** | | 6 | `finalmente` | 462 | **2,61** |
| 7 | `destaca` (+ `destacan`) | 288 | **1,63** | | 7 | `no obstante` | 387 | **2,19** |
| 8 | `propone` (+ `proponen`) | 280 | **1,58** | | 8 | `asimismo` | 376 | **2,13** |
| 9 | `observa` | 258 | **1,46** | | 9 | `por lo tanto` | 352 | **1,99** |
| 10 | `explica` | 192 | **1,09** | | 10 | `por otro lado` | 322 | **1,82** |
| 11 | `sostiene` | 129 | **0,73** | | 11 | `por su parte` | 262 | **1,48** |
| 12 | `analiza` | 123 | **0,70** | | 12 | `por otra parte` | 239 | **1,35** |
| 13 | `sugiere` | 108 | **0,61** | | 13 | `en relación con` | 230 | **1,30** |
| 14 | `identifica` | 93 | **0,53** | | 14 | `en primer lugar` | 188 | **1,06** |

Conviene notar que `conectores_inicio` (oraciones que abren explícitamente con un conector) sigue siendo moderado en la academia chilena (**media `7,3 %`**, mediana `6,8 %`, `p90 = 13,0 %` en cuerpo; `15,8 %` en ventana): los académicos chilenos sí usan `sin embargo`, `además` o `por lo tanto`, pero la mayoría de las veces **intercalados** dentro de la oración o con mesura, nunca en ráfagas al inicio de cada frase.

### 5.3. Anglicismos técnicos reales en papers chilenos pre-2023

La densidad global de anglicismos técnicos es muy baja (**media `0,055` por 100 palabras**, mediana `0,015`, `p90 = 0,18`), concentrada en Medicina (`0,098`), Ciencia Política (`0,098`), Ingeniería (`0,076`) y Economía (`0,062`), y casi nula en Derecho (`0,009`) y Ciencias Sociales (`0,017`). El español académico chileno **no escribe en spanglish corporativo**, pero sí incorpora un núcleo estable de préstamos técnicos disciplinares:

| Término técnico (inglés) | Artículos (`n=353`) | % corpus | Ocurrencias | Disciplinas principales | ¿Colisionaba con `_INGLES` v5? |
|---|---:|---:|---:|---|---|
| `software` (`+ softwares`) | 42 (+4) | **11,9 %** | 122 | Ingeniería, Medicina, Cs. sociales | No |
| `web` | 30 | **8,5 %** | 59 | Cs. política, Ingeniería, Derecho | No |
| `online` | 18 | **5,1 %** | 26 | Medicina, Cs. política, Urbanismo | No |
| `test` | 17 | **4,8 %** | 52 | Medicina, Cs. naturales, Ingeniería | No |
| `stock` (`+ stocks`) | 14 (+5) | **4,0 %** | 34 | Ingeniería, Urbanismo, Cs. política | No |
| `boom` | 13 | **3,7 %** | 20 | Urbanismo, Humanidades, Cs. política | No |
| `ranking` (`+ rankings`) | 12 (+4) | **3,4 %** | 36 | Ingeniería, Urbanismo, Cs. política | No |
| `shock` (`+ shocks`) | 11 (+3) | **3,1 %** | 21 | Economía, Humanidades, Cs. sociales | No |
| **`performance`** | **11** | **3,1 %** | **25** | Ingeniería, Humanidades, Cs. sociales | **Sí (bloqueante)** |
| `marketing` | 11 | **3,1 %** | 14 | Ingeniería, Urbanismo, Economía | No |
| `burnout` | 7 | **2,0 %** | 14 | Medicina, Cs. sociales | No |
| `anova` | 7 | **2,0 %** | 11 | Cs. naturales, Ingeniería, Cs. política | No |
| `big data` | 7 | **2,0 %** | 10 | Cs. política, Ingeniería, Economía | No |
| `commodities` | 6 | **1,7 %** | 21 | Economía, Cs. política, Humanidades | No |
| **`stakeholders`** | **5** | **1,4 %** | **11** | Cs. sociales, Ingeniería, Cs. política | **Sí (bloqueante)** |
| `kit` | 5 | **1,4 %** | 6 | Cs. naturales, Cs. sociales, Ingeniería | No |
| `peak` | 5 | **1,4 %** | 7 | Cs. política, Urbanismo, Ingeniería | No |
| `top-down` / `bottom-up` | 4 / 3 | 1,1 % | 11 | Cs. política, Cs. sociales, Ingeniería | No |
| `machine learning` | 4 | 1,1 % | 6 | Cs. política, Cs. sociales, Economía | No |
| `default` | 4 | 1,1 % | 4 | Economía, Cs. sociales, Cs. política | No |
| `common law` | 4 | 1,1 % | 4 | Derecho, Cs. política | No |
| `odds ratio` | 4 | 1,1 % | 4 | Medicina | No |
| `lobby`, `input`, `open data`, `spss`, `buffer`, `holding`, `outsourcing`, `cluster`, `think tanks`, `policy`, `outliers` | 2–3 c/u | 0,6–0,8 % | 2–9 c/u | Transversal según disciplina | No (`feedback`/`workflow`/`insight` sí colisionan en `n=1`) |

El hallazgo operativo es doble: primero, **la jerga de consultora** (*mindset, storytelling, onboarding, roadmap, engagement, insights*) prácticamente **no existe** en la academia chilena pre-2023 y debe seguir sancionándose; segundo, en `--genero paper` conviene eximir préstamos técnicos reales y frecuentes como `performance` y `stakeholders` (además de términos estadísticos/computacionales como `benchmark`, `framework`, `pipeline`, `workflow`, `feedback`, `outliers`, `p-value`, `odds ratio`, `bootstrap`, `cluster`, `machine learning`, `big data`) cuando aparezcan en contexto disciplinar.

---

## 6. Auditoría de `revisar-cl/6.0.0` sobre papers humanos e implicaciones para v6

Al evaluar las 353 ventanas de ~600 palabras de papers chilenos humanos reales con `revisar.py --genero paper` (`revisar-cl/6.0.0`, antes de ajustar los umbrales con estos datos), el revisor obtuvo una **nota media de `91,26`** y **mediana de `94,0`**, pero la auditoría destapó tres fuentes concretas de falsos positivos mecánicos en prosa académica real:

1. **Calibración empírica de `PERFILES_GENERO["paper"]`.** Sustituir las bandas preliminares por los percentiles `p10–p90` medidos en las 353 ventanas chilenas:
   - `cv_oracion`: `(0.415, 0.740)`
   - `media_oracion`: `(22.6, 42.0)`
   - `oraciones_parrafo`: `(2.33, 7.50)`
   - `comas_oracion`: `(1.26, 3.54)`
   - `dos_puntos_100`: `(0.00, 0.78)`
   - `comillas_100`: `(0.00, 0.95)`
   - `cifras_100`: `(0.77, 8.20)`
   - `propios_100`: `(1.70, 9.49)`
   - `nominal_100`: `(3.63, 8.73)` (más acotado que el techo preliminar `11.50`, evitando tolerar exceso de sustantivación artificial)
   - `inicio_articulo`: `(0.07, 0.40)`
   - `diversidad_inicios`: `(0.59, 0.90)`
2. **Falso positivo de `exceso_punto_coma` (`61` ventanas / `17,3 %`).** El techo anti-Goodhart heredado de prensa (`> 0,80/100p`) castiga sistemáticamente las citas múltiples APA `(Autor, 2018; Otro, 2020)` y las cláusulas paralelas de resultados y abstracts (`p90 = 1,20` en ventana, `1,51` en abstracts). En `--genero paper` conviene subir el umbral a `> 1,50/100p` o excluir los `;` dentro de paréntesis de cita.
3. **Falso positivo de `otro_alfabeto` (`21` ventanas / `5,9 %`).** Símbolos griegos de estadística y ciencia (`α, β, γ, δ, ε, μ, σ, τ, χ, Δ, Σ, Ω, π, ρ, λ`) caen en el rango Unicode griego `[Ͱ-Ͽ]` de `_RE_OTRO_ALFABETO` y gatillan un bloqueante diseñado para fugas de chino o cirílico. En `--genero paper` conviene permitir símbolos griegos matemáticos aislados sin dejar de bloquear palabras completas en otro alfabeto.
4. **Higiene editorial que sí conviene mantener en `references/paper.md`.** Aunque los papers humanos pre-2023 ocasionalmente contienen muletillas de informe (`en este contexto` apareció en `85` ventanas, `gerundio_cola` en `49`, `perífrasis nominal` en `29`, `cabe destacar` en `27`), los LLM multiplican esas fórmulas de forma mecánica. Mantenerlas controladas —mientras se libera la arquitectura genuina del paper chileno: párrafos de `3–6` oraciones, paréntesis metodológicos, citas autor-año verificables, voz impersonal con verbos expositivos reales (`muestra, encuentra, evidencia, señala, observa, indica, propone`) y términos técnicos en inglés estrictamente disciplinares— permite sonar a investigador chileno publicado y no a borrador genérico de asistente.
