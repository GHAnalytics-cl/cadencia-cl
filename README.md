# Cadencia-CL

Experimento open-source para lograr prosa humana natural en **español neutral chileno** en modelos locales sobre Apple Silicon (**MLX** y **oMLX**), evaluando dos frentes en igualdad de condiciones:

1. **Frente 1 — Fine-tuning estilo [Cadence-9B](https://newmeasure.ai/research/cadence-9b)** sobre `Qwen/Qwen3.5-9B` BF16 (corpus humano chileno pre-IA hasta 2024, síntesis solo del lado del *input*, SFT LoRA + DPO contrastivo on-policy en MLX).
2. **Frente 2 — Skill vs Fine-Tune**: ¿puede una Skill editorial dedicada ([skills/escritura-chilena-humana/SKILL.md](skills/escritura-chilena-humana/SKILL.md)) en modelos locales más grandes (`gemma-4-26B-A4B`, `Qwen4-35B-A3B` en oMLX) igualar o superar al 9B fine-tuneado?

> **Resumen del hallazgo principal ([resultados completos](docs/resultados-experimento.md))**:
> - **Ingeniería MLX (Frente 1 — v1 → v3)**: implementamos **Gated Delta Rule por bloques (`C=64`, Schur 2×2)** en MLX puro (**7,1× más rápido**, `25,86 s → 3,63 s/ejemplo`) y aislamos la causa raíz del colapso por bucles de v1/v2: **`mlx.optimizers.AdamW` usa `bias_correction=False` por defecto**, inflando 3–6,5× el LR efectivo en corridas LoRA cortas. Corregido en v3 (`bias_correction=True` + SFT no truncado con replay humano + DPO v3.2 con pares mínimos anti-bucle), **`cadencia-cl-9b-v3` eliminó el 100% de los bucles (`16/27 → 0/27`)**, subió de `2,41 → 3,15` en juicio ciego de Opus 5.5 y superó a `Base 9B` (`3,12`) con `MTLD 105,6`, `min_palabras 22/22` y `formato 29/30`.
> - **Skill vs Fine-Tune (Frente 2)**: aun con v3 sin bucles, **`gemma-4-26B-A4B + SKILL.md v1.1`** ganó **10/10** casos ciegos frente a `cadencia-cl-9b-v3` y `Base 9B` (`4,42` vs `3,15`, aprobando la puerta editorial en `10/10` casos), y los modelos Frontier + `SKILL.md` (`Opus 5.5`, `Sol 6.2`, `Astra 6.2`, `Neon 4`) alcanzaron `Slop 6,80–8,54`, `0,00` IA-ismos/1k y distribución estadística indistinguible de humanos chilenos pre-2022 en Fast-DetectGPT (`-1,40` a `-2,45` vs humano `-1,75`).

## Estructura del repositorio

- [src/cadencia_cl/recolector.py](src/cadencia_cl/recolector.py) y [scripts/recolectar.py](scripts/recolectar.py): recolección asíncrona de 11 medios e instituciones chilenas (22.131 artículos crudos, 77% pre-noviembre 2022).
- [src/cadencia_cl/scrubber.py](src/cadencia_cl/scrubber.py) y [scripts/limpiar_corpus.py](scripts/limpiar_corpus.py): limpieza HTML, cero Unicode invisible, filtro de agencias, deduplicación exacta + MinHash LSH y partición sin fuga (18.775 textos limpios).
- [src/cadencia_cl/slopbench.py](src/cadencia_cl/slopbench.py): **SlopBench-CL**, analizador determinista de IA-ismos, ritmo (*burstiness*, MATTR/MTLD), registro chileno y auditor de Unicode invisible.
- [src/cadencia_cl/prompts_sintesis.py](src/cadencia_cl/prompts_sintesis.py) y [scripts/sintetizar_inputs.py](scripts/sintetizar_inputs.py): síntesis únicamente del lado del *input* (borradores rígidos, briefs factuales y anclas deterministas de formato; cero *targets* sintéticos).
- [src/cadencia_cl/gated_delta_chunk.py](src/cadencia_cl/gated_delta_chunk.py): regla Gated Delta por bloques (`C=64`) con inversión triangular recursiva de Schur 2×2 (aceleración 7,1× en MLX).
- [src/cadencia_cl/sft_mlx.py](src/cadencia_cl/sft_mlx.py) y [src/cadencia_cl/dpo_mlx.py](src/cadencia_cl/dpo_mlx.py): entrenamiento SFT LoRA BF16 + precálculo de referencia + DPO contrastivo on-policy anti-colapso (`rpo_alpha`, `chosen_logp_delta`, `rejected_logp_delta`).
- [scripts/evaluar_modelo.py](scripts/evaluar_modelo.py) y [datos/eval/ood_prompts.jsonl](datos/eval/ood_prompts.jsonl): evaluación de 7 puertas sobre 30 prompts OOD chilenos y test held-out (soporta MLX y oMLX + inyección de `SKILL.md`).
- [skills/escritura-chilena-humana/SKILL.md](skills/escritura-chilena-humana/SKILL.md): Skill editorial open-source lista para usar en cualquier LLM.
- [docs/resultados-experimento.md](docs/resultados-experimento.md), [docs/guia-estilo-chileno.md](docs/guia-estilo-chileno.md), [docs/auditoria-ciega-v1-opus.md](docs/auditoria-ciega-v1-opus.md), [docs/auditoria-tecnica-v1-astra.md](docs/auditoria-tecnica-v1-astra.md) y [docs/auditoria-ciega-final-opus.md](docs/auditoria-ciega-final-opus.md).

## Reproducir

```sh
uv sync --extra dev
uv run pytest -q
```

1. **Descargar `Qwen/Qwen3.5-9B` (BF16)**:
   ```sh
   uv run hf download Qwen/Qwen3.5-9B --revision c202236235762e1c871ad0ccb60c8ee5ba337b9a --local-dir modelos/qwen3.5-9b
   ```
2. **Recolectar y limpiar corpus chileno pre-IA**:
   ```sh
   uv run python scripts/recolectar.py --escala 1.0
   uv run python scripts/limpiar_corpus.py --entrada datos/crudo --salida datos/limpio --min-palabras 140 --max-palabras 750
   ```
3. **Sintetizar inputs y entrenar v2 (SFT + DPO)**:
   ```sh
   uv run python scripts/sintetizar_inputs.py --backend mlx-batch --modelo-mlx modelos/qwen3.5-9b-4bit --batch-size 64
   uv run python scripts/preparar_v2.py --n-sft 1200
   uv run python scripts/entrenar_sft.py --config config/sft_v2.yaml
   uv run python scripts/exportar_omlx.py --modelo-base modelos/qwen3.5-9b --adaptador corridas/v2-sft/adaptador --salida-bf16 modelos/pi_ref_v2
   uv run python scripts/precomputar_ref_dpo.py --config config/dpo_v2.yaml
   uv run python scripts/entrenar_dpo.py --config config/dpo_v2.yaml
   uv run python scripts/exportar_omlx.py --modelo-base modelos/pi_ref_v2 --adaptador corridas/v2-dpo/adaptador --salida-bf16 modelos/cadencia-cl-9b-v2 --omlx-destino ~/.omlx/models/GHAnalytics/cadencia-cl-9b-v2-mlx-8bit --q-bits 8
   ```
4. **Evaluar (MLX o oMLX con Skill)**:
   ```sh
   uv run python scripts/evaluar_modelo.py --nombre omlx-gemma4-26b-skill --backend omlx --modelo gemma-4-26B-A4B-it-oQ6e-mtp --skill-md skills/escritura-chilena-humana/SKILL.md --max-tokens 2048
   ```

## Higiene de datos y licencia

- Los textos descargados de medios chilenos se mantienen locales en `datos/` (ignorados por Git) para no redistribuir contenido con copyright; el repo publica solo código, manifiestos de recolección, métricas, rúbricas, benchmarks OOD y la Skill.
- Código, Skill y documentación: [Apache-2.0](LICENSE). Modelo base: `Qwen/Qwen3.5-9B` (Apache-2.0).
