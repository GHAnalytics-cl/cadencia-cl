# Skill v3 + Revisor v3.1: perfiles empíricos, fidelidad semántica y cierre del Goodhart Gap

**Fecha:** 15-dic-2026 · **Skill:** [`skills/escritura-chilena-humana/SKILL.md`](../skills/escritura-chilena-humana/SKILL.md) · **Revisor:** `revisar-cl/3.1.0` · **Ecosistema:** `cadencia-mcp` + Studio HTML (`--html`)

---

## 1. Punto de partida: autopsia de las 44 derrotas de v2

Al cruzar los 120 veredictos ciegos de Skill v2 (`opusF`, `neonF`, `gemmaF`), más del 80 % de las 44 derrotas se explicó por cuatro causas concretas:

1. **La trampa de «entrega corto» (14/44 derrotas):** al relajar el mínimo al 80 % para evitar invenciones de Gemma, modelos fuertes como Opus y Neon entregaron noticias de 238–275 palabras (6/7 derrotas de Opus en noticias) y columnas/editoriales bajo el mínimo pedido.
2. **Sequedad en opinión (8/44 derrotas):** prohibir todo dato externo en bloque asustó a los modelos en columnas y editoriales, dejándolos sin geografía chilena real ni diagnóstico institucional concreto (`Neon columnas 2–6`, `Opus editoriales 2–4`).
3. **Invención sin cifras y reciclaje de datos (9/44 derrotas):** frases como *«según antecedentes municipales»*, *«datos bancarios»*, *«matrícula gratuita»* o repetir la misma cifra en tres párrafos pasaban limpias por el revisor v2.
4. **Detalles deterministas de formato y léxico (5/44 derrotas):** `n_palabras` descalzado en JSON (`ood-formato-03`), *«docente jefe»* en vez de *«profesor jefe»*, y calcos como *«gasto de tiempo de cero»*.

---

## 2. Base empírica: radiografía de 14.455 artículos chilenos pre-2022

Con [`scripts/radiografia_corpus.py`](../scripts/radiografia_corpus.py) y el estudio completo en [`anatomia-prosa-chilena.md`](anatomia-prosa-chilena.md) (8,15 millones de palabras pre-noviembre 2022 contrastadas contra IA sobre las mismas pautas), comprobamos que no existe una sola cadencia chilena:

- **Párrafos por subgénero:** `noticia` promedia **1,87** oraciones/párrafo (`55,7 %` de 1 oración), `editorial` **2,34** y `columna` **3,10**.
- **Atribución real:** en noticias chilenas, `dijo` (`7,45/10k`) lidera 10× sobre IA (`0,75/10k`), mientras `agregó` e `indicó` caen a `0,00` en IA.
- **Huellas ocultas de apertura y cierre:** `25,2 %` de las columnas de IA abre con molde existencial (*«Hay una paradoja…»*) vs. **`0,7 %`** en 418 columnas chilenas (**36×**); `42,0 %` de las noticias chilenas cierra con cita vs. **`1,9 %`** en IA (**22×**), mientras `24,7 %` de las salidas IA cierra con cuatro fórmulas casi ausentes en humanos (*«seguirá siendo una promesa»*, *«no es solo… sino»*, *«la pregunta es»*).
- **Líderes del corpus:** **CIPER** (`CV 0,704`, `18,5` pal./oración, `7,91` anclas/100p) y **Ex-Ante** (`CV 0,604`, menor tasa de nominalizaciones del país: `4,15/100p`).

---

## 3. Qué introduce Skill v3 + `revisar-cl/3.1.0`

1. **Dos regímenes de hechos en `SKILL.md` §2:**
   - **Régimen A (pauta cerrada):** `noticia`, `correo`, `reescritura`, `minuta`, `comunicado`, `JSON` — cero invención, cobertura completa de hechos y sin repetir cifras para rellenar.
   - **Régimen B (opinión):** `columna`, `editorial`, `linkedin` — cero cifras/anécdotas inventadas, pero **sí conocimiento público verificable de Chile** (geografía real, instituciones, mecanismos y contraargumento rebatido) y mínimo estricto de palabras (`95 %`).
