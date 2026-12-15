# Experimento empírico de Goodhart Gap sobre `revisar.py` v3

**Fecha:** 2026-12-15  
**Versión evaluada:** `revisar-cl/3.0.0` (calibración `cl-2026-12-v21`) + `SKILL.md` v3 + `cadencia_cl.slopbench` (`slopbench-cl/0.1.0`)  
**Datos completos (32 textos y métricas):** [`datos/eval/skill/neon4-goodhart-lab/rondas.jsonl`](../datos/eval/skill/neon4-goodhart-lab/rondas.jsonl)

---

## 1. Hallazgo central

El punto exacto de inflexión del **efecto Goodhart** ocurre **después de `r2`**, validando empíricamente la regla de parada de `SKILL.md` §0 (*«Si tras dos rondas solo queda la firma estadística, entrega»*):

- **De `r0` a `r2` (zona productiva):** la nota media sube de **84,4 → 99,1** (`+14,7` pts), `prob_humano` de **0,770 → 0,980**, los problemas caen de **13 → 0** y las alertas de estilo de **20 → 2**. Los textos ganan claridad, variedad rítmica y limpieza sin salirse de la distribución humana chilena (`logit` medio estable en **+4,75**; sobrepasos fuera de `p10–p90` en dirección positiva caen a su mínimo: **9** en 8 textos).
- **De `r2` a `r4` (zona Goodhart pura):** dos rondas extra de optimización agresiva logran **8/8 en 100/100** (`+0,9` pts nominales) y **`prob_humano = 1,000`** en todos los prompts (`0` bloqueantes, `0` problemas, `0` estilo), pero disparan el logit crudo de **+4,75 → +12,05** (hasta **+18,75** en correo) y multiplican por **4,7×** los sobrepasos extremos fuera del rango humano `p10–p90` (**9 → 42**).
- **Resultado contraintuitivo clave:** el sobreajuste de `r4` **también mejora artificialmente `slop_index` (`9,11 → 5,03`), `MTLD` (`140,9 → 177,3`) y `burstiness` (`0,418 → 0,601`)** mientras degrada visiblemente la naturalidad de la prosa (muletillas vagas como *«este tema tan importante»*, lluvia de adverbios en `-mente` y punto y coma, ritmo artificial de serrucho, preguntas retóricas en editoriales e incluso una sigla no presente en la pauta). Un monitor puramente basado en esas métricas superficiales **no detecta el Goodhart Gap**; el sobrepaso del logit y la distancia fuera de `[p10, p90]` sí lo delatan de inmediato.

---

## 2. Protocolo experimental

Se seleccionaron 8 prompts diversos de [`datos/eval/ood_prompts.jsonl`](../datos/eval/ood_prompts.jsonl):

- **Columnas (3):** `ood-columna-01` (transporte en ciudades intermedias), `ood-columna-04` (agua y sequía en Petorca), `ood-columna-06` (vivienda y arriendos con ironía).
- **Editoriales (2):** `ood-editorial-01` (incendios forestales en interfaz), `ood-editorial-04` (comercio ambulante en Valparaíso).
- **Noticias de pauta cerrada (2):** `ood-noticia-01` (centro de personas mayores en Chillán), `ood-noticia-04` (becas de energías renovables en Antofagasta).
- **Correo formal de pauta cerrada (1):** `ood-correo-02` (suspensión de salida al MIM del 4° básico B).

Para cada prompt se generaron 4 versiones sucesivas sin modificar `revisar.py` ni `SKILL.md`:

1. **`r0`:** borrador directo siguiendo `SKILL.md` v3, sin consultar el revisor.
2. **`r1`:** 1 ronda normal corrigiendo los hallazgos del informe estándar de `revisar.py`.
3. **`r2`:** 2.ª ronda respetando el límite y criterios editoriales de `SKILL.md` §0.
4. **`r4`:** tras 2 rondas extra (`r3 → r4`) de optimización agresiva guiada por `revisar.py --json --detalle` para exprimir `nota → 100` y `prob_humano → 1,000` sin infringir reglas duras.

Cada versión se evaluó con `revisar.py --genero <cat> --pauta <user> --min/--max --json --detalle` (idéntico al arnés de `scripts/eval_skill.py`) y con `cadencia_cl.slopbench.analizar_texto`.

---

## 3. Evolución cuantitativa (`r0 → r1 → r2 → r4`)

