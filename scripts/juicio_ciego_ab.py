"""Juicio ciego A/B (v2) con rigor estadístico, trazabilidad por género, Turing y doble juez.

Comandos:
- ``preparar``: baraja el orden A/B por caso con semilla fija, escribe el paquete sin etiquetas
  y guarda la clave secreta aparte. Soporta cualquier archivo de prompts vía ``--prompts``.
- ``resolver``: cruza veredictos con la clave, calcula p-valor binomial exacto, IC Wilson 95 %,
  sesgo de posición (A vs B), desglose por género y, si existe ``cual_parece_ia``, tasa de
  evasión Turing (para comparaciones contra periodistas humanos reales pre-2024).
- ``consolidar``: combina dos veredictos ciegos independientes de distintas familias de jueces
  sobre el mismo paquete y calcula acuerdo bruto + kappa de Cohen.

Uso::

    uv run python scripts/juicio_ciego_ab.py preparar --x A.jsonl --y B.jsonl --nombre exp1 \
        --prompts datos/eval/skill/bench_v5_40.jsonl
    uv run python scripts/juicio_ciego_ab.py resolver --nombre exp1
    uv run python scripts/juicio_ciego_ab.py consolidar --nombres exp1_astra exp1_neon --salida exp1_doble
"""

from __future__ import annotations

import argparse
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
DIR = RAIZ / "datos/eval/skill/juicio"
PROMPTS_DEFECTO = (
    "datos/eval/ood_prompts.jsonl",
    "datos/eval/chat_prompts.jsonl",
    "datos/eval/profesional_prompts.jsonl",
    "datos/eval/skill/bench_v5_40.jsonl",
)


def leer(ruta: str | Path) -> dict[str, dict[str, Any]]:
    return {d["id"]: d for d in (json.loads(x) for x in open(ruta, encoding="utf-8") if x.strip())}


def _p_binomial_dos_colas(k: int, n: int) -> float | None:
    """P-valor exacto de prueba binomial dos colas H0: p = 0.5."""
    if n <= 0:
        return None
    m = min(k, n - k)
    cola = sum(math.comb(n, i) for i in range(m + 1)) / (2 ** n)
    return round(min(1.0, 2.0 * cola), 4)


def _ic_wilson_95(k: int, n: int) -> list[float] | None:
    """Intervalo de confianza de Wilson al 95 % para proporción k/n (en %)."""
    if n <= 0:
        return None
    z = 1.959963984540054
    p = k / n
    denom = 1.0 + z * z / n
    centro = (p + z * z / (2 * n)) / denom
    margen = (z / denom) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round(100.0 * max(0.0, centro - margen), 1), round(100.0 * min(1.0, centro + margen), 1)]


