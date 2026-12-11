#!/usr/bin/env python3
"""Fusiona el adaptador LoRA sobre el modelo base y exporta una copia lista para oMLX."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys


def run_cmd(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modelo-base", type=Path, required=True, help="Modelo base o fusionado Etapa 1 (BF16)")
    parser.add_argument("--adaptador", type=Path, required=True, help="Carpeta con adapters.safetensors y adapter_config.json")
    parser.add_argument("--salida-bf16", type=Path, required=True, help="Destino del modelo fusionado BF16")
    parser.add_argument(
        "--omlx-destino",
        type=Path,
        default=None,
        help="Ruta opcional dentro de ~/.omlx/models/ para exportar versión cuantizada lista para oMLX",
    )
    parser.add_argument("--q-bits", type=int, default=8, choices=(4, 6, 8), help="Bits de cuantización para oMLX")
    parser.add_argument("--forzar", action="store_true", help="Sobrescribe destinos si existen")
    args = parser.parse_args()

    if args.salida_bf16.exists():
        if not args.forzar:
            sys.exit(f"Error: {args.salida_bf16} ya existe (usa --forzar para sobrescribir)")
        shutil.rmtree(args.salida_bf16)

    run_cmd(
        [
            sys.executable,
            "-m",
            "mlx_lm.fuse",
            "--model",
            str(args.modelo_base),
            "--adapter-path",
            str(args.adaptador),
            "--save-path",
            str(args.salida_bf16),
        ]
    )

    if args.omlx_destino is not None:
        if args.omlx_destino.exists():
            if not args.forzar:
                sys.exit(f"Error: {args.omlx_destino} ya existe (usa --forzar para sobrescribir)")
            shutil.rmtree(args.omlx_destino)
        args.omlx_destino.parent.mkdir(parents=True, exist_ok=True)
        run_cmd(
            [
                sys.executable,
                "-m",
                "mlx_lm.convert",
                "--hf-path",
                str(args.salida_bf16),
                "--mlx-path",
                str(args.omlx_destino),
                "-q",
                "--q-bits",
                str(args.q_bits),
            ]
        )
        print(f"Modelo listo para oMLX en: {args.omlx_destino}", flush=True)


if __name__ == "__main__":
    main()
