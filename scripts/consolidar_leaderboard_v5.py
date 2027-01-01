#!/usr/bin/env python3
"""Consolida el Leaderboard Público Cadencia-CL Bench v5 (40 prompts · 11 géneros).

Auto-descubre todos los modelos evaluados sobre `datos/eval/skill/bench_v5_40.jsonl`
(`datos/eval/skill/bench5-*/salidas.jsonl` completos de 40 líneas), cruza sus métricas
objetivas (`bench_v5.py` + `revisar-cl/5.0.0` + `SlopBench-CL`), opcionalmente
`Fast-DetectGPT` (`docs/fast-detectgpt-leaderboard-v5.json` o `docs/fast-detectgpt-skill-v5.json`)
y todos los duelos ciegos A/B de Bench v5 (`datos/eval/skill/juicio/*_resultado.json`),
calculando un ranking **Bradley-Terry Elo** con regularización leve e **IC 95% por
bootstrap determinista (1.000 remuestreos)**.

Uso::

    PYTHONPATH=src python3 scripts/consolidar_leaderboard_v5.py
    PYTHONPATH=src python3 scripts/consolidar_leaderboard_v5.py --salida docs/leaderboard-v5.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ / "src") not in sys.path:
    sys.path.insert(0, str(RAIZ / "src"))

from cadencia_cl.rutas import ruta_publicable  # noqa: E402

DIR_SKILL = RAIZ / "datos/eval/skill"
DIR_JUICIO = DIR_SKILL / "juicio"
RUTA_PROMPTS = DIR_SKILL / "bench_v5_40.jsonl"
RUTA_FDG_LEADERBOARD = RAIZ / "docs/fast-detectgpt-leaderboard-v5.json"
RUTA_FDG_SKILL = RAIZ / "docs/fast-detectgpt-skill-v5.json"
RUTA_TRACK_B_V2_HIGIENE = RAIZ / "docs/track-b-v2-higiene.json"
RUTA_TRACK_B_V2_TURING = RAIZ / "docs/track-b-v2-turing-resultados.json"
RUTA_TRACK_B_V2_FDG = RAIZ / "docs/track-b-v2-fastdetectgpt.json"
RUTA_PARIDAD_V1 = DIR_JUICIO / "paridad_opus_v5_resultado.json"
RUTA_SALIDA_DEFECTO = RAIZ / "docs/leaderboard-v5.json"

CATEGORIAS_BENCH5 = (
    "chat",
    "columna",
    "comunicado",
    "correo",
    "editorial",
    "formato",
    "linkedin",
    "minuta",
    "noticia",
    "reescritura",
    "reportaje",
)

CRITERIOS_CIEGOS = ("fidelidad", "formato", "registro", "humano", "calidad")

# Metadatos conocidos por familia de modelo (prefijo tras "bench5-")
CATALOGO_FAMILIAS: dict[str, dict[str, str]] = {
    "opus55": {"familia": "Claude Opus 5.5", "liga": "frontier", "tamano": "API"},
    "opus": {"familia": "Claude Opus 5.5", "liga": "frontier", "tamano": "API"},
    "astra63": {"familia": "GPT 6.3 Astra", "liga": "frontier", "tamano": "API"},
    "astra": {"familia": "GPT 6.3 Astra", "liga": "frontier", "tamano": "API"},
    "neon4": {"familia": "Gemini 4 Neon", "liga": "frontier", "tamano": "API"},
    "neon": {"familia": "Gemini 4 Neon", "liga": "frontier", "tamano": "API"},
    "gemma4": {"familia": "Gemma-4-26B-A4B", "liga": "local", "tamano": "21 GB"},
    "gemma4-26b": {"familia": "Gemma-4-26B-A4B", "liga": "local", "tamano": "21 GB"},
    "qwen38": {"familia": "Qwen3.8-27B", "liga": "local", "tamano": "16 GB"},
    "qwen38-27b": {"familia": "Qwen3.8-27B", "liga": "local", "tamano": "16 GB"},
    "qwen4": {"familia": "Qwen4-35B-A3B", "liga": "local", "tamano": "45 GB"},
    "qwen4-35b": {"familia": "Qwen4-35B-A3B", "liga": "local", "tamano": "45 GB"},
    "inkling2": {"familia": "Inkling-2-Mini", "liga": "local", "tamano": "17 GB"},
    "inkling2-mini": {"familia": "Inkling-2-Mini", "liga": "local", "tamano": "17 GB"},
}

_RX_RC = re.compile(r"(?:^|[-_])v\d+rc\d+$", re.IGNORECASE)
_RX_VERSION = re.compile(r"^(base|sin[-_]?skill|v\d+(?:\.\d+)?(?:rc\d+)?)$", re.IGNORECASE)


def _cargar_modulo_bench_v5():
    ruta = RAIZ / "scripts/bench_v5.py"
    spec = importlib.util.spec_from_file_location("bench_v5_mod", ruta)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def leer_jsonl(ruta: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in ruta.read_text(encoding="utf-8").splitlines() if line.strip()]


def inferir_metadatos_modelo(model_id: str) -> dict[str, str]:
    """Infiere familia, liga (`frontier` | `local`), versión de Skill y tamaño a partir de `bench5-*`."""
    slug = model_id
    if slug.startswith("bench5-"):
        slug = slug[len("bench5-") :]

    partes = slug.split("-")
    skill_raw = "v5"
    if len(partes) >= 2 and _RX_VERSION.match(partes[-1]):
        skill_raw = partes[-1].lower()
        fam_key = "-".join(partes[:-1]).lower()
    else:
        fam_key = slug.lower()

    if skill_raw in ("base", "sinskill", "sin_skill", "sin-skill"):
        skill_ver = "sin Skill (Base)"
        sufijo_nombre = "(Base)"
    elif re.fullmatch(r"v\d+", skill_raw):
        skill_ver = f"{skill_raw}.0"
        sufijo_nombre = f"+ Skill {skill_ver}"
    else:
        skill_ver = skill_raw
        sufijo_nombre = f"+ Skill {skill_ver}"

    info = CATALOGO_FAMILIAS.get(fam_key)
    if info is None:
        # Intento por primer segmento (ej. gemma4-26b -> gemma4)
        info = CATALOGO_FAMILIAS.get(fam_key.split("-")[0])
    if info is None:
        familia = " ".join(p.capitalize() for p in fam_key.split("-")) or model_id
        liga = "local" if any(k in fam_key for k in ("gemma", "qwen", "inkling", "llama", "mistral", "mlx")) else "frontier"
        tamano = "Local" if liga == "local" else "API"
    else:
        familia = info["familia"]
        liga = info["liga"]
        tamano = info["tamano"]

    return {
        "id": model_id,
        "nombre": f"{familia} {sufijo_nombre}",
        "familia": familia,
        "liga": liga,
        "skill_version": skill_ver,
        "tamano": tamano,
    }


def _normalizar_resultado_duelo(ganador: str) -> str:
    g = str(ganador or "").strip().lower()
    if g in ("a", "x", "1"):
        return "a"
    if g in ("b", "y", "2"):
        return "b"
    return "empate"


def bradley_terry_elo(
    duelos: list[tuple[str, str, str]],
    *,
    reg: float = 0.25,
    max_iter: int = 500,
    tol: float = 1e-9,
    escala_base: float = 1500.0,
    escala_factor: float = 400.0,
    modelos_fijos: list[str] | None = None,
) -> dict[str, float]:
    """Resuelve ratings Bradley-Terry Elo mediante algoritmo MM iterativo (Hunter 2004).

    Cada duelo es `(modelo_a, modelo_b, ganador)` con `ganador` en `{"a", "b", "empate"}`
    (también acepta `"x"`/`"y"`). Los empates aportan 0,5 victorias a cada lado.

    La regularización `reg > 0` añade un ancla virtual con `theta_0 = 1.0` (`reg` pseudo-victorias
    y `reg` pseudo-derrotas por jugador), garantizando existencia, unicidad, simetría exacta y
    convergencia finita incluso con victorias 100 % o grafos desconectados.

    Escala: `Elo_i = 1500 + 400 * log10(theta_i)`, centrada exactamente en media 1500.
    """
    if modelos_fijos is not None:
        modelos = sorted(set(modelos_fijos))
    else:
        s: set[str] = set()
        for a, b, _ in duelos:
            if a != b:
                s.add(a)
                s.add(b)
        modelos = sorted(s)

    k = len(modelos)
    if k == 0:
        return {}
    if k == 1:
        return {modelos[0]: round(escala_base, 1)}

    idx = {m: i for i, m in enumerate(modelos)}
    wins = [0.0] * k
    # Matriz densa pequeña de enfrentamientos n_ij (simétrica)
    n_mat = [[0.0] * k for _ in range(k)]

    for a, b, raw_g in duelos:
        if a == b or a not in idx or b not in idx:
            continue
        ia, ib = idx[a], idx[b]
        g = _normalizar_resultado_duelo(raw_g)
        n_mat[ia][ib] += 1.0
        n_mat[ib][ia] += 1.0
        if g == "a":
            wins[ia] += 1.0
        elif g == "b":
            wins[ib] += 1.0
        else:
            wins[ia] += 0.5
            wins[ib] += 0.5

    # Vecinos con al menos un duelo para acelerar el loop
    vecinos = [
        [(j, n_mat[i][j]) for j in range(k) if j != i and n_mat[i][j] > 0.0]
        for i in range(k)
    ]

    theta = [1.0] * k
    reg_eff = max(float(reg), 0.0)

    for _ in range(max_iter):
        max_diff = 0.0
        nuevo = [0.0] * k
        for i in range(k):
            ti = theta[i]
            denom = 0.0
            for j, nij in vecinos[i]:
                denom += nij / (ti + theta[j])
            if reg_eff > 0.0:
                denom += (2.0 * reg_eff) / (ti + 1.0)
            num = wins[i] + reg_eff
            val = (num / denom) if denom > 0.0 else 1.0
            nuevo[i] = val
        # Normalización geométrica a media log = 0 (mantiene ancla estable si reg=0)
        if reg_eff == 0.0:
            mean_log = sum(math.log(max(x, 1e-15)) for x in nuevo) / k
            inv_geo = math.exp(-mean_log)
            nuevo = [x * inv_geo for x in nuevo]
        for i in range(k):
            diff = abs(nuevo[i] - theta[i])
            if diff > max_diff:
                max_diff = diff
        theta = nuevo
        if max_diff < tol:
            break

    log10_vals = [math.log10(max(t, 1e-15)) for t in theta]
    mean_log10 = sum(log10_vals) / k
    elos = {
        modelos[i]: escala_base + escala_factor * (log10_vals[i] - mean_log10)
        for i in range(k)
    }
    return elos


def _percentil(ordenados: list[float], p: float) -> float:
    """Percentil lineal (p en [0, 100]) sobre lista ya ordenada."""
    if not ordenados:
        return 0.0
    if len(ordenados) == 1:
        return ordenados[0]
    pos = (p / 100.0) * (len(ordenados) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return ordenados[lo]
    frac = pos - lo
    return ordenados[lo] * (1.0 - frac) + ordenados[hi] * frac


def bootstrap_bradley_terry(
    duelos: list[tuple[str, str, str]],
    *,
    n_bootstrap: int = 1000,
    semilla: int = 2026,
    reg: float = 0.25,
    max_iter: int = 300,
    tol: float = 1e-7,
) -> dict[str, dict[str, Any]]:
    """Calcula Bradley-Terry Elo puntual + IC 95 % por bootstrap determinista."""
    validos = [(a, b, _normalizar_resultado_duelo(g)) for a, b, g in duelos if a != b]
    if not validos:
        return {}

    modelos = sorted({m for a, b, _ in validos for m in (a, b)})
    puntual = bradley_terry_elo(validos, reg=reg, modelos_fijos=modelos)
    if n_bootstrap <= 0:
        return {
            m: {"elo": round(puntual[m], 1), "ci95": [round(puntual[m], 1), round(puntual[m], 1)]}
            for m in modelos
        }

    rng = random.Random(semilla)
    muestras: dict[str, list[float]] = {m: [] for m in modelos}
    n_duelos = len(validos)

    for _ in range(n_bootstrap):
        remuestra = rng.choices(validos, k=n_duelos)
        elos_b = bradley_terry_elo(
            remuestra,
            reg=reg,
            max_iter=max_iter,
            tol=tol,
            modelos_fijos=modelos,
        )
        for m in modelos:
            muestras[m].append(elos_b[m])

    salida: dict[str, dict[str, Any]] = {}
    for m in modelos:
        vals = sorted(muestras[m])
        lo = _percentil(vals, 2.5)
        hi = _percentil(vals, 97.5)
        salida[m] = {
            "elo": round(puntual[m], 1),
            "ci95": [round(lo, 1), round(hi, 1)],
        }
    return salida


def _resolver_id_modelo_desde_campo(campo: str, modelos_validos: set[str]) -> str | None:
    """Extrae el `model_id` (`bench5-*`) desde un campo `x`/`y` de `*_resultado.json`."""
    if not campo:
        return None
    if campo in modelos_validos:
        return campo
    # Evitar corpus humanos de calibración
    low = campo.lower().replace("\\", "/")
    if "calibracion/" in low or "/humano" in low:
        return None
    p = Path(campo)
    for cand in (p.parent.name, p.stem, p.name):
        if cand in modelos_validos:
            return cand
    return None


def _extraer_juez(doc: dict[str, Any], ruta: Path) -> str:
    if doc.get("juez"):
        return str(doc["juez"])
    stem = ruta.stem
    if stem.endswith("_resultado"):
        stem = stem[: -len("_resultado")]
    partes = stem.split("_")
    conocidos = {"astra", "neon", "opus", "gemma", "qwen", "inkling", "claude", "gpt", "gemini"}
    if len(partes) >= 2 and partes[-2].lower() != "vs" and partes[-1].lower() in conocidos:
        return partes[-1].lower()
    return stem


def descubrir_modelos_bench5(
    dir_skill: Path = DIR_SKILL,
    prompts_path: Path = RUTA_PROMPTS,
    *,
    incluir_rc: bool = False,
) -> list[dict[str, Any]]:
    """Auto-descubre directorios `bench5-*/salidas.jsonl` completos sobre `bench_v5_40.jsonl`."""
    prompts = leer_jsonl(prompts_path)
    ids_esperados = {p["id"] for p in prompts}
    n_esperado = len(ids_esperados)

    encontrados: list[dict[str, Any]] = []
    if not dir_skill.is_dir():
        return encontrados

    for sub in sorted(dir_skill.glob("bench5-*")):
        if not sub.is_dir():
            continue
        model_id = sub.name
        if not incluir_rc and _RX_RC.search(model_id):
            continue
        salidas_path = sub / "salidas.jsonl"
        if not salidas_path.is_file():
            continue
        try:
            filas = leer_jsonl(salidas_path)
        except Exception:
            continue
        ids_modelo = {str(f.get("id")) for f in filas if f.get("id") and str(f.get("output") or f.get("texto") or "").strip()}
        if len(filas) == n_esperado and ids_esperados.issubset(ids_modelo):
            meta = inferir_metadatos_modelo(model_id)
            meta["dir"] = str(sub)
            meta["salidas_path"] = str(salidas_path)
            encontrados.append(meta)

    return encontrados


def _obtener_eval_bench5(
    modelo_meta: dict[str, Any],
    prompts_path: Path,
    bench_mod,
    *,
    recalcular: bool = False,
) -> dict[str, Any]:
    """Carga `bench_v5.json` cacheado si está actualizado con `revisar-cl/5.0.0`, o evalúa en vivo."""
    salidas_path = Path(modelo_meta["salidas_path"])
    sub = salidas_path.parent
    prompts_ids = {p["id"] for p in leer_jsonl(prompts_path)}
    rv_ver = bench_mod.cargar_revisor(bench_mod.RUTA_REVISOR_DEFECTO).VERSION

    if not recalcular:
        for cand_name in ("bench_v5.json", "bench_v5_rev5.json"):
            cand = sub / cand_name
            if not cand.is_file():
                continue
            try:
                if cand.stat().st_mtime + 1e-6 < salidas_path.stat().st_mtime:
                    continue
                doc = json.loads(cand.read_text(encoding="utf-8"))
                filas_ids = {f["id"] for f in doc.get("filas", [])}
                if (
                    doc.get("revisor_version") == rv_ver
                    and doc.get("resumen", {}).get("n") == len(prompts_ids)
                    and prompts_ids.issubset(filas_ids)
                ):
                    return doc
            except Exception:
                continue

    return bench_mod.evaluar_lote(salidas_path, prompts_path)


def cargar_duelos_juicio(
    rutas_juicio: list[Path],
    modelos_validos: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Lee archivos `*_resultado.json` de Bench v5 (excluyendo consolidados sin `detalle`).

    Retorna `(duelos_individuales, matriz_resumen)`.
    """
    duelos_individuales: list[dict[str, Any]] = []
    matriz: list[dict[str, Any]] = []
    vistos: set[tuple[str, str, str, str]] = set()

    for ruta in sorted(rutas_juicio):
        if not ruta.is_file():
            continue
        try:
            doc = json.loads(ruta.read_text(encoding="utf-8"))
        except Exception:
            continue
        # Saltar consolidados (doble juez) que no tienen x/y/detalle para evitar doble conteo
        if "jueces" in doc and "detalle" not in doc:
            continue
        mx = _resolver_id_modelo_desde_campo(str(doc.get("x") or ""), modelos_validos)
        my = _resolver_id_modelo_desde_campo(str(doc.get("y") or ""), modelos_validos)
        if not mx or not my or mx == my:
            continue
        detalle = doc.get("detalle") or []
        if not detalle:
            continue

        juez = _extraer_juez(doc, ruta)
        vx = vy = ve = 0
        por_cat: dict[str, Counter] = defaultdict(Counter)

        for item in detalle:
            pid = str(item.get("id") or "")
            if not pid:
                continue
            clave_dedup = (juez, pid, mx, my)
            if clave_dedup in vistos:
                continue
            vistos.add(clave_dedup)

            g_raw = str(item.get("ganador") or "empate").strip().lower()
            if g_raw == "x":
                g_norm = "a"
                vx += 1
            elif g_raw == "y":
                g_norm = "b"
                vy += 1
            else:
                g_norm = "empate"
                ve += 1
            cat = str(item.get("categoria") or "otro")
            por_cat[cat][g_raw if g_raw in ("x", "y") else "empate"] += 1
            duelos_individuales.append({
                "prompt_id": pid,
                "categoria": cat,
                "modelo_a": mx,
                "modelo_b": my,
                "ganador": g_norm,
                "juez": juez,
                "fuente": ruta.name,
            })

        n_eff = vx + vy + ve
        if n_eff == 0:
            continue
        matriz.append({
            "duelo": doc.get("nombre") or ruta.stem,
            "archivo": ruta.name,
            "juez": juez,
            "x": mx,
            "y": my,
            "n": n_eff,
            "victorias_x": vx,
            "victorias_y": vy,
            "empates": ve,
            "medias_x": (doc.get("medias") or {}).get("x", {}),
            "medias_y": (doc.get("medias") or {}).get("y", {}),
            "por_categoria": {c: dict(cnt) for c, cnt in sorted(por_cat.items())},
        })

    return duelos_individuales, matriz


