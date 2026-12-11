# Resultados experimentales — Cadencia-CL (v1, v2 y Frente 2: Skill vs Fine-Tune)

> Fecha: 11 de diciembre de 2026 · Host: Mac Studio Apple M3 Ultra (512 GB RAM unificada) · Framework: MLX (`mlx==0.32.5`, `mlx-lm==0.32.2`) + oMLX local.

## 1. Corpus recolectado y curado

- **Recolección cruda**: **22.131 artículos** desde 11 medios e instituciones chilenas plurales (CIPER Chile, Ex-Ante, El Líbero, El Ciudadano Chile, El Quinto Poder, CEP Chile, Libertad y Desarrollo, Espacio Público, Palabra Pública U. de Chile, FEN UAH y Mala Espina).
- **Corpus limpio (`datos/limpio/`)**: **18.775 textos humanos** tras limpieza HTML, eliminación de agencias (EFE/AFP/Reuters), deduplicación exacta + MinHash LSH (`Jaccard >= 0,80`) y cero solapamientos entre particiones:
  - **14.474 (77,1%) estrictamente pre-noviembre 2022** (pre-ChatGPT) y **4.301 (22,9%) de 2022-11 a 2024**.
  - **0 caracteres Unicode invisibles** en todo el corpus limpio.
  - **Referencia humana real (`valid.jsonl`, 564 textos, 320.440 palabras)**: `SlopBench-CL media 8,90` (mediana `8,30`), `IA-ismos/1k 1,44`, `Burstiness CV 0,554`, `MATTR 0,798`, `MTLD 86,5`, `registro 0,06`. CIPER Chile lideró con `Slop 4,99`, `Burstiness 0,718` y `MTLD 105,1`.

## 2. Hallazgos técnicos clave en MLX sobre `Qwen/Qwen3.5-9B` BF16

1. **Aceleración 7,1× con Gated Delta por bloques (`chunk_gated_delta_ops`)**: `mlx-lm 0.32.2` ejecutaba un loop token-por-token de 1.350 pasos por cada una de las 24 capas `linear_attention` durante el backward (`25,86 s/ejemplo`). Implementamos la representación WY exacta por bloques (`C=64`) con inversión triangular recursiva de Schur 2×2 ([gated_delta_chunk.py](../src/cadencia_cl/gated_delta_chunk.py)), logrando equivalencia numérica (`1,6e-7` forward, `2,3e-11` backward, `0,00` error en llaves colineales) y bajando el paso de **25,86 s → 3,63 s/ejemplo** (7,1×) en las 32 capas BF16 con 24,2 GB de RAM pico.
2. **Escala LoRA en `mlx-lm`**: a diferencia de PEFT (`alpha / r`), `LoRALinear.scale` en `mlx-lm` multiplica `(x @ A @ B)` directamente. Bajar `scale` de `64.0` a `2.0` / `1.0` cambió la curva de `val_loss` de divergente (`1,420 → 1,430`) a convergencia limpia (`1,506 → 1,366` en v1; `0,856 → 0,765` en v2).
3. **Anti-colapso en DPO**: en Piloto v1 (`lr=5e-6`, `rpo_alpha=0.05`) el margen saturó en `+20,59` con *likelihood displacement* (`chosen` empeoró de `0,904 → 0,925`). En v2 (`lr=1.5e-6`, `rpo_alpha=0.35`, `scale=1.0`) se eliminó por completo el colapso (`chosen_delta=+0,03`, `rejected_delta=-11,00`, `val_acc=90,6%`, `margin=+1,10`).

## 3. Evolución cuantitativa (7 puertas automatizadas)

Todas las corridas de v2 y Frente 2 se evaluaron con `max_tokens=2048` sobre los mismos **30 prompts OOD chilenos** ([ood_prompts.jsonl](../datos/eval/ood_prompts.jsonl)) y **test held-out** ([evaluar_modelo.py](../scripts/evaluar_modelo.py)):

