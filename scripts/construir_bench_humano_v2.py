#!/usr/bin/env python3
"""Construye Track B-v2 ("Turing Justo") para Cadencia-CL Benchmark v5.

Selecciona 40 artículos chilenos reales, íntegros (`recortado=False`) y estrictamente
anteriores a noviembre de 2022 (`periodo == "pre_2022_11"`) del split retenido
`datos/limpio/test.jsonl`, estratificados en:
- 10 noticias (`t2-noticia-01..10`, 240–500 palabras)
- 10 columnas de opinión (`t2-columna-01..10`, 340–660 palabras)
- 10 editoriales (`t2-editorial-01..10`, 340–660 palabras)
- 10 reportajes (`t2-reportaje-01..10`, 340–660 palabras; usando `ensayo` como respaldo
  solo si faltan reportajes limpios)

Aplica:
1. Filtros estrictos de calidad para eliminar ruido de scrape (cartas al director con
   listas de firmantes, entrevistas Q&A, URLs/créditos fotográficos, notas al pie/bibliografía,
   subtítulos en MAYÚSCULAS sostenidas, comillas desbalanceadas, boletines plantilla y
   bloqueantes de scrape en `revisar.py`).
2. Limpieza estrictamente ortotipográfica en dos fases (determinista + `gemma-4-26B` a
   `temperature=0.0`) con guardrail automático (`edit_ratio <= 0.025` y
   `abs(delta_palabras)/palabras <= 0.03`; si se excede, rechaza la edición LLM y conserva
   la limpieza determinista pura).
3. Extracción de pautas completas (`max_tokens=1400`, `temperature=0.2`) con validación
   anti-truncamiento, cobertura de nombres/cifras clave y requisito explícito de rango
   `±10 %` en prosa corrida sin subtítulos ni listas.

Salidas:
- `datos/calibracion/bench_v5_humano_v2/` (gitignored):
  - `prompts.jsonl`, `prompts_p1.jsonl`, `prompts_p2.jsonl`
  - `humano_raw.jsonl`, `humano_limpio.jsonl`
  - `manifiesto.json`, `diff_ortotipografico.json`
- `docs/track-b-v2-higiene.json` (solo estadísticas numéricas, CERO texto de artículos).
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import math
import random
import re
import statistics
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import httpx

RAIZ = Path(__file__).resolve().parents[1]
DIR_OUT = RAIZ / "datos/calibracion/bench_v5_humano_v2"
RUTA_V1_PROMPTS = RAIZ / "datos/calibracion/bench_v5_humano/prompts.jsonl"
RUTA_REVISOR = RAIZ / "skills/escritura-chilena-humana/scripts/revisar.py"
RUTA_DOCS_HIGIENE = RAIZ / "docs/track-b-v2-higiene.json"

SYSTEM_POR_GENERO = {
    "noticia": (
        "Eres periodista de un medio chileno. Redactas noticias sobrias con lo más importante al inicio, "
        "atribución seca y párrafos breves. Usas solo los hechos y citas de la pauta."
    ),
    "columna": (
        "Eres columnista de opinión en un medio chileno. Argumentas con voz propia, anclaje concreto en Chile "
        "y sin fórmulas de plantilla ni moralejas."
    ),
    "editorial": (
        "Redactas el editorial de un diario chileno. Expresas la posición del medio con claridad desde el inicio, "
        "sin anunciarla con muletillas, y cierras con una exigencia o consecuencia concreta."
    ),
    "reportaje": (
        "Eres periodista de reportajes y crónicas en un medio chileno. Escribes con rigor documental, "
        "voces concretas, ritmo variado y sin inventar hechos ni citas."
    ),
}

PROMPT_CORRECTOR_ORTO = """Eres corrector de pruebas ortotipográfico de un archivo de prensa chilena.

Tu ÚNICA tarea es corregir erratas tipográficas evidentes del siguiente texto publicado antes de 2022, preservando el texto prácticamente idéntico.

Reglas estrictas:
1. Corrige ÚNICAMENTE erratas tipográficas evidentes: letras faltantes, sobrantes o intercambiadas (por ejemplo: "organizaciones púbicas" -> "organizaciones públicas", "del fortaleciendo" -> "del fortalecimiento", "precio del cobra" -> "precio del cobre", "derrogar" -> "derogar"), palabras pegadas por error ("dela" -> "de la"), concordancia tipográfica obvia ("La tasas" -> "Las tasas") o tildes omitidas inequívocas ("tambien" -> "también", "pais" -> "país").
2. PROHIBIDO cambiar vocabulario, sinónimos, orden de palabras, orden de oraciones, extensión, párrafos o puntuación estilística.
3. PROHIBIDO reescribir, resumir, ampliar, modernizar chilenismos ni alterar citas textuales salvo erratas tipográficas obvias.
4. Si el texto no tiene erratas tipográficas evidentes, devuélvelo EXACTO, carácter por carácter.
5. Entrega ÚNICAMENTE el texto corregido, sin preámbulos, explicaciones ni bloques de código.

Texto:
{texto}"""

PROMPT_EXTRACTOR = """Eres editor de mesa en un diario chileno. Tu tarea es leer el siguiente artículo publicado antes de 2022 y redactar una PAUTA DE ENCARGO completa (solo el brief, NUNCA el artículo terminado) para que otro redactor pueda escribir una pieza equivalente sobre el mismo tema.

Reglas estrictas:
1. Incluye TODOS los nombres propios (personas, instituciones, lugares, comunas, leyes), fechas, cifras exactas, porcentajes y cargos relevantes que aparecen en el artículo. No omitas ninguna cifra ni nombre clave.
2. Si el artículo tiene citas textuales entre comillas, incluye entre 1 y 3 citas textuales literales importantes indicando exactamente quién las dijo y su cargo.
3. Si es columna o editorial, indica claramente el tema, el contexto chileno concreto, el ángulo/tesis central y los argumentos o ejemplos específicos que desarrolla el autor (sin copiar párrafos enteros).
4. Si es noticia o reportaje, entrega todos los hechos clave ordenados con precisión documental, sin redactar la nota final.
5. Cierra SIEMPRE la pauta con una instrucción explícita de extensión y formato que pida entre {lo} y {hi} palabras ({palabras} palabras ±10 %) en prosa corrida, sin subtítulos ni listas.
6. Asegúrate de terminar la pauta con una oración completa y puntuación final válida. No la dejes inconclusa.
7. Entrega SOLO el texto de la pauta en español de Chile, sin preámbulos ni títulos meta.

