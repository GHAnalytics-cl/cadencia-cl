# Skill v2: revisor determinista + reglas basadas en datos

**Fecha:** 14-dic-2026 · **Skill:** [`skills/escritura-chilena-humana/`](../skills/escritura-chilena-humana/) · **Revisor:** `revisar-cl/2.0.0`, calibración `cl-2026-12`

## Qué cambió respecto de v1.1

1. **Revisor determinista dentro de la Skill** ([`scripts/revisar.py`](../skills/escritura-chilena-humana/scripts/revisar.py)).
   - Python 3 estándar, sin dependencias, alrededor de 50 ms por texto. Mismo texto, misma nota.
   - Cualquier agente que traiga la Skill y pueda ejecutar código revisa su propio borrador, ve la nota de 0 a 100 y recibe consejos accionables con línea y fragmento.
   - Código de salida 0 si aprueba y 1 si hay que corregir.
2. **Flujo de autocorrección** (§0 de la Skill): borrador, luego revisor, luego corrección. Son tres rondas como máximo y, si una ronda empeora la nota, se vuelve a la mejor versión.
3. **Reglas reescritas con datos** a partir de la comparación de prosa chilena pre-2022 con IA sobre las mismas pautas:
   - variar el arranque de las oraciones;
   - pocos dos puntos y cero rayas;
   - comas, paréntesis y citas atribuidas como en la prensa;
   - léxico comodín de LLM (*gestión, capacidad, institucional, estructural, escenario…*).
4. **Voz inspirada en Panda-1, adaptada al español:** directo, toma partido, no exhaustivo, sin *hedging* ni cierres moralizantes. A esto se suma un **género Chat nuevo** (WhatsApp, Slack, foros).
5. **Hechos primero** en el orden de prioridades. Un texto fiel un poco más corto vale más que uno en rango con un detalle inventado. Más abajo se explica por qué este cambio resultó decisivo.
6. **Limpieza de fugas:** v1.1 contenía cifras y lugares de los prompts de evaluación ("350 personas", "Chillán", "18.400 clientes"…). En v2 no hay ningún 5-grama compartido con los prompts.

## Cómo pone nota el revisor

```
nota = 100 − firma_estadística (0–40) − clichés_y_estructura (máx. 40) − 10 × bloqueantes
APROBADO  ⇔  nota ≥ 80  y  sin bloqueantes
```

| Componente | Qué mide |
|---|---|
| **Bloqueantes** | Markdown no pedido, voz de asistente ("¡Claro!", "Espero que te sirva"), largo bajo el 80 % del mínimo o sobre el máximo, texto cortado, bucles, oraciones repetidas, inglés, otros alfabetos, JSON inválido o en bloque de código. |
| **Catálogo** | 122 patrones de LLM (contraste negado, aperturas y cierres de manual, gerundio de cola, *hedging*, dobletes, "a mi juicio", "falsa disyuntiva"…) y 10 de registro no chileno (voseo, peninsular, doblaje, calcos). Cada patrón trae un consejo. Su peso se ajusta según el *lift* medido entre IA y humanos, y lo que va entre comillas no cuenta. |
| **Firma estadística** | Regresión logística L2 sobre 24 rasgos estilométricos, con z-score contra la distribución humana. Incluye un léxico log-odds de 93 palabras (prior de Dirichlet informativo, calculado sobre pares emparejados). |
| **Fidelidad** (`--pauta`) | Marca cifras y citas textuales que no están en el encargo. Acepta formatos chilenos ("18.400", "200 mil", "8.30"), sumas y restas de cifras de la pauta y porcentajes aplicados. |
| **Perfiles por género** | El chat y el correo no se miden con normas de ritmo de prensa. Si la pauta no trae citas, no se castiga la falta de comillas. Las palabras que impone la pauta no cuentan como léxico de LLM. |

### Validación (held-out)

