"""Limpia, deduplica y separa el corpus chileno."""
import argparse
import json
from pathlib import Path

from cadencia_cl.scrubber import procesar


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entrada", type=Path, default=Path("datos/crudo"))
    parser.add_argument("--salida", type=Path, default=Path("datos/limpio"))
    parser.add_argument("--min-palabras", type=int, default=140)
    parser.add_argument("--max-palabras", type=int, default=1200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--valid", type=float, default=.05)
    parser.add_argument("--test", type=float, default=.05)
    print(json.dumps(procesar(**vars(parser.parse_args())), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
