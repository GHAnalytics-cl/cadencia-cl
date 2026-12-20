# Cadencia-CL v5.0 — Corpus Pre-2024 de 25 Medios, Benchmark v5, Revisor v5 y Validación Final Opus 5.5

Este reporte documenta la versión **v5.0** de Cadencia-CL (`SKILL.md` v5.0 + `revisar-cl/5.0.0`, calibración `cl-2026-12-v5`), construida sobre cuatro pilares ejecutados de principio a fin:

1. **Expansión del corpus estrictamente pre-2024 (`11 → 25` medios chilenos):** `41.583` artículos crudos → **`30.262` textos limpios y deduplicados** (`27.028` estrictamente `pre_2022_11` + `3.234` de `2022_11` a `2023_12`, con `0` solapamientos entre `train=27.236`, `valid=1.513` y `test=1.513`).
2. **Benchmark v5 de tres pistas (`Track A / B / C`):** `40` prompts en `11` géneros (incorporando reportajes/crónicas, reescrituras, noticias ricas multi-fuente, columnas complejas, JSON estricto, minuta en prosa y comunicado de crisis), paridad humana ciega contra `20` artículos chilenos pre-2022 reales sin editar, métricas anti-plantilla/distancia distribucional y doble juicio ciego con significancia estadística.
3. **Reentrenamiento del revisor (`revisar-cl/5.0.0`) y tuning iterativo de `SKILL.md` sobre modelos locales oMLX:** recalibrado sobre `25` medios (`1.513` humanos en test) y `733` textos pareados de `4` familias locales; afinado en iteraciones masivas locales (`Gemma-4-26B` y `Qwen3.8-27B`) sin usar Claude para ajustar reglas.
4. **Validación final ciega con `Claude Opus 5.5` (prueba final) + detector externo independiente (`Fast-DetectGPT`):** **`56–22–2` (`71,8 %`, `p = 0,0001`)** a favor de Skill v5.0 sobre Skill v4 en `80` veredictos ciegos cruzados (`GPT 6.3 Astra` + `Gemini 4 Neon`), respaldado por un salto de **`68,4 % → 80,6 % (+12,2 pp)`** en `Fast-DetectGPT` (umbral P90 humano chileno).

![Resultados Cadencia-CL v5.0](assets/skill-v5-resultados.svg)

---

## 1. Expansión del corpus estrictamente pre-2024 (`11 → 25` medios chilenos)

Se auditaron y añadieron **14 nuevos medios chilenos** en [`src/cadencia_cl/recolector.py`](../src/cadencia_cl/recolector.py) (filtrados estrictamente a fecha `< 2024-01-01`), ampliando la diversidad regional, literaria, cultural y de crónica/reportaje frente a los 11 medios originales de prensa/think tanks:

- **Prensa regional (6):** *El Rancagüino* (`elrancaguino`), *El Observador* de Quillota (`elobservador`), *La Prensa Austral* de Punta Arenas (`laprensaaustral`), *La Discusión* de Chillán (`ladiscusion`), *Diario de Antofagasta* (`diarioantofagasta`) y *El Regionalista* (`elregionalista`).
- **Crónica, cultura, ensayo y periodismo narrativo (5):** *Revista Santiago* (`revistasantiago`), *Puroperiodismo* (`puroperiodismo`), *Revista Mensaje* (`mensaje`), *Ojo en Tinta* (`ojoentinta`) y *Revista Hiedra* (`revistahiedra`).
- **Prensa independiente y opinión plural (3):** *El Periodista* (`elperiodista`), *El Clarín* (`elclarin`) y *Fundación para el Progreso* (`fppchile`).

El limpiador ([`src/cadencia_cl/scrubber.py`](../src/cadencia_cl/scrubber.py)) se amplió para depurar shortcodes WordPress/WPBakery (`[vc_...]`), avisos de descarga PDF y clasificar `reportaje` / `crónica` como subgénero propio (`reportaje`). El manifiesto de recolección actualizado vive en [`datos/manifiesto_recoleccion.json`](../datos/manifiesto_recoleccion.json) y la radiografía estilométrica completa sobre **`26.980` artículos `pre_2022_11`** en [`docs/radiografia-corpus-cl.json`](radiografia-corpus-cl.json).

