"""Entrena LoRA DPO en MLX con log-probabilidades precomputadas."""
import argparse
from pathlib import Path

from cadencia_cl.dpo_mlx import entrenar_dpo
from cadencia_cl.sft_mlx import cargar_config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/dpo_qwen35_9b.yaml"))
    entrenar_dpo(cargar_config(parser.parse_args().config))


if __name__ == "__main__":
    main()
