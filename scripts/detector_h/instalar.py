"""Instalar H en una carpeta privada del usuario en macOS Apple Silicon con uv."""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

ORIGEN = Path(__file__).resolve().parent
BASE = Path.home() / ".local/share/cadencia-cl"
REMOTOS = {
    "v9-gpt2-es": (
        "flax-community/gpt-2-spanish/resolve/69e8e9b8b05e76535a40c8010f5804bde808fed0",
        ["model.safetensors", "config.json", "tokenizer.json"],
    ),
    "v9-e5": (
        "intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3/onnx",
        ["model.onnx", "tokenizer.json"],
    ),
}
MUESTRA = " ".join(
    f"En la jornada {i} participaron familias de la comuna y dos estudiantes de la escuela rural."
    for i in range(1, 13)
)


def instalar(modelos, offline=False):
    if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        raise SystemExit("H requiere macOS Apple Silicon.")
    BASE.mkdir(parents=True, exist_ok=True)
    activo = BASE / "h-1"
    if activo.exists() and not activo.is_symlink():
        raise SystemExit(f"Se conserva el directorio ajeno {activo}")
    destino = Path(tempfile.mkdtemp(dir=BASE, prefix="motor-h-"))
    try:
        for nombre in ("motor.py", "proyecciones.json.gz", "requirements.txt"):
            shutil.copyfile(ORIGEN / nombre, destino / nombre)
        for carpeta, (url, nombres) in REMOTOS.items():
            (destino / carpeta).mkdir()
            for nombre in nombres:
                ruta = destino / carpeta / nombre
                if modelos is not None:
                    shutil.copyfile(modelos / carpeta / nombre, ruta)
                else:
                    with (
                        urllib.request.urlopen(
                            f"https://huggingface.co/{url}/{nombre}", timeout=120
                        ) as respuesta,
                        ruta.open("xb") as archivo,
                    ):
                        shutil.copyfileobj(respuesta, archivo)
        uv = ["uv", "--offline"] if offline else ["uv"]
        python = destino / "venv/bin/python"
        subprocess.run([*uv, "venv", "--python", "3.12", destino / "venv"], check=True)
        subprocess.run(
            [
                *uv,
                "pip",
                "install",
                "--python",
                python,
                "-r",
                destino / "requirements.txt",
            ],
            check=True,
        )
        # Motor verifica SHA-256 de todos los recursos antes de usarlos.
        p = subprocess.run(
            [python, "-I", "-B", destino / "motor.py"],
            env={
                **os.environ,
                "HF_HUB_OFFLINE": "1",
                "TOKENIZERS_PARALLELISM": "false",
                "VECLIB_MAXIMUM_THREADS": "2",
                "OMP_NUM_THREADS": "2",
                "OPENBLAS_NUM_THREADS": "2",
            },
            input=MUESTRA.encode(),
            stdout=subprocess.PIPE,
            check=True,
            timeout=90,
        )
        salida = json.loads(p.stdout)
        if type(salida) is not float or not math.isclose(
            salida, 2.9011729196819, rel_tol=0, abs_tol=1e-8
        ):
            raise ValueError("No se pudo verificar H")
        enlace = destino / "activar"
        enlace.symlink_to(destino, target_is_directory=True)
        enlace.replace(activo)
    except Exception:
        shutil.rmtree(destino)
        raise
    print(f"Detector H verificado en {destino}. Margen de control {salida:.10f}")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    fuente = parser.add_mutually_exclusive_group(required=True)
    fuente.add_argument(
        "--modelos", type=Path, help="Directorio local con v9-gpt2-es y v9-e5"
    )
    fuente.add_argument(
        "--descargar", action="store_true", help="Obtener los dos modelos públicos"
    )
    parser.add_argument(
        "--offline", action="store_true", help="Usar solo dependencias locales de uv"
    )
    a = parser.parse_args()
    if a.descargar and a.offline:
        parser.error("--offline requiere --modelos")
    instalar(a.modelos, a.offline)
