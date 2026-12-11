"""DPO contrastivo LoRA con referencia inmutable precomputada en MLX."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import random
from tempfile import TemporaryDirectory

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten, tree_map
from mlx_lm.tuner.datasets import ChatDataset
from mlx_lm.tuner.trainer import grad_checkpoint
from mlx_lm.tuner.utils import build_schedule, linear_to_lora_layers
from mlx_lm.utils import save_config

from .gated_delta_chunk import activar_gated_delta_chunk
from .sft_mlx import (Registro, batch_tokens, cargar_bf16, config_schedule, leer_filas,
                      logps_respuesta, secuencia_respuesta)


def huella_modelo(modelo):
    """Identifica por contenido los pesos, el config y la plantilla local de π_ref."""
    directorio = Path(modelo)
    pesos = sorted(directorio.glob("*.safetensors"))
    if not pesos:
        raise ValueError(f"Sin pesos de referencia en {modelo}")
    archivos = pesos + sorted(directorio.glob("*.json")) + sorted(directorio.glob("*.jinja"))
    h = hashlib.sha256()
    for path in archivos:
        h.update(path.name.encode() + b"\0")
        with path.open("rb") as f:
            h.update(hashlib.file_digest(f, "sha256").digest())
    return h.hexdigest()


def dpo_loss(pi_w, pi_l, ref_w, ref_l, len_w, beta=.1, rpo_alpha=.05):
    margen = beta * ((pi_w - ref_w) - (pi_l - ref_l))
    contraste = mx.logaddexp(0.0, -margen)
    total = contraste - rpo_alpha * pi_w / len_w
    return total.mean()


@dataclass
class Par:
    chosen: tuple
    rejected: tuple
    ref_w: float = 0.
    ref_l: float = 0.

    def huella(self):
        return hashlib.sha256(json.dumps([self.chosen, self.rejected],
                                         separators=(",", ":")).encode()).hexdigest()


def tokenizar_par(tok, row, limite):
    if not isinstance(row.get("id"), (str, int)) or str(row["id"]).strip() == "":
        raise ValueError("Par DPO sin id")
    if row.get("source_type") not in {"on_policy", "sloppy", "constraint"}:
        raise ValueError(f"source_type inválido: {row['id']}")
    prompt = row["messages"]
    if not prompt or prompt[-1]["role"] != "user":
        raise ValueError(f"Prompt sin turno final de usuario: {row['id']}")
    if row["chosen"] == row["rejected"]:
        raise ValueError(f"Par idéntico: {row['id']}")
    seqs = []
    ds = ChatDataset([], tok, mask_prompt=True)
    for k in ("chosen", "rejected"):
        messages = [*prompt, {"role": "assistant", "content": row[k]}]
        seqs.append(secuencia_respuesta(ds, {"id": row["id"], "messages": messages}, limite))
    return Par(*seqs)


def _batch(pares):
    return batch_tokens([p.chosen for p in pares] + [p.rejected for p in pares])


def _leer_splits(directorio):
    splits = {s: leer_filas(Path(directorio) / f"{s}.jsonl") for s in ("train", "valid")}
    def conjuntos(rows):
        return ({str(row["id"]) for row in rows},
                {json.dumps(row["messages"], ensure_ascii=False, sort_keys=True) for row in rows},
                {row["chosen"] for row in rows})
    if any(a & b for a, b in zip(conjuntos(splits["train"]), conjuntos(splits["valid"]))):
        raise ValueError("Solapamiento de id, prompt o texto elegido entre train y valid")
    for s, rows in splits.items():
        if len({str(r["id"]) for r in rows}) != len(rows):
            raise ValueError(f"Id DPO duplicado en {s}")
    return splits


def precomputar(config):
    out = Path(config["reference_data"])
    if out.exists():
        raise FileExistsError(out)
    splits = _leer_splits(config["data"])
    batch_size = config["batch_size"]
    if batch_size < 1:
        raise ValueError("batch_size debe ser positivo")
    ref_id = huella_modelo(config["model"])
    model, tok = cargar_bf16(config["model"])
    model.eval()
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        staged = Path(tmp) / "referencia"
        staged.mkdir()
        for s, rows in splits.items():
            with (staged / f"{s}.jsonl").open("w", encoding="utf-8") as f:
                for i in range(0, len(rows), batch_size):
                    lote = rows[i:i+batch_size]
                    pares = [tokenizar_par(tok, row, config["max_seq_length"]) for row in lote]
                    logp, counts = logps_respuesta(model, *_batch(pares))
                    scores, lengths = logp.tolist(), counts.tolist()
                    for j, (row, par) in enumerate(zip(lote, pares)):
                        outrow = dict(row, ref_model_sha256=ref_id, ref_tokens_sha256=par.huella())
                        for k, n in (("chosen", j), ("rejected", j+len(lote))):
                            outrow[f"ref_{k}_logp"] = scores[n]
                            outrow[f"ref_{k}_tokens"] = lengths[n]
                            outrow[f"ref_{k}_logp_mean"] = scores[n] / lengths[n]
                        print(json.dumps(outrow, ensure_ascii=False, allow_nan=False), file=f)
                    if (i // batch_size + 1) % 8 == 0:
                        mx.clear_cache()
                    if (i // batch_size + 1) % 50 == 0 or i + batch_size >= len(rows):
                        print(f"[precomputar:{s}] {min(i+batch_size, len(rows))}/{len(rows)}", flush=True)
        staged.rename(out)


def _cargar_cache(row, tok, cfg, ref_id):
    par = tokenizar_par(tok, row, cfg["max_seq_length"])
    if row["ref_model_sha256"] != ref_id or row["ref_tokens_sha256"] != par.huella():
        raise ValueError(f"Referencia obsoleta (modelo o tokens): {row['id']}")
    for k in ("chosen", "rejected"):
        total = row[f"ref_{k}_logp"]
        seq, offset = getattr(par, k)
        n = len(seq)-offset
        if (not math.isfinite(total) or total > 0 or n != row[f"ref_{k}_tokens"] or
                not math.isclose(total/n, row[f"ref_{k}_logp_mean"], rel_tol=1e-6)):
            raise ValueError(f"Log-probabilidad de referencia inválida: {row['id']}")
    par.ref_w, par.ref_l = row["ref_chosen_logp"], row["ref_rejected_logp"]
    return par


METRICAS_DPO = ("loss", "loss_dpo", "reward_accuracy_pct", "margen",
                "chosen_logp_delta", "rejected_logp_delta")


def _objetivo(model, tokens, limites, ref_w, ref_l, beta, alpha):
    lp, lengths = logps_respuesta(model, tokens, limites)
    pi_w, pi_l = mx.split(lp, 2)
    n = lengths[:pi_w.size]
    delta_w, delta_l = pi_w - ref_w, pi_l - ref_l
    margen = beta * (delta_w - delta_l)
    loss = dpo_loss(pi_w, pi_l, ref_w, ref_l, n, beta, alpha)
    metricas = mx.stack([loss, mx.logaddexp(0., -margen).mean(),
                         100 * (margen > 0).mean(), margen.mean(), delta_w.mean(), delta_l.mean()])
    return loss, metricas


def _args(pares, cfg):
    return (*_batch(pares), mx.array([p.ref_w for p in pares]), mx.array([p.ref_l for p in pares]),
            cfg["beta"], cfg["rpo_alpha"])


def _datos_metricas(vec):
    vals = vec.tolist()
    if not all(math.isfinite(v) for v in vals):
        raise FloatingPointError("Métrica DPO no finita")
    return dict(zip(METRICAS_DPO, vals, strict=True))


def evaluar(model, valid, cfg):
    model.eval()
    suma = mx.zeros((len(METRICAS_DPO),))
    for i in range(0, len(valid), cfg["batch_size"]):
        lote = valid[i:i+cfg["batch_size"]]
        _, vals = _objetivo(model, *_args(lote, cfg))
        suma += len(lote) * vals
        mx.eval(suma)
        if (i // cfg["batch_size"] + 1) % 8 == 0:
            mx.clear_cache()
    model.train()
    return _datos_metricas(suma / len(valid))


def guardar_adaptador(model, out, step):
    """Mismo árbol de pesos y nombre canónico que mlx_lm.tuner.trainer."""
    out = Path(out)
    weights = dict(tree_flatten(model.trainable_parameters()))
    if not weights or any(k.rsplit(".", 1)[-1] not in {"lora_a", "lora_b"} for k in weights):
        raise ValueError("Solo se pueden guardar matrices LoRA")
    ckpt = out / f"{step:07d}_adapters.safetensors"
    with TemporaryDirectory(dir=out) as tmp:
        archivo = Path(tmp) / "adapters.safetensors"
        mx.save_safetensors(str(archivo), weights)
        archivo.replace(ckpt)
        archivo.hardlink_to(ckpt)
        archivo.replace(out / "adapters.safetensors")


def entrenar_dpo(cfg):
    activar_gated_delta_chunk()
    if min(cfg[k] for k in ("batch_size", "grad_accumulation_steps", "epochs",
                            "steps_per_eval", "save_every")) < 1:
        raise ValueError("Lote, acumulación, épocas e intervalos deben ser positivos")
    if cfg["beta"] <= 0 or cfg["rpo_alpha"] < 0 or cfg["max_grad_norm"] <= 0:
        raise ValueError("Coeficientes DPO inválidos")
    splits = _leer_splits(cfg["reference_data"])
    ref_id = huella_modelo(cfg["model"])
    model, tok = cargar_bf16(cfg["model"])
    data = {s: [_cargar_cache(row, tok, cfg, ref_id) for row in rows] for s, rows in splits.items()}
    del splits
    rng = random.Random(cfg["seed"])
    mx.random.seed(cfg["seed"])
    model.freeze()
    linear_to_lora_layers(model, cfg["num_layers"], cfg["lora_parameters"])
    if cfg.get("grad_checkpoint"):
        grad_checkpoint(model.layers[0])
    model.train()
    micro = cfg["batch_size"]
    efectivo = micro * cfg["grad_accumulation_steps"]
    updates = math.ceil(len(data["train"])/efectivo) * cfg["epochs"]
    opt = optim.AdamW(learning_rate=build_schedule(config_schedule(cfg["learning_rate"], updates,
                                                                    cfg["warmup_ratio"])),
                      weight_decay=cfg.get("weight_decay", 0.),
                      bias_correction=cfg.get("bias_correction", True))
    grad_fn = nn.value_and_grad(model, _objetivo)
    out = Path(cfg["adapter_path"])
    out.mkdir(parents=True, exist_ok=False)
    save_config(dict(cfg, fine_tune_type="lora", ref_model_sha256=ref_id), out / "adapter_config.json")
    step = 0
    with (out / "metricas_dpo.jsonl").open("x") as f:
        log = Registro(f)
        log.log("valid", dict(step=0, **evaluar(model, data["valid"], cfg)))
        for epoch in range(1, cfg["epochs"]+1):
            rng.shuffle(data["train"])
            for i in range(0, len(data["train"]), efectivo):
                step += 1
                grupo = data["train"][i:i+efectivo]
                acumulado = None
                stats = mx.zeros((len(METRICAS_DPO),))
                for j in range(0, len(grupo), micro):
                    lote = grupo[j:j+micro]
                    (_, vals), grads = grad_fn(model, *_args(lote, cfg))
                    peso = len(lote) / len(grupo)
                    grads = tree_map(lambda g: g * peso, grads)
                    acumulado = grads if acumulado is None else tree_map(mx.add, acumulado, grads)
                    stats += vals * peso
                    mx.eval(acumulado, stats)
                metrics = _datos_metricas(stats)
                grads, norm = optim.clip_grad_norm(acumulado, cfg["max_grad_norm"])
                norma = norm.item()
                if not math.isfinite(norma):
                    raise FloatingPointError(f"Gradiente no finito en paso {step}")
                opt.update(model, grads)
                mx.eval(model.trainable_parameters(), opt.state)
                mx.clear_cache()
                lr = opt.learning_rate.item()
                row_train = dict(step=step, epoch=epoch, pares=len(grupo), lr=lr, grad_norm=norma, **metrics)
                log.log("train", row_train)
                print(
                    f"[dpo] step={step}/{updates} loss={metrics['loss']:.4f} "
                    f"acc={metrics['reward_accuracy_pct']:.1f}% margin={metrics['margen']:.4f} grad={norma:.2f}",
                    flush=True,
                )
                if step % cfg["steps_per_eval"] == 0 or step == updates:
                    v_res = evaluar(model, data["valid"], cfg)
                    mx.clear_cache()
                    log.log("valid", dict(step=step, **v_res))
                    print(
                        f"[dpo:valid] step={step} loss={v_res['loss']:.4f} "
                        f"acc={v_res['reward_accuracy_pct']:.1f}% margin={v_res['margen']:.4f} "
                        f"chosen_delta={v_res['chosen_logp_delta']:.2f} rejected_delta={v_res['rejected_logp_delta']:.2f}",
                        flush=True,
                    )
                if step % cfg["save_every"] == 0 or step == updates:
                    guardar_adaptador(model, out, step)
