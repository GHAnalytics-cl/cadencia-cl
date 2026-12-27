"""Prueba de lectura contra una fuente. Una sola variante de cada caso por lector.

Preparar genera dos lotes aislados y una clave que se guarda fuera de los lotes.
Resolver valida todas las decisiones y distingue errores de falsas alarmas.
"""
import argparse
import json
import random
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "datos/eval/skill"


def leer(path):
    filas = {}
    for linea in path.read_text(encoding="utf-8").splitlines():
        fila = json.loads(linea)
        if fila["id"] in filas:
            raise ValueError(f"ID repetido en {path}")
        filas[fila["id"]] = fila
    return filas


def guardar(path, filas):
    path.write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in filas), encoding="utf-8")


def preparar(destino, semilla):
    rng = random.Random(semilla)
    casos = [c for origen in ("opus56", "neon4")
             for c in leer(BASE / f"transferencia_v7_{origen}.jsonl").values()]
    if len({c["id"] for c in casos}) != 36:
        raise ValueError("Se requieren 36 pares distintos")
    destino.mkdir(parents=True, exist_ok=True)
    clave, lotes = [], [[], []]
    for c in casos:
        lado = rng.randrange(2)
        for i in range(2):
            pid = f"{rng.getrandbits(64):016x}"
            etiqueta = "incorrecto" if i == lado else "correcto"
            lotes[i].append({"id": pid, "fuente": c["pauta"], "texto": c[etiqueta]})
            clave.append({"id": pid, "par": c["id"], "familia": c["familia"], "variante": etiqueta, "lote": i})
    for i, lote in enumerate(lotes):
        rng.shuffle(lote)
        guardar(destino / f"lote-{i}.jsonl", lote)
    guardar(destino / "clave.jsonl", clave)


def resolver(destino):
    clave = leer(destino / "clave.jsonl")
    if len(clave) != 72:
        raise ValueError("Se requieren las dos variantes de los 36 pares")
    resultado = {}
    for i in range(2):
        respuestas = leer(destino / f"respuestas-{i}.jsonl")
        if respuestas.keys() != {k for k, v in clave.items() if v["lote"] == i}:
            raise ValueError(f"IDs incorrectos en lote {i}")
        for pid, r in respuestas.items():
            if type(r.get("alerta")) is not bool or not isinstance(r.get("motivo"), str) or not r["motivo"].strip():
                raise ValueError(f"{pid}: se requiere alerta booleana y motivo")
            c = clave[pid]
            par = resultado.setdefault(c["par"], {"familia": c["familia"]})
            par[c["variante"]] = {"alerta": r["alerta"], "motivo": r["motivo"]}
    grupos = {}
    for par in resultado.values():
        for grupo in ("total", par["familia"]):
            error, control = par["incorrecto"]["alerta"], par["correcto"]["alerta"]
            grupos.setdefault(grupo, Counter()).update(pares=1, detectados=int(error),
                falsas_alarmas=int(control), discriminados=int(error and not control))
    return {"resumen": grupos, "pares": resultado}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("accion", choices=["preparar", "resolver"])
    p.add_argument("directorio", type=Path)
    p.add_argument("--semilla", type=int, default=71227)
    args = p.parse_args()
    if args.accion == "preparar":
        preparar(args.directorio, args.semilla)
    else:
        print(json.dumps(resolver(args.directorio), ensure_ascii=False, indent=2))
