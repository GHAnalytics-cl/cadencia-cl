# Cadencia-CL

Entrenamiento open-source de **Qwen3.5-9B** para escribir en **español neutral chileno** con prosa humana natural — inspirado en la metodología de [Cadence-9B](https://newmeasure.ai/research/cadence-9b) (New Measure): corpus humano chileno pre-IA (priorizando pre-noviembre 2022, hasta 2024), síntesis exclusivamente en el lado del *input* (cero *targets* sintéticos), ajuste en dos etapas (**SFT LoRA + DPO contrastivo on-policy**) en Apple Silicon (**MLX**) y evaluación multi-gate sin detectores en el ciclo de entrenamiento.

> Estado: en construcción activa (recolección de corpus, pipeline SFT+DPO y evaluación de 7 controles).

## Principios del proyecto

1. **Solo prosa humana como objetivo (`chosen`)**: noticias, columnas de opinión, editoriales y ensayos de medios e instituciones chilenas publicados hasta 2024 (priorizando 2015–2022).
2. **Síntesis únicamente en el *input***: borradores rígidos/acartonados para reescritura, *briefs* factuales con *system prompts* realistas y anclas breves de formato.
3. **Cero redistribución de textos con copyright**: este repositorio publica el código, manifiestos reproducibles, rúbricas, benchmarks y resultados; los textos bajados de medios permanecen locales en `datos/` (ignorados por Git).
4. **Evaluación de 7 puertas**: SlopBench-CL (IA-ismos y cadencia en español), juicio ciego A/B, preservación factual, prosa limpia, cero Unicode invisible, no-regresión de formato y escritura OOD desde cero.

## Licencia

- Código y documentación: [Apache-2.0](LICENSE).
- Modelo base: derivado de `Qwen/Qwen3.5-9B` (Apache-2.0).