def _cargar_fast_detectgpt(ruta_fdg: Path | None) -> tuple[dict[str, Any], str | None]:
    candidatos = [ruta_fdg] if ruta_fdg else [RUTA_FDG_LEADERBOARD, RUTA_FDG_SKILL]
    for cand in candidatos:
        if cand and cand.is_file():
            try:
                return json.loads(cand.read_text(encoding="utf-8")), ruta_publicable(cand, RAIZ)
            except Exception:
                continue
    return {}, None


def _cargar_modulo_correlacion():
    ruta = RAIZ / "scripts/correlacion_arena.py"
    spec = importlib.util.spec_from_file_location("correlacion_arena_lb_mod", ruta)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cargar_resumen_track_b_v2(
    *,
    ruta_higiene: Path = RUTA_TRACK_B_V2_HIGIENE,
    ruta_turing: Path = RUTA_TRACK_B_V2_TURING,
    ruta_fdg: Path = RUTA_TRACK_B_V2_FDG,
    ruta_paridad_v1: Path = RUTA_PARIDAD_V1,
) -> dict[str, Any]:
    """Construye el resumen agregado de Track B-v2 ("Turing Justo") sin texto con copyright."""
    meta: dict[str, Any] = {
        "disponible": False,
        "titulo": "Track B-v2 · Test de Turing Justo (Pre-2022)",
        "generos": ["noticia", "columna", "editorial", "reportaje"],
        "n_items": 40,
        "medios_distintos": None,
        "nota_revisor_humano_raw": None,
        "nota_revisor_humano_limpio": None,
        "edit_ratio_medio": None,
        "edicion_llm_aceptadas": None,
        "higiene_por_categoria": None,
        "resultados_turing": None,
        "fast_detectgpt": None,
        "referencia_v1": None,
        "nota_higiene": (
            "Los artículos humanos pre-2022 nunca se versionan en Git ni en arena/src/data/. "
            "En modo Turing se leen únicamente desde CADENCIA_TURING_DIR (local) o la tabla "
            "privada turing_items en Supabase."
        ),
    }

    if ruta_higiene.is_file():
        try:
            h = json.loads(ruta_higiene.read_text(encoding="utf-8"))
            res = h.get("resumen") if isinstance(h.get("resumen"), dict) else h
            meta["disponible"] = True
            meta["n_items"] = int(res.get("n_items") or res.get("n") or 40)
            meta["medios_distintos"] = res.get("medios_distintos") or res.get("n_medios")
            meta["nota_revisor_humano_raw"] = res.get("nota_revisor_raw_media") or res.get("nota_media_raw")
            meta["nota_revisor_humano_limpio"] = res.get("nota_revisor_limpio_media") or res.get("nota_media_limpio")
            meta["edit_ratio_medio"] = res.get("edit_ratio_medio")
            meta["edicion_llm_aceptadas"] = res.get("edicion_llm_aceptadas")
            if isinstance(h.get("por_categoria"), dict):
                meta["higiene_por_categoria"] = h["por_categoria"]
        except Exception:
            pass

    if ruta_turing.is_file():
        try:
            tr = json.loads(ruta_turing.read_text(encoding="utf-8"))
            cons = tr.get("consolidado") or {}
            ctrl = tr.get("control_lector_sin_pauta") or {}
            n_pauta = int(tr.get("n_veredictos_totales") or 0)
            n_lector = int(ctrl.get("n_veredictos_totales") or 0)
            meta["disponible"] = True
            meta["resultados_turing"] = {
                "track": tr.get("track"),
                "n_articulos": tr.get("n_articulos"),
                "n_veredictos_totales": n_pauta + n_lector,
                "con_pauta": {
                    "n_veredictos": n_pauta,
                    "victorias": cons.get("victorias"),
                    "paridad_y_pct": cons.get("paridad_y_pct"),
                    "paridad_ic95": cons.get("paridad_ic95"),
                    "evasion_turing_pct": cons.get("evasion_turing_pct"),
                    "evasion_ic95": cons.get("evasion_ic95"),
                    "acuerdo_interjuez_ganador_pct": cons.get("acuerdo_interjuez_ganador_pct"),
                    "acuerdo_interjuez_turing_pct": cons.get("acuerdo_interjuez_turing_pct"),
                    "medias": cons.get("medias"),
                    "por_categoria": cons.get("por_categoria"),
                },
                "modo_lector_sin_pauta": {
                    "n_veredictos": n_lector,
                    "victorias": ctrl.get("victorias"),
                    "paridad_y_pct": ctrl.get("paridad_y_pct"),
                    "paridad_ic95": ctrl.get("paridad_ic95"),
                    "evasion_turing_pct": ctrl.get("evasion_turing_pct"),
                    "evasion_ic95": ctrl.get("evasion_ic95"),
                    "acuerdo_interjuez_ganador_pct": ctrl.get("acuerdo_interjuez_ganador_pct"),
                    "acuerdo_interjuez_turing_pct": ctrl.get("acuerdo_interjuez_turing_pct"),
                    "jueces": {
                        jk: {
                            "n": jv.get("n"),
                            "victorias": jv.get("victorias"),
                            "paridad_y_pct": jv.get("paridad_y_pct"),
                            "paridad_ic95": jv.get("paridad_ic95"),
                            "evasion_turing_pct": jv.get("evasion_turing_pct"),
                            "evasion_ic95": jv.get("evasion_ic95"),
                            "por_categoria": jv.get("por_categoria"),
                        }
                        for jk, jv in (ctrl.get("jueces") or {}).items()
                        if isinstance(jv, dict)
                    },
                }
                if ctrl
                else None,
            }
        except Exception:
            pass

    if ruta_fdg.is_file():
        try:
            tfdg = json.loads(ruta_fdg.read_text(encoding="utf-8"))
            meta["fast_detectgpt"] = {
                "scorer": tfdg.get("scorer"),
                "umbral_p90_humano": tfdg.get("umbral_p90_humano"),
                "fuentes": tfdg.get("fuentes"),
            }
        except Exception:
            pass

    if ruta_paridad_v1.is_file():
        try:
            pv1 = json.loads(ruta_paridad_v1.read_text(encoding="utf-8"))
            meta["referencia_v1"] = {
                "nombre": pv1.get("nombre"),
                "n": pv1.get("n"),
                "victorias": pv1.get("victorias"),
                "turing": pv1.get("turing"),
            }
        except Exception:
            pass

    return meta