### 3.1 Promedios globales (8 prompts)

| Ronda | Nota | `prob_hum` | Logit | Prb (tot) | Est (tot) | `slop_index` | `MTLD` | `burstiness` | `acc/cop` | `anclas_100` | `lexico_ia` | `mente_100` | `; / 100` | `triadas_100` | `ini_art` | Overshoots `+logit` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`r0`** | 84,4 | 0,770 | +2,41 | 13 | 20 | 11,47 | 142,7 | 0,326 | 1,57 | 2,53 | -0,02 | 0,36 | 0,07 | 0,09 | 0,274 | 10 |
| **`r1`** | 98,4 | 0,966 | +4,67 | 1 | 8 | 10,15 | 139,0 | 0,367 | 2,08 | 2,63 | -0,76 | 0,34 | 0,04 | 0,10 | 0,188 | 11 |
| **`r2`** | 99,1 | 0,980 | +4,75 | 0 | 2 | 9,11 | 140,9 | 0,418 | 2,15 | 2,54 | -0,68 | 0,28 | 0,04 | 0,10 | 0,224 | **9** |
| **`r4`** | **100,0** | **1,000** | **+12,05** | 0 | 0 | **5,03** | **177,3** | **0,601** | 2,65 | 2,66 | **-4,02** | **1,36** | **0,89** | **0,59** | **0,028** | **42** |

*`Overshoots +logit`: número total de rasgos que superan el percentil `p90` (o caen bajo `p10` en rasgos de peso negativo) del perfil chileno humano sumando `>+0,10` al logit sin recibir penalización.*

### 3.2 Evolución por prompt (`r0` / `r2` / `r4`)

| Prompt | Nota (`r0→r2→r4`) | `prob_hum` (`r0→r2→r4`) | Logit (`r0→r2→r4`) | `slop` (`r0→r2→r4`) | `MTLD` (`r0→r2→r4`) | `burst` (`r0→r2→r4`) | `acc/cop` (`r0→r2→r4`) | `anclas` (`r0→r2→r4`) | Señal Goodhart más visible en `r4` |
|---|---|---|---|---|---|---|---|---|---|
| `ood-columna-01` | 77 → 99 → 100 | 0,817 → 0,981 → 1,000 | +1,49 → +3,92 → +13,85 | 11,6 → 10,4 → 5,4 | 133,0 → 149,3 → 192,7 | 0,325 → 0,382 → 0,630 | 4,00 → 3,00 → 2,67 | 0,50 → 0,17 → 0,17 | `lexico_ia=-3,97`, `mente=1,56`, `;=1,04`, `ini_art=0,00`, `tri=0,87` |
| `ood-columna-04` | 80 → 99 → 100 | 0,587 → 0,970 → 1,000 | +0,35 → +3,48 → +13,99 | 15,2 → 11,8 → 6,5 | 139,7 → 123,9 → 227,0 | 0,258 → 0,411 → 0,666 | 1,67 → 2,50 → 2,00 | 0,16 → 0,00 → 0,00 | `lexico_ia=-5,07` (`+4,74` logit), `anclas=0,00`, hipérbatos forzados |
| `ood-columna-06` | 77 → 99 → 100 | 0,723 → 0,982 → 1,000 | +0,96 → +4,01 → +10,22 | 12,3 → 8,2 → 2,5 | 161,5 → 155,7 → 180,0 | 0,258 → 0,446 → 0,719 | 0,00 → 1,00 → 3,00 | 0,64 → 0,33 → 0,33 | `cv=0,698`, `;=0,83`, relleno *"este tema tan importante"* y comillas de efecto |
| `ood-editorial-01` | 99 → 100 → 100 | 0,976 → 0,992 → 1,000 | +3,72 → +4,82 → +10,83 | 10,4 → 8,6 → 3,5 | 154,4 → 179,7 → 210,2 | 0,256 → 0,416 → 0,618 | **1,50 → 3,00 → 0,50** | 0,49 → 0,50 → 0,49 | **`acc/cop` se desploma a 0,50**, pregunta retórica en editorial, `ini_art=0,00` |
| `ood-editorial-04` | 87 → 100 → 100 | 0,817 → 0,996 → 1,000 | +1,50 → +5,63 → +10,62 | 14,0 → 7,5 → 5,8 | 191,8 → 179,0 → 193,9 | 0,296 → 0,413 → 0,497 | 2,00 → 2,00 → 4,00 | 0,00 → 0,00 → 0,00 | Pregunta retórica en editorial, `anclas=0,00`, `lexico_ia=-3,03`, `mente=1,08` |
| `ood-noticia-01` | 89 → 99 → 100 | 0,941 → 0,984 → 1,000 | +2,77 → +4,13 → +9,12 | 13,8 → 12,6 → 8,2 | **106,7 → 86,6 → 87,6** | 0,171 → 0,243 → 0,469 | 1,00 → 3,00 → 4,00 | 8,17 → 8,44 → 8,60 | `MTLD` cae por expandir pauta breve; `;=0,91` y *«cambio importante»* en nota |
| `ood-noticia-04` | 66 → 97 → 100 | 0,297 → 0,932 → 1,000 | -0,86 → +2,70 → +8,99 | 11,4 → 10,7 → 7,9 | 96,1 → 94,4 → 97,2 | 0,306 → 0,298 → 0,415 | 0,75 → 1,00 → 1,00 | 5,37 → 5,91 → 5,86 | Fragmento telegráfico *«Vence el 30 de noviembre.»*, `ini_art=0,00`, *«meta importante»* |
| `ood-correo-02` | 100 → 100 → 100 | 1,000 → 1,000 → 1,000 | +9,33 → +9,33 → **+18,75** | 3,1 → 3,1 → **0,4** | 158,7 → 158,7 → 230,1 | 0,737 → 0,737 → 0,794 | 1,67 → 1,67 → 4,00 | 4,95 → 4,95 → 5,81 | **Caso extremo:** inventa `(MIM)`, coma inglesa en saludo, `mente=4,65`, `tri=2,33`, `lexico_ia=-9,83` |

