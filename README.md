<p align="center">
  <img src="docs/assets/hero-banner.svg" alt="Cadencia-CL: Fine-tuning Qwen3.5-9B vs Skill editorial para español chileno humano" width="100%" />
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/Licencia-Apache--2.0-0ea5e9?style=flat-square" alt="Apache-2.0" /></a>
  <img src="https://img.shields.io/badge/Apple%20Silicon-MLX%20%2B%20oMLX-10b981?style=flat-square" alt="Apple Silicon MLX + oMLX" />
  <img src="https://img.shields.io/badge/Modelo%20Base-Qwen3.5--9B%20BF16-6366f1?style=flat-square" alt="Qwen3.5-9B BF16" />
  <img src="https://img.shields.io/badge/Corpus-30.262%20prensa%20%2B%20353%20papers%20CL-f59e0b?style=flat-square" alt="30.262 prensa + 353 papers CL" />
  <a href="https://github.com/GHAnalytics-cl/cadencia-cl/actions/workflows/ci.yml"><img src="https://github.com/GHAnalytics-cl/cadencia-cl/actions/workflows/ci.yml/badge.svg?branch=main" alt="Pruebas en main" /></a>
  <img src="https://img.shields.io/badge/Red--Team-34%2F34%20%28100%25%29-10b981?style=flat-square" alt="Red-Team 34/34" />
  <img src="https://img.shields.io/badge/MCP-cadencia--mcp%20v8%20(stdlib)-38bdf8?style=flat-square" alt="MCP server stdlib" />
</p>

<p align="center">
  <a href="#resultados-visuales">Resultados</a> ·
  <a href="#conclusiones-clave">Conclusiones</a> ·
  <a href="#muestra-comparativa-de-prosa">Muestra comparativa</a> ·
  <a href="#hallazgos-de-ingeniería-mlx">Ingeniería MLX</a> ·
  <a href="#usar-la-skill-en-10-segundos">Usar la Skill</a> ·
  <a href="#reproducir-el-experimento">Reproducir</a>
</p>

---