### Anatomía empírica actualizada por subgénero (`n = 26.980` pre-2022-11, 25 medios)

| Subgénero | `n` | Palabras | Burstiness CV (`cv_oracion`) | Oraciones / párrafo | Nominalizaciones / 100 | Acción / cópula | Anclas / 100 | MATTR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`noticia`** | 13.376 | 487 | 0,526 | 1,72 | 4,63 | **1,62** | 2,51 | 0,792 |
| **`columna`** | 10.363 | 628 | 0,547 | 3,06 | 4,81 | 0,89 | 1,19 | **0,805** |
| **`ensayo`** | 1.597 | 781 | **0,615** | 3,08 | 4,22 | 0,86 | 2,59 | 0,804 |
| **`editorial`** | 1.305 | 443 | 0,531 | 2,18 | 5,00 | 1,25 | 2,23 | 0,796 |
| **`reportaje`** *(nuevo)* | 339 | 588 | 0,516 | 2,01 | **4,00** | 1,06 | **5,21** | 0,783 |

**Dos hallazgos directos de los 14 medios nuevos:**
1. **El periodismo narrativo y cultural reduce casi a la mitad la nominalización:** *Ojo en Tinta* (`3,19`), *Revista Santiago* (`3,57`) y *Puroperiodismo* (`3,93`) duplican la ligereza verbal frente a think tanks/universidades (`fen_uah 6,35`, `espaciopublico 5,89`) y prosa LLM típica (`6,05`), con la mayor variación rítmica del corpus (*CIPER* `0,704`, *Ojo en Tinta* `0,669`, *Hiedra* `0,666`, *Puroperiodismo* `0,626`).
2. **La prensa regional dispara el ratio acción/cópula y la brevedad de párrafo:** *Diario de Antofagasta* (`2,11`), *El Observador* (`1,80`), *La Discusión* (`1,65`) y *La Prensa Austral* (`1,57`) consolidan un estándar noticioso de `1,72` oraciones por párrafo.

---

## 2. Benchmark v5 (3 pistas: Cobertura, Paridad Humana y Anti-Plantilla)

El benchmark anterior (`torneo_24.jsonl`) tenía techo de saturación en el revisor (`99–100` en Frontier), carecía de reportajes/crónicas y de reescrituras, no comparaba directamente contra artículos humanos pre-2022 ni reportaba significancia estadística. Benchmark v5 introduce tres pistas complementarias:

- **Track A — [`datos/eval/skill/bench_v5_40.jsonl`](../datos/eval/skill/bench_v5_40.jsonl)** (`40` prompts, `11` géneros, construido con [`scripts/construir_bench_v5.py`](../scripts/construir_bench_v5.py)): conserva los `24` prompts de `torneo_24.jsonl` para continuidad histórica y añade **`16` encargos difíciles nuevos**: `4` reportajes/crónicas con pauta rica, `4` reescrituras reales (de informe burocrático, correo confuso, prensa en registro peninsular y borrador corporativo), `2` noticias ricas multi-fuente, `2` columnas complejas (ironía controlada + regulación), `2` salidas JSON estrictas con conteo exacto, `1` minuta en prosa corrida sin viñetas y `1` comunicado de crisis. Verificado con **0 fugas de 5-gramas** frente a `SKILL.md` y `100 %` de `hechos_obligatorios` presentes en el prompt.
- **Track B — Paridad Humana + Turing (`20` artículos chilenos `pre_2022_11` reales):** construido con [`scripts/construir_bench_humano.py`](../scripts/construir_bench_humano.py) desde `limpio/test.jsonl` (13 medios distintos: `5` noticias, `5` columnas, `5` editoriales, `5` reportajes). Los textos humanos originales permanecen en `datos/calibracion/` (ignorado por Git) y los prompts sintetizados obligan al modelo a redactar desde la misma pauta factual para evaluación ciega A/B + pregunta forzada de Turing (`cual_parece_ia`).
- **Track C — Evaluador estructural + Rigor estadístico ([`scripts/bench_v5.py`](../scripts/bench_v5.py) y [`scripts/juicio_ciego_ab.py`](../scripts/juicio_ciego_ab.py)):** mide plantillas inducidas por la propia Skill (`este_diario`, `objecion_molde`, `cierre_mientras`, `eco_consigna`), tautología entre párrafos de noticias, repetición de 4-gramas entre textos, distancia Z media al corpus chileno de 25 medios, p-valor binomial exacto de dos colas, intervalo de confianza Wilson 95 %, sesgo de posición `A/B` y consolidación multi-juez (`consolidar`).

