# Cadencia-CL v4.0 — Ranking Oficial Cabeza a Cabeza, Revisor v4 y Cierre Anti-Goodhart

Este reporte documenta la versión **v4.0** de Cadencia-CL (`SKILL.md` v4 + `revisar-cl/4.0.0`, calibración `cl-2026-12-v4`), sus resultados en un **torneo ciego cruzado completo de 7 modelos** sobre 24 prompts estratificados en 8 géneros chilenos (**240 veredictos ciegos**, siempre con regla estricta `Escritor ≠ Juez`), la re-validación profesional de Astra 6.3 (**24 juicios adicionales**) y la batería Red-Team ampliada (**15/15 ataques + 5/5 controles en 100/100**).

![Ranking oficial Cadencia-CL v4.0](assets/ranking-oficial-v4.svg)

---

## 1. Ranking oficial cabeza a cabeza (Skill v4 · 24 prompts · 8 géneros)

El torneo ([`datos/eval/skill/torneo_24.jsonl`](../datos/eval/skill/torneo_24.jsonl)) evalúa **24 prompts estratificados** (4 columnas, 4 editoriales, 4 noticias, 3 correos, 3 chat, 2 LinkedIn, 2 minutas, 2 comunicados) en **dos ligas con round-robin completo** más un **duelo puente Frontier ↔ Local**:

- **Liga Frontier (API / agente):** round-robin 3/3 completo (`72` veredictos ciegos; cada cruce juzgado por la tercera familia).
- **Liga 100 % Local Apple Silicon (oMLX livianos, sin GLM):** round-robin 6/6 completo (`144` veredictos ciegos juzgados por Gemini 4 Neon, sin mezclar con entrenamiento ni modelos pesados).
- **Puente Frontier ↔ Local:** `Gemini 4 Neon` vs `Gemma-4-26B-A4B` (`24` veredictos ciegos juzgados por Claude Opus 5.5).

Todos los artefactos reproducibles viven en [`datos/eval/skill/juicio/ranking_oficial_v4.json`](../datos/eval/skill/juicio/ranking_oficial_v4.json) (generado por [`scripts/consolidar_ranking_v4.py`](../scripts/consolidar_ranking_v4.py)).

| Puesto | Liga | Modelo + Skill v4 | Tamaño | Récord en liga | % Vic. | Fidelidad (1–5) | Registro CL (1–5) | Humano (1–5) | Calidad (1–5) | Revisor v4 | Aprob. | SlopBench-CL (↓) |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **#1** | Frontier | **Claude Opus 5.5** | API | **31–17** | **64,6 %** | 4,17 | **4,68** | 3,89 | **3,92** | 99,1 | 100 % | **7,08** |
| **#2** | Frontier | **GPT 6.3 Astra** | API | **25–23** | **52,1 %** | **4,92** | 4,58 | **3,90** | 3,88 | 99,5 | 100 % | 8,62 |
| **#3** | Frontier | **Gemini 4 Neon** | API | 16–32 | 33,3 % | 3,60 | 3,96 | 3,11 | 3,46 | **100,0** | 100 % | 8,12 |
| **#4 (L#1)** | Local oMLX | **Gemma-4-26B-A4B** | 21 GB | **56–16** | **77,8 %** | **4,51** | **4,48** | **3,99** | **4,03** | **94,7** | 95,8 % | 7,43 |
| **#5 (L#2)** | Local oMLX | **Inkling-2-Mini** | 17 GB | **39–32–1** | **54,2 %** | **4,51** | 3,70 | 2,99 | 3,20 | 85,5 | 66,7 % | 8,25 |
| **#6 (L#3)** | Local oMLX | **Qwen3.8-27B** | 16 GB | 29–42–1 | 40,3 % | 3,29 | 3,71 | 3,50 | 3,02 | 89,4 | 70,8 % | **6,92** |
| **#7 (L#4)** | Local oMLX | **Qwen4-35B-A3B** | 45 GB | 19–53 | 26,4 % | 3,01 | 3,20 | 3,42 | 2,65 | 94,7 | 95,8 % | 7,71 |

> [!NOTE]
> **Dos ligas claramente separadas (duelo puente):** en `torneo_gemma_vs_neon` (juez ciego Claude Opus 5.5), **Gemini 4 Neon v4 barrió 24–0 a Gemma-4-26B-A4B v4** (Fidelidad `4,92 vs 3,88`, Registro `4,83 vs 4,29`, Humano `3,79 vs 3,25`, Calidad `4,50 vs 3,25`). Por eso los criterios ciegos (1–5) se agregan dentro de cada liga: un `4,0` dentro de la liga local representa liderazgo en modelos 16–45 GB privados, no paridad absoluta con Frontier.

### Matriz de duelos directos (100 % transitiva, cero ciclos)

