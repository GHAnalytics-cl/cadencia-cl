"""Fast-DetectGPT analítico (Bao et al., 2024) con MLX, como detector externo e independiente.

Criterio de curvatura condicional con el mismo modelo para muestrear y puntuar::

    d(x) = (sum_t log p(x_t) - sum_t E_p[log p]) / sqrt(sum_t Var_p[log p])

Valores altos = más "predecible" para el modelo = más probable que sea de máquina. No se
entrena con nuestros datos ni comparte rasgos con ``revisar.py``: sirve para comprobar que
una mejora de la Skill no es solo sobreajuste a nuestro propio revisor.

Uso::

    uv run python scripts/fast_detectgpt.py --entrada datos/eval/skill/X/salidas.jsonl --campo output
    uv run python scripts/fast_detectgpt.py --humanos datos/limpio/test.jsonl --n 150
"""

from __future__ import annotations

import argparse
import json
import sys
import math
import statistics
from pathlib import Path

import mlx.core as mx
from mlx_lm import load

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from cadencia_cl.rutas import modelo_publicable  # noqa: E402

ESCORER_DEFECTO = "LiquidAI/LFM2.5-8B-A1B-MLX-8bit"


def puntuar(modelo, tok, texto: str, max_tokens: int = 512) -> float | None:
    ids = tok.encode(texto)
    if hasattr(tok, "bos_token_id") and tok.bos_token_id is not None and (not ids or ids[0] != tok.bos_token_id):
        ids = [tok.bos_token_id] + ids
    ids = ids[: max_tokens + 1]
    if len(ids) < 40:
        return None
    x = mx.array(ids)[None]
    logits = modelo(x[:, :-1]).astype(mx.float32)
    lp = logits - mx.logsumexp(logits, axis=-1, keepdims=True)
    obj = x[:, 1:]
    ll = mx.take_along_axis(lp, obj[..., None], axis=-1).squeeze(-1)
    p = mx.exp(lp)
    media = (p * lp).sum(-1)
    var = (p * lp * lp).sum(-1) - media * media
    d = (ll.sum() - media.sum()) / mx.sqrt(var.sum())
    mx.eval(d)
    return float(d.item())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", nargs="*", default=[])
    ap.add_argument("--campo", default="output")
    ap.add_argument("--humanos", default=None)
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--modelo", default=ESCORER_DEFECTO)
    ap.add_argument("--salida", default="docs/fast-detectgpt-skill-v2.json")
    args = ap.parse_args()

    modelo, tok = load(args.modelo)
    resultados = {}
    ruta_salida = Path(args.salida)
    if ruta_salida.exists():
        resultados = json.loads(ruta_salida.read_text(encoding="utf-8")).get("fuentes", {})

    def correr(nombre, textos):
        vals = [v for v in (puntuar(modelo, tok, t) for t in textos) if v is not None]
        resultados[nombre] = {"n": len(vals), "media": round(statistics.fmean(vals), 3),
                              "mediana": round(statistics.median(vals), 3), "valores": [round(v, 3) for v in vals]}
        print(f"{nombre:40s} n={len(vals):4d} media={resultados[nombre]['media']:+.3f} mediana={resultados[nombre]['mediana']:+.3f}",
              flush=True)

    if args.humanos:
        filas = [json.loads(x) for x in open(args.humanos, encoding="utf-8")]
        textos = [f["texto"] for f in filas if len(f["texto"].split()) >= 150][: args.n]
        correr("humano:" + Path(args.humanos).stem, textos)
    for ruta in args.entrada:
        filas = [json.loads(x) for x in open(ruta, encoding="utf-8") if x.strip()]
        textos = [f.get(args.campo) or f.get("texto") or "" for f in filas]
        textos = [t for t in textos if len(t.split()) >= 60 and not t.lstrip().startswith("{")]
        correr(Path(ruta).parent.name, textos)

    hum = [v for k, r in resultados.items() if k.startswith("humano:") for v in r["valores"]]
    umbral = None
    if hum:
        orden = sorted(hum)
        umbral = orden[int(0.9 * (len(orden) - 1))]
        for r in resultados.values():
            r["pasa_p90_humano_pct"] = round(100 * sum(v <= umbral for v in r["valores"]) / max(len(r["valores"]), 1), 1)
    ruta_salida.write_text(json.dumps({"scorer": modelo_publicable(args.modelo, RAIZ), "umbral_p90_humano": umbral, "fuentes": resultados},
                                      ensure_ascii=False, indent=1), encoding="utf-8")
    if umbral is not None:
        print(f"umbral p90 humano = {umbral:+.3f}")
        for k, r in resultados.items():
            print(f"  {k:40s} pasa p90 humano: {r['pasa_p90_humano_pct']:5.1f}%")


if __name__ == "__main__":
    main()
