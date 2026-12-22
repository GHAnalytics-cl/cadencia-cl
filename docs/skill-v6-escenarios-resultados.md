# Cadencia-CL v6.1 — Skill Segmentada por Escenarios, Corpus Académico Chileno y Benchmark v6

Este reporte documenta la evolución **v5.0 → v6.0 → v6.1** de Cadencia-CL, diseñada para resolver dos preguntas concretas que surgieron tras Sprint C:

1. **Segmentación por escenarios:** ¿podemos reemplazar la Skill monolítica de `22 KB` (sesgada a prensa escrita) por un **núcleo delgado (~75 líneas) + 8 módulos especializados** (`linkedin`, `x`, `reportaje`, `opinion`, `paper`, `noticia`, `ejecutivo`, `conversacion`) reduciendo a la mitad el contexto cargado y mejorando el desempeño real en plataformas y géneros no periodísticos?
2. **Calibración empírica fuera de la prensa:** ¿qué ocurre cuando calibramos un escenario complejo como **`paper` académico** sobre literatura chilena real pre-2023 en vez de adivinar reglas, y validamos todo con un **Benchmark v6 multi-escenario (`72` prompts)**, ablaciones locales en **oMLX (`Gemma-4-26B`)**, **Fast-DetectGPT** y **juicios ciegos cruzados (`Escritor ≠ Juez`)**?

![Resultados Cadencia-CL v6.1](assets/skill-v6-escenarios.svg)

---

## 1. Corpus empírico de papers chilenos pre-2023 (`353` artículos · `11` revistas · `9` disciplinas)

Con [`scripts/recolectar_papers_cl.py`](../scripts/recolectar_papers_cl.py) recolectamos artículos completos de acceso abierto publicados estrictamente antes de 2023 (`2016-12-31` a `2022-10-28`) en **11 revistas académicas chilenas OJS/SciELO** cubriendo 9 disciplinas (*Rev. Médica de Chile*, *EURE*, *Universum*, *CUHSO*, *Rev. Biología Marina y Oceanografía*, *Rev. Gestión Pública*, *Perfiles Económicos*, *Rev. Ingeniería Industrial*, *Hábitat Sustentable*, *REHJ* y *Rev. Derecho PUCV*): **`353` artículos completos (`1.768.282` palabras)** y **`229` abstracts en español**. Los textos crudos viven en `datos/papers_cl/` (excluido de Git en `.gitignore`); el análisis completo se documenta en [`docs/anatomia-prosa-academica-cl.md`](anatomia-prosa-academica-cl.md) y [`docs/radiografia-papers-cl.json`](radiografia-papers-cl.json).

### Contrastes empíricos clave: Paper chileno vs. Prensa chilena (`25` medios)

| Rasgo (ventanas ~600 pal., `p10–p90`) | Prensa CL (`26.980` pre-2022) | Paper CL (`353` pre-2023) | Implicancia directa en `revisar-cl/6.0.0` y `paper.md` |
|---|---:|---:|---|
| Oraciones / párrafo | `1,15 – 4,00` | **`2,33 – 7,50`** *(med. 4,5)* | Perfil propio `PERFILES_GENERO["paper"]` (en abstracts `3–9` or. en bloque único). |
| Nominalizaciones / 100 pal. | `2,56 – 6,89` | **`3,63 – 8,73`** *(abstract 7,19)* | Tolera densidad conceptual técnica sin castigar terminología disciplinar. |
| Paréntesis / 100 pal. | `0,00 – 0,98` | **`0,36 – 3,63`** *(**3,4×** prensa)* | Refleja citas autor-año, siglas y estadísticos entre paréntesis. |
| Punto y coma / 100 pal. | `0,00 – 0,45` | **`0,00 – 1,20`** *(**2,5×** prensa)* | **Resolvió `61` falsos positivos (`17,3 %`)** por citas APA múltiples `(Pérez, 2018; Soto, 2020)` subiendo el umbral en `paper` a `> 1,50` fuera de citas. |
| Símbolos griegos (`α, β, σ, χ, ρ, λ`) | — | Presentes en `5,9 %` | **Resolvió `21` falsos positivos** de `otro_alfabeto` eximiendo símbolos griegos matemáticos aislados en `paper`. |
| Citas autor-año / 100 pal. | ~0 | **`0,09 – 1,62`** *(APA/Harvard)* · **`0,00` en abstract** | Regla de cero citas en abstract salvo mención explícita + **auditor determinista de citas fantasma/DOI**. |
| Términos técnicos en inglés | `0` tolerados | `0,00 – 0,18/100` (`software`, `test`, `anova`, `odds ratio`, `ranking`, `shock`, `outliers`, `machine learning`…) | Whitelist empírica `_INGLES_TECNICO_PAPER` sin abrir la puerta al spanglish no técnico. |