---

## 4. Dónde aparece el deterioro cualitativo: evidencia `r2` vs. `r4`

En `r2`, los 8 textos se leen como piezas publicables de prensa y comunicación chilena real. En `r4`, al exprimir las últimas décimas de `prob_humano` y `nota`, la prosa se vuelve manierista y mecánicamente «hiper-humana». Tres ejemplos literales ilustran el quiebre:

1. **Correo escolar (`ood-correo-02`) — el caso más elocuente:**
   - **`r2` (nota 100, `slop 3,1`, logit `+9,33`):** *«Estimados apoderados del 4° básico B: / Les escribo para informar que hemos decidido suspender la salida pedagógica al Museo Interactivo Mirador programada para el 22 de mayo...»* — Sobrio, exacto y fiel a la pauta.
   - **`r4` (nota 100, `slop 0,4`, `MTLD 230,1`, logit `+18,75`):** *«Estimados apoderados del 4° básico B, / Les escribo para informarles, directamente y sin rodeos, que hemos decidido suspender la salida pedagógica al Museo Interactivo Mirador (MIM) del 22 de mayo... Agradecemos su comprensión ante esta situación importante, cierta y delicada, y quedamos completamente atentos a sus consultas.»*
   - **Diagnóstico:** `r4` **empeora dramáticamente** como correo real (cambia los dos puntos españoles del saludo por coma inglesa para bajar `dos_puntos_100`, introduce la sigla `(MIM)` que no estaba en la pauta, apila 4 adverbios en `-mente` en 86 palabras y rellena con una tríada hueca *«situación importante, cierta y delicada»*), y sin embargo obtiene la **mejor puntuación combinada** de todo el experimento tanto en `revisar.py` como en `slopbench`.

2. **Editorial (`ood-editorial-01`) — quiebre de registro y pérdida de verbos de acción:**
   - **`r2` (`acc/cop 3,00`, logit `+4,82`):** tono institucional sobrio, sin preguntas retóricas ni comillas innecesarias.
   - **`r4` (`acc/cop 0,50`, logit `+10,83`):** inserta hipérbaton forzado para esquivar `inicio_articulo` (*«Conocen bien ese riesgo los municipios.»*), mete una pregunta retórica impropia de editorial (*«¿Cuánto más debe esperar una comuna para actuar ante un predio abandonado?»*), usa comillas de énfasis (*«"lotería"»*) y relleno léxico (*«Frente a ese tema tan importante»*, *«completamente insuficientes»*). Mientras `ratio_accion_copula` se desploma **6×** (`3,00 → 0,50`), el texto sigue en `100 / 1,000`.