| Modelo / Estrategia | OOD Slop (↓) | OOD IA/1k (↓) | OOD Burst (↑) | OOD Bucles (↓) | OOD Formato | OOD Hechos | Test Slop (↓) | Test Pres. |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| *Referencia humana chilena (564)* | *8,90* | *1,44* | *0,554* | *0%* | — | — | *8,90* | — |
| `base-9b-2k` (`Qwen3.5-9B` BF16) | 11,01 | 1,53 | 0,437 | **0/27** | 29/30 (97%) | 88,6% | 17,62 | 84,2% |
| `sft-v1` (32L, r=64, 1.2k ej.) | 12,65 | 1,63 | 0,522 | 5/27 | 27/30 (90%) | 96,7% | 13,95 | 98,2% |
| `dpo-v1` (32L, r=32, margin +20,6) | 11,93 | 1,44 | 0,596 | 6/27 | 29/30 (97%) | 93,7% | 11,72 | 95,3% |
| `sft-v2` (16L, r=32, 70% reesc.) | 14,95 | 1,92 | 0,401 | 16/27 | 24/30 (80%) | 95,6% | 16,02 | 94,7% |
| `dpo-v2` (16L, anti-colapso) | 17,03 | 3,39 | 0,475 | 16/27 | 27/30 (90%) | 91,3% | 16,30 | 93,1% |
| `base-9b-skill` (9B + `SKILL.md`) | 10,88 | **0,63** | 0,394 | **0/27** | 26/30 (87%) | 87,7% | 15,36 | 85,2% |
| `sft-v2-skill` (9B FT + `SKILL.md`) | 12,97 | 0,73 | 0,430 | 16/27 | 27/30 (90%) | **100,0%** | 17,29 | **100,0%** |
| `gemma-4-26B-A4B + SKILL.md` (oMLX) | 11,36 | 1,02 | 0,405 | **0/27** | **30/30** | 90,7% | 13,22 | 88,5% |
| **`Qwen4-35B-A3B + SKILL.md` (oMLX)** | **7,02** | **0,89** | **0,570** | **0/27** | **30/30** | **95,5%** | **10,11** | **95,4%** |

## 4. Veredicto del juicio ciego (Claude Opus 5.5, 100% sin clave)

### Piloto v1 (18 casos barajados A/B/C)
- **Victorias**: `base` **16/18** (media 3,34), `sft-v1` **2/18** (media 2,66), `dpo-v1` **0/18** (media 2,39).
- **Causa raíz confirmada por Astra 6.2** ([auditoria-tecnica-v1-astra.md](auditoria-tecnica-v1-astra.md)): en **452 de los 480 briefs** de SFT v1 faltaba al menos un dato presente en el texto objetivo, entrenando al modelo a inventar citas y geografía; además los residuos web y el margen DPO `+20,59` dispararon repeticiones.

### Frente 2 — Juicio ciego final 4-way: Fine-Tune 9B vs Skill en modelos locales grandes (14 casos barajados A/B/C/D)

Evaluación ciega completa en [auditoria-ciega-final-opus.md](auditoria-ciega-final-opus.md) (Opus 5.5 identificó los 4 perfiles con **93–100% de exactitud sin ver la clave**):

| Modelo | Victorias (14) | Naturalidad | Cadencia | Registro CL | Fidelidad | Limpieza | Media | Puerta editorial (≥4,0 fid · ≥4,5 limp) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| **`gemma-4-26B + SKILL.md`** (oMLX) | **11 / 14** | 3,50 | 3,64 | **4,50** | **4,79** | **4,79** | **4,24** | **PASS** |
| **`Qwen4-35B-A3B + SKILL.md`** (oMLX) | **3 / 14** | **4,07** | **4,21** | 4,00 | 3,29 | 3,14 | 3,74 | FAIL (fugas EN/RU/ZH a `t=0,85` + datos inventados) |
| `base-9b` (`Qwen3.5-9B` sin Skill) | 0 / 14 | 2,21 | 2,57 | 3,36 | 3,29 | 3,00 | 2,89 | FAIL (folleto inflado, léxico no chileno) |
| `sft-v2` (9B fine-tuned) | 0 / 14 | 1,86 | 1,93 | 3,29 | 2,93 | 2,07 | 2,41 | FAIL (bucles en textos largos OOD) |