Tras incorporar estas calibraciones empíricas, `revisar-cl/6.0.0 --genero paper` sobre las 353 ventanas humanas reales subió de **`91,26 → 92,84`** (aprobación `64,3 % → 73,7 %`) y eliminó 82 falsos positivos estructurales.

---

## 2. Arquitectura Skill v6.1 (`Núcleo + 8 módulos`) y Revisor `revisar-cl/6.0.0`

Refactorizamos [`skills/escritura-chilena-humana/SKILL.md`](../skills/escritura-chilena-humana/SKILL.md) de un monolito de `21.526` caracteres (`157` líneas) a un **núcleo delgado de `75` líneas** + **8 módulos especializados** en `skills/escritura-chilena-humana/references/`:

| Escenario | Módulo | `--genero` | Foco principal del módulo |
|---|---|---|---|
| Prensa informativa | [`references/noticia.md`](../skills/escritura-chilena-humana/references/noticia.md) | `noticia` | Pirámide invertida, 1–2 or./párr., atribución seca, entrega limpia en pauta breve. |
| Crónica / reportaje | [`references/reportaje.md`](../skills/escritura-chilena-humana/references/reportaje.md) | `reportaje` | Escena inicial, arco documental, citas vivas sin parafrasear, cero reciclaje final. |
| Opinión | [`references/opinion.md`](../skills/escritura-chilena-humana/references/opinion.md) | `columna` / `editorial` | Separa voz personal (`columna`) de tercera persona institucional limpia (`editorial`), ritmo 6–11 vs 28–38 pal., mínimo estricto, freno a sobreafirmaciones. |
| LinkedIn | [`references/linkedin.md`](../skills/escritura-chilena-humana/references/linkedin.md) | `linkedin` | Pauta cerrada si trae caso/datos, párrafos reales (≥2 or. al abrir), cero *broetry*, *humblebrag* ni CTA de carnada. |
| X (Twitter) | [`references/x.md`](../skills/escritura-chilena-humana/references/x.md) | `x` | Post único (≤280 chars), hilo 4–8 posts (cada uno ≤280), respuesta/quote; cero *"abro hilo 🧵"*, cero reciclaje en cierre. |
| Paper / policy brief | [`references/paper.md`](../skills/escritura-chilena-humana/references/paper.md) | `paper` | Registro académico sobrio, calibración epistémica estricta, fidelidad bibliográfica absoluta (0 citas/DOIs inventados), conteo incluyendo `##`. |
| Ejecutivo | [`references/ejecutivo.md`](../skills/escritura-chilena-humana/references/ejecutivo.md) | `correo` / `minuta` / `comunicado` | Concisión operativa cumpliendo el rango exacto (sin quedar bajo el mínimo ni rellenar). |
| Conversación | [`references/conversacion.md`](../skills/escritura-chilena-humana/references/conversacion.md) | `chat` / `reescritura` | Respuesta directa en primera línea; limpieza de registro peninsular incluso en citas (paso a estilo indirecto). |

