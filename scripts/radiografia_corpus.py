"""Radiografía estilométrica del corpus chileno pre-IA (18.775 textos) por subgénero y medio.

Mide distribución real (media, mediana, p10, p90, desv) de los rasgos estilométricos de
``revisar.py`` y de métricas adicionales de vitalidad/oficio (ratio de verbos de acción vs.
cópula, anclajes concretos, ritmo de apertura/cierre) sobre los artículos humanos chilenos
estrictamente pre-noviembre 2022, desagregados por subgénero (noticia, columna, editorial,
ensayo) y por medio (CIPER, Ex-Ante, El Líbero, CEP, LyD, Palabra Pública, etc.).

Uso::

    uv run python scripts/radiografia_corpus.py \
        --datos-raiz /Users/cobgestionmacstudio/dev/GHAnalytics/opensource/cadencia-cl
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
RUTA_REVISOR = RAIZ / "skills/escritura-chilena-humana/scripts/revisar.py"

_RE_COPULA = re.compile(
    r"\b(?:es|son|fue|fueron|era|eran|sera|seran|seria|serian|sea|sean|"
    r"esta|estan|estuvo|estaba|estaban|resulta|resultan|parece|parecen|"
    r"constituye|constituyen|representa|representan)\b"
)
_RE_VERBO_ACCION = re.compile(
    r"\b[a-zñ]{3,}(?:aron|ieron|aban|ian|emos|imos|ando|iendo)\b|"
    r"\b(?:dijo|explico|señalo|afirmo|nego|pidio|exigio|anuncio|aprobo|rechazo|"
    r"cerro|abrio|subio|bajo|cayo|crecio|perdio|gano|pago|cobro|entro|salio|"
    r"llego|volvio|quedo|dejo|puso|hizo|dio|vio|trajo|llevo|tomo|paso|cambio|"
    r"creo|lanzo|firmo|voto|ordeno|decidio|resolvio|detecto|informo|agrego|"
    r"advirtio|sostuvo|planteo|propuso|critico|denuncio|acuso|condeno|multo|"
    r"construyo|reparo|instalo|entrego|financio|redujo|aumento|recorto)\b"
)
_RE_ANCLA_CONCRETA = re.compile(
    r"\b(?:\d+(?:[.,]\d+)*|lunes|martes|miercoles|jueves|viernes|sabado|domingo|"
    r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|"
    r"pesos|millones|uf|metros|kilometros|horas|minutos|por ciento)\b"
)


def cargar_revisor():
    spec = importlib.util.spec_from_file_location("revisar_rad", RUTA_REVISOR)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def limpiar_texto(t: str) -> str:
    t = re.sub(r"^\(…\)\s*,?\s*", "", t.strip())
    t = re.sub(r"\b\d+ min(?:utos)? de lectura\b", "", t)
    parrafos, vistos = [], set()
    for par in re.split(r"\n\s*\n", t):
        clave = re.sub(r"\W+", " ", par.lower()).strip()
        if not clave or clave in vistos:
            continue
        vistos.add(clave)
        parrafos.append(par.strip())
    while parrafos and parrafos[-1][-1:] not in ".!?…»\"”)":
        parrafos.pop()
    return "\n\n".join(parrafos)


def rasgos_vitalidad(texto: str, rv) -> dict[str, float]:
    pleg = rv.plegar(texto)
    toks = rv.tokenizar(texto)
    n = max(len(toks), 1)
    por100 = 100.0 / max(n, 30)
    cop = len(_RE_COPULA.findall(pleg))
    acc = len(_RE_VERBO_ACCION.findall(pleg))
    anclas = len(_RE_ANCLA_CONCRETA.findall(pleg))
    parrafos = rv.dividir_parrafos(texto)
    oraciones = rv.dividir_oraciones(texto)
    p1 = len(rv.tokenizar(parrafos[0])) if parrafos else 0
    pu = len(rv.tokenizar(parrafos[-1])) if parrafos else 0
    o1 = len(rv.tokenizar(oraciones[0])) if oraciones else 0
    ou = len(rv.tokenizar(oraciones[-1])) if oraciones else 0
    par_1_oracion = (
        sum(1 for p in parrafos if len(rv.dividir_oraciones(p)) == 1 and len(rv.tokenizar(p)) <= 12)
        / max(len(parrafos), 1)
    )
    return {
        "copula_100": cop * por100,
        "accion_100": acc * por100,
        "ratio_accion_copula": acc / max(cop, 1),
        "anclas_100": anclas * por100,
        "palabras_p1": float(p1),
        "palabras_p_final": float(pu),
        "palabras_o1": float(o1),
        "palabras_o_final": float(ou),
        "frac_parrafo_eslogan": par_1_oracion,
        "palabras": float(n),
    }


def resumir_grupo(filas: list[dict[str, float]]) -> dict[str, dict[str, float]]:
    claves = list(filas[0].keys())
    salida = {}
    for k in claves:
        vals = np.array([f[k] for f in filas], dtype=float)
        salida[k] = {
            "media": round(float(vals.mean()), 4),
            "mediana": round(float(np.median(vals)), 4),
            "desv": round(float(vals.std()), 4),
            "p10": round(float(np.percentile(vals, 10)), 3),
            "p25": round(float(np.percentile(vals, 25)), 3),
            "p75": round(float(np.percentile(vals, 75)), 3),
            "p90": round(float(np.percentile(vals, 90)), 3),
        }
    return salida


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos-raiz", type=Path, default=RAIZ)
    ap.add_argument("--solo-pre2022", action="store_true", default=True)
    ap.add_argument("--salida", type=Path, default=RAIZ / "docs/radiografia-corpus-cl.json")
    args = ap.parse_args()

    rv = cargar_revisor()
    ruta = args.datos_raiz.resolve() / "datos/limpio/limpio.jsonl"
    por_genero: dict[str, list[dict[str, float]]] = defaultdict(list)
    por_fuente: dict[str, list[dict[str, float]]] = defaultdict(list)
    conteo_total = Counter()
    usados = 0

    with ruta.open(encoding="utf-8") as f:
        for linea in f:
            if not linea.strip():
                continue
            r = json.loads(linea)
            conteo_total["total"] += 1
            if args.solo_pre2022 and r.get("periodo") != "pre_2022_11":
                continue
            texto = limpiar_texto(r.get("texto", ""))
            if len(texto.split()) < 120:
                continue
            rasgos = rv.extraer_rasgos(texto)
            rasgos.update(rasgos_vitalidad(texto, rv))
            gen = r.get("genero") or r.get("categoria") or "otro"
            fuente = r.get("fuente") or "otro"
            por_genero[gen].append(rasgos)
            por_fuente[fuente].append(rasgos)
            usados += 1

    reporte = {
        "corpus_total": conteo_total["total"],
        "analizados_pre_2022_11": usados,
        "por_genero": {
            g: {"n": len(v), "rasgos": resumir_grupo(v)}
            for g, v in sorted(por_genero.items(), key=lambda kv: -len(kv[1]))
        },
        "por_fuente": {
            fn: {"n": len(v), "rasgos": resumir_grupo(v)}
            for fn, v in sorted(por_fuente.items(), key=lambda kv: -len(kv[1]))
        },
    }
    args.salida.write_text(json.dumps(reporte, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Analizados {usados} artículos pre-2022-11 (de {conteo_total['total']} totales)")
    claves_clave = [
        "cv_oracion", "media_oracion", "oraciones_parrafo", "comas_oracion",
        "dos_puntos_100", "comillas_100", "cifras_100", "propios_100",
        "inicio_articulo", "diversidad_inicios", "nominal_100", "ratio_accion_copula",
        "anclas_100", "palabras_o1", "palabras_o_final", "frac_parrafo_eslogan",
    ]
    print("\n=== POR SUBGÉNERO (media) ===")
    header = f"{'rasgo':22s}" + "".join(f"{g:>12s}" for g in reporte["por_genero"])
    print(header)
    for k in claves_clave:
        row = f"{k:22s}" + "".join(
            f"{reporte['por_genero'][g]['rasgos'][k]['media']:12.3f}" for g in reporte["por_genero"]
        )
        print(row)

    print("\n=== POR MEDIO (n, cv_oracion, media_orac, comillas, nominal, accion/cop, anclas) ===")
    for fn, info in reporte["por_fuente"].items():
        rr = info["rasgos"]
        print(
            f"  {fn:16s} n={info['n']:4d}  cv={rr['cv_oracion']['media']:.3f}  "
            f"len={rr['media_oracion']['media']:5.1f}  com={rr['comillas_100']['media']:.2f}  "
            f"nom={rr['nominal_100']['media']:.2f}  a/c={rr['ratio_accion_copula']['media']:.2f}  "
            f"anc={rr['anclas_100']['media']:.2f}"
        )


if __name__ == "__main__":
    main()