def calcular_correlacion_elo_vs_metricas(
    tabla: list[dict[str, Any]],
    *,
    semilla: int = 2026,
) -> dict[str, Any]:
    """Calcula Pearson `r` y Spearman `ρ` (con p-valor determinista) entre Bradley-Terry Elo y métricas."""
    corr_mod = _cargar_modulo_correlacion()
    specs = (
        ("nota_revisor", "mayor_es_mejor"),
        ("slopbench_cl", "menor_es_mejor"),
        ("fast_detectgpt_p90_pct", "mayor_es_mas_humano"),
        ("fast_detectgpt_media", "menor_es_mas_humano"),
        ("burstiness_cv", "mayor_es_mas_variado"),
        ("z_dist_corpus_cl", "menor_es_mas_cercano_cl"),
    )
    salida: dict[str, Any] = {}
    for campo, direccion in specs:
        pares = [
            (r["id"], float(r["elo_bt"]), float(r[campo]))
            for r in tabla
            if r.get("elo_bt") is not None and r.get(campo) is not None
        ]
        xs = [p[1] for p in pares]
        ys = [p[2] for p in pares]
        salida[campo] = {
            "direccion_esperada": direccion,
            "n_modelos": len(pares),
            "modelos": [p[0] for p in pares],
            "pearson": corr_mod.correlacion_con_pvalor(xs, ys, metodo="pearson", semilla=semilla),
            "spearman": corr_mod.correlacion_con_pvalor(xs, ys, metodo="spearman", semilla=semilla),
        }
    return salida


