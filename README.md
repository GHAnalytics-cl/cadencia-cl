# Cadencia-CL

Experimento open-source para lograr prosa humana natural en **español neutral chileno** en modelos locales sobre Apple Silicon (**MLX** y **oMLX**), evaluando dos frentes en igualdad de condiciones:

1. **Frente 1 — Fine-tuning estilo [Cadence-9B](https://newmeasure.ai/research/cadence-9b)** sobre `Qwen/Qwen3.5-9B` BF16 (corpus humano chileno pre-IA hasta 2024, síntesis solo del lado del *input*, SFT LoRA + DPO contrastivo on-policy en MLX).
2. **Frente 2 — Skill vs Fine-Tune**: ¿puede una Skill editorial dedicada ([skills/escritura-chilena-humana/SKILL.md](skills/escritura-chilena-humana/SKILL.md)) en modelos locales más grandes (`gemma-4-26B-A4B`, `Qwen4-35B-A3B` en oMLX) igualar o superar al 9B fine-tuneado?

> **Resumen del hallazgo principal ([resultados completos](docs/resultados-experimento.md))**: en el juicio ciego 4-way (Claude Opus 5.5 sin clave, 14 casos), **la Skill sobre modelos locales grandes ganó 14/14 veces** frente a `Qwen3.5-9B` base y al fine-tune 9B v2 (1.200 ejemplos). **`gemma-4-26B + SKILL.md`** ganó **11/14** y fue el único en aprobar la puerta editorial estricta (`Registro CL 4,50`, `Fidelidad 4,79`, `Limpieza 4,79`, `30/30` formato), mientras **`Qwen4-35B-A3B + SKILL.md`** obtuvo la prosa más humana (`Naturalidad 4,07`, `Cadencia 4,21`, `SlopBench-CL 7,02`, `Burstiness 0,570`), penalizado solo por fugas de tokens extranjeros a `t=0,85`. Como aporte de ingeniería, implementamos **Gated Delta Rule por bloques (`C=64`, Schur 2×2)** en MLX puro, acelerando **7,1×** el entrenamiento BF16 de `Qwen3.5-9B` (`25,86 s → 3,63 s/ejemplo`).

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
