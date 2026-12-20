# Cadencia-CL Sprint C — Turing Justo (`Track B-v2`), Leaderboard Público Bench v5 y Arena Cadencia-CL

Este reporte documenta **Sprint C**, enfocado en llevar la evaluación de español chileno humano más allá de jueces LLM ad-hoc hacia un **estándar público, reproducible y calibrable con lectores humanos reales**:

1. **Track B-v2 ("Turing Justo"):** `40` artículos `pre_2022_11` reales de `19` medios chilenos sometidos únicamente a higiene ortotipográfica mínima (`edit_ratio = 0,25 %`, cero reescritura estilística), evaluados en un diseño experimental **2×2 de `160` veredictos ciegos** (`80` con pauta + `80` en modo lector puro sin pauta) frente a **Claude Opus 5.5 + Skill v5.0**, más `Fast-DetectGPT` sobre las cuatro series.
2. **Leaderboard Público Bench v5 (`9` modelos × `40` prompts × `11` géneros · `400` juicios ciegos):** grafo completo Frontier (`Opus 5.5 v5`, `Astra 6.3 v5`, `Neon 4 v5`, `Opus 5.5 v4`) + puente Frontier↔Local + liga 100 % local Apple Silicon (`Gemma-4-26B v5`, `Inkling-2-Mini v5`, `Gemma-4-26B Base`, `Qwen3.8-27B v5`, `Gemma-4-26B v4`), con **Bradley-Terry Elo + bootstrap IC 95 %** y `Fast-DetectGPT` en los 9 sistemas.
3. **Aplicación Web `Arena Cadencia-CL` (`arena/`) + Motor de Correlación Humanos vs LLM (`scripts/correlacion_arena.py`):** app Next.js 15 + Tailwind v4 lista para Vercel/Supabase (con fallback JSONL local y tokens sellados `AES-256-GCM`) para recolectar votos reales de lectores y periodistas chilenos en modo Arena A/B y Test de Turing Justo, manteniendo higiene estricta de copyright.

![Resultados Sprint C: Leaderboard Público Bench v5, Turing Justo y Arena](assets/sprint-c-leaderboard-v5.svg)

---

## 1. Leaderboard Público Bench v5 (`400` juicios ciegos · `9` modelos · `11` géneros)

Consolidado con [`scripts/consolidar_leaderboard_v5.py`](../scripts/consolidar_leaderboard_v5.py) y publicado en [`docs/leaderboard-v5.json`](leaderboard-v5.json) (y [`arena/src/data/leaderboard.json`](../arena/src/data/leaderboard.json)). El Elo usa solver iterativo **Bradley-Terry MM** (escala `1500 + 400·log10(θ)`, centrado en `1500`) con **1.000 remuestreos bootstrap deterministas** sobre 10 bloques de 40 duelos ciegos (`Escritor ≠ Juez`).

| Puesto | Liga | Modelo | Skill | Elo BT (IC 95 %) | Revisor v5 (↑) | Aprob. | SlopBench (↓) | IA/1k (↓) | Burst (↑) | Plant. (↓) | Z-CL (↓) | Fast-DetectGPT P90 (↑) |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **#1** | Frontier | **Claude Opus 5.5** | `v5.0` | **1902,3** `[1811, 2022]` | 98,83 | 90,0 %* | **5,65** | **0,000** | **0,574** | **0** | **0,63** | **80,6 %** (`+0,42`) |
| **#2** | Frontier | **GPT 6.3 Astra** | `v5.0` | **1842,8** `[1743, 1958]` | 98,70 | 90,0 %* | 8,80 | 0,283 | 0,466 | **0** | 0,84 | **82,9 %** (`+0,34`) |
| **#3** | Frontier | **Gemini 4 Neon** | `v5.0` | **1750,2** `[1679, 1849]` | **99,65** | **100 %** | 7,27 | **0,000** | 0,514 | **0** | 0,79 | **100,0 %** (`-1,36`) |
| **#4** | Frontier | **Claude Opus 5.5** | `v4.0` | **1743,2** `[1630, 1874]` | 96,97 | 100 % | 6,98 | 0,166 | 0,542 | 17 | 0,64 | 68,4 % (`+0,49`) |
| **#5 (L#1)** | Local 21 GB | **Gemma-4-26B-A4B** | `v5.0` | **1294,3** `[1197, 1373]` | **91,05** | **87,5 %** | 8,43 | 0,237 | 0,477 | **0** | 0,76 | **50,0 %** (`+1,37`) |
| **#6 (L#2)** | Local 17 GB | **Inkling-2-Mini** | `v5.0` | **1207,4** `[1090, 1304]` | 85,10 | 75,0 % | **7,77** | **0,217** | **0,525** | 2 | 0,99 | 41,7 % (`+1,79`) |
| **#7 (Base)** | Local 21 GB | **Gemma-4-26B-A4B** | `Base` | **1161,3** `[1019, 1281]` | 70,72 | 22,5 % | 16,02 | 2,555 | 0,503 | 0 | 0,59 | 63,2 % (`+0,57`) |
| **#8 (L#3)** | Local 16 GB | **Qwen3.8-27B** | `v5.0` | **1098,4** `[971, 1200]` | 83,85 | 60,0 % | 8,71 | 0,495 | 0,484 | **0** | 1,05 | 38,9 % (`+1,65`) |
| *ref.* | Local 21 GB | *Gemma-4-26B-A4B* | *`v4.0`* | *— (sin duelos A/B)* | *86,60* | *70,0 %* | *8,68* | *0,186* | *0,463* | *0* | *0,72* | *52,8 % (`+1,18`)* |

