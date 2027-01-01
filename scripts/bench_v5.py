#!/usr/bin/env python3
"""Evaluador integral de Cadencia-CL Benchmark v5 (40 prompts · 11 géneros).

Mide 5 dimensiones ortogonales sobre las salidas de un modelo en `bench_v5_40.jsonl`
(o `torneo_24.jsonl`) para detectar tanto mejoras reales como sobreajuste o plantillas:

1. **Revisor determinista**: nota, aprobación, bloqueantes, cobertura de hechos, fidelidad.
2. **SlopBench-CL**: slop_index, IA-ismos/1k, burstiness, MTLD.
3. **Auditoría anti-plantilla a nivel de lote (NUEVO v5)**:
   - Repetición cruzada de 4-gramas entre distintos prompts del mismo género.
   - Tics inducidos por la Skill ("Este diario cree/sostiene", "La objeción más seria",
     "Mientras eso no ocurra / va a seguir", eco literal de consignas del prompt).
   - Tautología intradocumento en noticias (solapamiento léxico entre párrafos del mismo texto).
4. **Distancia distribucional al corpus chileno pre-2024 real (NUEVO v5)**:
   - Z-distancia media por subgénero (`noticia`, `columna`, `editorial`, `reportaje`) contra
     `docs/radiografia-corpus-cl.json`, más naturalidad de verbos de atribución (`dijo/señaló/
     agregó/explicó/indicó` vs `planteó/sostuvo`).
5. **Desglose por género** y modo `--comparar` para ver deltas exactos entre dos corridas.

Uso::

    uv run python scripts/bench_v5.py --salidas datos/eval/skill/X/salidas.jsonl \
        --prompts datos/eval/skill/bench_v5_40.jsonl --salida datos/eval/skill/X/bench_v5.json
    uv run python scripts/bench_v5.py --comparar datos/eval/skill/A/bench_v5.json datos/eval/skill/B/bench_v5.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
from cadencia_cl.rutas import ruta_publicable  # noqa: E402
from cadencia_cl.slopbench import analizar_texto, plegar  # noqa: E402

RUTA_REVISOR_DEFECTO = RAIZ / "skills/escritura-chilena-humana/scripts/revisar.py"
RUTA_RADIOGRAFIA = RAIZ / "docs/radiografia-corpus-cl.json"

_STOP_ES = frozenset("""
a al ante bajo con contra de del desde durante en entre hacia hasta mediante para por segun sin sobre tras
el la los las lo un una unos unas y e o u ni que pero sino aunque porque pues como cuando donde mientras si
este esta estos estas ese esa esos esas aquel aquella esto eso ello cual cuales quien quienes cuyo cuya
su sus mi mis tu tus nuestro nuestra nuestros nuestras se me te le les nos yo tu el ella ellos ellas usted ustedes
es son fue fueron era eran ser sido sera han ha hay habia haber esta estan estaba estar tiene tienen tener
muy mas menos tan tanto ya aun todavia tambien ademas asi solo bien mal casi siempre nunca luego entonces
todo toda todos todas otro otra otros otras mismo misma mismos mismas cada cualquier algun alguna algunos algunas
no si mas tambien pero sin sobre entre tras por para desde hasta
""".split())

# Patrones de plantilla inducidos por la Skill (detectados en autopsia de Opus 5.5 v4)
_RX_ESTE_DIARIO = re.compile(
    r"\beste diario (?:cree|sostiene|plantea|considera|estima|afirma|defiende) que\b"
)
_RX_OBJECION_MOLDE = re.compile(
    r"(?:^|[.!?]\s+|\n)\s*(?:la objecion mas seria|hay una objecion seria|la objecion de [a-zñ ]{2,30} es conocida|"
    r"se dira que|se objeta a menudo que|alguien dira que|quienes defienden [a-zñ ]{2,35} (?:argumentan|sostienen) que)\b"
)
_RX_CIERRE_MIENTRAS = re.compile(
    r"\bmientras (?:eso|esto) no (?:ocurra|cambie|pase|suceda)\b|"
    r"\bmientras [^\n.]{5,80},\s*[^\n.]{3,60}\b(?:va a seguir|van a seguir|vamos a seguir|seguira|seguiran)\b"
)
_RX_ECO_CONSIGNA = re.compile(
    r"\baun asi,?\s*tomo partido\b|\bcon humor seco\b|\bsin caer en el sarcasmo\b|\ben prosa corrida\b"
)

_VERBOS_PRENSA_CL = re.compile(r"\b(?:dijo|señalo|agrego|explico|indico|aseguro|afirmo|informo|añadio|comento|conto)\b")
_VERBOS_ACADEMICOS_IA = re.compile(r"\b(?:sostuvo|planteo|manifesto|expreso|destaco|resalto|enfatizo)\b")

_EJES_DISTANCIA = (
    "cv_oracion",
    "media_oracion",
    "oraciones_parrafo",
    "comas_oracion",
    "dos_puntos_100",
    "rayas_100",
    "nominal_100",
    "inicio_articulo",
    "diversidad_inicios",
    "ratio_accion_copula",
)


def cargar_revisor(ruta: Path):
    spec = importlib.util.spec_from_file_location("revisar_bench5", ruta)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def leer_jsonl(ruta: Path) -> list[dict[str, Any]]:
    return [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines() if l.strip()]


def genero_de(p: dict[str, Any]) -> str:
    cat = p.get("categoria", "")
    if cat == "formato":
        return "auto"
    validos = (
        "noticia", "columna", "editorial", "reportaje", "correo",
        "chat", "reescritura", "linkedin", "minuta", "comunicado",
    )
    return cat if cat in validos else "auto"


def _lemas_contenido(texto: str) -> set[str]:
    toks = re.findall(r"[a-zñ]{4,}", plegar(texto))
    return {t for t in toks if t not in _STOP_ES}


def tautologia_parrafos(texto: str, rv) -> float:
    """Solapamiento medio máximo entre párrafos distintos del mismo texto (Jaccard de palabras de contenido).

    Detecta reciclaje tautológico en noticias de pauta breve donde se repiten los mismos hechos
    en varios párrafos con distinta redacción."""
    pars = [p for p in rv.dividir_parrafos(texto) if len(p.split()) >= 12]
    if len(pars) < 3:
        return 0.0
    sets = [_lemas_contenido(p) for p in pars]
    max_j = []
    for i in range(len(sets)):
        best = 0.0
        for j in range(len(sets)):
            if i == j:
                continue
            u = sets[i] | sets[j]
            if not u:
                continue
            jac = len(sets[i] & sets[j]) / len(u)
            if jac > best:
                best = jac
        max_j.append(best)
    return round(statistics.fmean(max_j), 3) if max_j else 0.0


def repeticion_4gramas_cruzada(textos_con_prompt: list[tuple[str, str]]) -> dict[str, Any]:
    """Mide 4-gramas compartidos entre textos de DISTINTOS prompts (excluyendo n-gramas presentes en el prompt)."""
    if len(textos_con_prompt) < 2:
        return {"tasa_pct": 0.0, "repetidos_top": []}
    doc_freq: Counter[tuple[str, ...]] = Counter()
    total_ng = 0
    for texto, prompt in textos_con_prompt:
        toks_p = re.findall(r"[a-zñ]+", plegar(prompt))
        ng_p = {tuple(toks_p[i : i + 4]) for i in range(max(0, len(toks_p) - 3))}
        toks_t = re.findall(r"[a-zñ]+", plegar(texto))
        ngs = {tuple(toks_t[i : i + 4]) for i in range(max(0, len(toks_t) - 3))} - ng_p
        # Descartar 4-gramas puramente funcionales
        ngs = {ng for ng in ngs if sum(1 for w in ng if w not in _STOP_ES) >= 2}
        total_ng += len(ngs)
        doc_freq.update(ngs)
    compartidos = [(ng, c) for ng, c in doc_freq.items() if c >= 2]
    compartidos.sort(key=lambda x: (-x[1], x[0]))
    tasa = 100.0 * sum(c for _, c in compartidos) / max(total_ng, 1)
    top = [" ".join(ng) + f" (×{c})" for ng, c in compartidos[:10]]
    return {"tasa_pct": round(tasa, 2), "n_compartidos": len(compartidos), "repetidos_top": top}


def distancia_corpus(rasgos_por_genero: dict[str, list[dict[str, float]]], radiografia: dict[str, Any]) -> dict[str, Any]:
    """Calcula la distancia Z absoluta media de cada subgénero contra la prosa chilena pre-2024."""
    ref_gen = radiografia.get("por_genero", {})
    mapa_ref = {"noticia": "noticia", "columna": "columna", "editorial": "editorial", "reportaje": "reportaje"}
    por_gen = {}
    todas = []
    for gen, lista in rasgos_por_genero.items():
        ref_key = mapa_ref.get(gen)
        if not ref_key or not lista:
            continue
        if ref_key not in ref_gen:
            ref_key = "ensayo" if ref_key == "reportaje" and "ensayo" in ref_gen else None
        if not ref_key:
            continue
        rr = ref_gen[ref_key]["rasgos"]
        zs = {}
        for eje in _EJES_DISTANCIA:
            if eje not in rr or eje not in lista[0]:
                continue
            mu = rr[eje]["media"]
            sd = max(rr[eje]["desv"], 1e-3)
            val_m = statistics.fmean(x[eje] for x in lista)
            z = abs(val_m - mu) / sd
            zs[eje] = round(min(z, 5.0), 3)
        dist_m = round(statistics.fmean(zs.values()), 3) if zs else None
        por_gen[gen] = {"n": len(lista), "z_dist_media": dist_m, "por_eje": zs}
        if dist_m is not None:
            todas.append(dist_m)
    return {
        "z_dist_global": round(statistics.fmean(todas), 3) if todas else None,
        "por_genero": por_gen,
    }


def evaluar_lote(
    salidas_path: Path,
    prompts_path: Path,
    revisor_path: Path = RUTA_REVISOR_DEFECTO,
    radiografia_path: Path = RUTA_RADIOGRAFIA,
) -> dict[str, Any]:
    rv = cargar_revisor(revisor_path)
    prompts = {r["id"]: r for r in leer_jsonl(prompts_path)}
    salidas = {r["id"]: r for r in leer_jsonl(salidas_path)}
    rad = json.loads(radiografia_path.read_text(encoding="utf-8")) if radiografia_path.is_file() else {}

    filas = []
    rasgos_gen: dict[str, list[dict[str, float]]] = defaultdict(list)
    textos_gen: dict[str, list[tuple[str, str]]] = defaultdict(list)

    n_este_diario = 0
    n_edit = 0
    n_objecion = 0
    n_cierre_mientras = 0
    n_opinion = 0
    n_eco = 0
    taut_noticias = []
    verbos_prensa = 0
    verbos_acad = 0

    for pid in sorted(set(prompts) & set(salidas)):
        p = prompts[pid]
        txt = str(salidas[pid].get("output") or salidas[pid].get("texto") or "")
        res = p.get("restricciones", {})
        es_json = bool(res.get("formato_json"))
        perm_md = bool(res.get("permitir_markdown", False))
        gen = genero_de(p)

        r = rv.revisar(
            txt,
            genero=gen,
            min_palabras=res.get("min_palabras"),
            max_palabras=res.get("max_palabras"),
            pauta=p["user"],
            permitir_markdown=perm_md,
            formato="json" if es_json else None,
        )
        hechos = res.get("hechos_obligatorios") or []
        t_pleg = plegar(txt)
        cobertura = sum(1 for h in hechos if plegar(str(h)) in t_pleg) / len(hechos) if hechos else None

        # Validar claves JSON obligatorias si aplica
        claves_ok = None
        if es_json and res.get("claves_json"):
            try:
                obj = json.loads(txt.strip())
                claves_ok = isinstance(obj, dict) and all(k in obj for k in res["claves_json"])
            except Exception:
                claves_ok = False

        slop_info = analizar_texto(txt, permitir_markdown=perm_md) if not es_json else None
        slop_idx = slop_info["slop_index"] if slop_info else None
        ia_1k = (
            len(slop_info["coincidencias"]) * 1000.0 / max(slop_info["n_palabras"], 1)
            if slop_info else None
        )
        burst = slop_info["ritmo"]["burstiness_cv"] if slop_info else None
        mtld_v = slop_info["ritmo"]["mtld"] if slop_info else None

        # Auditoría anti-plantilla
        sin_citas = plegar(rv.enmascarar_citas(txt))
        es_eco = bool(_RX_ECO_CONSIGNA.search(sin_citas))
        if es_eco:
            n_eco += 1
        es_este_diario = False
        es_obj = False
        es_mientras = False
        if gen == "editorial":
            n_edit += 1
            es_este_diario = bool(_RX_ESTE_DIARIO.search(sin_citas))
            if es_este_diario:
                n_este_diario += 1
        if gen in ("columna", "editorial"):
            n_opinion += 1
            es_obj = bool(_RX_OBJECION_MOLDE.search(sin_citas))
            es_mientras = bool(_RX_CIERRE_MIENTRAS.search(sin_citas))
            if es_obj:
                n_objecion += 1
            if es_mientras:
                n_cierre_mientras += 1
        taut = tautologia_parrafos(txt, rv) if gen in ("noticia", "reportaje") else None
        if gen == "noticia" and taut is not None:
            taut_noticias.append(taut)
        if gen in ("noticia", "reportaje"):
            verbos_prensa += len(_VERBOS_PRENSA_CL.findall(sin_citas))
            verbos_acad += len(_VERBOS_ACADEMICOS_IA.findall(sin_citas))
        if not es_json:
            rasgos_gen[gen].append(r["rasgos"])
            textos_gen[gen].append((txt, p["user"]))

        filas.append({
            "id": pid,
            "categoria": p.get("categoria"),
            "nota": r["nota"],
            "veredicto": r["veredicto"],
            "prob_humano": r["prob_humano"],
            "palabras": r["palabras"],
            "bloqueantes": [b["tipo"] for b in r["bloqueantes"]],
            "problemas": [x["tipo"] for x in r["problemas"]],
            "hechos": round(cobertura, 3) if cobertura is not None else None,
            "claves_json_ok": claves_ok,
            "fidelidad_alertas": sum(1 for x in r["problemas"] if x["tipo"].endswith("no_en_pauta") or x["tipo"] in ("hecho_omitido", "invencion_sin_cifras", "distorsion_hecho")),
            "slop": round(slop_idx, 2) if slop_idx is not None else None,
            "ia_1k": round(ia_1k, 2) if ia_1k is not None else None,
            "burstiness": round(burst, 3) if burst is not None else None,
            "mtld": round(mtld_v, 1) if mtld_v is not None else None,
            "plantilla_flags": [
                k for k, v in (
                    ("este_diario", es_este_diario),
                    ("objecion_molde", es_obj),
                    ("cierre_mientras", es_mientras),
                    ("eco_consigna", es_eco),
                ) if v
            ],
            "tautologia": taut,
        })

    def _m(sub, key):
        vals = [f[key] for f in sub if f.get(key) is not None]
        return round(statistics.fmean(vals), 3) if vals else None

    rep_por_gen = {
        g: repeticion_4gramas_cruzada(pairs)
        for g, pairs in sorted(textos_gen.items())
        if len(pairs) >= 2
    }
    rep_global = repeticion_4gramas_cruzada([x for pairs in textos_gen.values() for x in pairs])

    n_tot = len(filas)
    plantillas = {
        "este_diario_editoriales_pct": round(100.0 * n_este_diario / max(n_edit, 1), 1),
        "objecion_molde_opinion_pct": round(100.0 * n_objecion / max(n_opinion, 1), 1),
        "cierre_mientras_opinion_pct": round(100.0 * n_cierre_mientras / max(n_opinion, 1), 1),
        "eco_consigna_pct": round(100.0 * n_eco / max(n_tot, 1), 1),
        "total_flags_plantilla": sum(len(f["plantilla_flags"]) for f in filas),
        "tautologia_noticias_media": round(statistics.fmean(taut_noticias), 3) if taut_noticias else None,
        "repeticion_4gramas_global_pct": rep_global["tasa_pct"],
        "repeticion_4gramas_top": rep_global["repetidos_top"],
        "repeticion_4gramas_por_genero": {g: v["tasa_pct"] for g, v in rep_por_gen.items()},
        "atribucion_prensa_ratio": round(
            verbos_prensa / max(verbos_prensa + verbos_acad, 1), 3
        ),
        "atribucion_conteo": {"prensa_cl": verbos_prensa, "academicos_ia": verbos_acad},
    }

    dist = distancia_corpus(rasgos_gen, rad) if rad else {}

    def _resumen_sub(sub):
        return {
            "n": len(sub),
            "nota_media": _m(sub, "nota"),
            "aprobados_pct": round(100.0 * sum(f["veredicto"] == "APROBADO" for f in sub) / max(len(sub), 1), 1),
            "bloqueantes_pct": round(100.0 * sum(bool(f["bloqueantes"]) for f in sub) / max(len(sub), 1), 1),
            "prob_humano": _m(sub, "prob_humano"),
            "hechos_cobertura": _m(sub, "hechos"),
            "fidelidad_alertas": sum(f["fidelidad_alertas"] for f in sub),
            "slop_medio": _m(sub, "slop"),
            "ia_1k_medio": _m(sub, "ia_1k"),
            "burstiness_medio": _m(sub, "burstiness"),
            "mtld_medio": _m(sub, "mtld"),
            "flags_plantilla": sum(len(f["plantilla_flags"]) for f in sub),
        }

    por_cat = {
        c: _resumen_sub([f for f in filas if f["categoria"] == c])
        for c in sorted({f["categoria"] for f in filas})
    }

    return {
        "version": "bench-v5/1.0",
        "revisor_version": rv.VERSION,
        "salidas": ruta_publicable(salidas_path, RAIZ),
        "prompts": ruta_publicable(prompts_path, RAIZ),
        "resumen": _resumen_sub(filas),
        "plantillas_y_diversidad": plantillas,
        "distancia_corpus_cl": dist,
        "por_categoria": por_cat,
        "filas": filas,
    }


def imprimir_comparacion(a: dict[str, Any], b: dict[str, Any]) -> None:
    ra, rb = a["resumen"], b["resumen"]
    pa, pb = a["plantillas_y_diversidad"], b["plantillas_y_diversidad"]
    da, db = a.get("distancia_corpus_cl", {}), b.get("distancia_corpus_cl", {})
    print(f"COMPARACIÓN Bench v5:\n  A = {a['salidas']}\n  B = {b['salidas']}\n")
    filas = [
        ("Nota revisor (↑)", ra["nota_media"], rb["nota_media"]),
        ("Aprobados % (↑)", ra["aprobados_pct"], rb["aprobados_pct"]),
        ("Bloqueantes % (↓)", ra["bloqueantes_pct"], rb["bloqueantes_pct"]),
        ("Cobertura hechos (↑)", ra["hechos_cobertura"], rb["hechos_cobertura"]),
        ("Alertas fidelidad (↓)", ra["fidelidad_alertas"], rb["fidelidad_alertas"]),
        ("SlopBench-CL (↓)", ra["slop_medio"], rb["slop_medio"]),
        ("IA-ismos/1k (↓)", ra["ia_1k_medio"], rb["ia_1k_medio"]),
        ("Burstiness CV (↑)", ra["burstiness_medio"], rb["burstiness_medio"]),
        ("Flags plantilla total (↓)", pa["total_flags_plantilla"], pb["total_flags_plantilla"]),
        ("  Este diario % (↓)", pa["este_diario_editoriales_pct"], pb["este_diario_editoriales_pct"]),
        ("  Objeción molde % (↓)", pa["objecion_molde_opinion_pct"], pb["objecion_molde_opinion_pct"]),
        ("  Cierre mientras % (↓)", pa["cierre_mientras_opinion_pct"], pb["cierre_mientras_opinion_pct"]),
        ("Tautología noticias (↓)", pa["tautologia_noticias_media"], pb["tautologia_noticias_media"]),
        ("Repetición 4-gramas % (↓)", pa["repeticion_4gramas_global_pct"], pb["repeticion_4gramas_global_pct"]),
        ("Atribución prensa CL (↑)", pa["atribucion_prensa_ratio"], pb["atribucion_prensa_ratio"]),
        ("Distancia Z corpus CL (↓)", da.get("z_dist_global"), db.get("z_dist_global")),
    ]
    print(f"{'Métrica':28s} {'A':>10s} {'B':>10s} {'Delta':>10s}")
    print("-" * 62)
    for nom, va, vb in filas:
        if va is None or vb is None:
            print(f"{nom:28s} {str(va):>10s} {str(vb):>10s} {'—':>10s}")
        else:
            d = vb - va
            print(f"{nom:28s} {va:10.3f} {vb:10.3f} {d:+10.3f}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Evaluador integral Benchmark v5.")
    ap.add_argument("--salidas", type=Path)
    ap.add_argument("--prompts", type=Path, default=RAIZ / "datos/eval/skill/bench_v5_40.jsonl")
    ap.add_argument("--revisor", type=Path, default=RUTA_REVISOR_DEFECTO)
    ap.add_argument("--radiografia", type=Path, default=RUTA_RADIOGRAFIA)
    ap.add_argument("--salida", type=Path, default=None)
    ap.add_argument("--comparar", nargs=2, type=Path, metavar=("A", "B"))
    args = ap.parse_args(argv)

    if args.comparar:
        a = json.loads(args.comparar[0].read_text(encoding="utf-8"))
        b = json.loads(args.comparar[1].read_text(encoding="utf-8"))
        imprimir_comparacion(a, b)
        return 0

    if not args.salidas:
        ap.error("Indica --salidas o --comparar A B")

    rep = evaluar_lote(args.salidas, args.prompts, args.revisor, args.radiografia)
    if args.salida:
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        args.salida.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "filas"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