def _r(val: Any, ndigits: int = 3) -> float | None:
    if val is None:
        return None
    return round(float(val), ndigits)


def consolidar_leaderboard(
    *,
    dir_skill: Path = DIR_SKILL,
    dir_juicio: Path = DIR_JUICIO,
    prompts_path: Path = RUTA_PROMPTS,
    rutas_juicio: list[Path] | None = None,
    ruta_fast_detectgpt: Path | None = None,
    n_bootstrap: int = 1000,
    semilla: int = 2026,
    reg_bt: float = 0.25,
    incluir_rc: bool = False,
    recalcular: bool = False,
) -> dict[str, Any]:
    """Ejecuta la consolidación completa del Leaderboard Público v5."""
    bench_mod = _cargar_modulo_bench_v5()
    prompts = leer_jsonl(prompts_path)
    generos = sorted({p["categoria"] for p in prompts})

    modelos_meta = descubrir_modelos_bench5(dir_skill, prompts_path, incluir_rc=incluir_rc)
    modelos_validos = {m["id"] for m in modelos_meta}

    if rutas_juicio is None:
        rutas_juicio = sorted(dir_juicio.glob("*_resultado.json")) if dir_juicio.is_dir() else []

    duelos_ind, matriz_duelos = cargar_duelos_juicio(rutas_juicio, modelos_validos)

    # Resolver Bradley-Terry Elo sobre los modelos que tienen al menos 1 duelo ciego
    duelos_bt = [(d["modelo_a"], d["modelo_b"], d["ganador"]) for d in duelos_ind]
    bt_res = bootstrap_bradley_terry(
        duelos_bt,
        n_bootstrap=n_bootstrap,
        semilla=semilla,
        reg=reg_bt,
    )

    # Acumuladores de victorias / criterios ciegos por modelo y categoría
    wins: Counter[str] = Counter()
    losses: Counter[str] = Counter()
    ties: Counter[str] = Counter()
    wins_cat: dict[str, Counter[str]] = defaultdict(Counter)
    losses_cat: dict[str, Counter[str]] = defaultdict(Counter)
    ties_cat: dict[str, Counter[str]] = defaultdict(Counter)

    for d in duelos_ind:
        ma, mb, g, cat = d["modelo_a"], d["modelo_b"], d["ganador"], d["categoria"]
        if g == "a":
            wins[ma] += 1
            losses[mb] += 1
            wins_cat[ma][cat] += 1
            losses_cat[mb][cat] += 1
        elif g == "b":
            wins[mb] += 1
            losses[ma] += 1
            wins_cat[mb][cat] += 1
            losses_cat[ma][cat] += 1
        else:
            ties[ma] += 1
            ties[mb] += 1
            ties_cat[ma][cat] += 1
            ties_cat[mb][cat] += 1

    sum_crit: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    cnt_crit: Counter[str] = Counter()
    for mduelo in matriz_duelos:
        n_d = int(mduelo["n"])
        for lado_key, med_key in (("x", "medias_x"), ("y", "medias_y")):
            mid = mduelo[lado_key]
            med = mduelo.get(med_key) or {}
            if med:
                for crit in CRITERIOS_CIEGOS:
                    if crit in med:
                        sum_crit[mid][crit] += float(med[crit]) * n_d
                cnt_crit[mid] += n_d

    fdg_doc, fdg_fuente = _cargar_fast_detectgpt(ruta_fast_detectgpt)
    fdg_fuentes = fdg_doc.get("fuentes", {}) if isinstance(fdg_doc, dict) else {}

    tabla: list[dict[str, Any]] = []
    revisor_version = None

    for meta in modelos_meta:
        mid = meta["id"]
        ev = _obtener_eval_bench5(meta, prompts_path, bench_mod, recalcular=recalcular)
        revisor_version = ev.get("revisor_version") or revisor_version
        res = ev.get("resumen", {})
        pl = ev.get("plantillas_y_diversidad", {})
        dist = ev.get("distancia_corpus_cl", {})
        por_cat_raw = ev.get("por_categoria", {})

        fdg_m = fdg_fuentes.get(mid, {})
        bt_m = bt_res.get(mid)

        w, l, t = wins[mid], losses[mid], ties[mid]
        duelos_n = w + l + t
        tasa_vic = round(100.0 * (w + 0.5 * t) / duelos_n, 1) if duelos_n > 0 else None

        crits = (
            {c: round(sum_crit[mid][c] / cnt_crit[mid], 2) for c in CRITERIOS_CIEGOS if c in sum_crit[mid]}
            if cnt_crit[mid] > 0
            else {}
        )

        por_categoria: dict[str, dict[str, Any]] = {}
        for cat in generos:
            cg = por_cat_raw.get(cat, {})
            wc, lc, tc = wins_cat[mid][cat], losses_cat[mid][cat], ties_cat[mid][cat]
            nc = wc + lc + tc
            por_categoria[cat] = {
                "n": int(cg.get("n", 0)),
                "nota_revisor": _r(cg.get("nota_media"), 2),
                "aprobados_pct": _r(cg.get("aprobados_pct"), 1),
                "bloqueantes_pct": _r(cg.get("bloqueantes_pct"), 1),
                "slopbench_cl": _r(cg.get("slop_medio"), 2),
                "ia_ismos_1k": _r(cg.get("ia_1k_medio"), 2),
                "burstiness_cv": _r(cg.get("burstiness_medio"), 3),
                "hechos_cobertura": _r(cg.get("hechos_cobertura"), 3),
                "fidelidad_alertas": int(cg.get("fidelidad_alertas", 0)),
                "flags_plantilla": int(cg.get("flags_plantilla", 0)),
                "duelos_n": nc,
                "victorias": wc,
                "derrotas": lc,
                "empates": tc,
                "tasa_victoria_pct": round(100.0 * (wc + 0.5 * tc) / nc, 1) if nc > 0 else None,
            }

        tabla.append({
            "id": mid,
            "nombre": meta["nombre"],
            "familia": meta["familia"],
            "liga": meta["liga"],
            "skill_version": meta["skill_version"],
            "tamano": meta["tamano"],
            "elo_bt": bt_m["elo"] if bt_m else None,
            "elo_ci95": bt_m["ci95"] if bt_m else None,
            "duelos_n": duelos_n,
            "victorias": w,
            "derrotas": l,
            "empates": t,
            "tasa_victoria_pct": tasa_vic,
            "criterios_ciegos": crits,
            "nota_revisor": _r(res.get("nota_media"), 2),
            "aprobados_pct": _r(res.get("aprobados_pct"), 1),
            "bloqueantes_pct": _r(res.get("bloqueantes_pct"), 1),
            "prob_humano": _r(res.get("prob_humano"), 3),
            "slopbench_cl": _r(res.get("slop_medio"), 2),
            "ia_ismos_1k": _r(res.get("ia_1k_medio"), 2),
            "burstiness_cv": _r(res.get("burstiness_medio"), 3),
            "mtld": _r(res.get("mtld_medio"), 1),
            "flags_plantilla": int(pl.get("total_flags_plantilla", res.get("flags_plantilla", 0))),
            "tautologia_noticias": _r(pl.get("tautologia_noticias_media"), 3),
            "rep_4gramas_pct": _r(pl.get("repeticion_4gramas_global_pct"), 2),
            "atribucion_prensa_ratio": _r(pl.get("atribucion_prensa_ratio"), 3),
            "z_dist_corpus_cl": _r(dist.get("z_dist_global"), 3),
            "hechos_cobertura": _r(res.get("hechos_cobertura"), 3),
            "fidelidad_alertas": int(res.get("fidelidad_alertas", 0)),
            "fast_detectgpt_media": _r(fdg_m.get("media"), 3),
            "fast_detectgpt_mediana": _r(fdg_m.get("mediana"), 3),
            "fast_detectgpt_p90_pct": _r(fdg_m.get("pasa_p90_humano_pct"), 1),
            "fast_detectgpt_n": int(fdg_m["n"]) if "n" in fdg_m else None,
            "por_categoria": por_categoria,
        })

    # Ordenación reproducible: primero modelos con Elo BT (desc), luego por nota_revisor (desc) y slopbench (asc)
    tabla.sort(
        key=lambda r: (
            r["elo_bt"] is None,
            -(r["elo_bt"] if r["elo_bt"] is not None else 0.0),
            -(r["nota_revisor"] if r["nota_revisor"] is not None else 0.0),
            r["slopbench_cl"] if r["slopbench_cl"] is not None else 999.0,
            r["z_dist_corpus_cl"] if r["z_dist_corpus_cl"] is not None else 999.0,
            r["id"],
        )
    )

    conteo_liga: Counter[str] = Counter()
    for idx_g, row in enumerate(tabla, 1):
        row["puesto_global"] = idx_g
        conteo_liga[row["liga"]] += 1
        row["puesto_liga"] = conteo_liga[row["liga"]]

    fdg_ref: dict[str, Any] | None = None
    if fdg_doc:
        hum_fdg = fdg_fuentes.get("humano:test", {})
        fdg_ref = {
            "fuente": fdg_fuente,
            "scorer": fdg_doc.get("scorer"),
            "umbral_p90_humano": fdg_doc.get("umbral_p90_humano"),
            "humano_test": {
                "n": hum_fdg.get("n"),
                "media": hum_fdg.get("media"),
                "mediana": hum_fdg.get("mediana"),
                "pasa_p90_humano_pct": hum_fdg.get("pasa_p90_humano_pct"),
            }
            if hum_fdg
            else None,
        }

    corr_metricas = calcular_correlacion_elo_vs_metricas(tabla, semilla=semilla)
    track_b_v2 = cargar_resumen_track_b_v2()

    return {
        "version": "leaderboard-v5/1.0",
        "generado_en": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "revisor_version": revisor_version or "revisar-cl/5.0.0",
        "prompts_archivo": ruta_publicable(prompts_path, RAIZ),
        "n_prompts": len(prompts),
        "generos": generos,
        "n_modelos": len(tabla),
        "n_modelos_con_elo": sum(1 for r in tabla if r["elo_bt"] is not None),
        "total_duelos_ciegos": len(duelos_ind),
        "bradley_terry_params": {
            "algoritmo": "MM iterativo (Hunter 2004)",
            "regularizacion_ancla": reg_bt,
            "escala": "1500 + 400*log10(theta)",
            "centrado_media": 1500.0,
            "bootstrap_remuestreos": n_bootstrap,
            "bootstrap_semilla": semilla,
        },
        "fast_detectgpt_ref": fdg_ref,
        "track_b_v2": track_b_v2,
        "correlacion_elo_vs_metricas": corr_metricas,
        "modelos": tabla,
        "matriz_duelos": matriz_duelos,
        "duelos_llm": duelos_ind,
    }


