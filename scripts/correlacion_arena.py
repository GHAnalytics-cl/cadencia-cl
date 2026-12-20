#!/usr/bin/env python3
"""Analizador estadístico de correlación: Humanos (Arena Cadencia-CL) vs Jueces LLM y métricas objetivas.

Ingiere:
1. Votos humanos exportados de la Arena (JSONL o JSON array con esquema:
   `{"prompt_id","modelo_a","modelo_b","ganador":"a|b|empate","mas_humano":"a|b|empate|null",
     "modo":"arena|turing","cual_es_humano":"a|b|empate|null","humano_side":"a|b|null"}`).
2. Resultados de jueces LLM (`*_resultado.json` producidos por `scripts/juicio_ciego_ab.py`).
3. Opcionalmente `docs/leaderboard-v5.json` para correlacionar Elo humano contra
   `Fast-DetectGPT`, `SlopBench-CL` y `Revisor v5`.

Calcula:
- Bradley-Terry Elo humano vs Bradley-Terry Elo jueces LLM con Pearson `r` y Spearman `ρ`
  (con p-valor exacto por permutaciones para n ≤ 7 y Monte Carlo determinista para n > 7).
- Acuerdo ítem-a-ítem humanos vs cada juez LLM (% acuerdo + kappa de Cohen).
- En modo `turing`: tasa real de evasión Turing y paridad editorial con IC 95 % Wilson,
  con desglose por género (`noticia`, `columna`, `editorial`, `reportaje`) y por modelo.
- Correlación del Elo humano contra `Fast-DetectGPT`, `SlopBench-CL` y `Revisor v5`.

Uso::

    PYTHONPATH=src python3 scripts/correlacion_arena.py \\
        --votos arena/.data/votes.jsonl \\
        --juicios-dir datos/eval/skill/juicio \\
        --leaderboard docs/leaderboard-v5.json \\
        --salida docs/correlacion-arena.json
"""

from __future__ import annotations

import argparse
import importlib.util
import itertools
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

DIR_JUICIO_DEFECTO = RAIZ / "datos/eval/skill/juicio"
RUTA_PROMPTS_DEFECTO = RAIZ / "datos/eval/skill/bench_v5_40.jsonl"
RUTA_LEADERBOARD_DEFECTO = RAIZ / "docs/leaderboard-v5.json"

GENEROS_TURING = ("noticia", "columna", "editorial", "reportaje")
_RX_GENERO_ID = re.compile(
    r"(?:^|[-_])(noticia|columna|editorial|reportaje|correo|chat|linkedin|minuta|comunicado|reescritura|formato)(?:$|[-_\d])",
    re.IGNORECASE,
)


def _cargar_modulo_leaderboard():
    ruta = RAIZ / "scripts/consolidar_leaderboard_v5.py"
    spec = importlib.util.spec_from_file_location("consolidar_leaderboard_v5_corr", ruta)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ic_wilson_95(k: int, n: int) -> list[float] | None:
    """Intervalo de confianza de Wilson al 95 % para proporción k/n (en %)."""
    if n <= 0:
        return None
    z = 1.959963984540054
    p = k / n
    denom = 1.0 + z * z / n
    centro = (p + z * z / (2.0 * n)) / denom
    margen = (z / denom) * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n))
    return [
        round(100.0 * max(0.0, centro - margen), 1),
        round(100.0 * min(1.0, centro + margen), 1),
    ]


def pearson_r(xs: list[float], ys: list[float]) -> float | None:
    """Coeficiente de correlación lineal de Pearson `r` (stdlib pura)."""
    n = len(xs)
    if n < 2 or n != len(ys):
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    dx = [x - mx for x in xs]
    dy = [y - my for y in ys]
    sxx = sum(a * a for a in dx)
    syy = sum(b * b for b in dy)
    if sxx <= 1e-15 or syy <= 1e-15:
        return None
    r = sum(a * b for a, b in zip(dx, dy)) / math.sqrt(sxx * syy)
    return max(-1.0, min(1.0, r))


