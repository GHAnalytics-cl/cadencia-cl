"""Entrypoint CLI `cadencia-revisar`: delega en el revisor determinista y soporta `--html`."""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path


def _cargar_script(nombre):
    candidatos = [
        Path(__file__).resolve().parents[2] / f"skills/escritura-chilena-humana/scripts/{nombre}.py",
        Path(__file__).resolve().parent / f"_{nombre}.py",
    ]
    for ruta in candidatos:
        if ruta.is_file():
            spec = importlib.util.spec_from_file_location(f"cadencia_{nombre}", ruta)
            assert spec and spec.loader
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise FileNotFoundError(f"No se encontró el script editorial {nombre}.py")


def _cargar_revisor():
    return _cargar_script("revisar")


def cotas_main():
    return _cargar_script("cotas").main()


def tasas_main():
    return _cargar_script("contraste_tasas").main()


def cotejo_main(argv=None):
    return _cargar_script("cotejo").main(argv)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--html", metavar="ARCHIVO", help="Guardar el informe visual de Studio en HTML.")
    opciones, filtrados = parser.parse_known_args(args)
    rv = _cargar_revisor()
    if "--help" in filtrados or "-h" in filtrados:
        parser.print_help()
    if opciones.html is None:
        return int(rv.main(filtrados))

    from cadencia_cl.studio_html import generar_html_informe

    def exportar(texto: str, resultado: dict, salida_json: bool) -> None:
        destino = Path(opciones.html).expanduser()
        try:
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(generar_html_informe(texto, resultado, rv), encoding="utf-8")
        except OSError as exc:
            parser.error(str(exc))
        if not salida_json:
            print(f"\nInforme visual HTML guardado en {destino}")

    return int(rv.main(filtrados, al_revisar=exportar))


if __name__ == "__main__":
    sys.exit(main())