---

## 3. Revisor v5 (`revisar-cl/5.0.0`) y Red-Team 22/22

Al auditar las salidas v4 contra `27.028` textos chilenos `pre_2022_11`, apareció el hallazgo más rentable del ciclo: **las macro-plantillas inducidas por la propia Skill v4**.

| Plantilla detectada en Opus 5.5 + Skill v4 | Frecuencia en prensa chilena pre-2022 | Frecuencia en Opus 5.5 v4 | Frecuencia en Opus 5.5 v5.0 |
|---|---:|---:|---:|
| *«Este diario cree/sostiene/plantea que…»* (editoriales) | **0,00 %** *(0 / 1.310)* | **100,0 %** *(4 / 4)* | **0,0 %** *(0 / 4)* |
| *«La objeción más seria / Se dirá que…»* (opinión) | **0,03 %** *(4 / 11.674)* | **80,0 %** | **0,0 %** |
| *«Mientras eso no ocurra, … va a seguir…»* (cierres) | **0,03 %** | **40,0 %** | **0,0 %** |
| **Total flags de plantilla (40 prompts)** | — | **17** | **0 (-100 %)** |

### Cambios en [`skills/escritura-chilena-humana/scripts/revisar.py`](../skills/escritura-chilena-humana/scripts/revisar.py) (`revisar-cl/5.0.0`)

- **Recalibración `cl-2026-12-v5` ([`docs/revisor-calibracion.json`](revisor-calibracion.json)):** entrenada con `25` medios y **`733` textos IA pareados de 4 familias locales** (`gemma4-26b`, `qwen4-35b`, `inkling2-mini`, `qwen38-27b`, generando `270` nuevos pares sobre los 14 medios añadidos vía [`scripts/preparar_calibracion_v5.py`](../scripts/preparar_calibracion_v5.py)). También se actualizaron todos los `PERFILES_GENERO` y se añadió el perfil nativo `reportaje` (`n=1.940` sumando reportajes y ensayos narrativos).
- **6 detectores de plantillas inducidas + `tautologia_parrafo`:** `este_diario_anunciado`, `objecion_molde`, `cierre_mientras_seguira`, `eco_consigna`, `debe_dejar_de_ser`, `en_la_misma_linea`, más detección de relleno tautológico (Jaccard léxico alto entre párrafos en noticias/reportajes con pauta).
- **5 correcciones de falsos positivos reales descubiertos en evaluación:** firma final en `genero="reescritura"` (antes disparaba `termina_cortado`), `"sin cifras inventadas"` en Régimen B (antes prohibía leyes reales como `Ley 20.585`), instrucciones de largo tipo `"390 palabras (±10%)"` en `hecho_omitido`, términos de `lexico_ia` pedidos textualmente en la pauta (p. ej. *«tutores de resiliencia»*) y chequeo de bucles campo por campo en modo JSON.
- **Depuración anti-Goodhart:** el recalibrado sobre 25 medios redujo naturalmente los pesos explotables heredados (`punto_coma_100: +0,717 → -0,043`; `mente_100: +0,745 → +0,122`) y filtró palabras en inglés y muletillas vagas del léxico estadístico.