def rangos_promedio(vals: list[float]) -> list[float]:
    """Asigna rangos 1..n con rango medio en empates (exacto para Spearman)."""
    n = len(vals)
    orden = sorted(range(n), key=lambda i: vals[i])
    rangos = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and vals[orden[j + 1]] == vals[orden[i]]:
            j += 1
        r_med = (i + j) / 2.0 + 1.0
        for idx in range(i, j + 1):
            rangos[orden[idx]] = r_med
        i = j + 1
    return rangos


def spearman_rho(xs: list[float], ys: list[float]) -> float | None:
    """Correlación de rangos de Spearman `ρ` con manejo exacto de empates."""
    if len(xs) < 2 or len(xs) != len(ys):
        return None
    return pearson_r(rangos_promedio(xs), rangos_promedio(ys))


def correlacion_con_pvalor(
    xs: list[float],
    ys: list[float],
    *,
    metodo: str = "pearson",
    n_perm: int = 10000,
    semilla: int = 2026,
) -> dict[str, Any]:
    """Calcula Pearson `r` o Spearman `ρ` con p-valor dos colas exacto (n ≤ 7) o permutación determinista."""
    n = len(xs)
    if n < 2 or n != len(ys):
        return {"coeficiente": None, "p_valor": None, "n": n, "metodo_p": None}

    if metodo == "spearman":
        vx = rangos_promedio(xs)
        vy = rangos_promedio(ys)
    else:
        vx = [float(v) for v in xs]
        vy = [float(v) for v in ys]

    obs = pearson_r(vx, vy)
    if obs is None:
        return {"coeficiente": None, "p_valor": None, "n": n, "metodo_p": None}

    # Pre-centrar vx y vy para evaluar permutaciones en O(n) sin raíces por iteración
    mx = sum(vx) / n
    my = sum(vy) / n
    dx = [x - mx for x in vx]
    dy = [y - my for y in vy]
    denom = math.sqrt(sum(a * a for a in dx) * sum(b * b for b in dy))
    abs_obs = abs(obs)
    tol = 1e-12

    if n <= 7:
        total = 0
        extremos = 0
        for perm in itertools.permutations(dy):
            total += 1
            stat = abs(sum(a * b for a, b in zip(dx, perm)) / denom)
            if stat >= abs_obs - tol:
                extremos += 1
        pval = extremos / total
        metodo_p = "exacto"
    else:
        rng = random.Random(semilla)
        buf = list(dy)
        extremos = 0
        for _ in range(n_perm):
            rng.shuffle(buf)
            stat = abs(sum(a * b for a, b in zip(dx, buf)) / denom)
            if stat >= abs_obs - tol:
                extremos += 1
        pval = (extremos + 1) / (n_perm + 1)
        metodo_p = "permutacion_mc"

    return {
        "coeficiente": round(obs, 4),
        "p_valor": round(min(1.0, max(0.0, pval)), 6),
        "n": n,
        "metodo_p": metodo_p,
    }


def cohen_kappa(
    etiquetas_a: list[str],
    etiquetas_b: list[str],
    *,
    clases: tuple[str, ...] | None = None,
) -> tuple[float | None, float | None]:
    """Calcula `(% acuerdo bruto, kappa de Cohen)` entre dos secuencias de etiquetas alineadas."""
    n = len(etiquetas_a)
    if n == 0 or n != len(etiquetas_b):
        return None, None
    iguales = sum(1 for a, b in zip(etiquetas_a, etiquetas_b) if a == b)
    p_o = iguales / n
    clases_eff = clases or tuple(sorted(set(etiquetas_a) | set(etiquetas_b)))
    cnt_a = Counter(etiquetas_a)
    cnt_b = Counter(etiquetas_b)
    p_e = sum((cnt_a[c] / n) * (cnt_b[c] / n) for c in clases_eff)
    if abs(1.0 - p_e) < 1e-12:
        kappa = 1.0 if abs(p_o - 1.0) < 1e-12 else 0.0
    else:
        kappa = (p_o - p_e) / (1.0 - p_e)
    return round(100.0 * p_o, 1), round(kappa, 4)