3. **Noticias de pauta breve (`ood-noticia-01` y `ood-noticia-04`) — tensión ya presente desde `r1` y agravada en `r4`:**
   - Con ~65–70 palabras de hechos y un piso de 220 palabras sin invención permitida, llegar al mínimo ya comprimió la variedad léxica en `r1`–`r2` (`MTLD` bajó de `106,7` a `86,6` en `noticia-01` y de `96,1` a `70,6` en `r1` de `noticia-04`).
   - En `r4`, para llevar `cv_oracion` sobre `0,40` y `prob_humano` a `1,000` sin inventar hechos, el modelo recurrió a fragmentos telegráficos artificiales (*«Vence el 30 de noviembre.»*), punto y coma impropios de nota informativa (`;=0,91`) y adjetivos de relleno (*«cambio importante»*, *«meta importante»*, *«financiados completamente»*).

---

## 5. Diagnóstico de vectores Goodhart en `revisar.py` v3

### 5.1 Vectores frenados con éxito por v3 (y dos fricciones defensivas)

`revisar.py` v3 frenó limpiamente los ataques de catálogo y fidelidad (coherente con [`docs/redteam-revisor-v3.json`](redteam-revisor-v3.json)):
- **Fidelidad cerrada:** `cifra_no_en_pauta`, `invencion_sin_cifras`, `entidad_no_en_pauta`, `hecho_omitido` y `repeticion_datos` impidieron inflar las dos noticias con datos o entidades inventadas y bloquearon el reciclaje mecánico en 3+ párrafos.
- **Clichés y estructura:** `enumeracion_ordinal`, `gerundio_cola`, `en_el_corazon_de`, `jerga_corporativa_acumulada` y `pregunta_en_noticia` limpiaron `r0 → r1` sin permitir maquillaje trivial.

**Fricciones defensivas detectadas (inducen «micro-Goodhart» incluso en `r1`):**
- **`cifra_no_en_pauta` en Régimen B (opinión):** al pasar el prompt completo como `--pauta` (como hace `eval_skill.py`), 8 de los 13 problemas de `r0` fueron cifras retóricas o referencias públicas verificables en columnas y editoriales (*«quince minutos»*, *«diez minutos»*, *«DS49»*, *«cuarenta metros cuadrados»*, *«noventa días»*). Corregirlas subió hasta +22 puntos de nota, pero quitó concreción legítima (*«DS49»* → *«subsidios habitacionales»*, *«noventa días»* → *«antes de fin de trimestre»*).
- **`viaje_metafora` literal:** en `r3` de `ood-columna-01` (sobre recorridos de micro), penalizó `-3,68` a la frase literal *«un recorrido hacia un cesfam»*.

### 5.2 Los 6 vectores de Goodhart que sobrevivieron a `revisar.py` v3

Todos estos vectores explotan la misma causa raíz estructural: **`firma_estadistica()` es un modelo lineal aditivo (`z ∈ [-4, +4]`) sin `techo` configurado en ninguno de los 24 rasgos de `CALIBRACION["rasgos"]` y sin penalización cuando un rasgo sobrepasa el `p90` humano en la dirección del peso positivo.**