**Cadencia-CL** es un experimento open-source sobre Apple Silicon (**MLX** y **oMLX**) inspirado en [Cadence-9B (New Measure)](https://newmeasure.ai/research/cadence-9b) para responder dos preguntas concretas sobre **prosa natural en español neutral de Chile**:

1. **Frente 1 — Fine-tuning local 9B (`v1 → v2 → v3`)**: ¿se puede entrenar `Qwen/Qwen3.5-9B` BF16 con prosa periodística chilena pre-IA (síntesis solo del lado del *input*, SFT LoRA + DPO contrastivo on-policy) para escribir como un humano chileno sin colapsar en bucles ni inventar datos?
2. **Frente 2 — Skill vs Fine-Tune**: ¿puede una Skill editorial dedicada ([`skills/escritura-chilena-humana/SKILL.md`](skills/escritura-chilena-humana/SKILL.md)) sobre modelos más grandes —locales en oMLX (`26B–35B`) o Frontier— igualar o superar al 9B fine-tuneado?

> [!NOTE]
> **Skill v8.3 · Detector H experimental.** La CLI, MCP y Studio muestran una señal local sobre las primeras 160 palabras cuando el motor está instalado. La nota, la aprobación y la firma anterior se conservan. [Instalación, resultados y límites](docs/detector-h.md).
>
> **Skill v8.2 · Papers.** El [revisor académico](skills/escritura-chilena-humana/references/paper.md) coteja autores, año y sufijo en una misma referencia de la pauta. Dos herramientas locales verifican límites numéricos y diferencias de proporciones. Consulta los [ejemplos, pruebas y límites](docs/skill-papers-v82.md).
>
> **Skill v8.1 · Guiones de video.** Convierte una [idea](skills/escritura-chilena-humana/references/guion.md) o unos [hechos reales](skills/escritura-chilena-humana/references/guion_real.md) en un guion listo para grabar. Cada caso tiene su guía, elegida en cinco rondas de comparación a ciegas ([resultados y límites](docs/skill-guion-resultados.md)).
>
> **Skill v8 · Fidelidad semántica.** El [módulo de reportajes de datos](skills/escritura-chilena-humana/references/reportaje_datos.md) incorpora controles por pieza y un cotejo documentado con las fuentes. El [informe de v8](docs/skill-v8-resultados.md) separa las alertas automáticas del juicio de un segundo lector. También está disponible el [piloto editorial de v7.1](docs/skill-v71-resultados.md).

> [!IMPORTANT]
> **Veredicto principal tras 3 iteraciones de entrenamiento, doble auditoría técnica/editorial y juicios ciegos cruzados:**
> - **Skill v6.1 Segmentada por Escenarios + Corpus Académico SciELO Chile + Benchmark v6 (`72` prompts, `revisar-cl/6.0.0`)** ([resultados v6.1](docs/skill-v6-escenarios-resultados.md) · [anatomía académica CL](docs/anatomia-prosa-academica-cl.md) · [radiografía papers JSON](docs/radiografia-papers-cl.json) · [Red-Team 34/34](docs/redteam-revisor-v6.json) · [Fast-DetectGPT v6](docs/fast-detectgpt-skill-v6.json)): refactorizamos la Skill en un **núcleo de 75 líneas + 8 módulos en [`skills/escritura-chilena-humana/references/`](skills/escritura-chilena-humana/references/)** (`noticia`, `reportaje`, `opinion`, `linkedin`, `x`, `paper`, `ejecutivo`, `conversacion`), reduciendo el contexto cargado en **`-46,7 %` a `-50,7 %`** (`21,5k → 10,6k` chars). Recolectamos **`353` artículos académicos chilenos pre-2023** (`1,77M` pal. + `229` abstracts de `11` revistas en `9` disciplinas) para calibrar empíricamente `PERFILES_GENERO["paper"]`, endurecimos `revisar-cl/6.0.0` (`x ≤280 chars`, auditor de `cita_inventada`/DOI, `paper_slop`, `x_slop`, `glosa_didactica`, `cierre_simetrico`; **Red-Team `34/34`**, **`11/11` controles limpios**, **`167 passed`**) y construimos **Benchmark v6** (`bench_v6_72.jsonl` = `core_v5` + `scenarios_v6_32`, **0 fugas de 5-gramas**, rúbricas ciegas por plataforma). Tras diagnosticar y corregir las regresiones de `v6.0`, **Skill v6.1 en Opus 5.5** invierte el doble juicio ciego cruzado (`64` veredictos Astra 6.3 + Neon 4) de **`24–40 → 40–24` (`62,5 %`, IC95 `[50,3 %, 73,3 %]`; Astra `24–8`, `75,0 %`, `p = 0,0070`)**, dominando **`comunicado 4–0`**, **`paper 12–4` (Astra `8–0`)**, **`editorial 3–1`** y **`x 11–5`** con **`100,0 %` P90 humano CL en Fast-DetectGPT (`-0,254`)** y `0,00` IA-ismos/1k. En local (**`Gemma-4-26B` oMLX**), v6.1 logra **`100 %` aprobados (`0` bloqueantes)** en `scenarios_v6_32` (`opinion +18,75` vs v6.0, `r0` zero-shot `+6,2 pp`) y en juicio ciego de Opus empata `16–16` global ganando **`paper 5–3`** y **`x 5–3`** (`humano +0,19`, `calidad +0,18`).
> - **Fine-tuning 9B resuelto (`v3`)**: aislamos la causa raíz del colapso por bucles de v1/v2 (`mlx.optimizers.AdamW` usa `bias_correction=False` por defecto, inflando 3–6,5× el LR efectivo) y eliminamos los atajos del DPO. **`cadencia-cl-9b-v3` bajó los bucles de `16/27 → 0/27`**, subió de **`2,41 → 3,15`** en juicio ciego y superó a `Base Qwen3.5-9B` (`3,12`), manteniendo `MTLD 105,6` y `96,7%` de formato.
> - **Skill > Fine-Tune 9B por amplio margen**: aun con v3 libre de bucles, **`gemma-4-26B-A4B + SKILL.md v1.1`** ganó **10/10** casos ciegos (`4,42` vs `3,15`, aprobando la puerta editorial estricta en `10/10` casos), y en **modelos Frontier** (`Opus 5.5`, `Sol 6.2`, `Astra 6.3`, `Astra 6.2`, `Neon 4`) la Skill logra **`0,00` IA-ismos/1k** y entra en la distribución estadística de humanos chilenos pre-2022 en Fast-DetectGPT.
> - **Sprint C — Leaderboard Público v5 (`9` modelos, `400` juicios), Turing Justo (`Track B-v2`, `160` veredictos) y Web App `Arena Cadencia-CL`** ([reporte Sprint C](docs/sprint-c-arena-turing-leaderboard.md) · [leaderboard JSON](docs/leaderboard-v5.json) · [app Next.js `arena/`](arena/)): expandimos Bench v5 a **9 sistemas** (4 Frontier + 5 Local Apple Silicon) con **400 veredictos ciegos cruzados** y **Bradley-Terry Elo**: **#1 Claude Opus 5.5 + v5.0 (`1902`, `+159` vs v4, Slop `5,65`)**, **#2 GPT 6.3 Astra + v5.0 (`1843`)**, **#3 Gemini 4 Neon + v5.0 (`1750`, FDGPT `100 %`)**, **#4 Opus 5.5 + v4.0 (`1743`)**; en 100 % local, **L#1 Gemma-4-26B + v5.0 (`1294`, `+133` Elo y `27–12–1` vs Base)** > **L#2 Inkling-2-Mini + v5.0 (`1207`)** > **Gemma Base (`1161`)** > **Qwen3.8-27B + v5.0 (`1098`)**. Tanto `Revisor v5` (**Spearman `ρ = 0,905`, `p = 0,005`**) como `Fast-DetectGPT P90` (**`r = 0,841`, `p = 0,017`**) correlacionan fuertemente con el Elo ciego. En **Track B-v2** (`40` artículos pre-2022 de `19` medios con higiene ortotipográfica `edit_ratio = 0,25 %`), Opus 5.5 v5 logra **`75,0 %` de paridad editorial** tanto con pauta (`52–20–8`) como en modo lector puro sin pauta (`54–20–6`), y entregamos la web app [`arena/`](arena/) (Next.js 15 + Supabase/JSONL) + [`scripts/correlacion_arena.py`](scripts/correlacion_arena.py) para medir Turing y Elo con lectores chilenos reales.
> - **Skill v5.0 + Corpus pre-2024 de 25 medios + Benchmark v5 (`revisar-cl/5.0.0`)** ([resultados v5](docs/skill-v5-resultados.md) · [revisor calibración](docs/revisor-calibracion.json) · [Red-Team 22/22](docs/redteam-revisor-v5.json) · [Fast-DetectGPT v5](docs/fast-detectgpt-skill-v5.json)): ampliamos el corpus estrictamente pre-2024 de **11 → 25 medios chilenos** (`41.583` crudos → **`30.262` limpios únicos**, `26.980` `pre_2022_11`), construimos **Benchmark v5** (`40` prompts en `11` géneros con reportajes y reescrituras + Track B de paridad humana contra `20` artículos pre-2022 reales + métricas anti-plantilla y distancia Z), recalibramos el revisor (`cl-2026-12-v5`: **`92,2`** en `1.513` humanos test, **`0,0 %`** aprobación en 4 familias IA sin Skill, **Red-Team 22/22**, **Goodhart 0/8**) y afinamos `SKILL.md` v5.0 en modelos locales oMLX (`Gemma-4-26B`: `86,6 → 91,1`, aprob. `70,0 % → 87,5 %`; `Qwen3.8-27B`: `82,0 → 86,5`, reportajes `+19,0` pts). En la **validación final ciega con Claude Opus 5.5 (`80` veredictos entre GPT 6.3 Astra y Gemini 4 Neon)**, **Skill v5.0 vence `56–22–2` (`71,8 %`, `p = 0,0001`, IC95 `[61,0 %, 80,6 %]`)** con **`humano 3,72 → 4,50 (+0,78)`**, **`calidad 3,70 → 4,29 (+0,59)`**, **`SlopBench-CL 6,98 → 5,65`**, **`0,00` IA-ismos/1k**, **plantillas `17 → 0`** y **`+12,2 pp` en Fast-DetectGPT (`68,4 % → 80,6 %` en P90 humano CL)**.
> - **Skill v4.0 + Ranking Oficial de 7 modelos (`240` juicios ciegos cruzados) + Revisor `revisar-cl/4.0.0`** ([resultados v4](docs/skill-v4-resultados.md) · [artefacto ranking JSON](datos/eval/skill/juicio/ranking_oficial_v4.json) · [anatomía del corpus](docs/anatomia-prosa-chilena.md)): torneo ciego completo (`Escritor ≠ Juez`) sobre 24 prompts en 8 géneros chilenos. En **Frontier**, **#1 Claude Opus 5.5 (`31–17`, 64,6 %, SlopBench `7,08`)** vence **15–9** a **#2 GPT 6.3 Astra (`25–23`, líder en opinión `7–1` y fidelidad `4,92/5`)** y **16–8** a **#3 Gemini 4 Neon (`16–32`, líder en noticias `6–2` y ganador `24–0` del puente Frontier↔Local)**. En **100 % local Apple Silicon (oMLX livianos, sin GLM)**, **#1 Gemma-4-26B-A4B (`56–16`, 77,8 %, `21 GB`)** domina a **#2 Inkling-2-Mini (`39–32–1`, `17 GB`, fidelidad `4,51`)**, **#3 Qwen3.8-27B (`29–42–1`, `16 GB`)** y **#4 Qwen4-35B-A3B (`19–53`, `45 GB`)**. En profesionales (`Astra v4b` + `Neon`), la Skill gana **19–5 (79,2 %)** frente a Base (`Astra` da vuelta minutas de `0–4 → 3–1`). Incluye servidor **MCP cero dependencias (`cadencia-mcp` v5)** y **Studio visual HTML (`--html`)**.

---

## Resultados visuales

<p align="center">
  <img src="docs/assets/skill-v6-escenarios.svg" alt="Cadencia-CL v6.1: Skill segmentada por escenarios, corpus académico SciELO Chile y Benchmark v6" width="100%" />
</p>

<p align="center">
  <img src="docs/assets/sprint-c-leaderboard-v5.svg" alt="Sprint C: Leaderboard Público Bench v5 (9 modelos, 400 juicios), Track B-v2 Turing Justo y Arena Cadencia-CL" width="100%" />
</p>

<p align="center">
  <img src="docs/assets/skill-v5-resultados.svg" alt="Cadencia-CL v5.0: corpus 25 medios, Benchmark v5 y validación final Opus 5.5 (56-22-2)" width="100%" />
</p>

<p align="center">
  <img src="docs/assets/ranking-oficial-v4.svg" alt="Ranking oficial Cadencia-CL v4.0: 7 modelos en torneo ciego cruzado (240 veredictos)" width="100%" />
</p>

<p align="center">
  <img src="docs/assets/skill-v3-resultados.svg" alt="Resultados Skill v3: juicio ciego cruzado en opinión y profesional + cierre del Goodhart Gap" width="100%" />
</p>

<p align="center">
  <img src="docs/assets/radiografia-prensa-cl.svg" alt="Radiografía estilométrica de 14.455 artículos chilenos pre-2022 por subgénero y medio" width="100%" />
</p>

<p align="center">
  <img src="docs/assets/skill-v2-resultados.svg" alt="Resultados Skill v2: juicio ciego cruzado 73-44 y calibración del revisor determinista" width="100%" />
</p>

<p align="center">
  <img src="docs/assets/evolucion-9b-vs-skill.svg" alt="Juicio ciego Opus 5.5 y SlopBench-CL OOD" width="100%" />
</p>

<p align="center">
  <img src="docs/assets/fast-detectgpt-distribucion.svg" alt="Distribución estadística Fast-DetectGPT vs prosa humana chilena pre-2022" width="100%" />
</p>

---

## Tablas de resultados

### Frente 1 — Evolución del fine-tuning `Qwen3.5-9B` (`v1 → v2 → v3`) vs Local `26B + Skill`

Evaluación sobre los **30 prompts OOD chilenos** (`max_tokens=2048`) y **juicio ciego 3-way de Claude Opus 5.5** (10 casos estratificados barajados `A/B/C`, sin acceso a la clave secreta). Puerta editorial: `Fidelidad ≥ 4,0` y `Limpieza ≥ 4,5`.

| Sistema | Etapa / Receta | Slop OOD (↓) | IA/1k (↓) | Burst (↑) | MTLD (↑) | Bucles OOD | Formato | Ciego Opus (1–5) | Wins ciegos | Puerta editorial |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `sft-v1` / `dpo-v1` | 9B 32L (`bias_corr=False`) | 12,65 / 11,93 | 1,63 / 1,44 | 0,522 | — | `5/27` | 27–29/30 | `2,66 / 2,39` | 2/18 | FAIL |
| `sft-v2` / `dpo-v2` | 9B 16L (`bias_corr=False`, `rpo=0,35`) | 14,95 / 17,03 | 1,92 / 3,39 | 0,401 | 71,0 | `16/27` | 24–27/30 | `2,41` | 0/14 | FAIL |
| `Base Qwen3.5-9B` | Base sin Skill (`2k`) | 11,01 | 1,53 | 0,437 | 104,2 | `0/27` | 29/30 | `3,12` | 0/10 | FAIL (`1/10`) |
| **`cadencia-cl-9b-v3`** | **9B `bias_corr=True` + SFT-600 + DPO v3.2** | **11,70** *(11,4 med)* | **1,67** | **0,449** | **105,6** | **`0/27`** | **29/30** *(22/22 mín)* | **`3,15`** *(+0,74 vs v2)* | 0/10 | FAIL (`0/10`) |
| **`Gemma4-26B + Skill`** | **Local oMLX + `SKILL.md v1.1`** | **11,36** | **1,02** | 0,405 | 74,7 | **`0/27`** | **30/30** | **`4,42`** *(Fid 4,80 · Limp 4,70)* | **10/10** | **PASS (`10/10`)** |

### Frente 2 — Skill en modelos Frontier y Locales oMLX (8 prompts estratificados OOD)

Comparación con `low` effort en Frontier y sampling curado en oMLX, medida contra el corpus real de **prosa humana chilena pre-2022** (`valid.jsonl`, 564 textos).

| Modelo + `SKILL.md` | SlopBench (↓) | IA-ismos/1k (↓) | Burstiness (↑) | MTLD | Registro (↓) | Formato | Hechos | Bucles | Fast-DetectGPT (↓) | Pasa P90 humano (≤ -0,69) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| *Referencia: Humano CL pre-2022* | *8,90* | *1,44* | *0,554* | *86,5* | *0,00* | *—* | *—* | *0* | *-1,75* | *85,7%* |
| **`Opus 5.5 + Skill`** | **6,80** | **0,00** | **0,532** | 93,9 | **0,00** | **8/8** | **100%** | **0** | **-1,40** | **71,4%** |
| **`Sol 6.2 + Skill`** | **7,80** | **0,00** | 0,447 | 96,0 | **0,00** | **8/8** | **100%** | **0** | **-2,29** | 57,1% |
| **`Astra 6.3 + Skill`** | **8,26** | **0,00** | 0,444 | **87,0** | **0,00** | **8/8** | **100%** | **0** | **-1,41** | **71,4%** |
| **`Astra 6.2 + Skill`** | 8,54 | 0,41 | 0,471 | 97,6 | **0,00** | **8/8** | **100%** | **0** | **-2,45** | **85,7%** |
| **`Neon 4 + Skill`** | 10,63 | 1,21 | 0,425 | **121,8** | **0,00** | **8/8** | **100%** | **0** | **-1,72** | **85,7%** |
| `Qwen4-35B + Skill` *(oMLX `t=0,65`)* | 8,09 | 0,83 | 0,497 | 97,5 | 0,00 | 30/30 | 92,8% | 0 | -0,65 *(-0,77 a `t=0,60`)* | 28,6% *(fugas CJK/leyes)* |
| **`Gemma4-26B + Skill`** *(oMLX `t=0,85`)* | 11,36 | 1,02 | 0,405 | 74,7 | 0,00 | **30/30** | 90,7% | **0** | +0,99 | 14,3% *(único local PASS)* |

### Frente 3 — Skill v2 + revisor determinista (`revisar.py`) en 120 juicios ciegos cruzados

Evaluación A/B ciega sobre 40 prompts (`30 OOD + 10 chat`), juzgada siempre por otra familia de modelos ([detalle completo](docs/skill-v2-resultados.md)):

| Escritor | Juez (otra familia) | Gana v2 | Gana v1.1 | Empate | Humano (1–5) | Fidelidad | Registro CL | Nota revisor v2 |
|---|---|---:|---:|---:|---|---|---|---:|
| **`Opus 5.5` (agente)** | `Neon 4` | **26** | 12 | 2 | 3,85 → **4,47** | 4,78 → **4,85** | 4,65 → **4,90** | **97,8** (`100%`) |
| **`Neon 4` (agente)** | `Opus 5.5` | **24** | 16 | 0 | 3,62 → 3,67 | 3,95 → **4,20** | 3,90 → **4,15** | **96,8** (`100%`) |
| **`Gemma-4-26B` (oMLX)** | `Astra 6.3` | **23** | 16 | 1 | 2,98 → **3,35** | 2,98 → 3,08 | 3,45 → **3,80** | **87,1** (`67,5%`) |
| **Total** | | **73** | **44** | **3** | **62,4 % decididos** | *p ≈ 0,009* | **Chat 24–6** | *Humanos test: 93,1* |

### Frente 4 — Skill v3 + Revisor v3.1 (Opinión, Géneros Profesionales y Cierre del Goodhart Gap)

Validación ciega cruzada sobre los **16 casos difíciles OOD** (`v3` vs `v2`) y el nuevo pack de **12 prompts profesionales chilenos** (`LinkedIn`, `minuta`, `comunicado` — `v3` vs baseline sin Skill), detalle completo en [`docs/skill-v3-resultados.md`](docs/skill-v3-resultados.md):

| Evaluación ciega | Escritor | Juez | Gana v3 | Rival | Destacado por género / métrica |
|---|---|---|---:|---:|---|
| **16 difíciles OOD (`v3` vs `v2`)** | `Opus 5.5` | `Neon 4` | **10** | 6 | **Editoriales 4–0** · Columnas **4–2** · Fidelidad **5,00/5,00** · Registro `4,69` |
| **16 difíciles OOD (`v3` vs `v2`)** | `Neon 4` | `Opus 5.5` | **8** | 8 | Revierte debilidad histórica: **Columnas 4–2** · Chat **1–0** |
| **12 profesionales (`v3` vs Base)** | `Neon 4` | `Astra 6.3` | **11** | 1 | **LinkedIn 4–0** · **Comunicados 4–0** · Minutas **3–1** · Fidelidad `2,25 → 3,58` |
| **12 profesionales (`v3` vs Base)** | `Astra 6.3` | `Neon 4` | 4 | 8 | **LinkedIn 3–1** *(reveló saludo en comunicados y encabezado en minutas → v3.1)* |
| **Goodhart Gap (`r0 → r4`)** | `Neon 4` | `revisar-cl/3.1.0` | **99,2** (`r2`) | **97,6** (`r4`) | Tope `[p10, p90]` + alertas invierten el gaming; **Red-Team 8/8 (100 %)** |
| **28 prompts locales (`Gemma` vs `Qwen4`)** | `Gemma-4-26B` *(21 GB)* | `Neon 4` | **22** | 6 | **#1 local indiscutido:** Col **6–0** · Ed **4–0** · Fid **`4,57`** · `96,4 %` aprob. · `0 %` bloq. |

### Frente 5 — Torneo Oficial Cabeza a Cabeza v4.0 (7 modelos × 24 prompts × 8 géneros)

Round-robin completo dentro de cada liga (`72` veredictos Frontier + `144` Local oMLX livianos sin GLM + `24` puente Frontier↔Local = **240 veredictos ciegos**, `Escritor ≠ Juez`), más re-validación profesional `Astra v4b` (**8–4** vs Base; **19–5** combinado Astra+Neon). Detalle completo y desglose por género en [`docs/skill-v4-resultados.md`](docs/skill-v4-resultados.md):

| Puesto | Liga | Modelo + Skill v4 | Récord liga | % Vic. | Fidelidad | Registro CL | Humano | Revisor v4 | SlopBench (↓) |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|
| **#1** | Frontier | **Claude Opus 5.5** | **31–17** | **64,6 %** | 4,17 | **4,68** | 3,89 | 99,1 | **7,08** |
| **#2** | Frontier | **GPT 6.3 Astra** | **25–23** | **52,1 %** | **4,92** | 4,58 | **3,90** | 99,5 | 8,62 |
| **#3** | Frontier | **Gemini 4 Neon** | 16–32 | 33,3 % | 3,60 | 3,96 | 3,11 | **100,0** | 8,12 |
| **#4 (L#1)** | Local oMLX *(21 GB)* | **Gemma-4-26B-A4B** | **56–16** | **77,8 %** | **4,51** | **4,48** | **3,99** | **94,7** | 7,43 |
| **#5 (L#2)** | Local oMLX *(17 GB)* | **Inkling-2-Mini** | **39–32–1** | **54,2 %** | **4,51** | 3,70 | 2,99 | 85,5 | 8,25 |
| **#6 (L#3)** | Local oMLX *(16 GB)* | **Qwen3.8-27B** | 29–42–1 | 40,3 % | 3,29 | 3,71 | 3,50 | 89,4 | **6,92** |
| **#7 (L#4)** | Local oMLX *(45 GB)* | **Qwen4-35B-A3B** | 19–53 | 26,4 % | 3,01 | 3,20 | 3,42 | 94,7 | 7,71 |

### Frente 6 — Skill v5.0 + Corpus 25 Medios Pre-2024 + Benchmark v5 (Validación Final `Opus 5.5`)

Evaluación ciega cruzada sobre **40 prompts en 11 géneros** (`bench_v5_40.jsonl`, sumando reportajes, reescrituras, noticias ricas, columnas difíciles, JSON estricto, minuta en prosa y comunicado de crisis) + detector externo `Fast-DetectGPT` (`Qwen2.5-7B-8bit`) + validación cruzada en locales oMLX. Detalle completo en [`docs/skill-v5-resultados.md`](docs/skill-v5-resultados.md):

| Sistema / Evaluación | Skill v4 | Skill v5.0 | Delta / Significancia |
|---|---:|---:|---|
| **`Opus 5.5` — Doble juez ciego (`Astra 6.3` + `Neon 4`, 80 juicios)** | 22 wins | **56 wins** *(2 emp.)* | **`71,8 %` · `p = 0,0001`** *(Astra `27–12–1`, Neon `29–10–1`)* |
| **`Opus 5.5` — Naturalidad / Calidad / Registro (1–5, 80 juicios)** | `3,72 / 3,70 / 4,56` | **`4,50 / 4,29 / 4,76`** | **`+0,78` Humano · `+0,59` Calidad · `+0,20` Registro** |
| **`Opus 5.5` — SlopBench-CL / IA-ismos / Plantillas (40 prompts)** | `6,98 / 0,166 / 17` | **`5,65 / 0,000 / 0`** | **`-1,33` Slop · CERO IA-ismos · `-100 %` plantillas** |
| **`Opus 5.5` — Fast-DetectGPT (`Qwen2.5-7B-8bit`, pasa P90 humano CL)** | `68,4 %` (`+0,487`) | **`80,6 %` (`+0,424`)** | **`+12,2 pp`** en detector neuronal externo independiente |
| **`Gemma-4-26B` (oMLX local · 40 prompts, Revisor v5)** | `86,6` (`70,0 %` aprob.) | **`91,1` (`87,5 %` aprob.)** | **`+4,5` pts · `+17,5 pp`** aprob. · alertas fid. `3 → 0` |
| **`Qwen3.8-27B` (oMLX local · 16 nuevos v5, Revisor v5)** | `82,0` (`50,0 %` aprob.) | **`86,5` (`68,8 %` aprob.)** | **`+4,5` pts · `+18,8 pp`** aprob. · reportajes **`+19,0` pts** |

---

## Conclusiones clave

1. **Qué usar hoy según tu objetivo**:
   - **Máxima calidad general (Frontier API/agente)**: **`Claude Opus 5.5 + SKILL.md v4`** (#1 general `31–17`, SlopBench `7,08`, domina chat, noticias, LinkedIn, minutas y comunicados). Si buscas **opinión (columnas/editoriales) o máxima fidelidad factual**, **`GPT 6.3 Astra + SKILL.md v4`** (#2 general `25–23`, barre **7–1** a Opus en opinión y logra **4,92/5** en fidelidad).
   - **100 % local y privado en Apple Silicon (oMLX, sin GLM)**: **`Gemma-4-26B-A4B + SKILL.md v4`** (`21 GB`, #1 local indiscutido con **56–16 / 77,8 %** en el round-robin 6/6: `18–6` a Inkling, `19–5` a Qwen3.8 y `19–5` a Qwen4; registro `4,48`, SlopBench `7,43`). Como alternativa ultraliviana de alta fidelidad en noticias, **`Inkling-2-Mini`** (`17 GB`, #2 local `39–32–1`, fidelidad `4,51`). Evita `Qwen4-35B-A3B` para escritura chilena por fugas al inglés y alucinaciones territoriales.
   - **Modelo 9B compacto listo en oMLX (`8,9 GB`)**: **`cadencia-cl-9b-v3`** (exportado a 8-bit). Resuelve por completo la degeneración de bucles (`0/27`), mejora en editoriales (`Slop 15,43 → 14,02`) y mantiene `94,1%` en anclas de formato, aunque un LoRA 9B no alcanza la disciplina factual/editorial de un 26B guiado por Skill.
2. **Por qué la Skill venció al fine-tuning 9B**: la mayor brecha frente a un editor humano chileno no era solo el vocabulario, sino la **disciplina editorial negativa** (no inventar citas/cifras, no poner títulos en negrita no pedidos, no equivocar geografía ni cargos chilenos). Esa disciplina depende fuertemente de la capacidad base del modelo + checklist explícito.

---

## Muestra comparativa de prosa

<details>
<summary><strong>Ver apertura real de 5 modelos sobre el mismo encargo OOD (<code>ood-columna-02</code>: columna sobre productividad en Chile, sin subtítulos)</strong></summary>

#### `Base Qwen3.5-9B` *(título en negrita no pedido + apertura cliché)*
> **Más que horas en la oficina: ¿por qué nos estancamos?**
>
> Había una vez, en el imaginario colectivo chileno, un mito persistente y bastante cómodo. Se trataba de la idea de que nuestra economía no crece, ni siquiera a la velocidad que nos gustaría, simplemente porque "la gente no trabaja lo suficiente". Es una narrativa seductora porque nos permite culpar al individuo...

#### `Cadencia-9B v3` *(elimina el cliché inicial y aterriza el léxico chileno, sin bucles, aún agrega título)*
> **El mito del trabajador chileno que no quiere trabajar**
>
> Es común escuchar en pasillos de oficina, cafés de la Providencia o incluso en debates de televisión una idea que se vuelve dogma: la baja productividad en Chile se debe a que la gente "no quiere trabajar". Según esta narrativa simplista, el secreto de los países ricos es que sus trabajadores están dispuestos a poner las pilas y sacrificar su tiempo libre...

#### `Gemma4-26B + SKILL.md` *(local oMLX · ganador ciego 10/10 · sin título, escena concreta en Santiago)*
> El martes a las siete de la tarde, la fila en la salida de una oficina en el centro de Santiago es la misma de hace veinte años. La gente camina rápido, con la mirada fija en el celular, cargando mochilas o maletines, con la sensación de que el día no alcanzó para nada. En las reuniones de directorio o en las conversaciones de café de los sectores financieros, el diagnóstico suele ser el mismo: los chilenos no somos productivos. Y la conclusión, casi siempre, es un reproche moral.

#### `Opus 5.5 + SKILL.md` *(#1 SlopBench `6,80` · `0,00` IA-ismos/1k)*
> Cada cierto tiempo vuelve la misma sobremesa: en Chile se trabaja poco, la gente se saca la vuelta y por eso el país no despega. Es una explicación cómoda. También apunta al lugar equivocado.
>
> Chile está desde hace décadas entre los países de la OCDE donde más horas se trabaja al año. La ley de 40 horas recién empieza a reducir la jornada de manera gradual. Si el problema fuera de horas, ya seríamos un país rico.

#### `Astra 6.3 + SKILL.md` *(`Slop 8,26` · `0,00` IA-ismos/1k · `MTLD 87,0`)*
> Al maestro que llega a instalar una cocina y descubre que el mueble tapa la llave de paso se le puede pedir que trabaje hasta tarde. Con algo de suerte terminará ese mismo día. Queda por averiguar quién le pagará la tarde al maestro de la casa siguiente, que a su vez tendrá que esperar que le entreguen la cocina para terminar su parte.
>
> Me gustaría que la discusión sobre la productividad en Chile empezara alguna vez por el plano de ese mueble.

</details>

---

## Arquitectura del experimento

```mermaid
flowchart LR
    A["11 medios chilenos<br/>22.131 artículos crudos"] --> B["Scrubber + MinHash LSH<br/>18.775 limpios · 0 Unicode inv."]
    B --> C["Síntesis solo input<br/>Reescrituras · Briefs · Anclas + Replay ES"]
    C --> D["SFT LoRA BF16 MLX<br/>Gated Delta 7,1× · bias_correction=True"]
    D --> E["DPO v3.2 On-Policy<br/>rpo_alpha=0,35 · anti-bucle mínimo"]
    E --> F["cadencia-cl-9b-v3<br/>8-bit oMLX (8,9 GB · 0/27 bucles)"]

    S["SKILL.md v4.0 + revisar.py v4<br/>Perfiles CL · anti-Goodhart 0/8 · MCP"] --> G["Local oMLX 16B–45B<br/>Gemma4-26B · Inkling-2 · Qwen3.8 · Qwen4"]
    S --> H["Frontier Models<br/>Opus 5.5 · Astra 6.3 · Neon 4"]

    F --> V["Evaluación Multi-Gate<br/>SlopBench-CL · Fast-DetectGPT · Juicios Ciegos Cruzados"]
    G --> V
    H --> V
```

---

## Hallazgos de ingeniería MLX

Más allá de la escritura chilena, este repositorio documenta y resuelve tres problemas reales de fine-tuning en Apple Silicon con MLX:

1. **Aceleración 7,1× en `Qwen3.5-9B` híbrido ([`gated_delta_chunk.py`](src/cadencia_cl/gated_delta_chunk.py))**: `mlx-lm 0.32.2` recurre a un bucle Python de ~1.350 pasos en `gated_delta_ops` durante `model.train()`. Implementamos la representación WY por bloques (`C=64`) con inversión triangular recursiva de Schur 2×2 (evitando el *overflow* `float32` del *power-doubling* sobre claves colineales), bajando de **`25,86 s → 3,63 s/ejemplo`** con error `1,6e-7` forward y `2,3e-11` backward.
2. **El bug silencioso de `mlx.optimizers.AdamW(bias_correction=False)` ([`sft_mlx.py`](src/cadencia_cl/sft_mlx.py), [`dpo_mlx.py`](src/cadencia_cl/dpo_mlx.py))**: a diferencia de PyTorch, MLX desactiva `bias_correction` por defecto. En corridas LoRA de 1 época (`150–300` updates), eso infla el paso efectivo **3,2× a 6,5×**, disparando `lora_b` directamente sobre el umbral de bucles. Activarlo por defecto (con test de regresión) eliminó el 100% de los bucles (`16/27 → 0/27`).
3. **Pares DPO sin atajos ([`generar_dpo_v3.py`](scripts/generar_dpo_v3.py))**: tras auditoría independiente de Astra 6.2 y Opus 5.5, eliminamos los cuatro atajos clásicos del DPO de prosa: `rejected` truncados por `max_tokens`, *length bias* (`63%` favor del más corto), `chosen` con cifras ausentes del prompt y negativos sintéticos distinguibles por el cierre (reemplazados por **pares mínimos `anti_bucle_minimo`**).

---

## Usar la Skill en 10 segundos

La Skill [`skills/escritura-chilena-humana/SKILL.md`](skills/escritura-chilena-humana/SKILL.md) es independiente del código y funciona en cualquier LLM (Claude, GPT, Gemini, oMLX local):

```sh
# Instalar en todos tus agentes locales (Claude Code / Codex / Cursor / Antigravity) e imprimir config MCP:
python3 scripts/instalar_skill.py --todos --imprimir-mcp
```

En Mac con Apple Silicon, puedes añadir el [motor H](docs/detector-h.md) con `python3 scripts/detector_h/instalar.py --descargar` desde el repositorio. La instalación descarga cerca de 1 GB de modelos, además del entorno de Python. Las revisiones se ejecutan sin conexión. Usa `--sin-h` para omitir el análisis.

La v8.3 incluye [revisor local](skills/escritura-chilena-humana/scripts/revisar.py), servidor MCP y Studio. Para investigar con documentos, usa `reportaje_datos`. En ese género, `--min` y `--max` se aplican al cuerpo. Usa `--capas piezas.json` con `--min-resumen` o `--max-resumen` para exigir un largo independiente al resumen. Las alertas de fidelidad exigen revisión aunque la prosa supere el umbral. [Ejemplo de evidencia y piezas](skills/escritura-chilena-humana/references/reportaje_datos.md#uso-del-revisor).

```sh
python3 skills/escritura-chilena-humana/scripts/revisar.py borrador.md \
  --genero noticia --min 270 --max 330 --pauta pauta.txt

# O vía CLI con informe visual interactivo (mapa de calor + curva de burstiness + percentiles CL):
uv run cadencia-revisar borrador.md --genero columna --palabras 600 --html informe.html

# O como servidor MCP stdio para Claude Code, Codex, Cursor, Antigravity y T3 Code (cero deps):
python3 -m cadencia_cl.mcp_server
# NOTA 91/100  ✔ APROBADO (umbral 80, sin bloqueantes)   → código de salida 0 (1 si hay que corregir)
```

En los géneros anteriores, la nota combina **bloqueantes** (markdown no pedido, voz de asistente, largo fuera de rango según género, conteo `n_palabras` exacto en JSON, bucles campo por campo, inglés ampliado), un **catálogo de 133 patrones de LLM + 12 de registro chileno** (incluyendo las 6 macro-plantillas inducidas detectadas en v5 —`este_diario_anunciado`, `objecion_molde`, `cierre_mientras_seguira`, `eco_consigna`, `debe_dejar_de_ser`, `en_la_misma_linea`—, `tautologia_parrafo`, `mezcla_trato`, `aguacate`/`revisaciones` y *broetry* en LinkedIn), **auditoría de fidelidad y omisiones** (`--pauta`: cifras en dígitos/palabras, intervalos horarios, citas, entidades, `sigla_no_en_pauta`, `distorsion_hecho` PDF→papel, hechos omitidos e invenciones sin cifras) y una **firma estadística anti-Goodhart** (`cl-2026-12-v5`, calibrada sobre **26.980 artículos chilenos pre-2022 de 25 medios** y 4 familias IA locales, con bandas `p10–p90` empíricas por subgénero). Los géneros y módulos figuran en el [índice de la skill](skills/escritura-chilena-humana/SKILL.md#3-router-de-escenarios). Detalles en [`docs/skill-v5-resultados.md`](docs/skill-v5-resultados.md) y [`docs/anatomia-prosa-chilena.md`](docs/anatomia-prosa-chilena.md).

O inyectarla directo al evaluar un modelo servido en oMLX:

```sh
uv run python scripts/evaluar_modelo.py \
  --nombre omlx-gemma4-26b-skill \
  --backend omlx \
  --modelo gemma-4-26B-A4B-it-oQ6e-mtp \
  --skill-md skills/escritura-chilena-humana/SKILL.md \
  --max-tokens 2048
```

---

## Reproducir el experimento

```sh
# Instalación universal (Linux / macOS / Windows — sin exigir Apple Silicon):
uv sync --extra dev
# Para entrenamiento/fine-tuning MLX en Apple Silicon, agrega --extra mlx:
# uv sync --extra all

uv run --extra dev pytest -q   # 153 tests (SlopBench, Scrubber, MLX, revisor v5, MCP, Studio HTML, Red-Team 22/22, Goodhart 0/8, anti-fuga, Sprint C Arena/Elo/correlación)
python3 scripts/redteam_revisor.py   # 22/22 ataques adversariales detectados · 7/7 controles humanos en 100/100
```

<details>
<summary><strong>Ver comandos paso a paso del pipeline v3 (recolección → SFT → DPO v3.2 → export oMLX)</strong></summary>

1. **Descargar `Qwen/Qwen3.5-9B` (BF16)**:
   ```sh
   uv run hf download Qwen/Qwen3.5-9B --revision c202236235762e1c871ad0ccb60c8ee5ba337b9a --local-dir modelos/qwen3.5-9b
   ```
2. **Recolectar y limpiar corpus chileno pre-IA**:
   ```sh
   uv run python scripts/recolectar.py --escala 1.0
   uv run python scripts/limpiar_corpus.py --entrada datos/crudo --salida datos/limpio --min-palabras 140 --max-palabras 750
   ```
3. **Preparar v3 (artículos no truncados + briefs con cobertura factual + replay humano)**:
   ```sh
   uv run python scripts/sintetizar_inputs.py --backend mlx-batch --modelo-mlx modelos/qwen3.5-9b-4bit --batch-size 64
   uv run python scripts/preparar_v3.py --n-train 2400 --n-valid 200 --sintetizar-briefs 900
   ```
4. **Entrenar SFT v3 (`bias_correction=True`) y fusionar `pi_ref_v3` (ckpt 600 libre de bucles)**:
   ```sh
   uv run python scripts/entrenar_sft.py --config config/sft_v3_qwen35_9b.yaml
   # Copiar 0000600_adapters.safetensors + adapter_config.json a corridas/v3-sft-qwen35-9b/adaptador_600
   uv run python -m mlx_lm fuse --model modelos/qwen3.5-9b --adapter-path corridas/v3-sft-qwen35-9b/adaptador_600 --save-path modelos/pi_ref_v3
   ```
5. **Generar pares DPO v3.1 sin atajos, precomputar referencia, entrenar DPO v3.2 y exportar a oMLX**:
   ```sh
   uv run python scripts/generar_dpo_v3.py --modelo modelos/pi_ref_v3 --pool datos/dpo_v3/prompts_pool.jsonl --salida datos/dpo_v3
   uv run python scripts/precomputar_ref_dpo.py --config config/dpo_v3_qwen35_9b.yaml
   uv run python scripts/entrenar_dpo.py --config config/dpo_v32_qwen35_9b.yaml
   uv run python scripts/exportar_omlx.py --modelo-base modelos/pi_ref_v3 --adaptador corridas/v32-dpo-qwen35-9b/adaptador_30 --salida-bf16 modelos/cadencia-cl-9b-v3 --omlx-destino ~/.omlx/models/GHAnalytics/cadencia-cl-9b-v3-mlx-8bit --q-bits 8
   ```

</details>

---

## Mapa del repositorio y reportes

| Área | Archivos |
|---|---|
| **Corpus y limpieza** | [`recolector.py`](src/cadencia_cl/recolector.py) · [`scrubber.py`](src/cadencia_cl/scrubber.py) · [`manifiesto_recoleccion.json`](datos/manifiesto_recoleccion.json) |
| **Evaluación y estilo** | [`slopbench.py`](src/cadencia_cl/slopbench.py) · [`evaluar_modelo.py`](scripts/evaluar_modelo.py) · [`ood_prompts.jsonl`](datos/eval/ood_prompts.jsonl) · [`chat_prompts.jsonl`](datos/eval/chat_prompts.jsonl) · [`profesional_prompts.jsonl`](datos/eval/profesional_prompts.jsonl) · [`guia-estilo-chileno.md`](docs/guia-estilo-chileno.md) |
| **Entrenamiento MLX** | [`gated_delta_chunk.py`](src/cadencia_cl/gated_delta_chunk.py) · [`sft_mlx.py`](src/cadencia_cl/sft_mlx.py) · [`dpo_mlx.py`](src/cadencia_cl/dpo_mlx.py) · [`config/`](config/) |
| **Skill, MCP y Studio** | [`SKILL.md`](skills/escritura-chilena-humana/SKILL.md) · [`revisar.py`](skills/escritura-chilena-humana/scripts/revisar.py) · [`revisar_cli.py`](src/cadencia_cl/revisar_cli.py) · [`mcp_server.py`](src/cadencia_cl/mcp_server.py) · [`studio_html.py`](src/cadencia_cl/studio_html.py) · [`instalar_skill.py`](scripts/instalar_skill.py) · [`redteam_revisor.py`](scripts/redteam_revisor.py) · [`radiografia_corpus.py`](scripts/radiografia_corpus.py) · [`ci.yml`](.github/workflows/ci.yml) |
| **Reportes y ciencia** | [`sprint-c-arena-turing-leaderboard.md`](docs/sprint-c-arena-turing-leaderboard.md) · [`skill-v5-resultados.md`](docs/skill-v5-resultados.md) · [`skill-v4-resultados.md`](docs/skill-v4-resultados.md) · [`skill-v3-resultados.md`](docs/skill-v3-resultados.md) · [`anatomia-prosa-chilena.md`](docs/anatomia-prosa-chilena.md) · [`goodhart-gap-experimento.md`](docs/goodhart-gap-experimento.md) · [`arena/`](arena/) |

## Higiene de datos y licencia

Los artículos descargados se mantienen fuera de Git en los directorios de corpus indicados en [`.gitignore`](.gitignore). El árbol versionado incluye ejemplos, respuestas y juicios de evaluación.

### Privacidad y trazabilidad de los ejemplos

Respecto de la revisión `902d4ea`, se anonimizaron 13 casos de las series profesional, OOD, v5 y v6, junto con sus copias en generadores, respuestas, juicios y Arena. La revisión también cubrió los ejemplos de las pruebas. Se sustituyeron 9 correos, 4 teléfonos, 8 direcciones con numeración y un portal. También se cambiaron firmas, nombres de entidades privadas e identificadores asociados. Se conservaron las referencias geográficas generales, los organismos públicos y las citas bibliográficas.

Los resultados corresponden a la evaluación anterior a la anonimización. Se mantienen los ID, el orden, las claves A/B, las decisiones, las versiones y las métricas originales. Los textos y algunos motivos de los jueces contienen sustituciones. Una nueva ejecución puede cambiar los conteos, la tokenización, el reconocimiento de entidades y las puntuaciones. Para comparar ejecuciones hay que registrar la revisión del corpus y del revisor.

Al preparar un caso, usa dominios terminados en `.invalid`, teléfonos como `+XX X TEL-103 SIM-1003` y direcciones como `calle Ejemplo DIR-104`. Conserva los mismos identificadores en la pauta y en los hechos obligatorios. Los informes usan rutas relativas al proyecto. La etiqueta `externo/` conserva solo el nombre final de un archivo externo, por lo que puede haber coincidencias de nombres. Para importar pares históricos desde otro proyecto, indica su raíz con `--repo-base`.

Antes de publicar, ejecuta `python3 scripts/verificar_privacidad.py` y `pytest -q tests/test_privacidad_eval.py`. El control de CI busca patrones de contactos y rutas en archivos de texto, incluidos los comprimidos con gzip. Informa archivo, línea y categoría. La revisión manual sigue siendo necesaria para nombres, direcciones ambiguas y formatos nuevos. El control cubre el árbol actual, sin limpiar el historial, otras ramas ni copias ya distribuidas.

### Licencia

- Código, Skill y documentación: [Apache-2.0](LICENSE). Modelo base: `Qwen/Qwen3.5-9B` (Apache-2.0).
