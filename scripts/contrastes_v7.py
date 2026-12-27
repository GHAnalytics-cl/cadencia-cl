"""Mide sensibilidad y falsas alarmas del revisor sin imponerle una lista de respuestas."""
import argparse
import json
import hashlib
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cadencia_cl.revisar_cli import _cargar_revisor


def evaluar(casos, rv):
    grupos = {}
    detalle = []
    ids = set()
    for c in casos:
        if c["id"] in ids or c["correcto"] == c["incorrecto"]:
            raise ValueError(f"Par duplicado o inválido: {c['id']}")
        ids.add(c["id"])
        fila = {"id": c["id"], "familia": c["familia"]}
        for etiqueta in ("correcto", "incorrecto"):
            r = rv.revisar(c[etiqueta], genero="reportaje_datos", pauta=c["pauta"])
            fila[etiqueta] = sorted({a["tipo"] for a in r["alertas_fidelidad"]})
        detalle.append(fila)
        for clave in ("total", c["familia"]):
            grupos.setdefault(clave, Counter()).update(
                pares=1, detectados=int(bool(fila["incorrecto"])),
                falsas_alarmas=int(bool(fila["correcto"])),
                discriminados=int(bool(fila["incorrecto"]) and not fila["correcto"]))
    if not detalle:
        raise ValueError("No hay pares")
    return {"version": rv.VERSION, "sha256_revisor": hashlib.sha256(Path(rv.__file__).read_bytes()).hexdigest(),
            "resumen": grupos, "filas": detalle}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path)
    parser.add_argument("--transferencia", action="store_true", help="Evaluar los pares externos en vez del desarrollo")
    args = parser.parse_args()
    base = ROOT / "datos/eval/skill"
    archivos = (["transferencia_v7_opus56.jsonl", "transferencia_v7_neon4.jsonl"] if args.transferencia
                else ["contrastes_v7.jsonl"])
    if args.salida and args.salida.resolve() in [(base / a).resolve() for a in archivos]:
        parser.error("La salida sobrescribiría los pares")
    casos = [json.loads(linea) for a in archivos for linea in (base / a).read_text(encoding="utf-8").splitlines()]
    informe = evaluar(casos, _cargar_revisor())
    informe["archivos"] = archivos
    if args.salida:
        args.salida.write_text(json.dumps(informe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(informe["resumen"], indent=2))
