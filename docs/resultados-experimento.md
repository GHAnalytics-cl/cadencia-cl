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

## 6. Conclusiones y próximos pasos (v3)

1. **¿Puede una Skill en un modelo local grande igualar o superar al fine-tuning 9B?**
   **Sí, hoy por amplio margen (14/14 victorias ciegas)**. Con [skills/escritura-chilena-humana/SKILL.md](../skills/escritura-chilena-humana/SKILL.md):
   - **`gemma-4-26B-A4B + Skill`** es la opción **lista para producción hoy** (única en pasar la puerta editorial estricta: `Fidelidad 4,79`, `Limpieza 4,79`, `Registro CL 4,50`, `30/30` formato, `0` bucles).
   - **`Qwen4-35B-A3B + Skill`** produce la **prosa más humana del experimento** (`Naturalidad 4,07`, `Cadencia 4,21`, `Slop 7,02`, `Burstiness 0,570`), pero a `temperature=0,85` en `oQ6e-mtp` filtró tokens en inglés/ruso/chino (`supermarket`, `细节`, `рычаgos`). Probarlo a `temperature=0,60–0,70` con `min_p=0,08` (y quitando de `SKILL.md` el ejemplo de Talca que se copió en `ood-columna-01`) es el experimento de mayor retorno inmediato.
2. **Por qué el fine-tuning 9B v1/v2 todavía no superó a la Skill y cómo resolverlo en v3**:
   - Incluso con LoRA conservadora (`16L`, `r=32`, `scale=1.0`, `lr=1e-5`), entrenar `Qwen3.5-9B` con `enable_thinking=False` solo sobre 1.200 textos periodísticos sin *replay* de instrucciones generales indujo bucles de repetición en columnas largas (`16/27` en OOD), aunque en noticias/reescrituras cortas funcionó muy bien (`100%` fidelidad en `sft-v2-skill`).
   - **Receta v3 recomendada**: (a) escalar a los **15.000+ artículos limpios ya recolectados** en `datos/limpio/` priorizando reescrituras puras + briefs de cobertura factual 100% verificada; (b) mezclar **25–30% de replay de instrucciones generales en español** para proteger la planificación de textos largos; (c) agregar **pares DPO anti-repetición** (usando bucles de `sft-v2` como `rejected`); y (d) evaluar también una arquitectura Transformer densa pura (ej. `Qwen3-8B`) como control frente a `Qwen3.5-9B` híbrido.

## Artefactos generados

- Modelo 9B v2 fusionado (BF16): `modelos/cadencia-cl-9b-v2` (local, ignorado por Git).
- Exportación cuantizada lista para oMLX (8-bit, 8,9 GB): `~/.omlx/models/GHAnalytics/cadencia-cl-9b-v2-mlx-8bit`.
- Skill open-source lista para usar: [skills/escritura-chilena-humana/SKILL.md](../skills/escritura-chilena-humana/SKILL.md).
- Auditorías completas: [auditoria-ciega-v1-opus.md](auditoria-ciega-v1-opus.md), [auditoria-tecnica-v1-astra.md](auditoria-tecnica-v1-astra.md), [auditoria-ciega-final-opus.md](auditoria-ciega-final-opus.md).