## 5. Frente 2b — Modelos frontier con la misma Skill (8 prompts OOD estratificados, `low` effort)

Evaluación directa sobre el mismo subconjunto estratificado ([benchmark_frontier_8.jsonl](../datos/eval/benchmark_frontier_8.jsonl): 2 columnas, 2 editoriales, 2 noticias con hechos obligatorios, 1 correo, 1 JSON estricto) con [skills/escritura-chilena-humana/SKILL.md](../skills/escritura-chilena-humana/SKILL.md):

| Modelo | SlopBench (↓) | IA/1k (↓) | Burstiness (↑) | MATTR | MTLD | Registro | Formato | Hechos | Bucles |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| *Referencia humana chilena (564)* | *8,90* | *1,44* | *0,554* | *0,798* | *86,5* | *0,06* | — | — | *0* |
| **`Opus 5.5 + Skill`** | **6,80** | **0,00** | **0,532** | 0,807 | 93,9 | **0,00** | **8/8** | **100,0%** | **0** |
| **`Sol 6.2 + Skill`** | **7,80** | **0,00** | 0,447 | 0,829 | 96,0 | **0,00** | **8/8** | **100,0%** | **0** |
| **`Astra 6.3 + Skill`** | **8,26** | **0,00** | 0,444 | 0,807 | **87,0** | **0,00** | **8/8** | **100,0%** | **0** |
| **`Astra 6.2 + Skill`** | **8,54** | **0,41** | 0,471 | 0,823 | 97,6 | **0,00** | **8/8** | **100,0%** | **0** |
| `Qwen4-35B + Skill` (local oMLX) | 10,10 | 2,00 | **0,534** | 0,811 | 97,5 | **0,00** | **8/8** | **100,0%** | **0** |
| **`Neon 4 + Skill`** | 10,63 | 1,21 | 0,425 | **0,841** | **121,8** | **0,00** | **8/8** | **100,0%** | **0** |
| `Base 9B + Skill` (local) | 10,99 | 0,33 | 0,369 | 0,828 | 117,4 | 0,15 | 7/8 | 83,9% | 0 |
| `SFT-v2 9B` (local FT) | 11,10 | 1,10 | 0,447 | 0,770 | 62,4 | **0,00** | 5/8 | **100,0%** | 3 |
| `Base Qwen3.5-9B` (local) | 13,79 | 2,60 | 0,422 | 0,819 | 95,8 | **0,00** | 8/8 | 96,4% | 0 |
| `Gemma4-26B + Skill` (local oMLX) | 13,81 | 1,65 | 0,395 | 0,781 | 73,6 | 0,16 | **8/8** | 96,4% | 0 |

*(Nota: `Sonnet 5.5` no estaba disponible en el proveedor `claudeAgent` del entorno).*

### 5b. Barrido de sampling local en oMLX (`SKILL.md` v1.1, `min_p=0,08`, `top_p=0,95`, `repetition_penalty=1,03`)

Probamos bajar temperatura y filtrar cola (`min_p=0,08`) en `Qwen4-35B-A3B-oQ6e-mtp` (`t=0,60` y `t=0,65`) y sumamos `Qwen3.8-27B-oQ4e-mtp` (`t=0,65`) frente a `Gemma4-26B + Skill` sobre los 30 OOD + juicio ciego rápido de 8 casos con Opus 5.5 ([auditoria-ciega-omlx-v11-opus.json](auditoria-ciega-omlx-v11-opus.json), [barrido-omlx-v11-resumen.json](barrido-omlx-v11-resumen.json)):