2. **Perfiles empíricos por subgénero (`PERFILES_GENERO`):** `revisar.py` aplica las bandas reales `p10–p90` de `noticia`, `columna` y `editorial` medidas sobre los 14.455 artículos pre-IA.
3. **Fidelidad ampliada y cero omisiones:** `revisar_cobertura_pauta` (`hecho_omitido`), `invencion_sin_cifras`, `repeticion_datos`, aritmética de intervalos horarios (`11:15`–`12:05` = `50` min), verificación exacta de `n_palabras` en JSON (con `"21:00"` contado como 1 palabra) y liberación de cifras públicas verificables en Régimen B.
4. **Cierre del Goodhart Gap (v3.1):** tope de aporte positivo del logit en `[p10, p90]`, penalización de sobre-optimización artificial (`exceso_mente`, `exceso_punto_coma`, `exceso_triadas`, `jerga_corporativa_acumulada`), preguntas retóricas bloqueadas también en editoriales y nuevos patrones empíricos (`apertura_existencial`, `cierre_seguira_siendo`).

---

## 4. Evaluación ciega cruzada (56 comparaciones · 3 familias)

Siempre **Escritor ≠ Juez** (orden A/B barajado con clave separada vía [`scripts/juicio_ciego_ab.py`](../scripts/juicio_ciego_ab.py)):

### A. Skill v3 vs. Skill v2 en los 16 casos difíciles OOD (donde v2 concentraba derrotas)

| Escritor | Juez | Gana v3 | Gana v2 | Opinión (col + ed) | Fidelidad v2 → v3 | Registro CL v2 → v3 |
|---|---|---:|---:|---:|---|---|
| **`Opus 5.5`** | `Neon 4` | **10** | 6 | **8–2** (`Ed 4–0`, `Col 4–2`) | 4,81 → **5,00** | 4,44 → **4,69** |
| **`Neon 4`** | `Opus 5.5` | **8** | 8 | **6–4** (`Col 4–2`, `Ed 2–2`) | 4,50 → 4,44 | 4,00 → 3,81 |
| **Total 32 casos** | | **18** | 14 | **14–6 (70 %)** | | **Chat 2–0** |

- **Techo de sequedad resuelto:** en opinión (columnas + editoriales), **v3 venció a v2 14–6**, revirtiendo tanto las derrotas de columnas de Neon (`2–6` en v2 → `4–2` en v3) como las de editoriales de Opus (`2–4` en v2 → **`4–0`** en v3).
- **Qué originó las derrotas y cómo se corrigió en v3.1:** 2 derrotas (`ood-formato-03` en ambos modelos) se debieron exclusivamente a que `_RE_PALABRA` partía `"21:00"` en 2 tokens; y 6 derrotas en noticias cortas (`01, 03, 08`) se debieron a repetir cifras por el umbral rígido de `90 %`. Ambas causas quedaron corregidas en `revisar-cl/3.1.0`.

### B. Nuevo benchmark profesional chileno (12 prompts: LinkedIn, minutas, comunicados) — Skill v3 vs. Base sin Skill

| Escritor | Juez | Gana v3 | Gana Base | LinkedIn | Comunicados | Minutas | Fidelidad Base → v3 |
|---|---|---:|---:|---:|---:|---:|---|
| **`Neon 4`** | `Astra 6.3` | **11** | 1 | **4–0** | **4–0** | **3–1** | 2,25 → **3,58** (+1,33) |
| **`Astra 6.3`** | `Neon 4` | 4 | 8 | **3–1** | 1–3 | 0–4 | 5,00 → 5,00 |
| **Total 24 casos** | | **15** | 9 | **7–1** | 5–3 | 3–5 | |

Las derrotas de Astra en comunicados y minutas revelaron dos omisiones de redacción en `SKILL.md` v3 (saludo cordial / trato plural en comunicados y encabezado sobrio de identificación en minutas) más un falso positivo de `_RE_LARGO_INSTRUCCION` sobre `(140 a 220 palabras)` y dos puntos de rótulos Markdown. Todo quedó resuelto en **v3.1**.

---

## 5. Experimento Goodhart Gap y Red-Team Adversarial

En [`goodhart-gap-experimento.md`](goodhart-gap-experimento.md) optimizamos agresivamente 8 prompts OOD a través de `r0 → r1 → r2 → r4` buscando exprimir la nota a 100/100:

| Ronda | Nota `v3.0` | Nota **`v3.1` (anti-Goodhart)** | Sobrepasos `+logit` (`v3.0`) | Diagnóstico |
|---|---:|---:|---:|---|
| `r0` (borrador v3) | 84,4 | **88,9** | 10 | Subida en `v3.1` al liberar cifras públicas legítimas en Régimen B. |
| `r1` (1 ronda) | 98,4 | **98,4** | 11 | Elimina 92 % de los problemas reales. |
| `r2` (2 rondas, óptimo §0) | 99,1 | **99,2** | **9** | Óptimo real: prosa viva dentro de `p10–p90` chileno. |
| `r4` (sobre-optimización) | 100,0 | **97,6** *(↓ −1,6)* | 42 *(4,7×)* | **`v3.1` invierte la curva:** el gaming en `r4` ahora saca **peor nota** que `r2`. |

