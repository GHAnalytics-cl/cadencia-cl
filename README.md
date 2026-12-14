<p align="center">
  <img src="docs/assets/hero-banner.svg" alt="Cadencia-CL: Fine-tuning Qwen3.5-9B vs Skill editorial para español chileno humano" width="100%" />
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/Licencia-Apache--2.0-0ea5e9?style=flat-square" alt="Apache-2.0" /></a>
  <img src="https://img.shields.io/badge/Apple%20Silicon-MLX%20%2B%20oMLX-10b981?style=flat-square" alt="Apple Silicon MLX + oMLX" />
  <img src="https://img.shields.io/badge/Modelo%20Base-Qwen3.5--9B%20BF16-6366f1?style=flat-square" alt="Qwen3.5-9B BF16" />
  <img src="https://img.shields.io/badge/Corpus-18.775%20textos%20pre--IA-f59e0b?style=flat-square" alt="18.775 textos pre-IA" />
  <img src="https://img.shields.io/badge/Pytest-107%20passed-22c55e?style=flat-square" alt="107 tests passed" />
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

> [!IMPORTANT]
> **Veredicto principal tras 3 iteraciones de entrenamiento, doble auditoría técnica/editorial y juicios ciegos de Claude Opus 5.5:**
> - **Fine-tuning 9B resuelto (`v3`)**: aislamos la causa raíz del colapso por bucles de v1/v2 (`mlx.optimizers.AdamW` usa `bias_correction=False` por defecto, inflando 3–6,5× el LR efectivo) y eliminamos los atajos del DPO. **`cadencia-cl-9b-v3` bajó los bucles de `16/27 → 0/27`**, subió de **`2,41 → 3,15`** en juicio ciego y superó a `Base Qwen3.5-9B` (`3,12`), manteniendo `MTLD 105,6` y `96,7%` de formato.
> - **Skill > Fine-Tune 9B por amplio margen**: aun con v3 libre de bucles, **`gemma-4-26B-A4B + SKILL.md v1.1`** ganó **10/10** casos ciegos (`4,42` vs `3,15`, aprobando la puerta editorial estricta en `10/10` casos), y en **modelos Frontier** (`Opus 5.5`, `Sol 6.2`, `Astra 6.3`, `Astra 6.2`, `Neon 4`) la Skill logra **`0,00` IA-ismos/1k** y entra en la distribución estadística de humanos chilenos pre-2022 en Fast-DetectGPT.
> - **Skill v2 con revisor determinista** ([resultados](docs/skill-v2-resultados.md)): la Skill trae ahora `scripts/revisar.py`, un revisor sin dependencias que pone nota de 0 a 100 al borrador y dice qué corregir. Está calibrado contra prensa chilena real sobre las mismas pautas: aprueba al 87 % de los humanos no vistos y a 0–2 % de la IA sin Skill (AUC ≥ 0,99). En **120 juicios ciegos cruzados** (Opus 5.5, Neon 4 y Gemma-4-26B local, cada uno juzgado por otra familia de modelos), **v2 le gana a v1.1 73–44** (p ≈ 0,009). Sube en humano, registro y fidelidad, y arrasa en el nuevo género chat (24–6).

---

## Resultados visuales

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

---

## Conclusiones clave