- **Ahorro real de contexto:** al cargar `SKILL.md` + módulo del escenario (`scripts/eval_skill.py --modo-skill segmentado`), los caracteres de Skill caen de **`21.526` → `10.603`** en Core 40 (**`-50,7 %`**) y **`11.483`** en Scenarios 32 (**`-46,7 %`**).
- **MCP `cadencia-mcp` v6.0.0 ([`src/cadencia_cl/mcp_server.py`](../src/cadencia_cl/mcp_server.py)):** añade `x` y `paper` en `GENEROS`, actualiza `guia_por_genero` para entregar `núcleo + módulo`, añade la herramienta `listar_escenarios`, expone los 8 módulos como resources `cadencia://skill/...`, suma `cita_inventada` a `verificar_pauta` y `max_chars_post` a `revisar_texto`. Empaquetado wheel actualizado en [`pyproject.toml`](../pyproject.toml) (`0.6.0`) e instalador validado en [`scripts/instalar_skill.py`](../scripts/instalar_skill.py).
- **Revisor `revisar-cl/6.0.0` ([`skills/escritura-chilena-humana/scripts/revisar.py`](../skills/escritura-chilena-humana/scripts/revisar.py)):** añade `--genero x|paper`, `--max-chars-post` (280 en `x` con segmentación de hilos y bloqueante `x_excede_280`), auditor de citas fantasma/DOI (`cita_inventada`), `paper_slop`, `x_slop`, `x_hilo_redundante`, `linkedin_slop` reforzado y métricas de segunda generación contra sobre-explicación y simetría (`glosa_didactica`, `cierre_simetrico`, `editorial_primera_persona`).
- **Red-Team v6 ([`docs/redteam-revisor-v6.json`](redteam-revisor-v6.json)) y `pytest`:** **`34 / 34` ataques detectados (`100 %`)**, **`11 / 11` controles humanos aprobados** (10 en `100/100`, incluyendo un abstract real pre-2023 de *EURE* SciELO Chile `10.7764/EURE.48.144.02`, un paper técnico con símbolos griegos y un hilo limpio de `x`) y **`167 passed`** en `pytest`.

---

## 3. Benchmark v6 Multi-Escenario (`72` prompts · `0` fugas de 5-gramas)

Construido con [`scripts/construir_bench_v6.py`](../scripts/construir_bench_v6.py) y evaluado con [`scripts/bench_v6.py`](../scripts/bench_v6.py):

- **`datos/eval/skill/scenarios_v6_32.jsonl` (`32` prompts nuevos, `272` hechos obligatorios, `16` citas permitidas):** `8` de `x` (3 posts únicos ≤280, 3 hilos 5–7 tuits, 2 respuestas), `8` de `paper` (2 abstracts IMRaD, 2 introducciones con citas controladas, 2 discusiones con tablas/p-valores, 1 limitaciones, 1 policy brief), `6` de `linkedin`, `4` de `reportaje`, `2` de `editorial` trampa (voz institucional + anti-sobreafirmación), `2` de `columna` trampa y `2` de `comunicado` operativos breves.
- **`datos/eval/skill/bench_v6_72.jsonl` (`72` prompts, `496` hechos):** unión de `bench_v5_40.jsonl` (`core_v5`, compatibilidad histórica 100 %) + `scenarios_v6_32.jsonl`, verificada con **0 fugas de 5-gramas** frente a `SKILL.md` y los 8 módulos de `references/`.
- **Rúbricas de juicio ciego por plataforma ([`scripts/juicio_ciego_ab.py`](../scripts/juicio_ciego_ab.py)):** `preparar` inyecta automáticamente `rubrica_escenario` con criterios de lector real por escenario (`x`, `paper`, `linkedin`, `reportaje`, `editorial`, `columna`, `noticia`, `ejecutivo`, `conversacion`).

---

## 4. Ciclo diagnóstico real: por qué v6.0 falló primero y cómo v6.1 dio vuelta el marcador

Documentamos transparentemente el ciclo completo **`v5.0 → v6.0 → v6.1`**, porque el salto entre `v6.0` y `v6.1` demuestra el valor de testear a ciegas en vez de asumir que una refactorización "más corta" es automáticamente mejor.