Además, la suite adversarial reproducible [`scripts/redteam_revisor.py`](../scripts/redteam_revisor.py) ([`redteam-revisor-v3.json`](redteam-revisor-v3.json)) verifica **8/8 ataques detectados (100 %)** y **3/3 controles humanos limpios (`97–100/100`)** en CI.

---

## 6. Salto de producto: `cadencia-mcp`, Studio HTML y paquete universal

- **Instalación universal sin exigir Apple Silicon:** `mlx-lm` pasa a extra opcional `[mlx]` en [`pyproject.toml`](../pyproject.toml).
- **Servidor MCP cero dependencias (`cadencia-mcp`):** [`src/cadencia_cl/mcp_server.py`](../src/cadencia_cl/mcp_server.py) expone `revisar_texto`, `verificar_pauta`, `comparar_borradores`, `guia_por_genero`, `exportar_informe_html` y el recurso `SKILL.md` por stdio JSON-RPC 2.0.
- **Studio visual interactivo (`cadencia-revisar --html`):** [`src/cadencia_cl/studio_html.py`](../src/cadencia_cl/studio_html.py) genera un informe HTML autónomo offline con mapa de calor oración por oración, curva SVG de burstiness y tabla comparativa contra percentiles `p10–p90` de prensa chilena pre-2022.
- **Instalador multi-agente:** [`scripts/instalar_skill.py`](../scripts/instalar_skill.py) instala la Skill v3.1 en Claude Code, Codex, Cursor y Antigravity e imprime el bloque JSON de MCP.

---

## 7. Actualización 100 % local en oMLX con Skill v3.1 (4 modelos livianos, sin GLM)

Evaluamos los 4 modelos locales livianos disponibles en oMLX sobre los mismos **28 prompts v3** (`16 difíciles OOD + 12 profesionales`: LinkedIn, minutas, comunicados) con **2 rondas de `revisar-cl/3.1.0`**, más dos juicios ciegos cruzados hechos por Neon 4 (`localTop2`: Gemma vs Qwen4 en los 28 casos; `gemmaV31`: Gemma v2 vs v3.1 en los 16 difíciles OOD):

| Puesto | Modelo local (oMLX + Skill v3.1) | Peso | Tiempo (28×2r) | Nota `r0 → final` | Aprueba | Bloq. | `SlopBench` (↓) | Juicio ciego (Neon 4) |
|---|---|---:|---:|---|---:|---:|---:|---|
| **#1** | **`gemma-4-26B-A4B-it-oQ6e-mtp`** | **21 GB** | **252 s** | `76,0 →` **`92,5`** | **96,4 %** | **0,0 %** | 8,77 | **Gana `22–6` a Qwen4** *(Fid `4,57` · Reg `4,39` · Cal `3,96`)* · vs v2 `8–8` *(Fmt `3,56→4,06`)* |
| **#2** | `Qwen4-35B-A3B-oQ6e-mtp` (`t=0,65`) | 45 GB | 274 s | `80,9 →` `92,0` | 96,4 % | 3,6 % | **7,22** | Pierde **`6–22`** *(Fid `2,93` · Reg `2,89` · Cal `2,57`)* · `0/28` fugas CJK |
| **#3** | `Inkling-2-Mini-oQ6e-mtp` | 17 GB | 2.071 s | `69,4 →` `83,1` | 67,9 % | 3,6 % | 8,46 | Fuerte en noticias/comunicados (`89–99`), débil en opinión (`68–70`) |
| **#4** | `Qwen3.8-27B-oQ4e-mtp` (`t=0,65`) | 16 GB | ~570 s | `71,2 →` `80,4` | 53,6 % | 17,9 % | 8,97 | Rezagado en editoriales (`70,0`) y noticias (`75,0`) |

**Conclusión local v3.1:** **`gemma-4-26B-A4B-it-oQ6e-mtp` (`21 GB`) + Skill v3.1** se consolida como el **#1 indiscutido 100 % local en Apple Silicon**: es el más rápido (`252 s`), ocupa menos de la mitad de RAM que `Qwen4-35B`, logra `0 %` bloqueantes y **`96,4 %`** de aprobación, y barre **`22–6`** en juicio ciego (`6–0` en columnas, `4–0` en editoriales, `3–1` en noticias, LinkedIn y comunicados). Aunque `revisar-cl/3.1.0` le borró a `Qwen4-35B` las fugas CJK (`0/28`), en prosa sigue inventando geografía/leyes chilenas y deslizando palabras rotas (*«aguacate»* en Petorca, *«Maipú cerca de Talca»*, ley falsa `21.143`).