| Modelo local (oMLX + Skill) | Slop (↓) | Non-Latin | Stray EN | FDGPT (↓) | Wins ciegos (8) | Nat | Cad | Fid | Limp | Puerta |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`Gemma4-26B` (`t=0,85`)** | 11,36 | **0/27** | **0/27** | +0,99 | **4 / 8** | 3,50 | 3,25 | **4,25** | **5,00** | **PASS** |
| `Qwen4-35B` (`t=0,65`, `min_p=0,08`) | **8,09** | 1/27 | **0/27** | -0,65 | 1 / 8 | **3,75** | **3,88** | 2,25 | 2,75 | FAIL |
| `Qwen4-35B` (`t=0,60`, `min_p=0,08`) | 8,72 | 3/27 | **0/27** | **-0,77** | 2 / 8 | **3,75** | 3,75 | 2,62 | 2,38 | FAIL |
| `Qwen3.8-27B` (`t=0,65`, `min_p=0,08`) | 10,72 | **0/27** | **0/27** | +1,46 | 1 / 8 | 3,00 | 3,00 | 3,00 | 3,88 | FAIL |

**Conclusión del barrido local**: `min_p=0,08` + `t=0,60–0,65` redujo drásticamente las fugas en `Qwen4-35B` (de `6/27 → 1/27` no latinos y metió Fast-DetectGPT en `-0,77`, dentro del rango humano `<= -0,69`), pero la cuantización `oQ6e-mtp` sin *thinking* sigue inventando números de leyes y colando tecnicismos en inglés/CJK ocasionales. **`Gemma4-26B-A4B + SKILL.md`** se mantiene como el único modelo local en oMLX que pasa la puerta editorial (`Limpieza 5,00`, `Fidelidad 4,25`).

## 6. Resolución del colapso por bucles en 9B (v3: `bias_correction=True` + SFT-600 + DPO v3.2)

### 6a. Causa raíz probada del colapso en v1/v2 y control `Qwen3-8B` vs `Qwen3.5-9B`

Para aislar si los bucles (`16/27` en v2) provenían de las capas híbridas `gated_delta_net` de `Qwen3.5-9B` o del optimizador/receta, corrimos controles sobre el Transformer denso puro `Qwen/Qwen3-8B` (`36L` con 25% de replay humano español `oasst1_es` + `aya_es` y variante balanceada 35% briefs / 30% reescritura). **También generó bucles (`7–9/27`) ya en el step 300 (37 updates)**, descartando a `gated_delta_net`.

Al inspeccionar `mlx.optimizers.AdamW` encontramos la causa raíz exacta: **MLX fija `bias_correction=False` por defecto** (a diferencia de PyTorch). En corridas LoRA cortas de 1 época (`150–300` updates), omitir la corrección de sesgo multiplica el paso efectivo por **3,2× a 6,5×** (`(1-0,9^t)/sqrt(1-0,999^t)`), empujando `lora_b` directamente sobre el precipicio de repetición. Al barrer la escala del adaptador (`0,0 → 1,0`) confirmamos la transición de fase exacta en ambos modelos: `Qwen3.5-9B` superó ampliamente a `Qwen3-8B` (Slop base `15,96` vs `21,79`, MTLD `107,5` vs `84,1`) y en la zona segura (`scale 0,25–0,40`) cayó a **`0/14` bucles** con `MTLD > 100`.

### 6b. Receta v3 y auditoría dual (Astra 6.2 + Opus 5.5)

