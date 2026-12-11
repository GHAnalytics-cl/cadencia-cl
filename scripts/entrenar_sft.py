"""Entrena una época SFT LoRA sobre Qwen3.5 BF16."""
import argparse
from pathlib import Path

from cadencia_cl.sft_mlx import entrenar_sft
from cadencia_cl.sft_mlx import cargar_config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/sft_qwen35_9b.yaml"))
    entrenar_sft(cargar_config(parser.parse_args().config))


if __name__ == "__main__":
    main()