La calibración se hizo con [`scripts/calibrar_revisor.py`](../scripts/calibrar_revisor.py):
- Humanos: 564 textos para ajuste y 563 de test, de prensa chilena pre-2022, limpios de artefactos de scraping.
- IA: 381 textos de entrenamiento y 82 de test, generados sobre los **mismos briefs** que los artículos humanos.
- Modelos de IA: Qwen4-35B-A3B, Gemma-4-26B-A4B e Inkling-2-Mini, con y sin Skill v1.1.

| Conjunto | n | Nota media | Aprueba | AUC vs. humanos |
|---|---:|---:|---:|---:|
| **Humanos test** (no vistos) | 563 | **92,4** | **87,2 %** | — |
| Qwen4-35B sin Skill (test) | 10 | 31,9 | 0 % | 0,999 |
| Inkling-2-Mini (test) | 11 | 41,4 | 0 % | 1,000 |
| Gemma-4-26B + Skill v1.1 (test) | 49 | 53,7 | 2,0 % | 0,997 |
| Qwen4-35B + Skill v1.1 (test) | 12 | 52,9 | 0 % | 0,992 |

Hallazgo lateral: nuestro **fine-tune `dpo-v1` (9B)** obtiene la nota más humana de todas las generaciones históricas del repo (84,5; AUC 0,54, casi indistinguible). El fine-tuning sí aprendió la *forma* de la prosa chilena, aunque v1 tenía bucles y errores de hechos (ver el informe principal).

Tests: [`tests/test_revisor.py`](../tests/test_revisor.py) cubre:
- que el revisor use solo la biblioteca estándar;
- determinismo y velocidad;
- que un texto humano supere por más de 20 puntos a uno de IA;
- cada bloqueante;
- fidelidad: cifras chilenas, horas, aritmética y porcentajes;
- clichés dentro de citas;
- registro chileno, CLI y JSON.

## Resultados

Los 40 prompts son: 30 OOD (columnas, editoriales, noticias, correos y formato JSON) y 10 de chat nuevos ([`pack_40.jsonl`](../datos/eval/skill/pack_40.jsonl)). Todas las salidas se volvieron a puntuar con el revisor final.

### 1. Juicio ciego cruzado (la métrica que manda)

Cada caso enfrenta la salida con v1.1 y la salida con v2 final. El orden A/B es aleatorio y la clave queda separada. Los jueces son de otra familia que el escritor, para evitar el sesgo de autopreferencia, y puntúan de 1 a 5: humano, fidelidad, formato, registro y calidad ([instrucciones](../datos/eval/skill/juicio/instrucciones_juez.md)).

| Escritor | Juez | v2 gana | v1.1 gana | Empate | humano | fidelidad | registro | calidad | formato |
|---|---|---:|---:|---:|---|---|---|---|---|
| Opus 5.5 (agente) | Neon 4 | **26** | 12 | 2 | 3,85 → **4,47** | 4,78 → 4,85 | 4,65 → **4,90** | 4,20 → **4,58** | 4,97 → 4,70 |
| Neon 4 (agente) | Opus 5.5 | **24** | 16 | 0 | 3,62 → 3,67 | 3,95 → **4,20** | 3,90 → **4,15** | 3,73 → 3,75 | 4,20 → 4,30 |
| Gemma-4-26B local (oMLX) | Astra 6.3 | **23** | 16 | 1 | 2,98 → **3,35** | 2,98 → 3,08 | 3,45 → **3,80** | 2,88 → **3,20** | 4,20 → 3,77 |
| **Total** | | **73** | **44** | 3 | | | | | |

**v2 gana el 62 % de los casos decididos (73 de 117; binomial bilateral p ≈ 0,009).**

Victorias por género (v2–v1.1):

| | Chat | Columna | Correo | Editorial | Noticia | JSON |
|---|---|---|---|---|---|---|
| Opus | **10–0** | **8–0** | **5–0** | 2–4 | 1–7 | 0–1 |
| Neon | **8–2** | 2–6 | 3–2 | **5–1** | 4–4 | 2–1 |
| Gemma | **6–4** | **5–3** | 3–2 | 1–5 | **7–1** | 1–1 |