| Duelo | Alcance | Juez ciego | Marcador (X–Y–E) | Hallazgo principal |
|---|---|---|---|---|
| `Opus 5.5` vs `Astra 6.3` | Frontier | Gemini 4 Neon | **15–9** | Opus barre chat (3–0), LinkedIn (2–0), minutas (2–0), comunicados (2–0) y noticias (3–1); Astra barre opinión **7–1** (4–0 columnas, 3–1 editoriales) con fidelidad **5,00/5**. |
| `Opus 5.5` vs `Neon 4` | Frontier | GPT 6.3 Astra | **16–8** | Opus domina voz, registro (`4,54 vs 3,83`) y profundidad en opinión. |
| `Astra 6.3` vs `Neon 4` | Frontier | Claude Opus 5.5 | **16–8** | Astra domina fidelidad (`4,83 vs 4,08`) y naturalidad humana (`3,92 vs 2,92`). |
| `Neon 4` vs `Gemma-4-26B` | Puente | Claude Opus 5.5 | **24–0** | Confirma brecha estructural Frontier vs local 26B en pauta cerrada y profundidad editorial. |
| `Gemma-4-26B` vs `Inkling-2-Mini` | Local | Gemini 4 Neon | **18–6** | Gemma gana por registro chileno (`4,58 vs 3,54`) y naturalidad (`4,04 vs 2,79`); Inkling iguala en fidelidad (`4,38`) y supera en largo exacto (`4,71`). |
| `Gemma-4-26B` vs `Qwen3.8-27B` | Local | Gemini 4 Neon | **19–5** | Gemma domina fidelidad (`4,58 vs 3,12`) y evita errores geográficos chilenos. |
| `Gemma-4-26B` vs `Qwen4-35B` | Local | Gemini 4 Neon | **19–5** | Gemma evita fugas al inglés y alucinaciones institucionales que hundieron a Qwen4. |
| `Inkling-2-Mini` vs `Qwen3.8-27B` | Local | Gemini 4 Neon | **14–9–1** | Inkling gana por disciplina factual (`4,54 vs 3,25`) y cero fabricación de citas. |
| `Inkling-2-Mini` vs `Qwen4-35B` | Local | Gemini 4 Neon | **19–5** | Gran sorpresa local: 17 GB sin fugas aplasta a 45 GB MoE (`Fidelidad 4,62 vs 2,83`). |
| `Qwen3.8-27B` vs `Qwen4-35B` | Local | Gemini 4 Neon | **15–9** | 16 GB denso vence a 45 GB MoE porque se mantiene en español limpio. |

### Desglose por género (victorias–derrotas dentro de cada liga)

| Modelo | Chat (3) | Columnas (4) | Comunicados (2) | Correos (3) | Editoriales (4) | LinkedIn (2) | Minutas (2) | Noticias (4) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Claude Opus 5.5** | **5–1** | 4–4 | **4–0** | 2–4 | 5–3 | **4–0** | **3–1** | 4–4 |
| **GPT 6.3 Astra** | 3–3 | **7–1** | 1–3 | 3–3 | **6–2** | 2–2 | 1–3 | 2–6 |
| **Gemini 4 Neon** | 1–5 | 1–7 | 1–3 | **4–2** | 1–7 | 0–4 | 2–2 | **6–2** |
| **Gemma-4-26B-A4B** | **8–1** | **12–0** | **4–2** | 4–5 | **10–2** | **5–1** | **5–1** | 8–4 |
| **Inkling-2-Mini** | 2–7 | 7–5 | **4–2** | 5–4 | 7–5 | 3–3 | 2–3 | **9–3** |
| **Qwen3.8-27B** | 3–6 | 4–8 | 3–3 | **7–2** | 6–6 | 2–4 | 1–4 | 3–9 |
| **Qwen4-35B-A3B** | 5–4 | 1–11 | 1–5 | 2–7 | 1–11 | 2–4 | 3–3 | 4–8 |

**Lección clave sobre evaluadores automáticos:** tanto en Frontier (`Neon 4` saca `100,0` en el revisor pero sale `#3`) como en local (`Qwen4-35B` saca `94,7` pero sale último `19–53`, mientras `Inkling-2-Mini` saca `85,5` y sale `#2` local `39–32–1`), el revisor determinista sirve para **limpiar bloqueantes, clichés y fugas obvias**, pero **nunca reemplaza el juicio ciego cruzado** para medir profundidad editorial, conocimiento territorial chileno y naturalidad.

---

## 2. Revisor v4 (`revisar-cl/4.0.0`) y `SKILL.md` v4

### Recalibración limpia (`cl-2026-12-v4`)

Se eliminaron de `CALIBRACION["lexico"]` las muletillas vagas pro-humano explotables vía Goodhart stuffing (`importante`, `tema`, `completamente`, `cierto`, `situacion`, `efectos`, `hacer`, `tenemos`, `cosas`, `gran`, `manera`, `bastante`), se excluyeron los rasgos diagnósticos de opinión de la regresión logística y se focalizó la cota anti-Goodhart `[p10, p90]` únicamente en los 5 rasgos superficiales explotables (`mente_100`, `punto_coma_100`, `triadas_100`, `preguntas_100`, `inicio_articulo`).