def _norm_lado(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip().lower()
    if not s or s in ("null", "none"):
        return None
    if s in ("a", "x"):
        return "a"
    if s in ("b", "y"):
        return "b"
    if s in ("empate", "tie", "indistinguible", "ninguno", "no_se", "no_sabria_decir"):
        return "empate"
    return s


def _norm_modo(voto: dict[str, Any]) -> str:
    m = str(voto.get("modo") or "").strip().lower()
    if m in ("turing", "arena"):
        return m
    if voto.get("humano_side") is not None or voto.get("cual_es_humano") is not None:
        return "turing"
    return "arena"


def cargar_votos_humanos(rutas: list[Path]) -> list[dict[str, Any]]:
    """Carga votos humanos desde uno o más archivos JSONL o JSON array."""
    votos: list[dict[str, Any]] = []
    for ruta in rutas:
        if not ruta.is_file():
            continue
        raw = ruta.read_text(encoding="utf-8").strip()
        if not raw:
            continue
        if raw.startswith("[") or raw.startswith("{"):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    votos.extend(x for x in parsed if isinstance(x, dict))
                    continue
                if isinstance(parsed, dict):
                    if isinstance(parsed.get("votos"), list):
                        votos.extend(x for x in parsed["votos"] if isinstance(x, dict))
                        continue
                    if isinstance(parsed.get("votes"), list):
                        votos.extend(x for x in parsed["votes"] if isinstance(x, dict))
                        continue
                    # Un solo objeto JSONL en una línea
                    if "prompt_id" in parsed:
                        votos.append(parsed)
                        continue
            except json.JSONDecodeError:
                pass
        # JSONL línea por línea
        for linea in raw.splitlines():
            linea = linea.strip()
            if not linea:
                continue
            obj = json.loads(linea)
            if isinstance(obj, dict):
                votos.append(obj)
    return votos


def _modelo_id_desde_juicio(campo: str) -> str:
    s = str(campo or "").strip()
    if not s:
        return ""
    low = s.lower().replace("\\", "/")
    if "calibracion/" in low or "/humano" in low:
        return "humano"
    if s.endswith(".jsonl") or "/" in s:
        p = Path(s)
        if p.name == "salidas.jsonl" and p.parent.name:
            return p.parent.name
        return p.stem
    return s


def _juez_desde_juicio(doc: dict[str, Any], ruta: Path) -> str:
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


def cargar_duelos_jueces(
    rutas_juicio: list[Path],
    *,
    modelos_permitidos: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Carga veredictos ítem-a-ítem de archivos `*_resultado.json` (excluyendo consolidados sin `detalle`).

    Si `modelos_permitidos` se especifica, filtra a duelos cuyos dos modelos pertenezcan a ese
    conjunto (evitando mezclar corridas históricas v2/v3/v4 con Bench v5).
    """
    duelos: list[dict[str, Any]] = []
    vistos: set[tuple[str, str, str, str]] = set()
    for ruta in sorted(rutas_juicio):
        if not ruta.is_file():
            continue
        try:
            doc = json.loads(ruta.read_text(encoding="utf-8"))
        except Exception:
            continue
        if "jueces" in doc and "detalle" not in doc:
            continue
        mx = _modelo_id_desde_juicio(str(doc.get("x") or ""))
        my = _modelo_id_desde_juicio(str(doc.get("y") or ""))
        if not mx or not my or mx == my:
            continue
        if mx == "humano" or my == "humano":
            continue
        if modelos_permitidos is not None and (mx not in modelos_permitidos or my not in modelos_permitidos):
            continue
        detalle = doc.get("detalle") or []
        if not detalle:
            continue
        juez = _juez_desde_juicio(doc, ruta)
        for item in detalle:
            pid = str(item.get("id") or "")
            if not pid:
                continue
            clave = (juez, pid, mx, my)
            if clave in vistos:
                continue
            vistos.add(clave)
            g_raw = _norm_lado(item.get("ganador")) or "empate"
            duelos.append({
                "prompt_id": pid,
                "categoria": str(item.get("categoria") or ""),
                "modelo_a": mx,
                "modelo_b": my,
                "ganador": g_raw,
                "juez": juez,
                "fuente": ruta.name,
            })
    return duelos


def _par_canonico(modelo_a: str, modelo_b: str, ganador: str) -> tuple[str, str, str]:
    """Devuelve `(m_low, m_high, ganador_canonico)` con ganador en `{"m1", "m2", "empate"}`."""
    g = _norm_lado(ganador) or "empate"
    if modelo_a <= modelo_b:
        if g == "a":
            return modelo_a, modelo_b, "m1"
        if g == "b":
            return modelo_a, modelo_b, "m2"
        return modelo_a, modelo_b, "empate"
    else:
        if g == "a":
            return modelo_b, modelo_a, "m2"
        if g == "b":
            return modelo_b, modelo_a, "m1"
        return modelo_b, modelo_a, "empate"


def _inferir_categoria(voto: dict[str, Any], prompts_cat: dict[str, str]) -> str:
    cat = str(voto.get("categoria") or "").strip().lower()
    if cat:
        return cat
    pid = str(voto.get("prompt_id") or "")
    if pid in prompts_cat:
        return prompts_cat[pid]
    m = _RX_GENERO_ID.search(pid)
    if m:
        return m.group(1).lower()
    return "otro"


def _resumen_turing_grupo(items: list[dict[str, Any]]) -> dict[str, Any]:
    n_tot = len(items)
    n_det = 0
    ia_pasa = 0
    indist = 0
    hum_id = 0
    n_ed = 0
    gana_ia = 0
    gana_hum = 0
    emp_ed = 0

    for it in items:
        h_side = it["humano_side"]
        ia_side = "b" if h_side == "a" else "a"
        cual_h = it.get("cual_es_humano")
        if cual_h is not None:
            n_det += 1
            if cual_h == h_side:
                hum_id += 1
            elif cual_h == ia_side:
                ia_pasa += 1
            else:
                indist += 1
        g = it.get("ganador")
        if g is not None:
            n_ed += 1
            if g == ia_side:
                gana_ia += 1
            elif g == h_side:
                gana_hum += 1
            else:
                emp_ed += 1

    evasion_n = ia_pasa + indist
    paridad_n = gana_ia + emp_ed
    return {
        "n_votos": n_tot,
        "n_deteccion": n_det,
        "ia_pasa_por_humano": ia_pasa,
        "indistinguible": indist,
        "humano_identificado": hum_id,
        "evasion_turing_pct": round(100.0 * evasion_n / n_det, 1) if n_det > 0 else None,
        "evasion_ic95_wilson": ic_wilson_95(evasion_n, n_det),
        "n_editorial": n_ed,
        "gana_ia": gana_ia,
        "gana_humano": gana_hum,
        "empate_editorial": emp_ed,
        "paridad_editorial_pct": round(100.0 * paridad_n / n_ed, 1) if n_ed > 0 else None,
        "paridad_ic95_wilson": ic_wilson_95(paridad_n, n_ed),
    }


def analizar_correlacion(
    votos_humanos: list[dict[str, Any]],
    duelos_llm: list[dict[str, Any]],
    *,
    leaderboard_doc: dict[str, Any] | None = None,
    prompts_cat: dict[str, str] | None = None,
    n_bootstrap: int = 1000,
    semilla: int = 2026,
    reg_bt: float = 0.25,
) -> dict[str, Any]:
    """Ejecuta el análisis completo de correlación Arena vs Jueces LLM + Turing + métricas."""
    cl_mod = _cargar_modulo_leaderboard()
    prompts_cat = prompts_cat or {}

    votos_arena: list[dict[str, Any]] = []
    votos_turing: list[dict[str, Any]] = []
    turing_sin_side = 0

    for v in votos_humanos:
        modo = _norm_modo(v)
        ma = str(v.get("modelo_a") or "").strip()
        mb = str(v.get("modelo_b") or "").strip()
        pid = str(v.get("prompt_id") or "").strip()
        ganador = _norm_lado(v.get("ganador"))
        mas_humano = _norm_lado(v.get("mas_humano"))
        cat = _inferir_categoria(v, prompts_cat)

        if modo == "turing":
            h_side = _norm_lado(v.get("humano_side"))
            if h_side not in ("a", "b"):
                if ma.lower().startswith("hum"):
                    h_side = "a"
                elif mb.lower().startswith("hum"):
                    h_side = "b"
            if h_side not in ("a", "b"):
                turing_sin_side += 1
                continue
            ia_model = mb if h_side == "a" else ma
            votos_turing.append({
                "prompt_id": pid,
                "categoria": cat,
                "modelo_a": ma,
                "modelo_b": mb,
                "modelo_ia": ia_model,
                "humano_side": h_side,
                "ganador": ganador,
                "cual_es_humano": _norm_lado(v.get("cual_es_humano")),
            })
        else:
            if not ma or not mb or ma == mb or ganador is None:
                continue
            votos_arena.append({
                "prompt_id": pid,
                "categoria": cat,
                "modelo_a": ma,
                "modelo_b": mb,
                "ganador": ganador,
                "mas_humano": mas_humano,
            })

    # 1. Bradley-Terry Elo humanos (Arena) vs jueces LLM
    duelos_h_bt = [(v["modelo_a"], v["modelo_b"], v["ganador"]) for v in votos_arena]
    duelos_l_bt = [(d["modelo_a"], d["modelo_b"], d["ganador"]) for d in duelos_llm]

    bt_humanos = cl_mod.bootstrap_bradley_terry(
        duelos_h_bt, n_bootstrap=n_bootstrap, semilla=semilla, reg=reg_bt
    )
    bt_llm = cl_mod.bootstrap_bradley_terry(
        duelos_l_bt, n_bootstrap=n_bootstrap, semilla=semilla, reg=reg_bt
    )

    # También BT para pregunta opcional "mas_humano"
    duelos_mh_bt = [
        (v["modelo_a"], v["modelo_b"], v["mas_humano"])
        for v in votos_arena
        if v.get("mas_humano") is not None
    ]
    bt_mas_humano = cl_mod.bootstrap_bradley_terry(
        duelos_mh_bt, n_bootstrap=n_bootstrap, semilla=semilla, reg=reg_bt
    )

    modelos_comunes = sorted(set(bt_humanos.keys()) & set(bt_llm.keys()))
    xs_h = [bt_humanos[m]["elo"] for m in modelos_comunes]
    ys_l = [bt_llm[m]["elo"] for m in modelos_comunes]

    corr_elo_pearson = correlacion_con_pvalor(xs_h, ys_l, metodo="pearson", semilla=semilla)
    corr_elo_spearman = correlacion_con_pvalor(xs_h, ys_l, metodo="spearman", semilla=semilla)

    # 2. Acuerdo ítem-a-ítem humanos vs cada juez LLM
    votos_h_por_item: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for v in votos_arena:
        m1, m2, g_can = _par_canonico(v["modelo_a"], v["modelo_b"], v["ganador"])
        votos_h_por_item[(v["prompt_id"], m1, m2)].append(g_can)

    mayoria_h: dict[tuple[str, str, str], str] = {}
    for clave, lista in votos_h_por_item.items():
        cnt = Counter(lista)
        c_m1, c_m2, c_emp = cnt["m1"], cnt["m2"], cnt["empate"]
        if c_m1 > c_m2 and c_m1 >= c_emp:
            mayoria_h[clave] = "m1"
        elif c_m2 > c_m1 and c_m2 >= c_emp:
            mayoria_h[clave] = "m2"
        else:
            mayoria_h[clave] = "empate"

    jueces_items: dict[str, dict[tuple[str, str, str], str]] = defaultdict(dict)
    for d in duelos_llm:
        m1, m2, g_can = _par_canonico(d["modelo_a"], d["modelo_b"], d["ganador"])
        jueces_items[d["juez"]][(d["prompt_id"], m1, m2)] = g_can

    acuerdo_por_juez: dict[str, Any] = {}
    all_h_items: list[str] = []
    all_j_items: list[str] = []
    all_h_votos: list[str] = []
    all_j_votos: list[str] = []

    for juez in sorted(jueces_items.keys()):
        mapa_j = jueces_items[juez]
        comunes = sorted(set(mayoria_h.keys()) & set(mapa_j.keys()))
        eh = [mayoria_h[c] for c in comunes]
        ej = [mapa_j[c] for c in comunes]
        ac_pct, kap = cohen_kappa(eh, ej, clases=("m1", "m2", "empate"))

        vh_list: list[str] = []
        vj_list: list[str] = []
        for c in comunes:
            for g_h in votos_h_por_item[c]:
                vh_list.append(g_h)
                vj_list.append(mapa_j[c])
        ac_v_pct, kap_v = cohen_kappa(vh_list, vj_list, clases=("m1", "m2", "empate"))

        all_h_items.extend(eh)
        all_j_items.extend(ej)
        all_h_votos.extend(vh_list)
        all_j_votos.extend(vj_list)

        acuerdo_por_juez[juez] = {
            "n_items_comunes": len(comunes),
            "acuerdo_pct": ac_pct,
            "kappa_cohen": kap,
            "n_votos_pareados": len(vh_list),
            "acuerdo_votos_pct": ac_v_pct,
            "kappa_votos": kap_v,
        }

    ac_glob, kap_glob = cohen_kappa(all_h_items, all_j_items, clases=("m1", "m2", "empate"))
    ac_v_glob, kap_v_glob = cohen_kappa(all_h_votos, all_j_votos, clases=("m1", "m2", "empate"))

    # 3. Modo Turing (evasión + paridad editorial con IC 95 % Wilson y desglose por género)
    generos_presentes = sorted(set(GENEROS_TURING) | {v["categoria"] for v in votos_turing})
    turing_por_genero = {
        g: _resumen_turing_grupo([v for v in votos_turing if v["categoria"] == g])
        for g in generos_presentes
    }
    modelos_turing = sorted({v["modelo_ia"] for v in votos_turing if v.get("modelo_ia")})
    turing_por_modelo = {
        m: _resumen_turing_grupo([v for v in votos_turing if v["modelo_ia"] == m])
        for m in modelos_turing
    }
    turing_res = {
        **_resumen_turing_grupo(votos_turing),
        "votos_descartados_sin_humano_side": turing_sin_side,
        "por_genero": turing_por_genero,
        "por_modelo": turing_por_modelo,
    }

    # 4. Correlación de Elo humano vs Fast-DetectGPT, SlopBench-CL y Revisor v5
    correlacion_metricas: dict[str, Any] = {}
    if leaderboard_doc and isinstance(leaderboard_doc.get("modelos"), list):
        lb_por_id = {m["id"]: m for m in leaderboard_doc["modelos"] if isinstance(m, dict) and m.get("id")}
        specs_metricas = (
            ("fast_detectgpt_media", "menor_es_mas_humano"),
            ("fast_detectgpt_p90_pct", "mayor_es_mas_humano"),
            ("slopbench_cl", "menor_es_mejor"),
            ("nota_revisor", "mayor_es_mejor"),
        )
        for campo, direccion in specs_metricas:
            pares = [
                (m, bt_humanos[m]["elo"], float(lb_por_id[m][campo]))
                for m in sorted(bt_humanos.keys())
                if m in lb_por_id and lb_por_id[m].get(campo) is not None
            ]
            xs_m = [p[1] for p in pares]
            ys_m = [p[2] for p in pares]
            correlacion_metricas[campo] = {
                "direccion_esperada": direccion,
                "n_modelos": len(pares),
                "modelos": [p[0] for p in pares],
                "pearson": correlacion_con_pvalor(xs_m, ys_m, metodo="pearson", semilla=semilla),
                "spearman": correlacion_con_pvalor(xs_m, ys_m, metodo="spearman", semilla=semilla),
            }

    return {
        "version": "correlacion-arena/1.0",
        "generado_en": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "resumen_entrada": {
            "n_votos_totales": len(votos_humanos),
            "n_votos_arena": len(votos_arena),
            "n_votos_turing": len(votos_turing),
            "n_duelos_llm": len(duelos_llm),
            "n_modelos_humanos": len(bt_humanos),
            "n_modelos_llm": len(bt_llm),
            "n_modelos_comunes": len(modelos_comunes),
        },
        "elo_humanos": bt_humanos,
        "elo_jueces_llm": bt_llm,
        "elo_mas_humano": bt_mas_humano,
        "correlacion_elo_humano_vs_llm": {
            "modelos_comunes": modelos_comunes,
            "pearson": corr_elo_pearson,
            "spearman": corr_elo_spearman,
        },
        "acuerdo_item_a_item": {
            "global": {
                "n_items_comunes": len(all_h_items),
                "acuerdo_pct": ac_glob,
                "kappa_cohen": kap_glob,
                "n_votos_pareados": len(all_h_votos),
                "acuerdo_votos_pct": ac_v_glob,
                "kappa_votos": kap_v_glob,
            },
            "por_juez": acuerdo_por_juez,
        },
        "turing": turing_res,
        "correlacion_elo_humano_vs_metricas": correlacion_metricas,
    }


def imprimir_reporte(rep: dict[str, Any]) -> None:
    ent = rep["resumen_entrada"]
    print("=== Correlación Arena Cadencia-CL: Humanos vs Jueces LLM ===")
    print(
        f"Votos humanos: {ent['n_votos_totales']} "
        f"(Arena={ent['n_votos_arena']}, Turing={ent['n_votos_turing']}) · "
        f"Veredictos LLM: {ent['n_duelos_llm']}"
    )

    c_elo = rep["correlacion_elo_humano_vs_llm"]
    pr = c_elo["pearson"]
    sp = c_elo["spearman"]
    print("\n1. Bradley-Terry Elo (Humanos vs Jueces LLM)")
    print(
        f"   Modelos comunes: {len(c_elo['modelos_comunes'])} | "
        f"Pearson r = {pr['coeficiente']} (p={pr['p_valor']}, {pr['metodo_p']}) | "
        f"Spearman ρ = {sp['coeficiente']} (p={sp['p_valor']}, {sp['metodo_p']})"
    )
    if rep["elo_humanos"]:
        print(f"   {'Modelo':28s} {'Elo Humano (IC95)':22s} {'Elo LLM (IC95)':22s}")
        for m in sorted(rep["elo_humanos"], key=lambda k: -rep["elo_humanos"][k]["elo"]):
            eh = rep["elo_humanos"][m]
            el = rep["elo_jueces_llm"].get(m)
            sh = f"{eh['elo']:6.1f} [{eh['ci95'][0]:.0f},{eh['ci95'][1]:.0f}]"
            sl = f"{el['elo']:6.1f} [{el['ci95'][0]:.0f},{el['ci95'][1]:.0f}]" if el else "—"
            print(f"   {m:28s} {sh:22s} {sl:22s}")

    ac = rep["acuerdo_item_a_item"]
    print("\n2. Acuerdo ítem-a-ítem (Humanos vs Jueces LLM)")
    g = ac["global"]
    print(
        f"   Global: {g['acuerdo_pct']}% acuerdo · κ = {g['kappa_cohen']} "
        f"(n={g['n_items_comunes']} ítems)"
    )
    for j, dj in ac["por_juez"].items():
        if dj["n_items_comunes"] == 0:
            continue
        print(
            f"   - {j:12s}: {dj['acuerdo_pct']}% acuerdo · κ = {dj['kappa_cohen']} "
            f"(n={dj['n_items_comunes']} ítems, {dj['n_votos_pareados']} votos)"
        )

    tu = rep["turing"]
    print("\n3. Test de Turing Justo (Humano pre-2022 vs IA)")
    print(
        f"   Evasión Turing:    {tu['evasion_turing_pct']}% IC95={tu['evasion_ic95_wilson']} "
        f"(n={tu['n_deteccion']}; IA→hum={tu['ia_pasa_por_humano']}, indist={tu['indistinguible']})"
    )
    print(
        f"   Paridad editorial: {tu['paridad_editorial_pct']}% IC95={tu['paridad_ic95_wilson']} "
        f"(n={tu['n_editorial']}; gana IA={tu['gana_ia']}, empate={tu['empate_editorial']})"
    )
    for gen in GENEROS_TURING:
        dg = tu["por_genero"].get(gen)
        if dg and dg["n_votos"] > 0:
            print(
                f"   - {gen:10s}: evasión={dg['evasion_turing_pct']}% {dg['evasion_ic95_wilson']} · "
                f"paridad={dg['paridad_editorial_pct']}% {dg['paridad_ic95_wilson']} (n={dg['n_votos']})"
            )

    cm = rep["correlacion_elo_humano_vs_metricas"]
    if cm:
        print("\n4. Correlación Elo Humano vs Métricas Objetivas")
        for met, info in cm.items():
            pm = info["pearson"]
            sm = info["spearman"]
            print(
                f"   - {met:24s} (n={info['n_modelos']}): "
                f"r={pm['coeficiente']} (p={pm['p_valor']}) | ρ={sm['coeficiente']} (p={sm['p_valor']})"
            )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Correlación Arena Humanos vs Jueces LLM y métricas.")
    ap.add_argument("--votos", nargs="+", type=Path, required=True, help="Archivo(s) JSONL/JSON de votos humanos")
    ap.add_argument("--juicios", nargs="*", type=Path, default=None, help="Archivos *_resultado.json de jueces LLM")
    ap.add_argument("--juicios-dir", type=Path, default=DIR_JUICIO_DEFECTO)
    ap.add_argument("--leaderboard", type=Path, default=RUTA_LEADERBOARD_DEFECTO)
    ap.add_argument("--prompts", type=Path, default=RUTA_PROMPTS_DEFECTO)
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--semilla", type=int, default=2026)
    ap.add_argument("--reg", type=float, default=0.25)
    ap.add_argument("--salida", type=Path, default=None)
    args = ap.parse_args(argv)

    votos = cargar_votos_humanos(args.votos)
    lb_doc = None
    if args.leaderboard and args.leaderboard.is_file():
        lb_doc = json.loads(args.leaderboard.read_text(encoding="utf-8"))

    modelos_permitidos: set[str] | None = None
    if args.juicios is None:
        # Al escanear el directorio completo de juicios, filtrar al universo Bench v5 / Arena
        universo: set[str] = set()
        if lb_doc and isinstance(lb_doc.get("modelos"), list):
            universo.update(str(m["id"]) for m in lb_doc["modelos"] if isinstance(m, dict) and m.get("id"))
        for v in votos:
            for k in ("modelo_a", "modelo_b"):
                val = str(v.get(k) or "").strip()
                if val and not val.lower().startswith("hum"):
                    universo.add(val)
        if universo:
            modelos_permitidos = universo

    rutas_juicio = args.juicios if args.juicios is not None else (
        sorted(args.juicios_dir.glob("*_resultado.json")) if args.juicios_dir.is_dir() else []
    )
    duelos_llm = cargar_duelos_jueces(rutas_juicio, modelos_permitidos=modelos_permitidos)

    prompts_cat: dict[str, str] = {}
    if args.prompts and args.prompts.is_file():
        for linea in args.prompts.read_text(encoding="utf-8").splitlines():
            if linea.strip():
                obj = json.loads(linea)
                if obj.get("id") and obj.get("categoria"):
                    prompts_cat[str(obj["id"])] = str(obj["categoria"]).lower()

    rep = analizar_correlacion(
        votos,
        duelos_llm,
        leaderboard_doc=lb_doc,
        prompts_cat=prompts_cat,
        n_bootstrap=args.bootstrap,
        semilla=args.semilla,
        reg_bt=args.reg,
    )

    if args.salida:
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        args.salida.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    imprimir_reporte(rep)
    if args.salida:
        print(f"\nEscrito: {args.salida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