| Validación del Revisor v5 (`cl-2026-12-v5`) | Resultado |
|---|---:|
| Humanos retenidos (`limpio/test`, `n = 1.513`, 25 medios) | Nota media **`92,2`** · `p50 = 96,0` · **`87,0 %`** aprob. (`umbral = 75`) |
| IA sin Skill en test (`inkling2`, `qwen4-35b`, `gemma4-26b-v5`, `qwen38-27b-v5`) | **`0,0 %` aprobados en las 4 familias** · AUC **`0,946–0,999`** |
| Anti-Goodhart Lab (`neon4-goodhart-lab`, `r4 > r2`) | **`0 / 8`** (`r4 < r2` en 7/8, empate `100=100` en 1/8) |
| Suite Red-Team adversarial v5 ([`docs/redteam-revisor-v5.json`](redteam-revisor-v5.json)) | **`22 / 22` ataques (100 %)** · **`7 / 7` controles humanos en `100/100`** |

---

## 4. Afinamiento iterativo de `SKILL.md` v5.0 con modelos locales (oMLX)

Siguiendo la separación estricta **tuning masivo en local (oMLX) → validación final en Claude Opus 5.5**, iteramos `SKILL.md` (`v4 → v5-rc1 → v5-rc2 → v5.0`) sobre `Gemma-4-26B-A4B` (`140+` generaciones en Track A y Track B) y verificamos transferencia cruzada en `Qwen3.8-27B` (todos reevaluados bajo el mismo `revisar-cl/5.0.0`):

### Evolución local en Apple Silicon (`revisar-cl/5.0.0` uniforme)

| Modelo local (oMLX) | Benchmark | Versión Skill | Nota rev. v5 (↑) | Aprobados % (↑) | Alertas fid. (↓) | SlopBench (↓) | Burstiness (↑) | Rep. 4-gr % (↓) | Borrador r0 nota (↑) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| **`Gemma-4-26B`** | Track A (40p) | `v4` | 86,60 | 70,0 % | 3 | 8,68 | 0,463 | 0,58 % | 76,65 |
| **`Gemma-4-26B`** | Track A (40p) | `v5-rc1` | 92,10 | 95,0 % | 0 | 8,45 | 0,451 | 0,51 % | 81,55 |
| **`Gemma-4-26B`** | Track A (40p) | `v5-rc2` | 91,83 | 90,0 % | 0 | **8,36** | 0,466 | **0,45 %** | 81,88 |
| **`Gemma-4-26B`** | Track A (40p) | **`v5.0 final`** | **91,05** *(+4,45)* | **87,5 %** *(+17,5 pp)* | **0** | **8,43** | **0,477** | 0,69 % | **82,15** *(+5,50)* |
| **`Qwen3.8-27B`** | 16 nuevos v5 | `v4` | 82,00 | 50,0 % | 0 *(1 en v4)* | **8,22** | 0,458 | 0,42 % | 72,63 |
| **`Qwen3.8-27B`** | 16 nuevos v5 | **`v5.0 final`** | **86,50** *(+4,50)* | **68,8 %** *(+18,8 pp)* | 1 *(0 en borrador)* | 8,31 | 0,450 | **0,16 %** *(-62 %)* | **78,50** *(+5,88)* |

**Saltos clave en los géneros nuevos locales:** en `Qwen3.8-27B`, `reportaje` saltó de **`62,25` (`0 %` aprob.) → `81,25` (`50 %` aprob., `+19,0` pts)** y el borrador *zero-shot* redujo bloqueantes de `43,8 % → 18,8 %` y alertas de fidelidad de `6 → 0`. En `Gemma-4-26B`, `Track B` *zero-shot* (`r0`, sin revisor) subió de `69,5` (`25 %` aprob.) en v4 a `76,0` (`50 %` aprob.) en v5-rc2.

### Qué cambió en [`skills/escritura-chilena-humana/SKILL.md`](../skills/escritura-chilena-humana/SKILL.md) (157 líneas, 0 fugas de 5-gramas)