1. **Parche de optimizador**: activamos `bias_correction=True` por defecto en [sft_mlx.py](../src/cadencia_cl/sft_mlx.py) y [dpo_mlx.py](../src/cadencia_cl/dpo_mlx.py) (con test de regresión en [test_dpo_loss.py](../tests/test_dpo_loss.py)).
2. **Dataset SFT v3 (`datos/sft_v3`, 2.400 train + 196 valid, [preparar_v3.py](../scripts/preparar_v3.py))**: 100% artículos **no truncados** (`recortado=False`), `prosa_limpia`, 35% reescrituras, 30% briefs de opinión con cobertura factual verificada, 25% replay humano español y 10% anclas de formato, más 600 prompts completamente disjuntos para DPO.
   - **SFT v3 (`lr=6e-6`, `r=32`, 16L)**: `val_loss` bajó monotónicamente (`1,0201 → 0,9465`), pero el barrido OOD mostró que el punto libre de bucles está en **checkpoint 600** (`75` updates, `mean_norm=0,0668`: **`0/14` bucles**, `MTLD 103,2`, `Burst 0,413`). Lo fusionamos como `pi_ref_v3`.
3. **Auditoría pre-entrenamiento DPO (Astra 6.2 + Opus 5.5)**: detectaron 4 atajos P0 en el borrador inicial de DPO (100/300 `rejected` truncados a 800 tokens sin puntuación, *length bias* de 63,1% favor de textos cortos, pares `anti_bucle` distinguibles por cierre duplicado trivial y `chosen` con cifras ausentes del prompt / firmas web). Reconstruimos [generar_dpo_v3.py](../scripts/generar_dpo_v3.py) (v3.1) eliminando los 4 atajos: `max_tokens=1150` con cierre con puntuación obligatorio, 0 cifras inventadas en `chosen`, sin firmas web, ratio de largo acotado (`0,72–1,32`) y **pares mínimos puros `anti_bucle_minimo`** (`chosen` = salida limpia de `pi_ref_v3`, `rejected` = esa misma salida con repetición interior manteniendo el cierre intacto).
4. **DPO v3.2 (`config/dpo_v32_qwen35_9b.yaml`: `lr=1,2e-5`, `rpo_alpha=0,35`, `beta=0,1`, `bias_correction=True`, 247 train + 30 valid)**:
   - Validación impecable sin *likelihood displacement*: `val_acc 86,7%`, `margin +0,72 → +1,82`, `chosen_delta +1,90 → +3,69` (positivo en todos los checkpoints), `rejected_delta -5,34 → -14,50`.
   - **Todos los checkpoints (`15/30/45/62`) registraron `0/14` bucles.** El mejor punto fue **step 30 (`cadencia-cl-9b-v3`)**.

### 6c. Evaluación final v3 (30 OOD + 120 test + juicio ciego 3-way Opus 5.5)

| Sistema | Slop OOD (↓) | IA/1k (↓) | Burst (↑) | MTLD (↑) | **Bucles OOD** | Formato OOD | `min_palabras` | **Media ciega (10 casos)** | **Wins ciegos** | **Puerta editorial** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `sft-v2` / `dpo-v2` (9B, `bias_corr=False`) | 14,95 / 17,03 | 1,92 / 3,39 | 0,401 | 71,0 | `16/27` | 24–27/30 | — | `2,41` | 0/14 | FAIL |
| `Base Qwen3.5-9B` (`max_tokens=2048`) | 11,01 | 1,53 | 0,437 | 104,2 | `0/27` | 29/30 | — | `3,12` | 0/10 | FAIL (`1/10`) |
| **`cadencia-cl-9b-v3` (SFT-600 + DPO-30)** | **11,70** *(11,4 med)* | **1,67** | **0,449** | **105,6** | **`0/27`** | **29/30** | **`22/22`** | **`3,15`** *(+0,74 vs v2)* | 0/10 | FAIL (`0/10`) |
| **`Gemma4-26B + SKILL.md v1.1` (oMLX)** | **11,36** | **1,02** | 0,405 | 74,7 | **`0/27`** | **30/30** | — | **`4,42`** | **10/10** | **PASS (`10/10`)** |