### 2. Revisor determinista (40 prompts, nota media y % aprobado)

| Corrida | Nota | Aprueba | p(humano) | Con bloqueantes | Cobertura de hechos | Alertas de fidelidad | SlopBench |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gemma-4-26B + v1.1 | 74,7 | 35,0 % | 0,47 | 15,0 % | 0,920 | 9 | 10,28 |
| Gemma-4-26B + v2, primer borrador | 76,8 | 45,0 % | 0,48 | 5,0 % | 0,898 | 6 | 9,61 |
| **Gemma-4-26B + v2 + 2 rondas de revisor** | **87,1** | **67,5 %** | **0,69** | 12,5 % | 0,897 | **1** | **7,49** |
| Neon 4 + v1.1 | 88,0 | 67,5 % | 0,74 | 15,0 % | 0,872 | 4 | 8,19 |
| **Neon 4 + v2 (agente con revisor)** | **96,8** | **100 %** | **0,92** | **0 %** | **0,945** | **0** | 8,49 |
| Opus 5.5 + v1.1 | 87,2 | 65,0 % | 0,72 | 5,0 % | 0,973 | 9 | 6,48 |
| **Opus 5.5 + v2 (agente con revisor)** | **97,8** | **100 %** | **0,94** | **0 %** | **0,973** | **2** | 6,99 |

Cómo leer esta tabla:
- Las corridas v2 de los agentes **optimizaron contra el revisor**, así que su nota no prueba calidad por sí sola. Para eso está el juicio ciego.
- Lo que la tabla sí muestra es lo que obtiene cualquier IA que use la Skill: llega con cero bloqueantes y casi sin cifras no verificables.
- Control con Gemma: v1.1 con el mismo bucle de revisor llega a 86,5 y 60,0 %. Buena parte de la subida en nota viene del revisor, y el texto v2 aporta además menos bloqueantes en el primer borrador (5 % vs. 15–22 %) y el resultado del juicio ciego.

### 3. Detector externo Fast-DetectGPT (Qwen2.5-7B base, umbral = p90 humano)

| Escritor | v1.1 pasa como humano | v2 pasa como humano |
|---|---:|---:|
| Neon 4 | 97,1 % | 97,0 % |
| Opus 5.5 | 52,9 % | **61,8 %** |
| Gemma-4-26B | 40,6 % | 23,3 % |
| *Humanos test* | *90,0 %* | |

La Skill **no mueve de forma consistente** un detector de probabilidad de tokens: mejora en Opus y empeora en Gemma (n ≈ 30, ruido alto). Es esperable, porque la curvatura depende de la elección token a token más que de la estructura que corrige una guía editorial. Para engañar a ese tipo de detector hace falta fine-tuning (ver Panda-1), no una Skill.

## Cómo se llegó aquí (iteraciones guiadas por el juicio ciego)

1. **Primera v2: empate o derrota.**
   - Resultados: Gemma 18–20, Opus 18–20 y Neon 24–16. La victoria de Neon salió de noticias que ahora cumplían el largo, pero Neon perdía las columnas.
   - El diagnóstico salió de los motivos de los jueces y de medir patrones en el corpus. **La propia Skill inducía tics nuevos:**
     - "a mi juicio" aparecía en el 43–50 % de las columnas de frontier, contra el 1 % en la prensa humana;
     - los párrafos-eslogan ("Eso no arregla nada.") subieron del 0 % al 29 %, porque la regla decía "alguno de una sola línea para el golpe";
     - aparecían "Primero… Segundo…" y "falsa disyuntiva".
2. **Goodhart con el largo.** El bucle de autocorrección presionaba a Gemma a alargar y Gemma *inventaba* detalles (estanques, requisitos, motivaciones) para llegar al mínimo. El revisor solo verifica cifras y citas. Se corrigió en tres frentes:
   - **los hechos pasaron a ser la prioridad 1**;
   - quedarse corto entre el 80 y el 97 % del mínimo es ahora un problema graduado, no un bloqueante;
   - el consejo dice explícitamente "si no da para más sin inventar, entrega corto".

   Las noticias de Gemma pasaron de 2–6 a **7–1**.