*\*En Opus 5.5 v5 y Astra 6.3 v5, las 4 noticias heredadas con pauta ultraescasa se entregaron limpias bajo el mínimo (§0.5) sin reciclar cifras.*

### Matriz de los 400 duelos ciegos cruzados (`Escritor ≠ Juez`)

| Bloque | Duelo (`X` vs `Y`) | Juez ciego | Marcador (`X–Y–E`) | `p` binomial | Hallazgo clave |
|---|---|---|---:|---:|---|
| Mejora Skill | `Opus v4` vs **`Opus v5`** | Astra + Neon (80) | **22–56–2** | `0,0001` | **`+159,1` Elo** para Skill v5.0 (`humano +0,78`, plantillas `17→0`). |
| Frontier 1/3 | **`Opus v5`** vs `Neon v5` | GPT 6.3 Astra | **35–5–0** | `<0,0001` | Opus barre `columna 6–0`, `editorial 4–0`, `reportaje 4–0`, `reescritura 4–0`. |
| Frontier 2/3 | `Opus v5` vs **`Astra v5`** | Gemini 4 Neon | **17–23–0** | `0,4296` | Duelo parejo: Opus gana `chat/linkedin/formato/reescritura`, Astra barre `columna 6–0` (`fidelidad 5,00`). |
| Frontier 3/3 | `Astra v5` vs **`Neon v5`** | Claude Opus 5.5 | **17–19–4** | `0,8679` | Empate técnico: con v5, Neon revierte su antiguo `8–16` y vence `5–1` en noticias y `3–0` en chat. |
| Puente F↔L | **`Neon v5`** vs `Gemma v5` | Claude Opus 5.5 | **37–1–2** | `<0,0001` | Gemma rompe el `0–24` previo (1 victoria en comunicado + 2 empates JSON), pero la brecha Frontier↔26B sigue siendo de ~456 Elo. |
| Salto Skill Local | `Gemma Base` vs **`Gemma v5`** | Claude Opus 5.5 | **12–27–1** | `0,0237` | **`+133,0` Elo** en local (`Nota +20,3`, `Slop 16,02→8,43`, alertas fidelidad `17→0`). |
| Local 1/3 | **`Gemma v5`** vs `Inkling v5` | Claude Opus 5.5 | **24–12–4** | `0,0652` | Gemma barre `reportaje 4–0`, `reescritura 4–0` y `linkedin 2–0`. |
| Local 2/3 | **`Gemma v5`** vs `Qwen3.8 v5` | Claude Opus 5.5 | **28–9–3** | `0,0026` | Gemma barre `columna 6–0`, `noticia 6–0`, `reportaje 4–0`. |
| Local 3/3 | **`Inkling v5`** vs `Qwen3.8 v5` | Claude Opus 5.5 | **25–11–4** | `0,0288` | Escalera local **100 % transitiva**: `Gemma v5 > Inkling v5 > Gemma Base > Qwen3.8 v5`. |

### Validación de métricas objetivas contra Bradley-Terry Elo (`n = 8` modelos con Elo)