1. **Supresión explícita de las macro-plantillas de v4:** eliminamos el bloque mecánico *«dedica un párrafo a la objeción más seria»*, la fórmula *«Este diario sostiene…»*, los cierres *«Mientras eso no ocurra… seguirá…»* y los ecos de consigna.
2. **Profundidad sin relleno ni plantillas (§1 y §3):** en opinión se pide sostener la extensión con un caso chileno concreto, un mecanismo verificable y su costo real (no con párrafos-relleno de objeción hipotética); en noticias con pauta breve (§0.5 y §3) se prioriza **entregar limpio antes que reciclar las mismas cifras tres veces**.
3. **Guía dedicada para `reportaje / crónica` y `reescritura` (§3):** escena de apertura desde los datos, atribución periodística chilena, respeto de citas textuales en reescrituras (con alternativa de estilo indirecto cuando la cita viene en otro dialecto) y separación estricta entre minuta con viñetas y minuta en prosa corrida.

---

## 5. Validación Final — `Claude Opus 5.5`: Skill v5.0 vs Skill v4 (Prueba Final)

### 5.1 Métricas objetivas + Detector externo independiente (`Fast-DetectGPT`, 40 prompts)

| Métrica (`Claude Opus 5.5` · 40 prompts · 11 géneros) | Skill v4 | Skill v5.0 | Delta |
|---|---:|---:|---:|
| **Nota Revisor v5** (↑) | 96,98 | **98,83** | **+1,85** |
| **SlopBench-CL** (↓) | 6,98 | **5,65** | **-1,33** *(récord histórico)* |
| **IA-ismos / 1.000 palabras** (↓) | 0,166 | **0,000** | **-100 % (CERO en 40 textos)** |
| **Burstiness CV** (↑, ref. prensa CL `0,53–0,55`) | 0,542 | **0,574** | **+0,032** |
| **Flags de plantilla inducida** (↓) | 17 | **0** | **-17 (-100 %)** |
| **Tautología intra-noticia** (↓) | 0,188 | **0,063** | **-66 %** |
| **Repetición de 4-gramas entre textos** (↓) | 0,39 % | **0,20 %** | **-49 %** |
| **Distancia Z al corpus chileno de 25 medios** (↓) | 0,638 | **0,629** | **-0,009** |
| **Cobertura de hechos / Alertas de fidelidad** | `1,000` / `0` | **`1,000` / `0`** | Empate perfecto |
| **Fast-DetectGPT (`Qwen2.5-7B-8bit`, media ↓)** *(humano CL: `-0,084`)* | `+0,487` | **`+0,424`** | **-0,063 (más humano)** |
| **Fast-DetectGPT · Pasa P90 humano CL (`≤ +1,169`)** (↑) | 68,4 % | **80,6 %** | **+12,2 pp** |

> [!NOTE]
> El único indicador automático donde v4 quedó arriba fue `aprobados_pct` (`100 % → 90 %`, `bloqueantes 0 % → 10 %`): en las 4 noticias heredadas con pauta ultraescasa (`ood-noticia-01/03/04/08`), Opus v5 obedeció la regla §0.5 y entregó notas limpias de `125–180` palabras en vez de repetir los mismos hechos tres veces para llegar al mínimo de `220–260`. En el juicio ciego, **Opus v5 barrió esas 4 noticias `8–0` entre ambos jueces** (`4–0` en Astra y `4–0` en Neon).

### 5.2 Doble juicio ciego cruzado (`80` veredictos · `Escritor ≠ Juez`)

Dos jueces de familias completamente distintas a Anthropic evaluaron a ciegas los `40` pares (`Opus 5.5 v4` vs `Opus 5.5 v5.0`) con semillas independientes (`701` y `702`), sin acceso a claves ni veredictos previos ([`bench5_opus_v4_vs_v5_doble_resultado.json`](../datos/eval/skill/juicio/bench5_opus_v4_vs_v5_doble_resultado.json)):