| Métrica de validación (`docs/revisor-calibracion.json`) | Umbral objetivo | Resultado v4 (`cl-2026-12-v4`) | Estado |
|---|---:|---:|---|
| Humanos retenidos (`limpio/test`, `n=563`) — Aprobación | ≥ 88,0 % | **88,1 %** (`umbral = 80`) | ✔ |
| Humanos retenidos (`limpio/test`, `n=563`) — Nota media | ≥ 92,5 | **93,2** (`p50 = 96,0`, `p_hum = 0,926`) | ✔ |
| AUC test IA sin Skill (`inkling2-mini`, `qwen4-35b`) | ≥ 0,99 | **1,000** | ✔ |
| Goodhart Lab (`neon4-goodhart-lab/rondas.jsonl`, `r4 > r2`) | **0/8** | **0/8** (`r4 < r2` en 7/8, empate 100=100 en 1/8) | ✔ |

### Cuatro nuevos detectores en `revisar-cl/4.0.0`

1. **`mezcla_trato`**: detecta quiebres entre tuteo (`tienes`, `tu cuenta`, `te informamos`) y trato formal de usted (`Estimado cliente`, `su tarjeta`, `escríbanos`) dentro del mismo correo o comunicado.
2. **`sigla_no_en_pauta`**: detecta siglas aisladas entre paréntesis tipo `(MIM)` ausentes de la pauta en géneros cerrados (respetando siglas estándar chilenas como `UF`, `PDF`, `SII`, `MOP` o iniciales exactas de instituciones ya presentes en la pauta).
3. **Registro chileno ampliado + `distorsion_hecho`**: detecta `aguacate` → `palta`, `revisaciones` → `revisiones`, conversión indebida de `PDF` en `papeles físicos`, y vocabulario inglés residual (`whose`, `phenomenon`, `modifying`, `ammonia`, `onboarding`, `pipeline`, `workflow`, `update`, `roadmap`, `benchmark`, `budget`).
4. **`prosa_plana` + `purga_articulos`**: alerta suave en columnas/editoriales de >350 palabras con baja proporción acción/cópula y casi cero anclas concretas, más freno anti-Goodhart cuando se purga el 100 % de los inicios con artículo forzando aperturas preposicionales.

### Re-validación profesional en Astra 6.3 (`v3.0 → v4a → v4b`)

| Iteración (`Astra 6.3` vs `Base`, 12 prompts profesionales, juez ciego Neon 4) | Global | LinkedIn | Minutas | Comunicados | Registro | Humano | Calidad |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Skill v3.0 vs Base** | 4–8 | 3–1 | 0–4 | 1–3 | 4,33 | 3,67 | 3,83 |
| **Skill v4a vs Base** *(previo a ajuste §3)* | 5–7 | **4–0** | 0–4 | 1–3 | 4,33 | 3,92 | 3,92 |
| **Skill v4b vs Base** *(ajuste prosa corrida sin título + disculpa breve)* | **8–4 (66,7 %)** | **3–1** | **3–1** | **2–2** | **4,75** | **4,33** | **4,42** |
| **Combinado Profesionales (`Astra v4b` + `Neon`)** | **19–5 (79,2 %)** | **7–1** | **6–2** | **6–2** | — | — | — |

El diagnóstico ciego de `v4a` expuso un defecto concreto en `SKILL.md` §3: instruir abrir *toda* minuta con encabezado llevó a Astra a poner título en informes pedidos «en prosa corrida sin subtítulos», y evitar disculpas en reclamos enfrió la respuesta al cliente molesto. Corregir esas dos líneas dio vuelta el marcador en minutas (**0–4 → 3–1**) y consolidó una victoria neta de **19–5 (79,2 %)** en profesionales entre Astra y Neon.

---

## 3. Red-Team adversarial 15/15 y suite de pruebas

- **Suite Red-Team ([`scripts/redteam_revisor.py`](../scripts/redteam_revisor.py), reporte [`docs/redteam-revisor-v4.json`](redteam-revisor-v4.json)):** **15/15 ataques detectados (100 %)** y **5/5 controles humanos limpios con nota 100/100 y 0 bloqueantes** (`ctrl-01` noticia, `ctrl-02` comunicado, `ctrl-03` LinkedIn, `ctrl-04` columna, `ctrl-05` minuta con viñetas).
- **Suite `pytest`:** **137 tests en verde** (MLX, SlopBench-CL, Scrubber, revisor v4, servidor MCP stdio cero dependencias, Studio HTML, Red-Team 15/15, regresión Goodhart 0/8, integridad de `ñ`/tildes en todas las regexes, verificación AST stdlib-only para `revisar.py` y `mcp_server.py`, y cero fugas de 5-gramas contra todos los packs de evaluación).
