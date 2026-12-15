"""Entrypoint CLI `cadencia-revisar`: delega en el revisor determinista de la Skill."""

from __future__ import annotations

import importlib.util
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
    rv = _cargar_revisor()
    return int(rv.main(argv))


if __name__ == "__main__":
    sys.exit(main())
