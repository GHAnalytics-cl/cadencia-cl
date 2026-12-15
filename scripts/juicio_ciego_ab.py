"""Juicio ciego A/B entre dos versiones de la Skill (mismas pautas, mismo modelo generador).

preparar: baraja el orden A/B por caso con semilla fija, escribe el paquete para el juez
          (sin etiquetas) y la clave secreta aparte.
resolver: cruza los veredictos del juez con la clave y resume victorias y puntajes.

Uso::

    uv run python scripts/juicio_ciego_ab.py preparar --x datos/eval/skill/neon4-v11/salidas.jsonl \
        --y datos/eval/skill/neon4-v2/salidas.jsonl --nombre neon4
    uv run python scripts/juicio_ciego_ab.py resolver --nombre neon4
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIR = RAIZ / "datos/eval/skill/juicio"


def leer(ruta):
    return {d["id"]: d for d in (json.loads(x) for x in open(ruta, encoding="utf-8") if x.strip())}


def preparar(args):
    DIR.mkdir(parents=True, exist_ok=True)
    prompts = {}
    for r in ("datos/eval/ood_prompts.jsonl", "datos/eval/chat_prompts.jsonl", "datos/eval/profesional_prompts.jsonl"):
        if (RAIZ / r).is_file():
            prompts.update(leer(RAIZ / r))
    x, y = leer(args.x), leer(args.y)
    rng = random.Random(args.semilla)
    paquete, clave = [], {}
    for pid in sorted(set(x) & set(y) & set(prompts)):
        a_es_x = rng.random() < 0.5
        ta, tb = (x[pid]["output"], y[pid]["output"]) if a_es_x else (y[pid]["output"], x[pid]["output"])
        paquete.append({"id": pid, "encargo_system": prompts[pid]["system"], "encargo_user": prompts[pid]["user"],
                        "A": ta, "B": tb})
        clave[pid] = {"A": "x" if a_es_x else "y", "B": "y" if a_es_x else "x"}
    with (DIR / f"{args.nombre}_paquete.jsonl").open("w", encoding="utf-8") as f:
        for p in paquete:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    (DIR / f"{args.nombre}_clave.json").write_text(
        json.dumps({"x": str(args.x), "y": str(args.y), "clave": clave}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(paquete)} casos -> {DIR / (args.nombre + '_paquete.jsonl')}")


def resolver(args):
    clave = json.loads((DIR / f"{args.nombre}_clave.json").read_text(encoding="utf-8"))
    veredictos = leer(DIR / f"{args.nombre}_veredictos.jsonl")
    gana = Counter()
    puntos = {"x": Counter(), "y": Counter()}
    n = 0
    detalle = []
    for pid, v in veredictos.items():
        k = clave["clave"].get(pid)
        if not k:
            continue
        n += 1
        g = v.get("ganador")
        gana[k[g] if g in ("A", "B") else "empate"] += 1
        for lado in ("A", "B"):
            for crit, val in (v.get(f"puntajes_{lado}") or {}).items():
                puntos[k[lado]][crit] += float(val)
        detalle.append({"id": pid, "ganador": k[g] if g in ("A", "B") else "empate", "motivo": v.get("motivo", "")})
    medias = {lado: {c: round(t / n, 2) for c, t in puntos[lado].items()} for lado in ("x", "y")}
    res = {"nombre": args.nombre, "x": clave["x"], "y": clave["y"], "n": n, "victorias": dict(gana), "medias": medias,
           "detalle": detalle}
    (DIR / f"{args.nombre}_resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "detalle"}, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("preparar")
    p.add_argument("--x", required=True)
    p.add_argument("--y", required=True)
    p.add_argument("--nombre", required=True)
    p.add_argument("--semilla", type=int, default=2026)
    r = sub.add_parser("resolver")
    r.add_argument("--nombre", required=True)
    args = ap.parse_args()
    preparar(args) if args.cmd == "preparar" else resolver(args)


if __name__ == "__main__":
    main()