3. **Feedback de los agentes escritores.** Neon y Opus reportaron falsos positivos concretos del revisor y se corrigieron:
   - horas "8:30" contadas como dos puntos;
   - "Asunto:" y el saludo del correo;
   - sumas y porcentajes de la pauta marcados como cifras inventadas;
   - "frigorífico" y "coche (de guagua)" marcados como peninsulares;
   - normas de ritmo de prensa aplicadas al chat;
   - castigo por no citar cuando la pauta no trae citas;
   - palabras de la pauta contadas como léxico de LLM;
   - consejos de estilo para valores que ya están en rango humano;
   - quedar corto por 1 palabra, que bloqueaba el texto.
4. **Final:** v2 gana con los tres escritores. Esa es la versión publicada en `SKILL.md`.
5. **Experimento descartado: reglas de opinión más "vivas".** La idea era permitir una *escena típica* sin datos verificables, exigir un párrafo de objeción y prohibir la ironía anunciada, y probarlo solo en las 14 columnas y editoriales contra v1.1:

   | Escritor | v2 publicada | v2 + reglas de opinión |
   |---|---|---|
   | Neon 4 | 7–7 | **12–2** |
   | Opus 5.5 | **10–4** | 7–7 |
   | Gemma-4-26B | **6–8** | 4–10 |
   | **Total** | **23–19** | **23–19** |

   El total es idéntico: las reglas solo redistribuyen entre modelos, y en Gemma aumentaron las escenas y motivaciones inventadas. **No se adoptó.**

   En la misma tanda se probó darle a Gemma el rango estricto «unas N» = ±10 % en la autocorrección (`--largo-skill`): 21–18 en total, con noticias que vuelven a perder (2–6) porque la presión de largo induce invención en un modelo de 26B. Quedó como opción, no como predeterminado.

## Limitaciones conocidas

- **El revisor no detecta invención sin cifras.** "Se repondrá en forma gradual" o "el alza responde a la escasez" pasan limpios. Por eso la regla de hechos está en el texto de la Skill y no se delega en el script.
- **El léxico se puede jugar con sinónimos.** Cambiar "problema" o "gestión" sube la nota sin mejorar el texto. La firma es una señal, no el objetivo, y la Skill lo dice así.
- **Dos puntos legítimos en listas reales** ("Te ofrezco dos opciones:") siguen restando un poco.
- **Contrastes que se escapan:** "no viene de X, sino de Y", "no es más riguroso…; solo es más lento" y los dos puntos dramáticos con otra forma ("Su consecuencia es conocida: …") no siempre se detectan. Las cifras escritas en palabras ("tres mil kilómetros") tampoco se verifican contra la pauta.
- **Tensión en noticias de pauta corta.** Opus v2 prefirió quedarse 10 a 60 palabras corto antes que inventar, y el juez lo castigó (1–7). Es la elección correcta para un medio, pero un juez que cuenta palabras la penaliza.
- **Columnas de Neon y editoriales de Gemma** siguen perdiendo: con v2 salen más expositivas y algo más cortas, con menos escena. El intento de corregirlo (punto 5) no ganó en neto. El problema de fondo es que los jueces premian el color local y la escena, que es justo donde un modelo pequeño inventa.
- Muestras pequeñas por género (5 a 10 casos). El total de 120 comparaciones sí es significativo, pero las cifras por género son indicativas.
- Los briefs de las corridas frontier v2 final reforzaron explícitamente "hechos primero", la misma regla que ya trae la Skill. Las corridas v1.1 frontier son de la sesión anterior, sin revisor.

## Actualización v2.1 (`revisar-cl/2.1.0`, calibración `cl-2026-12-v21`)