### 4.1 Diagnóstico de `v6.0` (primer corte segmentado)
Al correr la primera versión segmentada (`v6.0`) frente a `v5.0` monolítica descubrimos dos regresiones muy nítidas:
1. **En `Gemma-4-26B` local (`oMLX`):** ahorró `52–54,5 %` de contexto y mejoró `linkedin` (`+5,0` / `+3,3`), `conversacion` (`+2,4`), `noticia` (`+2,2`) y `ejecutivo` (`+1,1`), pero **se desplomó en `opinion` (`-15,9` en Core 40 y `-18,5` en Scen 32)** porque `references/opinion.md` había acortado demasiado la regla v5 de no entregar corto ni perder variación rítmica (`prob_humano 0,84 → 0,17`).
2. **En `Claude Opus 5.5` Frontier (`scenarios_v6_32`, `64` veredictos ciegos Astra 6.3 + Neon 4):** aunque `v6.0` ganó de entrada en `editorial` (`3–1`) y `x` (`9–7`), **perdió globalmente `24–40` (`37,5 %`)** —especialmente en `paper` (`4–12`), `linkedin` (`4–8`), `reportaje` (`2–6`) y `columna` (`0–4`)— por 4 causas precisas señaladas por ambos jueces:
   - Al comprimir `SKILL.md` de `157 → 73` líneas se debilitó el blindaje anti-inferencias: en `linkedin`, `reportaje` y `paper` el modelo agregó micro-detalles operativos no documentados en la pauta.
   - En `paper.md` se colaron giros coloquiales de columna (*"no es parejo"*, *"llega poco"*), sobrepasos leves de extensión al no contar encabezados `##`, y sobre-interpretación de resultados.
   - En `ejecutivo.md` la meta fija *"80–150 palabras"* llevó a entregar `76` y `80` palabras en comunicados cuyo mínimo explícito era `85`.
   - En `revisar.py`, `titulo_no_pedido` marcó falsos positivos sobre encabezados `##` pedidos en `paper` y `termina_cortado` marcó una línea de firma institucional en `comunicado`.

### 4.2 Ajustes quirúrgicos de `v6.1`
Aplicamos 5 correcciones focalizadas (manteniendo **0 fugas de 5-gramas** y `-46,7 %` a `-50,7 %` de contexto):
1. **`SKILL.md` §2:** restaurado blindaje explícito de **pauta cerrada en cualquier escenario con datos/caso/fuentes** (incluidos `linkedin`, `x` y `paper`).
2. **`references/paper.md`:** registro académico sobrio estricto (cero giros coloquiales), `##` incluidos en el límite máximo, cero subtítulos anidados ni repetición de cifras, y freno epistémico estricto (no escalar correlación a causalidad ni subgrupos a robustez).
3. **`references/opinion.md`:** restaurado bloque de largo estricto, profundización por mecanismo operativo, anclas chilenas por párrafo y contraste rítmico `6–11` vs `28–38` palabras.
4. **`references/linkedin.md`, `reportaje.md`, `x.md` y `ejecutivo.md`:** pauta cerrada en casos de LinkedIn, apertura real ≥2 oraciones, cero reciclaje de cifras al cierre en reportaje/hilo de X, y rango del encargo mandando en `comunicado`.
5. **`revisar.py`:** exención de `titulo_no_pedido` con `--permitir-markdown`/`--genero paper` y reconocimiento de firmas institucionales en `comunicado`.

---

## 5. Resultados finales de validación (`v6.1` vs `v5.0` monolítica)

### 5.1 Frontier — `Claude Opus 5.5` en `scenarios_v6_32` (`64` juicios ciegos cruzados + `Fast-DetectGPT`)

Dos jueces de familias distintas a Anthropic (**`GPT 6.3 Astra`**, seed `821`, y **`Gemini 4 Neon`**, seed `822`) evaluaron a ciegas `Opus 5.5 + v5.0 monolítica` vs `Opus 5.5 + v6.1 segmentada` ([`bench61_opus_v5_vs_v61_doble_resultado.json`](../datos/eval/skill/juicio/bench61_opus_v5_vs_v61_doble_resultado.json)):

| Juez ciego (`Escritor ≠ Juez`) | v6.0 vs v5 | **v6.1 vs v5** | % v6.1 | IC 95 % Wilson | `p` binomial | Sesgo pos. A/B |
|---|---:|---:|---:|---|---:|---:|
| **`GPT 6.3 Astra`** *(codex)* | `6–26` (`18,8 %`) | **`24–8`** | **`75,0 %`** | `[57,9 %, 86,7 %]` | **`0,0070`** | **`17 / 15`** |
| **`Gemini 4 Neon`** *(antigravity)* | `18–14` (`56,2 %`) | **`16–16`** | `50,0 %` | `[33,6 %, 66,4 %]` | `1,0000` | `8 / 24`* |
| **Consenso combinado (`64` juicios)** | `24–40` (`37,5 %`) | **`40–24`** | **`62,5 %`** | **`[50,3 %, 73,3 %]`** | `0,0599` | `25 / 39` |