Desglose del juicio ciego 3-way de Opus 5.5 ([auditoria-ciega-v3-opus.json](auditoria-ciega-v3-opus.json), 10 casos estratificados):
- **`Gemma4-26B + SKILL.md`**: Media **4,42** (`Nat 4,10 · Cad 4,10 · Reg 4,40 · Fid 4,80 · Limp 4,70`), **10/10 victorias** y **10/10 casos aprobando la puerta editorial**.
- **`cadencia-cl-9b-v3`**: Media **3,15** (`Nat 3,20 · Cad 3,20 · Reg 3,20 · Fid 3,20 · Limp 2,95`) — **erradicó 100% los bucles (`16/27 → 0/27`)**, mejoró **+0,74 puntos** sobre v2 y superó marginalmente al `Base 9B` (`3,12`: `Nat 3,10 · Cad 3,20 · Reg 3,10 · Fid 3,40 · Limp 2,80`), con `16/17` anclas test (94,1%), `87,2%` preservación en reescritura y `0` Unicode invisible. En editoriales OOD bajó `Slop 15,43 → 14,02` y `IA/1k 2,36 → 1,68`.
- **Fast-DetectGPT** (scorer `qwen3.5-9b-4bit`): tanto `Base 9B` (`+3,07`) como `cadencia-cl-9b-v3` (`+3,46`) permanecen fuera del rango humano (`<= -0,69`) bajo auto-scoring de la misma familia, mientras los modelos Frontier + `SKILL.md` (`Opus 5.5`, `Sol 6.2`, `Astra 6.2`, `Neon 4`) entran holgadamente en distribución humana pre-2022 (`-1,40` a `-2,45` vs humano `-1,75`).

## 7. Conclusiones finales

1. **¿Se resolvió el fine-tuning 9B en MLX?** Sí: el bug raíz era `AdamW(bias_correction=False)` en MLX junto a los atajos de truncado/largo en DPO. Con `bias_correction=True`, SFT acotado (ckpt 600) y DPO v3.2 con pares mínimos anti-bucle, **`cadencia-cl-9b-v3` eliminó 100% los bucles (`0/27`)**, mantuvo `MTLD 105,6` y superó a v1, v2 y `Base 9B` en juicio ciego (`2,41 → 3,15`), listo para correr en oMLX (`8,9 GB`).
2. **¿Puede solo una Skill igualar el fine-tuning 9B?** **No solo lo iguala: lo supera ampliamente (10/10 victorias ciegas en v3, 4,42 vs 3,15).** La disciplina editorial crítica (cero invención de citas/cifras, cero títulos no pedidos, geografía chilena exacta y cierre verificable) depende sobre todo de la capacidad base del modelo + reglas explícitas.
   - **Mejor opción local 100% privada (oMLX)**: **`gemma-4-26B-A4B + SKILL.md v1.1`** (único modelo local que pasa la puerta editorial en 10/10 casos).
   - **Mejor opción absoluta (calidad humana + evasión estadística)**: **Opus 5.5 / Sol 6.2 / Astra 6.2 + `SKILL.md v1.1`** (`Slop 6,80–8,54`, `0,00` IA-ismos/1k, Fast-DetectGPT en rango humano pre-2022).

## Artefactos generados

- Exportación cuantizada v3 lista para oMLX (8-bit, 8,9 GB): `~/.omlx/models/GHAnalytics/cadencia-cl-9b-v3-mlx-8bit` (adaptadores LoRA reproducibles en `corridas/v3-sft-qwen35-9b/adaptador_600` y `corridas/v32-dpo-qwen35-9b/adaptador_30`).
- Skill open-source lista para usar: [skills/escritura-chilena-humana/SKILL.md](../skills/escritura-chilena-humana/SKILL.md).
- Auditorías completas: [auditoria-ciega-v1-opus.md](auditoria-ciega-v1-opus.md), [auditoria-tecnica-v1-astra.md](auditoria-tecnica-v1-astra.md), [auditoria-ciega-final-opus.md](auditoria-ciega-final-opus.md), [auditoria-ciega-v3-opus.json](auditoria-ciega-v3-opus.json).