| Métrica objetiva | Pearson `r` | `p` Pearson | Spearman `ρ` | `p` Spearman | Interpretación |
|---|---:|---:|---:|---:|---|
| **`Revisor v5` (`nota_revisor`)** | **+0,8623** | **`0,0063`** | **+0,9048** | **`0,0052`** | Predictor más fuerte del ordenamiento ciego global. |
| **`Fast-DetectGPT P90` (`Qwen2.5-7B`)** | **+0,8407** | **`0,0167`** | **+0,8333** | **`0,0158`** | Detector neuronal independiente confirma fuerte alineación con Elo ciego. |
| `Fast-DetectGPT media` (↓) | -0,6703 | 0,0643 | **-0,7857** | **`0,0286`** | Menor curvatura predictiva correlaciona significativamente con mayor Elo. |
| `SlopBench-CL` (↓) | -0,5541 | 0,0752 | -0,5476 | 0,1654 | Captura bien la caída de Base (`16,02`), pero satura dentro de Frontier (`5,65–8,80`). |
| `Distancia Z corpus CL` (↓) | -0,4331 | 0,2844 | -0,2857 | 0,5010 | Señal útil en dirección esperada, complementaria al juicio editorial. |

---

## 2. Track B-v2 ("Turing Justo"): Higiene Ortotipográfica y Ablación 2×2 (`160` veredictos)

Construido con [`scripts/construir_bench_humano_v2.py`](../scripts/construir_bench_humano_v2.py) sobre **40 artículos íntegros `pre_2022_11`** de **19 medios chilenos** (`10` noticias, `10` columnas, `10` editoriales, `10` reportajes) extraídos del split retenido `datos/limpio/test.jsonl`, filtrando cartas con listas de firmantes, entrevistas Q&A, enlaces, créditos y subtítulos en mayúsculas.

### 2.1 Auditoría de limpieza ortotipográfica ([`docs/track-b-v2-higiene.json`](track-b-v2-higiene.json))

- **`edit_ratio` medio:** **`0,253 %`** de caracteres (`0,00253`, máximo `1,443 %`; todos muy por debajo del tope estricto `≤ 2,5 %`). El guardrail rechazó automáticamente `2/40` ediciones LLM (`t2-columna-08/09`), conservando limpieza determinista pura.
- **Revisor v5 en humanos reales:** subió de **`97,55 → 98,20/100`** (`40/40 APROBADO`, `0` bloqueantes), eliminando por completo los artefactos de scrape que contaminaban Track B-v1.
- **Preservación distribucional en `Fast-DetectGPT` ([`docs/track-b-v2-fastdetectgpt.json`](track-b-v2-fastdetectgpt.json)):** `humano_raw` (`-0,006`, P90 **`80,0 %`**) ≈ `humano_limpio` (`+0,083`, P90 **`77,5 %`**), frente a **`Opus 5.5 + Skill v5.0`** (`+0,707`, P90 **`70,0 %`**, a solo `7,5 pp` del periodista chileno real!) y `Gemma-4-26B + Skill v5.0` (`+1,362`, P90 `47,5 %`).

### 2.2 Resultado del experimento 2×2 (`Con pauta` vs `Modo lector sin pauta` · [`docs/track-b-v2-turing-resultados.json`](track-b-v2-turing-resultados.json))

Para separar el efecto de *ver la pauta* de la *prosa pura*, los dos jueces cruzados (`GPT 6.3 Astra` + `Gemini 4 Neon`) evaluaron los 40 pares limpios (`humano_limpio` vs `Opus 5.5 + Skill v5.0`) bajo dos condiciones independientes (semillas distintas, cero sesgo de posición):

| Condición experimental (`Opus 5.5 v5` vs `Prensa CL pre-2022 limpia`) | Veredictos | Victorias Opus–Hum–Emp | Paridad editorial (IC 95 %) | Acuerdo ganador | Calidad (`Hum → Opus`) | Evasión Turing LLM (IC 95 %) |
|---|---:|---:|---:|---:|---:|---:|
| **Con pauta editorial** (`Astra` + `Neon`) | 80 | **52–20–8** | **75,0 %** `[64,5 %, 83,2 %]` | 60,0 % | `3,54 → 4,45` *(+0,91)* | 0,0 % `[0,0 %, 4,6 %]` |
| **Modo lector puro — SIN pauta** (`Astra` + `Neon`) | 80 | **54–20–6** | **75,0 %** `[64,5 %, 83,2 %]` | **80,0 %** | — | 0,0 % `[0,0 %, 4,6 %]` |
| **Desglose por género (Con pauta, 80 veredictos)** | — | Not `16–3–1` · Rep `14–4–2` · Ed `11–6–3` · Col `11–7–2` | **65–85 %** en los 4 géneros | — | — | `0/20` en los 4 géneros |