1. **Qué usar hoy según tu objetivo**:
   - **Máxima calidad editorial + evasión estadística (API/agente)**: **`Opus 5.5`**, **`Sol 6.2`** o **`Astra 6.3`** con [`skills/escritura-chilena-humana/SKILL.md`](skills/escritura-chilena-humana/SKILL.md). Cero IA-ismos detectados (`0,00/1k`), 100% de fidelidad factual y estadística indistinguishable de prensa chilena pre-2022.
   - **100% local y privado en Apple Silicon (oMLX)**: **`gemma-4-26B-A4B + SKILL.md v1.1`**. Único modelo local que aprobó la puerta editorial en `10/10` casos ciegos (`Fidelidad 4,80`, `Limpieza 4,70`, `Registro CL 4,40`, cero fugas de idiomas).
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

    S["SKILL.md v1.1<br/>94 líneas editoriales"] --> G["Local oMLX 26B–35B<br/>Gemma4-26B · Qwen4-35B"]
    S --> H["Frontier Models<br/>Opus 5.5 · Sol 6.2 · Astra 6.3 · Neon 4"]

    F --> V["Evaluación Multi-Gate<br/>SlopBench-CL · Fast-DetectGPT · Juicio Ciego Opus 5.5"]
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
# Instalar como skill local para tus agentes (Claude Code / Codex / Antigravity): copia la carpeta completa
mkdir -p ~/.agents/skills
cp -R skills/escritura-chilena-humana ~/.agents/skills/
```

Desde la v2 la Skill trae un **revisor determinista** ([`scripts/revisar.py`](skills/escritura-chilena-humana/scripts/revisar.py)): Python 3 puro, sin dependencias, ~50 ms por texto y mismo resultado en cada corrida. Cualquier agente que pueda ejecutar código lo usa para ponerle nota a su propio borrador y saber qué corregir:

```sh
python3 skills/escritura-chilena-humana/scripts/revisar.py borrador.md \
  --genero noticia --min 270 --max 330 --pauta pauta.txt
# NOTA 91/100  ✔ APROBADO (umbral 80, sin bloqueantes)   → código de salida 0 (1 si hay que corregir)
```

La nota combina tres cosas: **bloqueantes** (markdown no pedido, voz de asistente, largo fuera de rango, bucles, inglés, JSON inválido), un **catálogo de 122 patrones de LLM** (más 10 de registro no chileno) con consejo accionable (lo que va entre comillas no se castiga) y una **firma estadística** (regresión logística sobre 24 rasgos estilométricos y un léxico calibrado con pares emparejados prensa chilena vs. IA). Con `--pauta` además marca cifras y citas que no están en el encargo. Detalles y validación en [`docs/skill-v2-resultados.md`](docs/skill-v2-resultados.md).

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
uv sync --extra dev
uv run pytest -q   # 107 tests (SlopBench, Scrubber, DPO loss, Gated Delta chunk, bias_correction, revisor de la Skill)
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
| **Evaluación y estilo** | [`slopbench.py`](src/cadencia_cl/slopbench.py) · [`evaluar_modelo.py`](scripts/evaluar_modelo.py) · [`ood_prompts.jsonl`](datos/eval/ood_prompts.jsonl) · [`guia-estilo-chileno.md`](docs/guia-estilo-chileno.md) |
| **Entrenamiento MLX** | [`gated_delta_chunk.py`](src/cadencia_cl/gated_delta_chunk.py) · [`sft_mlx.py`](src/cadencia_cl/sft_mlx.py) · [`dpo_mlx.py`](src/cadencia_cl/dpo_mlx.py) · [`config/`](config/) |
| **Skill open-source** | [`SKILL.md`](skills/escritura-chilena-humana/SKILL.md) · [`revisar.py`](skills/escritura-chilena-humana/scripts/revisar.py) · [`calibrar_revisor.py`](scripts/calibrar_revisor.py) · [`eval_skill.py`](scripts/eval_skill.py) · [`juicio_ciego_ab.py`](scripts/juicio_ciego_ab.py) · [`skill-v2-resultados.md`](docs/skill-v2-resultados.md) |
| **Reportes y auditorías** | [`resultados-experimento.md`](docs/resultados-experimento.md) · [`auditoria-ciega-v1-opus.md`](docs/auditoria-ciega-v1-opus.md) · [`auditoria-tecnica-v1-astra.md`](docs/auditoria-tecnica-v1-astra.md) · [`auditoria-ciega-final-opus.md`](docs/auditoria-ciega-final-opus.md) · [`auditoria-ciega-v3-opus.json`](docs/auditoria-ciega-v3-opus.json) · [`muestras-para-detectores-web.md`](docs/muestras-para-detectores-web.md) |

## Higiene de datos y licencia

- Los artículos descargados de medios chilenos se mantienen exclusivamente en local (`datos/`, ignorado por Git) para respetar el copyright de los medios; este repositorio publica únicamente código, manifiestos de recolección, métricas, rúbricas, prompts OOD originales y la Skill.
- Código, Skill y documentación: [Apache-2.0](LICENSE). Modelo base: `Qwen/Qwen3.5-9B` (Apache-2.0).