def imprimir_resumen(doc: dict[str, Any]) -> None:
    print(
        f"Leaderboard Bench v5 — {doc['n_modelos']} modelos · {doc['n_prompts']} prompts "
        f"({len(doc['generos'])} géneros) · {doc['total_duelos_ciegos']} juicios ciegos\n"
    )
    print(
        f"{'#':>2s} {'Liga':8s} {'Modelo':32s} {'Elo BT (IC95)':21s} "
        f"{'Rev5':>6s} {'Slop↓':>6s} {'IA/1k':>6s} {'Burst':>6s} {'Pl':>3s} {'Z↓':>5s} {'FDG P90':>7s}"
    )
    print("-" * 112)
    for r in doc["modelos"]:
        if r["elo_bt"] is not None and r["elo_ci95"]:
            elo_s = f"{r['elo_bt']:6.1f} [{r['elo_ci95'][0]:.0f},{r['elo_ci95'][1]:.0f}]"
        else:
            elo_s = "—"
        fdg_s = f"{r['fast_detectgpt_p90_pct']:6.1f}%" if r["fast_detectgpt_p90_pct"] is not None else "   —"
        z_s = f"{r['z_dist_corpus_cl']:5.2f}" if r["z_dist_corpus_cl"] is not None else "  —"
        print(
            f"{r['puesto_global']:2d} {r['liga']:8s} {r['nombre'][:32]:32s} {elo_s:21s} "
            f"{r['nota_revisor']:6.2f} {r['slopbench_cl']:6.2f} {r['ia_ismos_1k']:6.2f} "
            f"{r['burstiness_cv']:6.3f} {r['flags_plantilla']:3d} {z_s:>5s} {fdg_s:>7s}"
        )
    cm = doc.get("correlacion_elo_vs_metricas") or {}
    if cm:
        print("\nCorrelación Bradley-Terry Elo vs Métricas Objetivas:")
        for met, info in cm.items():
            pr = info.get("pearson") or {}
            sp = info.get("spearman") or {}
            print(
                f"  - {met:24s} (n={info.get('n_modelos', 0)}): "
                f"Pearson r={pr.get('coeficiente')} (p={pr.get('p_valor')}) | "
                f"Spearman ρ={sp.get('coeficiente')} (p={sp.get('p_valor')})"
            )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Consolida el Leaderboard Público Cadencia-CL Bench v5.")
    ap.add_argument("--dir-skill", type=Path, default=DIR_SKILL)
    ap.add_argument("--dir-juicio", type=Path, default=DIR_JUICIO)
    ap.add_argument("--prompts", type=Path, default=RUTA_PROMPTS)
    ap.add_argument("--juicios", nargs="*", type=Path, default=None, help="Lista explícita de *_resultado.json")
    ap.add_argument("--fast-detectgpt", type=Path, default=None)
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--semilla", type=int, default=2026)
    ap.add_argument("--reg", type=float, default=0.25)
    ap.add_argument("--incluir-rc", action="store_true")
    ap.add_argument("--recalcular", action="store_true")
    ap.add_argument("--salida", type=Path, default=RUTA_SALIDA_DEFECTO)
    args = ap.parse_args(argv)

    doc = consolidar_leaderboard(
        dir_skill=args.dir_skill,
        dir_juicio=args.dir_juicio,
        prompts_path=args.prompts,
        rutas_juicio=args.juicios,
        ruta_fast_detectgpt=args.fast_detectgpt,
        n_bootstrap=args.bootstrap,
        semilla=args.semilla,
        reg_bt=args.reg,
        incluir_rc=args.incluir_rc,
        recalcular=args.recalcular,
    )
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    imprimir_resumen(doc)
    print(f"\nEscrito: {ruta_publicable(args.salida, RAIZ)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
