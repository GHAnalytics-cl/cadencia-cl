#!/usr/bin/env python3
"""CLI para recolectar corpus chileno pre-IA (2015-2024) en datos/crudo/."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from cadencia_cl.recolector import FUENTES_CHILE, recolectar_todas


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path, default=Path("datos/crudo"))
    parser.add_argument(
        "--manifiesto",
        type=Path,
        default=Path("datos/manifiesto_recoleccion.json"),
    )
    parser.add_argument(
        "--fuentes",
        nargs="*",
        default=None,
        choices=[f.nombre for f in FUENTES_CHILE],
        help="Subconjunto de fuentes a recolectar (por defecto todas).",
    )
    parser.add_argument(
        "--escala",
        type=float,
        default=1.0,
        help="Factor sobre las cuotas base (1.0 ≈ 23.400 artículos crudos).",
    )
    parser.add_argument("--concurrencia-fuentes", type=int, default=6)
    parser.add_argument("--concurrencia-html", type=int, default=8)
    args = parser.parse_args()

    resumenes = asyncio.run(
        recolectar_todas(
            out_dir=args.salida,
            fuentes_nombres=args.fuentes,
            escala=args.escala,
            concurrencia_fuentes=args.concurrencia_fuentes,
            concurrencia_html=args.concurrencia_html,
        )
    )

    total = sum(r["total_en_disco"] for r in resumenes)
    args.manifiesto.parent.mkdir(parents=True, exist_ok=True)
    args.manifiesto.write_text(
        json.dumps({"total_crudo": total, "fuentes": resumenes}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\nRecolección finalizada: {total} documentos crudos en {args.salida}")


if __name__ == "__main__":
    main()