| Juez ciego (otra familia) | Victorias v5.0 | Victorias v4 | Empates | % v5 decididos | IC 95 % Wilson | `p` binomial exacto | Sesgo pos. A/B | Humano (`v4→v5`) | Calidad (`v4→v5`) | Registro (`v4→v5`) |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| **`GPT 6.3 Astra`** *(seed 701)* | **27** | 12 | 1 | **69,2 %** | `[53,6 %, 81,4 %]` | **`0,0237`** | 25 / 14 | `3,52 → 4,20` *(+0,68)* | `3,40 → 3,92` *(+0,52)* | `4,40 → 4,55` |
| **`Gemini 4 Neon`** *(seed 702)* | **29** | 10 | 1 | **74,4 %** | `[58,9 %, 85,4 %]` | **`0,0034`** | **20 / 19** | `3,92 → 4,80` *(+0,88)* | `4,00 → 4,65` *(+0,65)* | `4,72 → 4,97` |
| **Consenso combinado (`80` juicios)** | **56** | **22** | **2** | **71,8 %** | **`[61,0 %, 80,6 %]`** | **`0,0001`** | 45 / 33 | **`3,72 → 4,50` (+0,78)** | **`3,70 → 4,29` (+0,59)** | **`4,56 → 4,76` (+0,20)** |

### 5.3 Desglose por género (`80` veredictos ciegos · `v5 – v4 – empate`)

| Género | Juicios | Astra 6.3 | Neon 4 | Consenso combinado | Lectura editorial |
|---|---:|---:|---:|---:|---|
| **`columna`** | 12 | **5–1** | **6–0** | **11–1 (91,7 %)** | Mayor salto del ciclo: desaparecen objeciones de molde y cierres *«mientras… seguirá»*. |
| **`noticia`** | 12 | **5–1** | **6–0** | **11–1 (91,7 %)** | Eliminar el relleno tautológico venció `8–0` en las 4 noticias breves y `3–1` en las ricas. |
| **`linkedin`** | 4 | **2–0** | **2–0** | **4–0 (100 %)** | Consenso unánime: tono más seco y concreto. |
| **`minuta`** | 6 | **3–0** | **2–1** | **5–1 (83,3 %)** | Incluye victoria en la nueva minuta en prosa corrida sin viñetas. |
| **`chat`** | 6 | **3–0** | 1–2 | **4–2 (66,7 %)** | Más directo y útil; sin suposiciones innecesarias. |
| **`editorial`** | 8 | 1–3 | **4–0** | **5–3 (62,5 %)** | Tensión instructiva: Neon premia eliminar *«Este diario sostiene»* (`4–0`), Astra penaliza 3 sobreafirmaciones factuales en v5. |
| **`reportaje`** | 8 | 2–2 | **3–1** | **5–3 (62,5 %)** | Mejor ritmo y entradas con escena concreta en v5. |
| **`reescritura`** | 8 | 2–2 | **3–1** | **5–3 (62,5 %)** | Mejor limpieza de burocracia; ambos aún dudan al tratar citas en dialecto peninsular. |
| **`correo`** | 6 | **3–0** | 0–3 | **3–3 (50,0 %)** | Diferencia pura de preferencia entre brevedad directa (Astra) y suavidad formal (Neon). |
| **`formato` (JSON)** | 4 | 0–1–1 | 1–0–1 | **1–1–2 (50,0 %)** | Ambos 100 % JSON válido y `n_palabras` exacto. |
| **`comunicado`** | 6 | 1–2 | 1–2 | **2–4 (33,3 %)** | Único punto débil relativo de v5: en 2 avisos operativos v4 fue ligeramente más conciso. |

> [!NOTE]
> **Transparencia sobre acuerdo inter-juez (`57,5 %`, `κ = 0,023`):** ambos jueces coinciden abrumadoramente en la dirección global (`69,2 %` y `74,4 %` para v5) y en los grandes géneros periodísticos (`columna 11–1`, `noticia 11–1`, `linkedin 4–0`, `minuta 5–1`), pero aplican rúbricas complementarias en casos límite: Astra es más estricto con inferencias factuales en opinión (`editorial 1–3`), mientras Neon castiga más las plantillas retóricas (`editorial 4–0`). El `κ` bajo refleja el fenómeno clásico de alta prevalencia (con tasas de victoria de `~72 %`, el acuerdo esperado por azar ya es `~59 %`) sumado a esa complementariedad de criterios en el 28 % de casos fronterizos.