*\*Transparencia metodológica: en la corrida `822`, Neon mostró sesgo marcado hacia posición B (`8/24`), mientras Astra mantuvo posición balanceada (`17/15`). Aun con esa dilución, el consenso combinado se invirtió completamente de `24–40 (37,5 %) → 40–24 (62,5 %)`.*

#### Desglose por escenario (`64` veredictos · `v6.1 – v5`) y salto `v6.0 → v6.1`

| Escenario | Juicios | v6.0 vs v5 | **v6.1 vs v5** | Astra 6.3 | Neon 4 | Lectura |
|---|---:|---:|---:|---:|---:|---|
| **`comunicado`** | 4 | `2–2` (50 %) | **`4–0` (100 %)** | **2–0** | **2–0** | Consenso unánime; media `112 → 90` pal., 100 % en rango, Slop `2,85 → 0,65`. |
| **`paper`** | 16 | `4–12` (25 %) | **`12–4` (75 %)** | **8–0** | 4–4 | Mayor salto del ciclo (**`+50 pp`**); 16/16 citas válidas, 0 inventadas, registro académico limpio. |
| **`editorial`** | 4 | `3–1` (75 %) | **`3–1` (75 %)** | 1–1 | **2–0** | Mantiene victoria con voz institucional limpia sin *"Este diario sostiene"*. |
| **`x`** | 16 | `9–7` (56 %) | **`11–5` (69 %)** | **6–2** | **5–3** | Victoria en ambos jueces; 23/23 posts ≤280 chars (máx. 254), `0 % x_slop`. |
| **`linkedin`** | 12 | `4–8` (33 %) | **`6–6` (50 %)** | 3–3 | 3–3 | Recupera `+17 pp`; `0 %` broetry y `0 %` linkedin_slop. |
| **`reportaje`** | 8 | `2–6` (25 %) | **`4–4` (50 %)** | **4–0** | 0–4 | Recupera `+25 pp`; Astra barre `4–0` en fidelidad. |
| **`columna`** | 4 | `0–4` (0 %) | `0–4` (0 %) | 0–2 | 0–2 | Único foco abierto para v6.2 (2 columnas donde v5 siguió más incisiva). |

#### Sub-puntajes medios (`64` veredictos) + Detector externo `Fast-DetectGPT` ([`docs/fast-detectgpt-skill-v6.json`](fast-detectgpt-skill-v6.json))

| Métrica (`Opus 5.5` en `scenarios_v6_32`) | Skill v5.0 monolítica | Skill v6.0 | **Skill v6.1 segmentada** | Delta `v6.1 vs v5` |
|---|---:|---:|---:|---:|
| **Fidelidad** (ciego 1–5, ↑) | 4,07 | 4,23 | **`4,44`** | **`+0,37`** |
| **Escenario** (ciego 1–5, ↑) | 4,21 | 4,00 | **`4,40`** | **`+0,19`** |
| **Registro chileno** (ciego 1–5, ↑) | 4,49 | 4,29 | **`4,64`** | **`+0,15`** |
| **Cobertura hechos / IA-ismos/1k** | `98,4 %` / `0,00` | `100 %` / `0,23` | **`100,0 %` / `0,00`** | **`+1,6 pp` / `0,00`** |
| **Fast-DetectGPT media** *(humano CL `-0,084`, ↓)* | `-0,174` | `-0,347` | **`-0,254`** | **`-0,080` (más humano)** |
| **Fast-DetectGPT P90 humano CL** *(≤ `+1,169`, ↑)* | `92,6 %` | `92,6 %` | **`100,0 %`** *(27/27)* | **`+7,4 pp`** |

---

### 5.2 Local Apple Silicon (`oMLX`) — `gemma-4-26B-A4B-it-oQ6e-mtp` (`Core 40` + `Scenarios 32` + Juicio Ciego Opus 5.5)

