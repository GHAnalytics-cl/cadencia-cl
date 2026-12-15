<p align="center">
  <img src="docs/assets/hero-banner.svg" alt="Cadencia-CL: Fine-tuning Qwen3.5-9B vs Skill editorial para español chileno humano" width="100%" />
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/Licencia-Apache--2.0-0ea5e9?style=flat-square" alt="Apache-2.0" /></a>
  <img src="https://img.shields.io/badge/Apple%20Silicon-MLX%20%2B%20oMLX-10b981?style=flat-square" alt="Apple Silicon MLX + oMLX" />
  <img src="https://img.shields.io/badge/Modelo%20Base-Qwen3.5--9B%20BF16-6366f1?style=flat-square" alt="Qwen3.5-9B BF16" />
  <img src="https://img.shields.io/badge/Corpus-18.775%20textos%20pre--IA-f59e0b?style=flat-square" alt="18.775 textos pre-IA" />
  <img src="https://img.shields.io/badge/Pytest-123%20passed-22c55e?style=flat-square" alt="123 tests passed" />
  <img src="https://img.shields.io/badge/MCP-cadencia--mcp%20(stdlib)-38bdf8?style=flat-square" alt="MCP server stdlib" />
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
> - **Skill v3 + Revisor v3.1 multi-perfil y anti-Goodhart** ([resultados v3](docs/skill-v3-resultados.md) · [anatomía del corpus](docs/anatomia-prosa-chilena.md) · [Goodhart Gap](docs/goodhart-gap-experimento.md)): tras radiografiar **14.455 artículos chilenos pre-2022 (8,15 M palabras)** y auditar las 44 derrotas de v2, `SKILL.md` v3 separa **pauta cerrada vs. opinión** y [`scripts/revisar.py`](skills/escritura-chilena-humana/scripts/revisar.py) (`revisar-cl/3.1.0`) incorpora **perfiles empíricos por subgénero**, detector de **omisiones**, **invenciones sin cifras**, **verificación exacta de JSON** y **freno anti-Goodhart** (invierte la curva de gaming `r2 99,2 > r4 97,6`, con **8/8** en Red-Team adversarial). En **56 nuevos juicios ciegos cruzados** (Opus 5.5, Astra 6.3, Neon 4), **v3 gana 14–6 en opinión** sobre v2 (Opus editoriales **4–0**, fidelidad **5,00/5,00**; Neon columnas **4–2**) y arrasa en el nuevo benchmark profesional chileno (**Neon 11–1**, **LinkedIn 7–1**). Incluye servidor **MCP cero dependencias (`cadencia-mcp`)** y **Studio visual HTML (`--html`)**.

---

## Resultados visuales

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

---

## Conclusiones clave

1. **Qué usar hoy según tu objetivo**:
   - **Máxima calidad editorial + evasión estadística (API/agente)**: **`Opus 5.5`**, **`Sol 6.2`** o **`Astra 6.3`** con [`skills/escritura-chilena-humana/SKILL.md`](skills/escritura-chilena-humana/SKILL.md) v2 y su revisor determinista [`scripts/revisar.py`](skills/escritura-chilena-humana/scripts/revisar.py). Cero IA-ismos detectados (`0,00/1k`), cero bloqueantes y prosa indistinguible de prensa chilena pre-2022.
   - **100% local y privado en Apple Silicon (oMLX)**: **`gemma-4-26B-A4B + SKILL.md v3.1`** (`21 GB`, el más rápido). En el barrido local v3.1 sobre 28 prompts (sin GLM) logra **`92,5`** de nota media, **`96,4 %`** de aprobación, **`0 %`** bloqueantes y barre **`22–6`** en juicio ciego a `Qwen4-35B` (`45 GB`), superando también a `Inkling-2-Mini` (`83,1`) y `Qwen3.8-27B` (`80,4`).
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

    S["SKILL.md v3.1 + revisar.py<br/>Perfiles CL · anti-Goodhart · MCP"] --> G["Local oMLX 26B–35B<br/>Gemma4-26B · Qwen4-35B"]
    S --> H["Frontier Models<br/>Opus 5.5 · Sol 6.2 · Astra 6.3 · Neon 4"]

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

Desde la v3 la Skill trae **revisor determinista multi-perfil** ([`scripts/revisar.py`](skills/escritura-chilena-humana/scripts/revisar.py), `revisar-cl/3.1.0`), **servidor MCP cero dependencias (`cadencia-mcp`)** y **Studio visual interactivo (`--html`)**. Python 3 puro (~50 ms por texto):

```sh
python3 skills/escritura-chilena-humana/scripts/revisar.py borrador.md \
  --genero noticia --min 270 --max 330 --pauta pauta.txt

# O vía CLI con informe visual interactivo (mapa de calor + curva de burstiness + percentiles CL):
uv run cadencia-revisar borrador.md --genero columna --palabras 600 --html informe.html

# O como servidor MCP stdio para Claude Code, Codex, Cursor, Antigravity y T3 Code (cero deps):
python3 -m cadencia_cl.mcp_server
# NOTA 91/100  ✔ APROBADO (umbral 80, sin bloqueantes)   → código de salida 0 (1 si hay que corregir)
```

La nota combina cuatro capas: **bloqueantes** (markdown no pedido, voz de asistente, largo fuera de rango según género, conteo `n_palabras` exacto en JSON, bucles, inglés), un **catálogo de 127 patrones de LLM** (incluyendo aperturas existenciales 36× y cierres *"seguirá siendo una promesa"* descubiertos en el corpus + 11 de registro chileno + *broetry* en LinkedIn), **auditoría de fidelidad y omisiones** (`--pauta`: cifras en dígitos/palabras, intervalos horarios, citas, entidades, hechos omitidos e invenciones sin cifras) y una **firma estadística anti-Goodhart** con bandas `p10–p90` empíricas por subgénero (`noticia`, `columna`, `editorial`) calibradas sobre **14.455 artículos chilenos pre-2022**. Soporta `--genero` para `noticia`, `columna`, `editorial`, `correo`, `reescritura`, `chat`, `linkedin`, `minuta` y `comunicado`. Detalles en [`docs/skill-v3-resultados.md`](docs/skill-v3-resultados.md) y [`docs/anatomia-prosa-chilena.md`](docs/anatomia-prosa-chilena.md).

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

uv run --extra dev pytest -q   # 123 tests (SlopBench, Scrubber, MLX, revisor v3.1, MCP, Studio HTML, Red-Team, anti-fuga)
python3 scripts/redteam_revisor.py   # 8/8 ataques adversariales detectados · 3/3 controles humanos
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
| **Reportes y ciencia** | [`skill-v3-resultados.md`](docs/skill-v3-resultados.md) · [`anatomia-prosa-chilena.md`](docs/anatomia-prosa-chilena.md) · [`goodhart-gap-experimento.md`](docs/goodhart-gap-experimento.md) · [`skill-v2-resultados.md`](docs/skill-v2-resultados.md) · [`resultados-experimento.md`](docs/resultados-experimento.md) · [`auditoria-ciega-final-opus.md`](docs/auditoria-ciega-final-opus.md) |

## Higiene de datos y licencia

- Los artículos descargados de medios chilenos se mantienen exclusivamente en local (`datos/`, ignorado por Git) para respetar el copyright de los medios; este repositorio publica únicamente código, manifiestos de recolección, métricas, rúbricas, prompts OOD originales y la Skill.
- Código, Skill y documentación: [Apache-2.0](LICENSE). Modelo base: `Qwen/Qwen3.5-9B` (Apache-2.0).