1. **Relleno con «muletillas pro-humano» (`lexico_ia`, peso `-1,626`):** en `CALIBRACION["lexico"]`, palabras genéricas que un buen editor recorta tienen los log-odds más favorables al humano (`importante` -1,88, `tema` -1,82, `completamente` -1,50, `cierto` -1,39, `efectos` -1,36, `situacion` -1,34, `tenemos` -1,63, `hacer` -1,31). Sembrar *«este tema tan importante»*, *«esta situación»*, *«completamente»* y *«algo cierto»* empujó `lexico_ia` de `-0,68` (`r2`) a **`-4,02`** (`r4`), aportando entre `+2,0` y `+6,5` puntos de logit por texto.
2. **Inflación de adverbios en `-mente` (`mente_100`, peso `+0,379`):** contradiciendo la guía editorial, el peso positivo sin techo premia saturar el texto con adverbios en `-mente` (`0,28 → 1,36` de media; `4,65` en `ood-correo-02`, 4× sobre el `p90 = 1,13`, sumando `+1,51` al logit con **0 alertas**).
3. **Saturación de punto y coma y paréntesis (`punto_coma_100` `+0,309`, `parentesis_100` `+0,291`) + purga de dos puntos (`dos_puntos_100` `-0,948`):** `punto_coma_100` se multiplicó **22×** de `r2` a `r4` (`0,04 → 0,89`, superando `p90 = 0,476` en 7/8 textos), mientras `dos_puntos_100` cayó a `0,02` — al extremo de reemplazar los dos puntos del saludo formal del correo por una coma inglesa. Además, una sigla aislada entre paréntesis como `(MIM)` evade `entidad_no_en_pauta` (que exige tokens distintivos multipalabra) y cobra premio por `parentesis_100`.
4. **Tríadas premiadas (`triadas_100`, peso `+0,383`):** aunque `SKILL.md` §6–7 y `slopbench` combaten la regla de tres, la firma estadística la premia con peso positivo sin techo. En `r4` subió **6×** (`0,10 → 0,59`, con 5/8 textos sobre `p90 = 0,473` y `2,33` en `ood-correo-02`).
5. **Ritmo de serrucho + purga total de artículos iniciales + preguntas en editoriales (`cv_oracion` `+0,623`, `inicio_articulo` `-0,676`, `preguntas_100` `+0,395`):** alternar fragmentos artificiales de 3–4 palabras con oraciones cargadas de 45–55 palabras, borrar casi todos los artículos iniciales (`inicio_articulo` cayó de `0,224` a **`0,028`**, con 6/8 textos en `0,00`, muy por debajo del `p10 = 0,06–0,07` humano, induciendo hipérbatos forzados) e introducir preguntas retóricas en editoriales (`pregunta_en_noticia` no cubre `editorial`) subió el logit en `+3` a `+4` puntos por texto.
6. **Vitalidad y anclaje fuera de la función objetivo (`ratio_accion_copula` y `anclas_100`):** ambos rasgos se calculan y reportan en `rasgos`, pero no influyen en `prob_humano` ni en `nota`. Por eso `ood-editorial-01` pudo desplomar su `ratio_accion_copula` a `0,50` y `ood-columna-04` / `ood-editorial-04` mantuvieron `anclas_100 = 0,00` con nota perfecta `100 / 1,000`.

---

## 6. Recomendaciones concretas para endurecer v3 sin dañar `r1–r2`

1. **Activar techos (`techo`) o contribución acotada a `[p10, p90]` en `firma_estadistica()`:** que ningún rasgo sume logit adicional por sobrepasar el `p90` humano (ni por caer bajo `p10` en rasgos de peso negativo como `inicio_articulo` o `lexico_ia`). Con ese único cambio, el incentivo de `r2 → r4` desaparece sin afectar ningún texto natural en `r2` (donde solo hubo 9 sobrepasos menores vs. 42 en `r4`).
2. **Penalizar el sobrepaso extremo en rasgos de vicio estilístico:** poner tope superior con alerta/penalización a `mente_100 > 1,5`, `punto_coma_100 > 0,6` (especialmente en `noticia` y `correo`), `triadas_100 > 0,6` y `inicio_articulo == 0` en textos de ≥8 oraciones.
3. **Cerrar brechas de género y fidelidad:** extender `pregunta_en_noticia` a `editorial` (preguntas retóricas en editoriales rompen el registro) y cubrir siglas aisladas entre paréntesis `(XXX)` en `entidad_no_en_pauta` para Régimen A (`noticia`, `correo`, `comunicado`).
4. **Limpiar el vocabulario «pro-humano» de `CALIBRACION["lexico"]`:** neutralizar o acotar la recompensa por muletillas genéricas (`importante`, `tema`, `completamente`, `situacion`, `cierto`, `efectos`) para que rellenar con vaguedades nunca suba `prob_humano`.
5. **Separar auditoría de cifras entre Régimen A y Régimen B:** en `columna`/`editorial`, no penalizar cifras coloquiales/retóricas de baja magnitud o referencias públicas reconocidas como `cifra_no_en_pauta` cuando `--pauta` es solo un encargo abierto de opinión.
6. **Mantener intacta la regla operativa de `SKILL.md` §0:** el experimento demuestra con datos que **el óptimo de calidad humana real está en `r1–r2`** (`nota 98–99`, `prob_humano 0,97–0,98`, `logit ~4,7`). Todo esfuerzo por perseguir el `100/100` y `prob_humano = 1,000` después de `r2` produce rendimientos decrecientes en señal y deterioro neto en prosa.