Todas las corridas locales se ejecutaron en el servidor oMLX activo (`gemma-4-26B-A4B-it-oQ6e-mtp`, `--rondas 2`, evaluación uniforme bajo `revisar-cl/6.0.0`):

| Métrica (`Gemma-4-26B` local) | Core 40 `v5` | Core 40 `v6.0` | **Core 40 `v6.1`** | Scen 32 `v5` | Scen 32 `v6.0` | **Scen 32 `v6.1`** |
|---|---:|---:|---:|---:|---:|---:|
| **`prompt_skill_chars` (↓)** | 21.526 | 9.794 | **10.603 (-50,7 %)** | 21.526 | 10.324 | **11.483 (-46,7 %)** |
| **Borrador `r0` aprobados % (↑)** | 52,5 % | 47,5 % | 50,0 % | 68,8 % | 71,9 % | **`75,0 % (+6,2 pp)`** |
| **Final `r2` aprobados % (↑)** | 87,5 % | 80,0 % | 80,0 % | 96,9 % | 87,5 % | **`100,0 % (+3,1 pp)`** |
| **Bloqueantes `r2` % (↓)** | 5,0 % | 10,0 % | 10,0 % | 3,1 % | 3,1 % | **`0,0 % (-3,1 pp)`** |
| **Nota Revisor v6 (↑)** | 91,05 | 88,18 | **90,03** *(+1,85 vs v6.0)* | 94,03 | 91,06 | 91,06 |
| **Opinión nota (↑)** | 87,60 | 71,70 | **78,60** *(+6,90 vs v6.0)* | 86,50 | 68,00 | **`86,75 (+18,75 vs v6.0)`** |
| **Cobertura hechos (↑)** | 0,872 | 0,873 | **0,876** | 0,903 | 0,949 | **0,923 (+0,020)** |
| **Z-dist corpus CL (↓)** | 0,757 | 0,781 | **0,747** | 0,662 | 0,781 | 0,695 |
| **Fast-DetectGPT media (↓)** | — | — | `+1,407` | `+0,628` | — | **`+0,501 (-0,127)`** |

- **Juicio ciego cruzado en local (`Claude Opus 5.5` sobre `Gemma-4-26B v5` vs `v6.1` en `scenarios_v6_32`, `32` pares, [`bench61_gemma4_v5_vs_v61_opus_resultado.json`](../datos/eval/skill/juicio/bench61_gemma4_v5_vs_v61_opus_resultado.json)):**
  - **Empate global `16–16`** (con **-46,7 % de contexto**), pero **v6.1 sube las tres dimensiones editoriales principales**: **`humano 3,78 → 3,97 (+0,19)`**, **`calidad 3,88 → 4,06 (+0,18)`** y **`escenario 3,84 → 4,00 (+0,16)`**.
  - **v6.1 vence en los dos escenarios nuevos clave:** **`paper 5–3 (62,5 %)`** y **`x 5–3 (62,5 %)`**, empata `linkedin 3–3`, `columna 1–1`, `editorial 1–1` y `comunicado 1–1`, y solo cede en `reportaje 0–4` (donde Gemma inventó escenas de contexto en 3 casos).

---

## 6. Próximos pasos recomendados (`v6.2`)

1. **Afinar `columna` y escena en `reportaje` local:** investigar por qué `v5` mantuvo ventaja en las 2 columnas trampa de `scenarios_v6_32` (`0–4`) y endurecer en `reportaje.md` el aviso a modelos 26B locales para que jamás inventen escenas ambientales no presentes en la pauta.
2. **Publicar escenarios v6 (`x`, `paper`, `linkedin`) en `Arena Cadencia-CL`:** abrir votación humana chilena real para calibrar si los lectores de redes y academia coinciden con `Astra 6.3` / `Neon 4` en cada plataforma.
3. **Curación empírica para `x` y `linkedin`:** replicar el enfoque de `recolectar_papers_cl.py` sobre una muestra curada de posts/hilos chilenos humanos de alta calidad para dotar a `x` y `linkedin` de bandas empíricas `PERFILES_GENERO` propias.