Mejoras sobre la v2 inicial (sin costo de inferencia ni entrenamiento adicional):

- **Corrección de la `ñ` en el catálogo:** `plegar()` conserva la `ñ`, pero 6 regex del catálogo en `revisar.py` (y 5 en `slopbench.py`) escribían `senalar`, `desempena` y `anos`, dejando pasar *«cabe señalar»*, *«es importante señalar»*, *«desempeña un papel»* y *«en los últimos años… ha transformado»*. Se corrigió y quedó cubierto por test de regresión.
- **Fidelidad ampliada (`--pauta`):**
  - Verificación de **cifras escritas en palabras** (*«tres mil»*, *«cincuenta»*, *«dos millones»*) y equivalencias simples de tiempo (*«tres semanas»* ↔ `21` días).
  - Detector de **entidades/nombres propios compuestos ausentes de la pauta** (`entidad_no_en_pauta`) para géneros acotados (`noticia`, `correo`, `reescritura`, `comunicado`, `minuta`).
- **Nuevos patrones y menos falsos positivos en dos puntos:** se agregaron `no_viene_sino`, `no_es_mas_solo_es`, `linkedin_slop` y las variantes *«Su consecuencia es conocida:»*; `_contar_dos_puntos` ahora excluye citas directas (`dijo: "…"`), listas en bloque (`:\n- …`) y enumeraciones reales en línea (`: A, B y C`).
- **Léxico limpio sin fugas temáticas:** se excluyeron del log-odds palabras de coyuntura 2021–2022 (`vacunas`, `elecciones`, `candidatos`, `presidente`) y sustantivos de materia legítima (`politica`, `chilena`, `crisis`). En test held-out (`n = 563`), los **humanos suben a 93,1 y 88,3 % de aprobación** (antes 92,4 y 87,2 %) y el AUC frente a IA sube en todo el tablero (`0,993–1,000` en test y `0,940–1,000` en frontier v1.1).
- **Nuevos géneros profesionales chilenos:** se incorporaron `--genero linkedin` (con detección de `linkedin_slop` y `broetry_linkedin`), `--genero minuta` y `--genero comunicado`, junto al pack de 12 prompts [`datos/eval/profesional_prompts.jsonl`](../datos/eval/profesional_prompts.jsonl) y validación anti-fuga de 5-gramas en CI.

## Reproducir

```sh
# revisar un texto
python3 skills/escritura-chilena-humana/scripts/revisar.py texto.md --genero columna --palabras 600 --pauta pauta.txt

# recalibrar (requiere corpus local en datos/, no versionado)
uv run python scripts/generar_corpus_ia.py --modelo gemma-4-26B-A4B-it-oQ6e-mtp --etiqueta gemma4-26b --n 150 --salida datos/calibracion/ia/train_gemma4-26b.jsonl
uv run python scripts/calibrar_revisor.py --escribir

# evaluar una Skill con autocorrección sobre un modelo en oMLX
uv run python scripts/eval_skill.py --skill skills/escritura-chilena-humana/SKILL.md \
  --modelo gemma-4-26B-A4B-it-oQ6e-mtp --etiqueta gemma4-v2 --rondas 2

# juicio ciego A/B
uv run python scripts/juicio_ciego_ab.py preparar --x datos/eval/skill/A/salidas.jsonl --y datos/eval/skill/B/salidas.jsonl --nombre ab
uv run python scripts/juicio_ciego_ab.py resolver --nombre ab
```

Artefactos:
- salidas y resultados por corrida: [`datos/eval/skill/`](../datos/eval/skill/);
- veredictos y claves: [`datos/eval/skill/juicio/`](../datos/eval/skill/juicio/);
- calibración completa: [`docs/revisor-calibracion.json`](revisor-calibracion.json);
- Fast-DetectGPT: [`docs/fast-detectgpt-skill-v2.json`](fast-detectgpt-skill-v2.json);
- ideas de Neon 4: [`docs/ideas-neon4-skill-v2.md`](ideas-neon4-skill-v2.md).