**Hallazgo científico central de Sprint C (la paradoja Calidad vs Turing en jueces LLM):**
1. **La victoria editorial (`75,0 %`) es real y robusta, no sesgo de pauta:** al quitar por completo la pauta, Opus 5.5 v5 mantuvo exactamente el **`75,0 %` de paridad (`54–20–6`)** y el acuerdo inter-juez subió de `60 %` a **`80 %`** (en Neon modo lector, Opus venció `8–1–1` en columnas y `8–2` en editoriales!).
2. **Por qué los jueces Frontier aún aciertan `160/160` en Turing pareado incluso sin pauta ni erratas:** las señales concretas registradas en `turing2_lector_astra_veredictos.jsonl` muestran que, una vez eliminados clichés, plantillas y erratas de scrape, lo único que delata a la IA frente a otro LLM Frontier es su **sobre-explicación didáctica y simetría ordenada** (*explicar qué significa «reservado»*, *cerrar con dos hipótesis simétricas*, *justificar por qué hay horas por país*), contrastada con la **imperfección orgánica y digresiones vividas** del periodista humano (*«inventar un juglar y ofrecer elixires para el amor»*, *acumular «el circo, la peluquería y la junta de vecinos en una sola frase»*, saltos de tiempo verbal).
3. **Consecuencia directa:** la única evaluación de Turing que queda por conquistar —y la que realmente importa en producción— es la de **lectores humanos chilenos reales** en nuestra Arena (`/turing`), donde esa pulcritud didáctica no suele leerse como señal automática de máquina.

---

## 3. Web App `Arena Cadencia-CL` (`arena/`) y Calibración Humanos vs LLM

Construimos la aplicación web completa en [`arena/`](../arena/) (Next.js 15 App Router, TypeScript, Tailwind CSS v4, diseño editorial sobrio en paleta papel frío / grafito / azul Pacífico):

- **`/` — Arena Ciega A/B:** sirve pares aleatorios de `bench_v5_40` con tokens sellados `AES-256-GCM` (el cliente nunca ve el modelo antes de votar), prioriza pares menos votados, soporta atajos `1/2/3`, pregunta opcional de naturalidad y revelación post-voto con `Revisor v5`, `SlopBench-CL`, `IA-ismos/1k` y `Burstiness`.
- **`/turing` — Test de Turing Justo (`Track B-v2`):** pregunta calidad editorial + detección humano/IA (`A es humano`, `B es humano`, `No sabría decir`) y actualiza en vivo la tasa de evasión Turing y paridad con IC 95 % Wilson. **Higiene de copyright blindada:** los artículos humanos pre-2022 nunca entran en Git; se cargan privadamente desde `CADENCIA_TURING_DIR` en local o tabla privada Supabase `turing_items` (`RLS` cerrado), mostrando una pantalla de configuración clara si se despliega en público sin corpus privado.
- **`/leaderboard` — Leaderboard Público Bench v5:** tabla ordenable con filtros de liga (`Todos`, `Frontier`, `Local Apple Silicon`), selector en vivo `Elo Jueces LLM` / `Elo Arena Humana` / `Combinado`, matriz de calor de los **11 géneros chilenos** y comparador lado a lado de respuestas reales de los 9 modelos.
- **Persistencia dual y exportación (`Supabase` + `JSONL` local):** [`arena/supabase/migrations/001_arena_cadencia.sql`](../arena/supabase/migrations/001_arena_cadencia.sql) + fallback automático en `arena/.data/*.jsonl`. El endpoint `GET /api/export` emite JSONL compatible 100 % con [`scripts/correlacion_arena.py`](../scripts/correlacion_arena.py) para calcular **Pearson `r`**, **Spearman `ρ`** (con p-valor exacto/permutación), **Cohen's κ** y **evasión Turing humana con IC Wilson 95 %**.

### Uso rápido

```sh
# 1. Re-exportar datos del leaderboard y arena (con verificación anti-copyright automática):
PYTHONPATH=src .venv/bin/python scripts/exportar_arena_datos.py

# 2. Levantar la Arena Cadencia-CL en local (usa Track B-v2 local automáticamente si existe):
cd arena && pnpm install && pnpm dev

# 3. Calcular correlación Humanos (Arena) vs Jueces LLM (Astra/Neon) tras recolectar votos:
PYTHONPATH=src .venv/bin/python scripts/correlacion_arena.py \
  --votos votos_arena.jsonl \
  --jueces datos/eval/skill/juicio/lb5_*_resultado.json \
  --leaderboard docs/leaderboard-v5.json \
  --salida docs/correlacion-arena.json
```