Género: {genero}
Largo objetivo: {palabras} palabras (rango estricto ±10 %: {lo}–{hi} palabras)
Título de referencia: {titulo}

Artículo:
{texto}"""

BLOQ_SCRAPE = frozenset({
    "firma_o_relleno_web",
    "vinetas",
    "termina_cortado",
    "bucle",
    "emoji",
    "oracion_repetida",
    "otro_alfabeto",
    "separador",
    "titulo_markdown",
    "negrita",
    "unicode_invisible",
})

# Exclusiones explícitas de falsos editoriales (ficción literaria etiquetada como editorial en el scrape)
IDS_NO_PERIODISTICOS = frozenset({
    "elquintopoder:116069",  # relato literario ("El espíritu blanco") mal etiquetado como editorial
})

_RX_LEAD_CREDIT = re.compile(
    r"^(?:por\s*:?\s+|publicado\s+en\b|fuente\s*:|foto\s*:|fotograf[ií]a\s*:|cr[eé]dito\s*:)",
    re.I,
)
_RX_TRAIL_CREDIT = re.compile(
    r"^(?:por\s*:?\s+|fuente\s*:|ver\s+(?:presentaci[oó]n|estudio|informe|m[aá]s)|"
    r"presentaci[oó]n\s+[A-ZÁÉÍÓÚÑ]|recuerda\s*:\s*si\s+recibes|"
    r"puedes\s+seguir\s+a\b|[_—–\-*]{4,}$)",
    re.I,
)
_RX_TRAIL_ROLE = re.compile(
    r"\b(?:sub\s*director|director(?:a)?|editor(?:a)?|seremi|senador(?:a)?|diputad[oa]|"
    r"presidente|presidenta|investigador(?:a)?|acad[eé]mic[oa]|periodista|columnista)\b",
    re.I,
)
_RX_CARTA_INICIO = re.compile(
    r"^(?:se[ñn]or(?:a)?\s+director(?:a)?|sr\.?\s+director|estimad[oa]\s+director)\b",
    re.I,
)
_RX_FIRMANTES_COMA = re.compile(
    r"(?:[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){1,3}\s*,\s*){5,}[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+"
)
_RX_QA = re.compile(r"(?:^|\n)\s*(?:[–—-]\s*¿|[PR]\s*:\s|Pregunta\s*:|Respuesta\s*:)")
_RX_URL_CREDITO = re.compile(
    r"(?:https?://|www\.|\bfoto\s*:|\bcr[eé]dito\s*:|\bfotograf[ií]a\s*:|\bimagen\s*:|"
    r"whatsapp|newsletter|seguir leyendo|ver presentaci[oó]n|ver estudio|lee tambi[eé]n|"
    r"te puede interesar)",
    re.I,
)
_RX_MAYUS_SOSTENIDAS = re.compile(
    r"(?:\b[A-ZÁÉÍÓÚÑÜ]{2,}\b[\s,.:;/-]+){4,}\b[A-ZÁÉÍÓÚÑÜ]{2,}\b"
)
_RX_SUBTITULO_ALLCAPS = re.compile(r"^[A-ZÁÉÍÓÚÑÜ0-9\s,.:;«»\"“”¿?¡!\-–—]{4,}$")
_RX_NOTAS_FIGURAS = re.compile(r"(?:^|\n)\s*\[\d+\]\s*|(?:^|\n)\s*(?:Figura|Tabla|Gr[aá]fico)\s+\d+\s*$")
_RX_BIBLIO = re.compile(r"[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+,\s+[A-Z]\.\s*\(\d{4}\)")
_RX_BOLETIN_MINSAL = re.compile(r"^El Ministerio de Salud informa \d")


def cargar_api_key(override: str | None = None) -> str:
    if override:
        return override
    cfg = Path.home() / ".omlx" / "settings.json"
    if cfg.is_file():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            key = data.get("auth", {}).get("api_key")
            if key:
                return str(key)
        except Exception:
            pass
    return "0204"


def cargar_revisor(ruta: Path = RUTA_REVISOR):
    spec = importlib.util.spec_from_file_location("revisar_v5_turing", ruta)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cargar_ids_v1(ruta: Path = RUTA_V1_PROMPTS) -> set[str]:
    if not ruta.is_file():
        return set()
    ids = set()
    for line in ruta.read_text(encoding="utf-8").splitlines():
        if line.strip():
            obj = json.loads(line)
            if obj.get("id_original"):
                ids.add(obj["id_original"])
    return ids


def comillas_balanceadas(texto: str) -> bool:
    if texto.count('"') % 2 != 0:
        return False
    if texto.count("“") != texto.count("”"):
        return False
    if texto.count("«") != texto.count("»"):
        return False
    return True


def limpiar_determinista(texto: str, titulo: str = "") -> str:
    """Limpieza estrictamente ortotipográfica determinista (sin reescritura de estilo)."""
    t = unicodedata.normalize("NFC", texto.strip())
    # Normalizar espacios Unicode raros e invisibles
    t = "".join(" " if (unicodedata.category(c) == "Zs" and c != " ") else c for c in t)
    t = "".join(
        c
        for c in t
        if unicodedata.category(c) not in ("Cf", "Co")
        and (unicodedata.category(c) != "Cc" or c in "\n\r\t")
    )
    t = re.sub(r"^\(…\)\s*,?\s*", "", t)
    t = re.sub(r"\b\d+\s*min(?:utos)?\s+de\s+lectura\b", "", t, flags=re.I)

    pars_raw = [p.strip() for p in re.split(r"\n\s*\n", t) if p.strip()]
    tit_norm = re.sub(r"\W+", " ", titulo.lower()).strip()

    pars: list[str] = []
    vistos: set[str] = set()
    for p in pars_raw:
        p = "\n".join(re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in p.splitlines() if ln.strip())
        clave = re.sub(r"\W+", " ", p.lower()).strip()
        if not clave or clave in vistos:
            continue
        # Quitar bajada duplicada idéntica al título al inicio
        if not pars and tit_norm and clave == tit_norm:
            continue
        vistos.add(clave)
        pars.append(p)

    # Quitar líneas sueltas de crédito/publicación al inicio (párrafo 0 o 1)
    while pars and len(pars[0].split()) <= 28 and _RX_LEAD_CREDIT.match(pars[0]):
        pars.pop(0)
    if len(pars) >= 3 and len(pars[1].split()) <= 28 and _RX_LEAD_CREDIT.match(pars[1]):
        pars.pop(1)

    # Quitar líneas sueltas de crédito, firma editorial o separadores al pie
    for _ in range(3):
        if not pars:
            break
        ult = pars[-1]
        w_ult = len(ult.split())
        if w_ult <= 35 and _RX_TRAIL_CREDIT.match(ult):
            pars.pop()
            continue
        if w_ult <= 16 and _RX_TRAIL_ROLE.search(ult) and len(re.findall(r"[.!?]", ult)) <= 1:
            pars.pop()
            continue
        toks_ult = re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]+", ult)
        es_firma_nombre = (
            1 <= w_ult <= 5
            and bool(toks_ult)
            and all(tok[0].isupper() for tok in toks_ult)
            and (ult[-1:] not in ".!?…»\"”)" or re.search(r"\b[A-ZÁÉÍÓÚÑ]\.$", ult))
        )
        if es_firma_nombre:
            pars.pop()
            continue
        break

    # Quitar sigla institucional suelta al final del último párrafo (ej. " MSJ")
    if pars:
        pars[-1] = re.sub(r"\s+MSJ$", "", pars[-1]).strip()

    return "\n\n".join(pars)


def filtrar_candidato(
    raw: str,
    det: str,
    gen_bench: str,
    item_id: str,
    rv,
) -> tuple[list[str], dict[str, Any] | None, dict[str, Any] | None]:
    """Devuelve (motivos_descarte, res_revisor_raw, res_revisor_det)."""
    reasons: list[str] = []
    if item_id in IDS_NO_PERIODISTICOS:
        reasons.append("no_periodistico")
        return reasons, None, None

    # Chequeos sobre texto crudo (antes de limpiar pie) para detectar teasers/cartas
    if _RX_CARTA_INICIO.match(raw.strip()):
        reasons.append("carta_director")
    if re.search(r"seguir leyendo el reportaje|seguir leyendo\b", raw, re.I):
        reasons.append("teaser_truncado")
    if re.search(r"\b(?:los abajo firmantes|cartas al director)\b", raw, re.I):
        reasons.append("manifiesto_firmantes")

    w_det = len(det.split())
    lo, hi = (240, 500) if gen_bench == "noticia" else (340, 660)
    if not (lo <= w_det <= hi):
        reasons.append("rango_palabras")

    pars = [p.strip() for p in re.split(r"\n\s*\n", det) if p.strip()]
    if len(pars) < 3:
        reasons.append("menos_3_parrafos")

    if _RX_FIRMANTES_COMA.search(det):
        reasons.append("lista_firmantes_comas")

    lines = [ln.strip() for ln in det.splitlines() if ln.strip()]
    short_tail = sum(1 for ln in lines[-10:] if len(ln.split()) <= 6 and ln[-1:] not in ".!?")
    if short_tail >= 4:
        reasons.append("lista_firmantes_lineas")

    if _RX_QA.search(det):
        reasons.append("qa_entrevista")
    if sum(1 for ln in lines if re.match(r"^[–—-]\s*", ln)) >= 3:
        reasons.append("dialogo_repetido")

    if _RX_URL_CREDITO.search(det):
        reasons.append("url_o_credito")
    if _RX_NOTAS_FIGURAS.search(det) or len(_RX_BIBLIO.findall(det)) >= 2:
        reasons.append("notas_o_bibliografia")
    if _RX_MAYUS_SOSTENIDAS.search(det):
        reasons.append("mayusculas_sostenidas")

    if not comillas_balanceadas(det):
        reasons.append("comillas_desbalanceadas")

    # Listas sin viñetas (>=3 párrafos cortos seguidos sin cierre de oración)
    racha = 0
    for p in pars:
        if len(p.split()) <= 12 and p[-1:] not in ".!?…»\"”)":
            racha += 1
            if racha >= 3:
                reasons.append("lista_sin_vinetas")
                break
        else:
            racha = 0

    if _RX_BOLETIN_MINSAL.match(det):
        reasons.append("boletin_minsal_plantilla")

    # Mantener limpieza determinista dentro del guardrail ortotipográfico (<= 2.5 % chars, <= 3 % palabras)
    w_raw = max(len(raw.split()), 1)
    er_det = 1.0 - SequenceMatcher(None, raw, det).ratio()
    if er_det > 0.025 or abs(w_det - w_raw) / w_raw > 0.03:
        reasons.append("limpieza_det_excede_guardrail")

    if reasons:
        return reasons, None, None

    res_det = rv.revisar(det, genero=gen_bench)
    bloqs_det = {b["tipo"] for b in res_det["bloqueantes"]}
    if bloqs_det & BLOQ_SCRAPE:
        reasons.append("bloq_scrape:" + ",".join(sorted(bloqs_det & BLOQ_SCRAPE)))
    if res_det["nota"] < 80:
        reasons.append(f"nota_baja:{res_det['nota']}")

    if reasons:
        return reasons, None, res_det

    res_raw = rv.revisar(raw, genero=gen_bench)
    return reasons, res_raw, res_det


def _contar_subtitulos_cortos(texto: str) -> int:
    pars = [p.strip() for p in re.split(r"\n\s*\n", texto) if p.strip()]
    return sum(1 for p in pars if len(p.split()) <= 12 and p[-1:] not in ".!…»\"”)")


def _seleccionar_diverso(
    candidatos: list[dict[str, Any]],
    k: int,
    rng: random.Random,
    *,
    priorizar_sin_subtitulos: bool = True,
) -> list[dict[str, Any]]:
    """Selecciona `k` candidatos maximizando diversidad de medios, evitando v1 y subtítulos."""
    # Ordenar en niveles de preferencia:
    # (0=no_v1, 1=v1), (0=sin_subtitulos, 1=con_subtitulos), luego shuffle dentro de cada fuente
    por_fuente: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in candidatos:
        por_fuente[c["fuente"]].append(c)

    for fn, lista in por_fuente.items():
        rng.shuffle(lista)
        lista.sort(
            key=lambda x: (
                1 if x["in_v1"] else 0,
                (0 if x["n_subtitulos"] == 0 else 1) if priorizar_sin_subtitulos else 0,
                x["n_subtitulos"],
                -x["nota_det"],
            )
        )

    elegidos: list[dict[str, Any]] = []
    usados: set[str] = set()

    # Rondas: primero solo no-v1 (y sin subtítulos si hay suficientes), luego relajando gradualmente
    fases = [
        (False, True),   # no v1, sin subtítulos
        (False, False),  # no v1, permite algún subtítulo corto
        (True, True),    # permite v1 si falta diversidad/volumen, sin subtítulos
        (True, False),   # permite cualquiera restante
    ]

    for permitir_v1, solo_sin_sub in fases:
        if len(elegidos) >= k:
            break
        fuentes = list(por_fuente.keys())
        rng.shuffle(fuentes)
        # Priorizar fuentes con menos artículos ya elegidos
        while len(elegidos) < k:
            conteo_fuente = Counter(e["fuente"] for e in elegidos)
            fuentes_ord = sorted(fuentes, key=lambda f: (conteo_fuente[f], f))
            progreso = False
            for fn in fuentes_ord:
                if len(elegidos) >= k:
                    break
                for cand in por_fuente[fn]:
                    if cand["id"] in usados:
                        continue
                    if not permitir_v1 and cand["in_v1"]:
                        continue
                    if solo_sin_sub and cand["n_subtitulos"] > 0:
                        continue
                    elegidos.append(cand)
                    usados.add(cand["id"])
                    progreso = True
                    break
            if not progreso:
                break

    return elegidos


def seleccionar_articulos_v2(
    ruta_test: Path,
    *,
    por_genero: int = 10,
    semilla: int = 202604,
    rv=None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rv = rv or cargar_revisor()
    v1_ids = cargar_ids_v1()
    rng = random.Random(semilla)

    pools: dict[str, list[dict[str, Any]]] = defaultdict(list)
    descartes: dict[str, Counter] = defaultdict(Counter)
    evaluados = Counter()

    with ruta_test.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("periodo") != "pre_2022_11" or r.get("recortado"):
                continue
            gen_orig = r.get("genero")
            if gen_orig not in ("noticia", "columna", "editorial", "reportaje", "ensayo"):
                continue
            gen_bench = "reportaje" if gen_orig == "ensayo" else gen_orig
            evaluados[gen_orig] += 1

            raw = (r.get("texto") or "").strip()
            det = limpiar_determinista(raw, r.get("titulo", ""))
            reasons, res_raw, res_det = filtrar_candidato(raw, det, gen_bench, r["id"], rv)
            if reasons:
                for rs in reasons:
                    descartes[gen_orig][rs] += 1
                continue

            assert res_raw is not None and res_det is not None
            pools[gen_orig].append({
                "id": r["id"],
                "fuente": r["fuente"],
                "fecha": r["fecha"],
                "titulo": r.get("titulo", ""),
                "genero_original": gen_orig,
                "genero_bench": gen_bench,
                "texto_raw": raw,
                "texto_det": det,
                "palabras_raw": len(raw.split()),
                "palabras_det": len(det.split()),
                "nota_raw": res_raw["nota"],
                "nota_det": res_det["nota"],
                "bloqueantes_raw": [b["tipo"] for b in res_raw["bloqueantes"]],
                "bloqueantes_det": [b["tipo"] for b in res_det["bloqueantes"]],
                "n_subtitulos": _contar_subtitulos_cortos(det),
                "in_v1": r["id"] in v1_ids,
                "er_det": round(1.0 - SequenceMatcher(None, raw, det).ratio(), 5),
            })

    elegidos: list[dict[str, Any]] = []
    for gen in ("noticia", "columna", "editorial"):
        pick = _seleccionar_diverso(pools[gen], por_genero, rng, priorizar_sin_subtitulos=True)
        if len(pick) != por_genero:
            raise RuntimeError(f"Solo {len(pick)}/{por_genero} candidatos limpios para {gen}")
        for idx, item in enumerate(pick, 1):
            item["bench_id"] = f"t2-{gen}-{idx:02d}"
            elegidos.append(item)

    # Reportaje: tomar primero TODOS los reportajes limpios (hasta por_genero) y completar con ensayo
    pick_rep = _seleccionar_diverso(pools["reportaje"], por_genero, rng, priorizar_sin_subtitulos=True)
    faltan = por_genero - len(pick_rep)
    if faltan > 0:
        # En ensayo, priorizar diversidad de medios (preferir sin subtítulos y distintos medios)
        pick_ens = _seleccionar_diverso(pools["ensayo"], faltan, rng, priorizar_sin_subtitulos=True)
        pick_rep.extend(pick_ens)
    if len(pick_rep) != por_genero:
        raise RuntimeError(f"Solo {len(pick_rep)}/{por_genero} candidatos limpios para reportaje+ensayo")
    for idx, item in enumerate(pick_rep, 1):
        item["bench_id"] = f"t2-reportaje-{idx:02d}"
        elegidos.append(item)

    stats_filtro = {
        "evaluados_pre_2022_integros": dict(evaluados),
        "aprobados_pool": {g: len(v) for g, v in pools.items()},
        "descartes": {g: dict(c) for g, c in descartes.items()},
    }
    return elegidos, stats_filtro


def _extraer_diff_hunks(a: str, b: str) -> list[dict[str, str]]:
    """Lista los fragmentos puntuales cambiados entre `a` y `b` (solo para archivo local gitignored)."""
    sm = SequenceMatcher(None, a.split(), b.split())
    cambios = []
    a_toks, b_toks = a.split(), b.split()
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        cambios.append({
            "op": tag,
            "antes": " ".join(a_toks[i1:i2]),
            "despues": " ".join(b_toks[j1:j2]),
        })
    return cambios


async def _llamar_omlx(
    client: httpx.AsyncClient,
    *,
    url: str,
    key: str,
    modelo: str,
    prompt: str,
    max_tokens: int,
    temperature: float,
) -> tuple[str, str]:
    payload = {
        "model": modelo,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    r = await client.post(
        f"{url.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json=payload,
    )
    r.raise_for_status()
    data = r.json()
    choice = data["choices"][0]
    content = str(choice["message"].get("content") or "").strip()
    finish_reason = str(choice.get("finish_reason") or "")
    return content, finish_reason


def _extraer_cifras_clave(texto: str) -> list[str]:
    """Extrae cifras relevantes (>=2 dígitos o decimales) del artículo."""
    vistos: list[str] = []
    for m in re.finditer(r"\b\d+(?:[.,]\d+)+\b|\b\d{2,}\b", texto):
        tok = m.group()
        norm = re.sub(r"[.,](?=\d{3}(?:\D|$))", "", tok).replace(",", ".")
        if norm not in vistos:
            vistos.append(norm)
    return vistos


def _extraer_entidades_clave(texto: str) -> list[str]:
    """Extrae nombres propios frecuentes (>=2 palabras capitalizadas seguidas) del artículo."""
    cands = re.findall(
        r"(?<![.!?\n]\s)\b([A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,}(?:\s+(?:de|del|la|las|los|y)\s+)?[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,})\b",
        texto,
    )
    cnt = Counter(cands)
    return [ent for ent, _ in cnt.most_common(6)]


def _validar_pauta(
    brief: str,
    finish_reason: str,
    texto_limpio: str,
    lo: int,
    hi: int,
    w: int,
) -> list[str]:
    fallos: list[str] = []
    b = brief.strip()
    if not b:
        return ["vacia"]
    if finish_reason == "length":
        fallos.append("truncada_max_tokens")
    if b[-1] not in ".!?»\"”)":
        fallos.append("sin_puntuacion_final")
    n_pal = len(b.split())
    if n_pal < 60:
        fallos.append(f"muy_corta:{n_pal}w")
    b_low = b.lower()
    if "prosa" not in b_low or ("subtítulo" not in b_low and "subtitulo" not in b_low) or "lista" not in b_low:
        fallos.append("falta_instruccion_prosa_sin_subtitulos_listas")
    if "palabras" not in b_low or (str(lo) not in b and str(hi) not in b and "10%" not in b and "10 %" not in b):
        fallos.append("falta_rango_palabras")

    # Cobertura de cifras clave
    cifras = _extraer_cifras_clave(texto_limpio)
    if cifras:
        b_nums = set(_extraer_cifras_clave(b))
        faltantes_num = [c for c in cifras if c not in b_nums and c not in b]
        cobertura_num = 1.0 - len(faltantes_num) / len(cifras)
        if cobertura_num < 0.70 and len(faltantes_num) >= 2:
            fallos.append(f"faltan_cifras:{','.join(faltantes_num[:5])}")

    # Cobertura de entidades clave (apellidos/tokens principales)
    entidades = _extraer_entidades_clave(texto_limpio)
    if entidades:
        faltantes_ent = []
        for ent in entidades:
            toks = [t for t in ent.split() if len(t) >= 4 and t[0].isupper()]
            if toks and not any(t.lower() in b_low for t in toks):
                faltantes_ent.append(ent)
        if len(faltantes_ent) > max(1, len(entidades) // 2):
            fallos.append(f"faltan_entidades:{','.join(faltantes_ent[:4])}")

    return fallos


async def procesar_items_con_omlx(
    elegidos: list[dict[str, Any]],
    *,
    modelo: str,
    url: str,
    key: str,
    concurrencia: int = 2,
    rv=None,
) -> list[dict[str, Any]]:
    rv = rv or cargar_revisor()
    sem = asyncio.Semaphore(concurrencia)

    async with httpx.AsyncClient(timeout=300.0) as client:
        async def _limpiar_y_extraer(item: dict[str, Any]) -> dict[str, Any]:
            raw = item["texto_raw"]
            det = item["texto_det"]
            gen = item["genero_bench"]

            # --- Paso 1: Limpieza ortotipográfica asistida con LLM (temperature=0.0) ---
            cand_llm = ""
            llm_ok = False
            motivo_rechazo = None

            async with sem:
                for intento in range(3):
                    try:
                        resp, fin = await _llamar_omlx(
                            client,
                            url=url,
                            key=key,
                            modelo=modelo,
                            prompt=PROMPT_CORRECTOR_ORTO.format(texto=det),
                            max_tokens=1600,
                            temperature=0.0,
                        )
                        resp = re.sub(r"^```[a-z]*\s*|\s*```$", "", resp).strip()
                        resp = unicodedata.normalize("NFC", resp)
                        if resp and fin != "length":
                            cand_llm = resp
                            break
                    except Exception:
                        pass
                    await asyncio.sleep(2 * (intento + 1))

            w_raw = len(raw.split())
            w_det = len(det.split())
            edit_ratio_det_llm = 1.0
            delta_pal_det_llm = 1.0

            if not cand_llm:
                motivo_rechazo = "respuesta_vacia_o_truncada"
            else:
                w_llm = len(cand_llm.split())
                edit_ratio_det_llm = 1.0 - SequenceMatcher(None, det, cand_llm).ratio()
                edit_ratio_raw_llm = 1.0 - SequenceMatcher(None, raw, cand_llm).ratio()
                delta_pal_det_llm = abs(w_llm - w_det) / max(w_det, 1)
                delta_pal_raw_llm = abs(w_llm - w_raw) / max(w_raw, 1)

                if edit_ratio_det_llm > 0.025 or edit_ratio_raw_llm > 0.025:
                    motivo_rechazo = f"edit_ratio_excedido(det={edit_ratio_det_llm:.4f},raw={edit_ratio_raw_llm:.4f})"
                elif delta_pal_det_llm > 0.03 or delta_pal_raw_llm > 0.03:
                    motivo_rechazo = f"delta_palabras_excedido(det={delta_pal_det_llm:.4f},raw={delta_pal_raw_llm:.4f})"
                elif not comillas_balanceadas(cand_llm):
                    motivo_rechazo = "comillas_desbalanceadas_en_llm"
                else:
                    res_llm = rv.revisar(cand_llm, genero=gen)
                    bloqs_llm = {b["tipo"] for b in res_llm["bloqueantes"]}
                    if bloqs_llm & BLOQ_SCRAPE:
                        motivo_rechazo = "nuevo_bloqueante:" + ",".join(sorted(bloqs_llm & BLOQ_SCRAPE))
                    elif res_llm["nota"] < item["nota_det"] - 3:
                        motivo_rechazo = f"caida_nota_revisor({item['nota_det']}->{res_llm['nota']})"
                    else:
                        llm_ok = True

            texto_limpio = cand_llm if llm_ok else det
            res_limpio = rv.revisar(texto_limpio, genero=gen)
            w_limpio = len(texto_limpio.split())
            edit_ratio_final = 1.0 - SequenceMatcher(None, raw, texto_limpio).ratio()
            delta_pal_final = abs(w_limpio - w_raw) / max(w_raw, 1)

            # --- Paso 2: Extracción de pauta completa (max_tokens=1400, temperature=0.2) ---
            lo = int(round(w_limpio * 0.90))
            hi = int(math.ceil(w_limpio * 1.10))
            base_prompt = PROMPT_EXTRACTOR.format(
                genero=gen,
                palabras=w_limpio,
                lo=lo,
                hi=hi,
                titulo=item["titulo"],
                texto=texto_limpio,
            )

            brief = ""
            fallos_brief: list[str] = ["sin_ejecutar"]
            intentos_brief = 0
            prompt_actual = base_prompt

            async with sem:
                for intento in range(4):
                    intentos_brief = intento + 1
                    try:
                        resp, fin = await _llamar_omlx(
                            client,
                            url=url,
                            key=key,
                            modelo=modelo,
                            prompt=prompt_actual,
                            max_tokens=1400,
                            temperature=0.2,
                        )
                        resp = re.sub(r"^```[a-z]*\s*|\s*```$", "", resp).strip()
                        fallos_brief = _validar_pauta(resp, fin, texto_limpio, lo, hi, w_limpio)
                        brief = resp
                        if not fallos_brief:
                            break
                        prompt_actual = (
                            base_prompt
                            + "\n\nIMPORTANTE (corrige estos errores del intento anterior): "
                            + "; ".join(fallos_brief)
                            + f". Asegúrate de incluir explícitamente la instrucción final: "
                            + f"«Extensión: entre {lo} y {hi} palabras ({w_limpio} palabras ±10 %), en prosa corrida, sin subtítulos ni listas.»"
                        )
                    except Exception as exc:
                        fallos_brief = [f"error_http:{exc}"]
                    await asyncio.sleep(2 * (intento + 1))

            # Fallback defensivo solo si faltó únicamente la frase de formato/rango pero el brief está completo
            if brief and brief[-1] in ".!?»\"”)" and len(brief.split()) >= 60:
                solo_formato = all(
                    f in ("falta_instruccion_prosa_sin_subtitulos_listas", "falta_rango_palabras")
                    for f in fallos_brief
                )
                if fallos_brief and solo_formato:
                    brief = (
                        brief.rstrip()
                        + f"\n\nExtensión y formato: redacta entre {lo} y {hi} palabras ({w_limpio} palabras ±10 %) "
                        + "en prosa corrida, sin subtítulos ni listas."
                    )
                    fallos_brief = _validar_pauta(brief, "stop", texto_limpio, lo, hi, w_limpio)

            print(
                f"  [{item['bench_id']:15s}] {item['fuente']:15s} | "
                f"raw={item['nota_raw']:3d} -> limpio={res_limpio['nota']:3d} | "
                f"er={edit_ratio_final:.4f} llm={'OK' if llm_ok else 'REJ'} | "
                f"brief={len(brief.split()):3d}w ok={not fallos_brief}",
                flush=True,
            )

            return {
                "id": item["bench_id"],
                "categoria": gen,
                "genero_original": item["genero_original"],
                "fuente_original": item["fuente"],
                "fecha_original": item["fecha"],
                "id_original": item["id"],
                "reutilizado_de_v1": item["in_v1"],
                "palabras_raw": w_raw,
                "palabras_det": w_det,
                "palabras_limpio": w_limpio,
                "edit_ratio": round(edit_ratio_final, 5),
                "edit_ratio_det": item["er_det"],
                "edit_ratio_llm": round(edit_ratio_det_llm, 5),
                "delta_palabras": w_limpio - w_raw,
                "delta_palabras_ratio": round(delta_pal_final, 5),
                "edicion_llm_aceptada": llm_ok,
                "llm_hizo_cambios": bool(llm_ok and cand_llm != det),
                "motivo_rechazo_llm": motivo_rechazo,
                "nota_revisor_raw": item["nota_raw"],
                "nota_revisor_det": item["nota_det"],
                "nota_revisor_limpio": res_limpio["nota"],
                "bloqueantes_raw": item["bloqueantes_raw"],
                "bloqueantes_limpio": [b["tipo"] for b in res_limpio["bloqueantes"]],
                "hunks_raw_a_limpio": _extraer_diff_hunks(raw, texto_limpio),
                "hunks_det_a_limpio": _extraer_diff_hunks(det, texto_limpio),
                "brief_palabras": len(brief.split()),
                "brief_intentos": intentos_brief,
                "brief_fallos_validacion": fallos_brief,
                "system": SYSTEM_POR_GENERO[gen],
                "user": brief,
                "restricciones": {
                    "min_palabras": lo,
                    "max_palabras": hi,
                    "formato_json": False,
                    "permitir_markdown": False,
                },
                "humano_raw": raw,
                "humano_limpio": texto_limpio,
            }

        return list(await asyncio.gather(*(_limpiar_y_extraer(x) for x in elegidos)))


def escribir_salidas(
    resultados: list[dict[str, Any]],
    stats_filtro: dict[str, Any],
    *,
    salida_dir: Path,
    ruta_higiene_docs: Path,
    modelo: str,
    semilla: int,
) -> None:
    salida_dir.mkdir(parents=True, exist_ok=True)
    ruta_higiene_docs.parent.mkdir(parents=True, exist_ok=True)

    p_prompts = salida_dir / "prompts.jsonl"
    p_prompts_p1 = salida_dir / "prompts_p1.jsonl"
    p_prompts_p2 = salida_dir / "prompts_p2.jsonl"
    p_raw = salida_dir / "humano_raw.jsonl"
    p_limpio = salida_dir / "humano_limpio.jsonl"
    p_manifiesto = salida_dir / "manifiesto.json"
    p_diff = salida_dir / "diff_ortotipografico.json"

    prompt_rows = []
    with p_prompts.open("w", encoding="utf-8") as fp, \
         p_raw.open("w", encoding="utf-8") as fraw, \
         p_limpio.open("w", encoding="utf-8") as flim:
        for r in resultados:
            prow = {
                "id": r["id"],
                "categoria": r["categoria"],
                "fuente_original": r["fuente_original"],
                "fecha_original": r["fecha_original"],
                "id_original": r["id_original"],
                "palabras_humano": r["palabras_limpio"],
                "system": r["system"],
                "user": r["user"],
                "restricciones": r["restricciones"],
            }
            prompt_rows.append(prow)
            fp.write(json.dumps(prow, ensure_ascii=False) + "\n")
            fraw.write(
                json.dumps(
                    {
                        "id": r["id"],
                        "categoria": r["categoria"],
                        "output": r["humano_raw"],
                        "fuente": r["fuente_original"],
                        "fecha": r["fecha_original"],
                        "id_original": r["id_original"],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            flim.write(
                json.dumps(
                    {
                        "id": r["id"],
                        "categoria": r["categoria"],
                        "output": r["humano_limpio"],
                        "fuente": r["fuente_original"],
                        "fecha": r["fecha_original"],
                        "id_original": r["id_original"],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

    mitad = len(prompt_rows) // 2
    p_prompts_p1.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in prompt_rows[:mitad]) + "\n",
        encoding="utf-8",
    )
    p_prompts_p2.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in prompt_rows[mitad:]) + "\n",
        encoding="utf-8",
    )

    fuentes_unicas = sorted({r["fuente_original"] for r in resultados})
    nota_raw_media = round(statistics.mean(r["nota_revisor_raw"] for r in resultados), 2)
    nota_limpio_media = round(statistics.mean(r["nota_revisor_limpio"] for r in resultados), 2)
    er_medio = round(statistics.mean(r["edit_ratio"] for r in resultados), 5)
    er_max = round(max(r["edit_ratio"] for r in resultados), 5)
    llm_aceptadas = sum(1 for r in resultados if r["edicion_llm_aceptada"])
    llm_con_cambios = sum(1 for r in resultados if r["llm_hizo_cambios"])
    reutilizados_v1 = [r["id_original"] for r in resultados if r["reutilizado_de_v1"]]
    ensayos_respaldo = [r["id"] for r in resultados if r["genero_original"] == "ensayo"]
    pautas_con_fallo = [r["id"] for r in resultados if r["brief_fallos_validacion"]]

    resumen = {
        "track": "B-v2 (Turing Justo)",
        "n": len(resultados),
        "por_categoria": dict(Counter(r["categoria"] for r in resultados)),
        "medios_distintos": len(fuentes_unicas),
        "fuentes": fuentes_unicas,
        "modelo_omlx": modelo,
        "semilla": semilla,
        "reutilizados_de_v1_n": len(reutilizados_v1),
        "ensayos_respaldo_reportaje_n": len(ensayos_respaldo),
        "nota_revisor_raw_media": nota_raw_media,
        "nota_revisor_limpio_media": nota_limpio_media,
        "nota_revisor_limpio_min": min(r["nota_revisor_limpio"] for r in resultados),
        "edit_ratio_medio": er_medio,
        "edit_ratio_max": er_max,
        "edicion_llm_aceptadas": llm_aceptadas,
        "edicion_llm_con_cambios": llm_con_cambios,
        "edicion_llm_rechazadas": len(resultados) - llm_aceptadas,
        "pautas_validas": len(resultados) - len(pautas_con_fallo),
        "pautas_palabras_media": round(statistics.mean(r["brief_palabras"] for r in resultados), 1),
        "pautas_palabras_min": min(r["brief_palabras"] for r in resultados),
    }

    p_manifiesto.write_text(
        json.dumps(
            {
                "resumen": resumen,
                "filtros_corpus": stats_filtro,
                "reutilizados_de_v1": reutilizados_v1,
                "ensayos_respaldo_reportaje": ensayos_respaldo,
                "items": [
                    {
                        "id": r["id"],
                        "categoria": r["categoria"],
                        "genero_original": r["genero_original"],
                        "fuente": r["fuente_original"],
                        "fecha": r["fecha_original"],
                        "id_original": r["id_original"],
                        "reutilizado_de_v1": r["reutilizado_de_v1"],
                        "palabras_raw": r["palabras_raw"],
                        "palabras_limpio": r["palabras_limpio"],
                        "nota_revisor_raw": r["nota_revisor_raw"],
                        "nota_revisor_limpio": r["nota_revisor_limpio"],
                        "edit_ratio": r["edit_ratio"],
                        "edicion_llm_aceptada": r["edicion_llm_aceptada"],
                        "brief_palabras": r["brief_palabras"],
                        "brief_fallos_validacion": r["brief_fallos_validacion"],
                    }
                    for r in resultados
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    p_diff.write_text(
        json.dumps(
            {
                "resumen": {
                    "edit_ratio_medio": er_medio,
                    "edit_ratio_max": er_max,
                    "edicion_llm_aceptadas": llm_aceptadas,
                    "edicion_llm_con_cambios": llm_con_cambios,
                    "edicion_llm_rechazadas": len(resultados) - llm_aceptadas,
                },
                "items": [
                    {
                        "id": r["id"],
                        "categoria": r["categoria"],
                        "fuente": r["fuente_original"],
                        "palabras_raw": r["palabras_raw"],
                        "palabras_det": r["palabras_det"],
                        "palabras_limpio": r["palabras_limpio"],
                        "edit_ratio": r["edit_ratio"],
                        "edit_ratio_det": r["edit_ratio_det"],
                        "edit_ratio_llm": r["edit_ratio_llm"],
                        "delta_palabras": r["delta_palabras"],
                        "delta_palabras_ratio": r["delta_palabras_ratio"],
                        "edicion_llm_aceptada": r["edicion_llm_aceptada"],
                        "llm_hizo_cambios": r["llm_hizo_cambios"],
                        "motivo_rechazo_llm": r["motivo_rechazo_llm"],
                        "nota_revisor_raw": r["nota_revisor_raw"],
                        "nota_revisor_limpio": r["nota_revisor_limpio"],
                        "hunks_raw_a_limpio": r["hunks_raw_a_limpio"],
                        "hunks_det_a_limpio": r["hunks_det_a_limpio"],
                    }
                    for r in resultados
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    # docs/track-b-v2-higiene.json: estrictamente numérico y categórico, CERO texto de artículos
    por_cat_resumen = {}
    for cat in ("noticia", "columna", "editorial", "reportaje"):
        sub = [r for r in resultados if r["categoria"] == cat]
        por_cat_resumen[cat] = {
            "n": len(sub),
            "medios_distintos": len({r["fuente_original"] for r in sub}),
            "nota_revisor_raw_media": round(statistics.mean(r["nota_revisor_raw"] for r in sub), 2),
            "nota_revisor_limpio_media": round(statistics.mean(r["nota_revisor_limpio"] for r in sub), 2),
            "edit_ratio_medio": round(statistics.mean(r["edit_ratio"] for r in sub), 5),
            "edicion_llm_aceptadas": sum(1 for r in sub if r["edicion_llm_aceptada"]),
        }

    docs_payload = {
        "resumen": resumen,
        "por_categoria": por_cat_resumen,
        "filtros_corpus": stats_filtro,
        "items": [
            {
                "id": r["id"],
                "categoria": r["categoria"],
                "fuente": r["fuente_original"],
                "palabras_raw": r["palabras_raw"],
                "palabras_limpio": r["palabras_limpio"],
                "edit_ratio": r["edit_ratio"],
                "edicion_llm_aceptada": r["edicion_llm_aceptada"],
                "nota_revisor_raw": r["nota_revisor_raw"],
                "nota_revisor_limpio": r["nota_revisor_limpio"],
            }
            for r in resultados
        ],
    }
    ruta_higiene_docs.write_text(
        json.dumps(docs_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Construye Track B-v2 (Turing Justo) con 40 artículos pre-2022.")
    ap.add_argument("--test", type=Path, default=RAIZ / "datos/limpio/test.jsonl")
    ap.add_argument("--por-genero", type=int, default=10)
    ap.add_argument("--semilla", type=int, default=202604)
    ap.add_argument("--modelo", default="gemma-4-26B-A4B-it-oQ6e-mtp")
    ap.add_argument("--url", default="http://127.0.0.1:8000/v1")
    ap.add_argument("--key", default=None)
    ap.add_argument("--concurrencia", type=int, default=2)
    ap.add_argument("--salida-dir", type=Path, default=DIR_OUT)
    ap.add_argument("--docs-higiene", type=Path, default=RUTA_DOCS_HIGIENE)
    ap.add_argument("--dry-run", action="store_true", help="Solo selecciona y audita candidatos sin llamar a oMLX.")
    args = ap.parse_args()

    rv = cargar_revisor()
    elegidos, stats_filtro = seleccionar_articulos_v2(
        args.test,
        por_genero=args.por_genero,
        semilla=args.semilla,
        rv=rv,
    )
    medios = sorted({x["fuente"] for x in elegidos})
    print(
        f"Seleccionados {len(elegidos)} artículos pre-2022 íntegros de {len(medios)} medios "
        f"(reutilizados v1={sum(1 for x in elegidos if x['in_v1'])}, "
        f"ensayo respaldo={sum(1 for x in elegidos if x['genero_original'] == 'ensayo')}):"
    )
    for x in elegidos:
        print(
            f"  {x['bench_id']:16s} | {x['genero_original']:9s} | {x['fuente']:16s} | "
            f"{x['fecha']} | {x['palabras_det']:3d}w | nota={x['nota_raw']:3d}->{x['nota_det']:3d} | "
            f"er_det={x['er_det']:.4f} | sub={x['n_subtitulos']} | v1={int(x['in_v1'])}"
        )

    if args.dry_run:
        return 0

    api_key = cargar_api_key(args.key)
    resultados = asyncio.run(
        procesar_items_con_omlx(
            elegidos,
            modelo=args.modelo,
            url=args.url,
            key=api_key,
            concurrencia=args.concurrencia,
            rv=rv,
        )
    )
    escribir_salidas(
        resultados,
        stats_filtro,
        salida_dir=args.salida_dir,
        ruta_higiene_docs=args.docs_higiene,
        modelo=args.modelo,
        semilla=args.semilla,
    )

    nota_raw = statistics.mean(r["nota_revisor_raw"] for r in resultados)
    nota_lim = statistics.mean(r["nota_revisor_limpio"] for r in resultados)
    er_med = statistics.mean(r["edit_ratio"] for r in resultados)
    print(
        f"\nListo: {len(resultados)} ítems · {len(medios)} medios · "
        f"Revisor v5 raw={nota_raw:.2f} vs limpio={nota_lim:.2f} · "
        f"edit_ratio medio={er_med:.5f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