def preparar(args):
    DIR.mkdir(parents=True, exist_ok=True)
    prompts: dict[str, dict[str, Any]] = {}
    rutas = args.prompts or list(PROMPTS_DEFECTO)
    for r in rutas:
        p = Path(r)
        if not p.is_absolute():
            p = RAIZ / p
        if p.is_file():
            prompts.update(leer(p))
    x, y = leer(args.x), leer(args.y)
    rng = random.Random(args.semilla)
    paquete, clave, categorias = [], {}, {}
    for pid in sorted(set(x) & set(y) & set(prompts)):
        a_es_x = rng.random() < 0.5
        tx = x[pid].get("output") or x[pid].get("texto") or ""
        ty = y[pid].get("output") or y[pid].get("texto") or ""
        ta, tb = (tx, ty) if a_es_x else (ty, tx)
        cat = prompts[pid].get("categoria") or prompts[pid].get("genero") or "otro"
        paquete.append({
            "id": pid,
            "categoria": cat,
            "encargo_system": prompts[pid].get("system", ""),
            "encargo_user": prompts[pid].get("user", ""),
            "A": ta,
            "B": tb,
        })
        clave[pid] = {"A": "x" if a_es_x else "y", "B": "y" if a_es_x else "x"}
        categorias[pid] = cat
    with (DIR / f"{args.nombre}_paquete.jsonl").open("w", encoding="utf-8") as f:
        for p in paquete:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    (DIR / f"{args.nombre}_clave.json").write_text(
        json.dumps(
            {"x": str(args.x), "y": str(args.y), "clave": clave, "categorias": categorias},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"{len(paquete)} casos -> {DIR / (args.nombre + '_paquete.jsonl')}")


def resolver(args):
    clave = json.loads((DIR / f"{args.nombre}_clave.json").read_text(encoding="utf-8"))
    veredictos = leer(DIR / f"{args.nombre}_veredictos.jsonl")
    cats_map = clave.get("categorias") or {}
    gana = Counter()
    pos_gana = Counter()
    puntos = {"x": Counter(), "y": Counter()}
    por_cat: dict[str, Counter] = defaultdict(Counter)
    turing = Counter()
    n = 0
    detalle = []

    for pid, v in veredictos.items():
        k = clave["clave"].get(pid)
        if not k:
            continue
        n += 1
        g = v.get("ganador")
        ganador_xy = k[g] if g in ("A", "B") else "empate"
        gana[ganador_xy] += 1
        if g in ("A", "B"):
            pos_gana[g] += 1
        cat = cats_map.get(pid, "otro")
        por_cat[cat][ganador_xy] += 1
        for lado in ("A", "B"):
            for crit, val in (v.get(f"puntajes_{lado}") or {}).items():
                puntos[k[lado]][crit] += float(val)
        ia_pick = v.get("cual_parece_ia")
        ia_xy = None
        if ia_pick in ("A", "B"):
            ia_xy = k[ia_pick]
            turing[f"señala_{ia_xy}_como_ia"] += 1
        elif ia_pick:
            ia_xy = "indistinguible"
            turing["indistinguible"] += 1
        item = {"id": pid, "categoria": cat, "ganador": ganador_xy, "motivo": v.get("motivo", "")}
        if ia_xy:
            item["cual_parece_ia"] = ia_xy
        detalle.append(item)

    medias = {lado: {c: round(t / n, 2) for c, t in puntos[lado].items()} for lado in ("x", "y")} if n else {"x": {}, "y": {}}
    vx, vy = gana["x"], gana["y"]
    decididos = vx + vy
    estad = {
        "decididos": decididos,
        "tasa_y_decididos_pct": round(100.0 * vy / decididos, 1) if decididos else None,
        "ic95_y_pct": _ic_wilson_95(vy, decididos),
        "p_binomial_dos_colas": _p_binomial_dos_colas(vy, decididos),
        "sesgo_posicion": {"gana_A": pos_gana["A"], "gana_B": pos_gana["B"]},
    }
    res: dict[str, Any] = {
        "nombre": args.nombre,
        "x": clave["x"],
        "y": clave["y"],
        "n": n,
        "victorias": dict(gana),
        "estadistica": estad,
        "medias": medias,
        "por_categoria": {c: dict(cnt) for c, cnt in sorted(por_cat.items())},
        "detalle": detalle,
    }
    if turing:
        # Convención para pista humano vs IA: x = humano, y = IA -> evasión Turing = juez NO señala a y como IA
        no_detecta_y = turing["señala_x_como_ia"] + turing["indistinguible"]
        res["turing"] = {
            **dict(turing),
            "evasion_y_pct": round(100.0 * no_detecta_y / max(n, 1), 1),
            "paridad_y_gana_o_empata_pct": round(100.0 * (vy + gana["empate"]) / max(n, 1), 1),
        }
    (DIR / f"{args.nombre}_resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "detalle"}, ensure_ascii=False, indent=1))


def consolidar(args):
    """Combina 2+ resultados ciegos independientes (distintas familias de jueces) sobre el mismo duelo."""
    docs = [json.loads((DIR / f"{nom}_resultado.json").read_text(encoding="utf-8")) for nom in args.nombres]
    por_juez = [{d["id"]: d["ganador"] for d in doc["detalle"]} for doc in docs]
    comunes = sorted(set.intersection(*(set(m.keys()) for m in por_juez)))
    total_vict = Counter()
    medias_acc = {"x": Counter(), "y": Counter()}
    por_cat: dict[str, Counter] = defaultdict(Counter)
    for doc in docs:
        for k, v in doc["victorias"].items():
            total_vict[k] += v
        for lado in ("x", "y"):
            for crit, val in doc["medias"].get(lado, {}).items():
                medias_acc[lado][crit] += val * doc["n"]
        for cat, cnt in (doc.get("por_categoria") or {}).items():
            for g, v in cnt.items():
                por_cat[cat][g] += v
    n_tot = sum(doc["n"] for doc in docs)
    medias = {lado: {c: round(v / max(n_tot, 1), 2) for c, v in medias_acc[lado].items()} for lado in ("x", "y")}

    acuerdo = None
    kappa = None
    if len(por_juez) == 2 and comunes:
        j1, j2 = por_juez
        iguales = sum(1 for pid in comunes if j1[pid] == j2[pid])
        p_o = iguales / len(comunes)
        etiquetas = ("x", "y", "empate")
        p_e = sum(
            (sum(1 for pid in comunes if j1[pid] == e) / len(comunes))
            * (sum(1 for pid in comunes if j2[pid] == e) / len(comunes))
            for e in etiquetas
        )
        acuerdo = round(100.0 * p_o, 1)
        kappa = round((p_o - p_e) / max(1.0 - p_e, 1e-9), 3)

    vy, vx = total_vict["y"], total_vict["x"]
    dec = vx + vy
    out = {
        "nombre": args.salida,
        "jueces": args.nombres,
        "n_casos_comunes": len(comunes),
        "n_juicios_totales": n_tot,
        "victorias_totales": dict(total_vict),
        "estadistica": {
            "decididos": dec,
            "tasa_y_decididos_pct": round(100.0 * vy / dec, 1) if dec else None,
            "ic95_y_pct": _ic_wilson_95(vy, dec),
            "p_binomial_dos_colas": _p_binomial_dos_colas(vy, dec),
            "acuerdo_entre_jueces_pct": acuerdo,
            "kappa_cohen": kappa,
        },
        "medias": medias,
        "por_categoria": {c: dict(cnt) for c, cnt in sorted(por_cat.items())},
    }
    (DIR / f"{args.salida}_resultado.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("preparar")
    p.add_argument("--x", required=True)
    p.add_argument("--y", required=True)
    p.add_argument("--nombre", required=True)
    p.add_argument("--semilla", type=int, default=2026)
    p.add_argument("--prompts", nargs="*", default=None)
    r = sub.add_parser("resolver")
    r.add_argument("--nombre", required=True)
    c = sub.add_parser("consolidar")
    c.add_argument("--nombres", nargs="+", required=True)
    c.add_argument("--salida", required=True)
    args = ap.parse_args()
    if args.cmd == "preparar":
        preparar(args)
    elif args.cmd == "resolver":
        resolver(args)
    else:
        consolidar(args)


if __name__ == "__main__":
    main()
