"""Entrypoint CLI `cadencia-revisar`: delega en el revisor determinista y soporta `--html`."""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path


def _cargar_revisor():
    candidatos = [
        Path(__file__).resolve().parents[2] / "skills/escritura-chilena-humana/scripts/revisar.py",
        Path(__file__).resolve().parent / "_revisar.py",
    ]
    for ruta in candidatos:
        if ruta.is_file():
            spec = importlib.util.spec_from_file_location("cadencia_revisar", ruta)
            assert spec and spec.loader
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise FileNotFoundError("No se encontró skills/escritura-chilena-humana/scripts/revisar.py")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    html_salida: str | None = None
    filtrados: list[str] = []
    i = 0
    while i < len(args):
        if args[i] == "--html" and i + 1 < len(args):
            html_salida = args[i + 1]
            i += 2
        elif args[i].startswith("--html="):
            html_salida = args[i].split("=", 1)[1]
            i += 1
        else:
            filtrados.append(args[i])
            i += 1

    rv = _cargar_revisor()
    if html_salida is None:
        return int(rv.main(filtrados))

    import argparse
    import json

    p = argparse.ArgumentParser(description="Revisor determinista de prosa en español de Chile (con salida HTML).")
    p.add_argument("archivo")
    p.add_argument("--genero", default="auto",
                   choices=["auto", "noticia", "columna", "editorial", "reportaje", "correo", "reescritura", "chat", "linkedin", "minuta", "comunicado"])
    p.add_argument("--palabras", type=int)
    p.add_argument("--min", type=int, dest="minimo")
    p.add_argument("--max", type=int, dest="maximo")
    p.add_argument("--pauta")
    p.add_argument("--formato", choices=["prosa", "json"], default="prosa")
    p.add_argument("--permitir-markdown", action="store_true")
    p.add_argument("--umbral", type=int)
    p.add_argument("--json", action="store_true")
    p.add_argument("--detalle", action="store_true")
    a = p.parse_args(filtrados)
    texto = sys.stdin.read() if a.archivo == "-" else Path(a.archivo).read_text(encoding="utf-8")
    minimo, maximo = a.minimo, a.maximo
    if a.palabras:
        minimo = minimo or int(a.palabras * 0.9)
        maximo = maximo or int(math.ceil(a.palabras * 1.1))
    pauta = Path(a.pauta).read_text(encoding="utf-8") if a.pauta else None
    r = rv.revisar(
        texto, genero=a.genero, min_palabras=minimo, max_palabras=maximo, pauta=pauta,
        permitir_markdown=a.permitir_markdown, formato=a.formato if a.formato == "json" else None, umbral=a.umbral,
    )
    from cadencia_cl.studio_html import generar_html_informe

    destino = Path(html_salida).expanduser()
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(generar_html_informe(texto, r, rv), encoding="utf-8")
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        rv._imprimir(r, a.detalle)
        print(f"\nInforme visual HTML guardado en: {destino}")
    return 0 if r["veredicto"] == "APROBADO" else 1


if __name__ == "__main__":
    sys.exit(main())