---

## 6. Track B — Paridad Humana y Turing contra 20 artículos chilenos pre-2022

Se enfrentaron a ciegas las salidas de `Claude Opus 5.5` (`v4` y `v5.0`) contra los **20 artículos reales pre-2022 sin editar** de 13 medios chilenos (juez `GPT 6.3 Astra`, artefactos [`paridad_opus_v4_resultado.json`](../datos/eval/skill/juicio/paridad_opus_v4_resultado.json) y [`paridad_opus_v5_resultado.json`](../datos/eval/skill/juicio/paridad_opus_v5_resultado.json)):

| Evaluación vs Prensa CL pre-2022 (`20` artículos) | Victorias Opus | Paridad (`≥50%`) | Humano Opus (1–5) | Registro CL Opus (1–5) | Calidad Opus (1–5) | Evasión Turing forzado |
|---|---:|---:|---:|---:|---:|---:|
| **`Opus 5.5 + Skill v4` vs Humano pre-2022** | 14–6 | 70,0 % | 2,95 *(hum: 4,00)* | 4,00 *(hum: 3,45)* | 3,60 *(hum: 2,95)* | 5,0 % *(1/20)* |
| **`Opus 5.5 + Skill v5.0` vs Humano pre-2022** | 10–10 | 50,0 % | **3,15 (+0,20)** *(hum: 4,20)* | **4,30 (+0,30)** *(hum: 3,40)* | 3,55 *(hum: 3,50)* | 0,0 % *(0/20)* |

**Dos lecciones honestas de Track B para la próxima iteración (v5.1):**
1. **Naturalidad y registro subieron en v5 (`humano 2,95 → 3,15`, `registro 4,00 → 4,30`),** con empate exacto en columnas (`3–2`), noticias (`4–1`) y reportajes (`2–3`), pero **editorial cayó de `5–0` a `1–4`**: al relajar la voz institucional del diario, Opus v5 escribió `hum-editorial-01` en primera persona plural (asumiendo la voz de 147 firmantes de una carta) y cometió tres sobreafirmaciones factuales. Preservar la voz institucional limpia sin *«Este diario sostiene»* y exigir freno a inferencias en editoriales es el foco más claro para `v5.1`.
2. **Por qué el Turing forzado contra artículos scrapeados crudos queda en `0–5 %`:** los textos reales pre-2022 del corpus contienen erratas humanas (*«organizaciones púbicas»*), oraciones de 100 palabras, pies de foto o créditos residuales y anécdotas vividas fuera de pauta (`formato 3,25–3,75`), mientras Opus entrega prosa impecable y ceñida a pauta (`formato 4,55–4,70`). En una pregunta forzada *«¿cuál fue escrito por IA?»*, la limpieza extrema y la ausencia de anécdotas fuera de pauta delatan automáticamente al modelo, incluso cuando gana en calidad editorial (`14–6` / `10–10`) y supera el `80,6 %` en `Fast-DetectGPT`.

---

## 7. Pruebas automatizadas e instalación

- **Suite `pytest`:** **`141 passed`** (`tests/test_revisor.py`, `tests/test_mcp_y_studio.py`, `tests/test_scrubber.py`, `tests/test_slopbench.py`, `tests/test_dpo_loss.py`, `tests/test_gated_delta_chunk.py`), incluyendo cobertura para los 6 nuevos detectores de plantillas, `tautologia_parrafo`, perfil `reportaje`, las 5 regresiones reales corregidas, Red-Team `22/22`, Goodhart `0/8`, MCP `v5.0.0`, validez de `bench_v5_40.jsonl` y cero fugas de 5-gramas contra los 5 packs de evaluación.
- **Instalación local actualizada:** `python3 scripts/instalar_skill.py --todos` instaló `SKILL.md` v5.0 y `revisar-cl/5.0.0` en `~/.agents/skills`, `~/.claude/skills`, `~/.codex/skills` y `~/.cursor/skills` (resolviendo además un bug previo con symlinks en `instalar_en`).
