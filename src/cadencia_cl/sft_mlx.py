"""Entrenamiento de texto sobre pesos BF16 con la plantilla nativa de Qwen."""
from __future__ import annotations

from functools import partial
import json
import math
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import mlx.core as mx
import mlx.nn as nn
from mlx_lm import load, lora
from mlx_lm.tuner.datasets import ChatDataset
from mlx.utils import tree_flatten
import numpy as np
import yaml

from .gated_delta_chunk import activar_gated_delta_chunk


def cargar_config(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def leer_filas(path):
    with Path(path).open(encoding="utf-8") as f:
        filas = [json.loads(linea) for linea in f if linea.strip()]
    if not filas:
        raise ValueError(f"Partición vacía: {path}")
    return filas


def sin_razonamiento(tok):
    tok.apply_chat_template = partial(tok.apply_chat_template, enable_thinking=False)
    return tok


def cargar_bf16(path):
    if not Path(path).is_dir():
        raise FileNotFoundError(f"Se requiere el modelo local BF16 en {path}")
    model, tok = load(str(path))
    matrices = [(k, w.dtype) for k, w in tree_flatten(model.parameters())
                if w.ndim == 2 and k.endswith(".weight")]
    if not matrices or any(dtype != mx.bfloat16 for _, dtype in matrices):
        raise ValueError("El modelo debe tener matrices BF16 nativas")
    return model, sin_razonamiento(tok)


def secuencia_respuesta(dataset, row, limite):
    """Contrasta ChatDataset con el prefijo de inferencia y termina exactamente en EOS."""
    messages = row["messages"]
    if not messages or messages[-1]["role"] != "assistant" or not messages[-1]["content"].strip():
        raise ValueError("Se requiere una respuesta assistant no vacía")
    ids, offset = dataset.process(row)
    tok = dataset.tokenizer
    prefijo = tok.apply_chat_template(messages[:-1], tools=row.get("tools"),
                                      add_generation_prompt=True, return_dict=False)
    if offset != len(prefijo) or ids[:offset] != prefijo:
        raise ValueError(f"Offset de prompt desalineado: {row.get('id', '?')}")
    try:
        fin = ids.index(tok.eos_token_id, offset)
    except ValueError:
        raise ValueError("Falta EOS en la respuesta") from None
    if tok.decode(ids[offset:fin], skip_special_tokens=False) != messages[-1]["content"]:
        raise ValueError(f"El primer token o el contenido de respuesta no coincide: {row.get('id', '?')}")
    if fin + 1 > limite:
        raise ValueError(f"Secuencia de {fin+1} tokens excede {limite}: {row.get('id', '?')}")
    return ids[:fin + 1], offset


def batch_tokens(secuencias, pad=0):
    padded = np.full((len(secuencias), max(len(ids) for ids, _ in secuencias)), pad, dtype=np.int32)
    limites = []
    for i, (ids, inicio) in enumerate(secuencias):
        padded[i, :len(ids)] = ids
        limites.append((inicio, len(ids)))
    return mx.array(padded), mx.array(limites)


def logps_respuesta(model, tokens, limites):
    targets = tokens[:, 1:]
    pos = mx.arange(1, tokens.shape[1])
    mask = (pos >= limites[:, :1]) & (pos < limites[:, 1:])
    logits = model(tokens[:, :-1])
    ce = nn.losses.cross_entropy(logits.astype(mx.float32), targets)
    return -mx.where(mask, ce, 0).sum(axis=1), mask.sum(axis=1)


def config_schedule(lr, updates, warmup_ratio):
    if updates < 1 or not 0 <= warmup_ratio < 1 or lr <= 0:
        raise ValueError("Programa de aprendizaje inválido")
    warmup = min(int(updates * warmup_ratio), updates - 1)
    return dict(name="cosine_decay", arguments=[lr, max(1, updates-warmup-1), lr*.1],
                warmup=warmup, warmup_init=lr*.1)


class Registro:
    def __init__(self, archivo):
        self.archivo = archivo

    def log(self, tipo, datos):
        print(json.dumps({"tipo": tipo, **datos}, allow_nan=False), file=self.archivo, flush=True)

    def on_train_loss_report(self, info):
        self.log("train", info)

    def on_val_loss_report(self, info):
        self.log("valid", info)


class Tokens:
    """CacheDataset de MLX llama process() sobre cada elemento la primera vez."""
    def __init__(self, seqs):
        self.seqs = seqs

    def __len__(self):
        return len(self.seqs)

    def __getitem__(self, i):
        return self.seqs[i]

    @staticmethod
    def process(seq):
        return seq


def iterador_sft(dataset, batch_size, max_seq_length, *, loop=False, comm_group=None, accum=1):
    if comm_group is not None and comm_group.size() != 1:
        raise ValueError("Este iterador requiere un solo host MLX")
    indices = np.random.permutation(len(dataset)) if loop else range(len(dataset))
    grupo = batch_size * (accum if loop else 1)
    for base in range(0, len(indices), grupo):
        filas = [dataset[i] for i in indices[base:base+grupo]]
        nt = sum(len(ids)-offset for ids, offset in filas)
        for i in range(accum if loop else 1):
            micro = filas[i*batch_size:(i+1)*batch_size]
            # MLX aplica update cada accum micros. El relleno de la última ventana
            # tiene gradiente cero; las filas reales contribuyen una sola vez.
            if not micro:
                micro = [([0, 0], 2)]
            tokens, limites = batch_tokens(micro)
            yield tokens, limites, mx.array(accum / nt if loop else 1 / nt)


def perdida_sft(model, tokens, limites, escala):
    lp, cantidad = logps_respuesta(model, tokens, limites)
    return -lp.sum() * escala, cantidad.sum()


def entrenar_sft(config):
    activar_gated_delta_chunk()
    args = SimpleNamespace(**(lora.CONFIG_DEFAULTS | config))
    opt_name = str(args.optimizer).lower()
    if opt_name in ("adam", "adamw"):
        opt_cfg = {k: dict(v) for k, v in (args.optimizer_config or {}).items()}
        opt_cfg.setdefault(opt_name, {}).setdefault("bias_correction", True)
        args.optimizer_config = opt_cfg
    if not args.mask_prompt or args.fine_tune_type != "lora" or args.epochs != 1:
        raise ValueError("SFT requiere mask_prompt, LoRA y una época")
    if min(args.batch_size, args.grad_accumulation_steps) < 1:
        raise ValueError("El lote y la acumulación deben ser positivos")
    raw = {s: leer_filas(Path(args.data) / f"{s}.jsonl") for s in ("train", "valid")}
    model, tok = cargar_bf16(args.model)
    sets = {}
    for split, filas in raw.items():
        chat = ChatDataset(filas, tok, mask_prompt=True)
        # Comprueba también las filas posteriores a las tres de muestra, antes del primer update.
        sets[split] = Tokens([secuencia_respuesta(chat, row, args.max_seq_length) for row in filas])
    if len(sets["train"]) < 3:
        raise ValueError("Se requieren tres muestras de train para comprobar el offset")
    updates = math.ceil(len(sets["train"]) / (args.batch_size * args.grad_accumulation_steps))
    args.iters = updates * args.grad_accumulation_steps
    args.lr_schedule = config_schedule(args.learning_rate, updates, args.warmup_ratio)
    np.random.seed(args.seed)
    out = Path(args.adapter_path)
    out.mkdir(parents=True, exist_ok=False)
    # train_model no expone los hooks loss/iterate_batches del trainer subyacente.
    trainer = partial(lora.train, loss=perdida_sft,
                      iterate_batches=partial(iterador_sft, accum=args.grad_accumulation_steps))
    with (out / "metricas_sft.jsonl").open("x") as f, patch.object(lora, "train", trainer):
        lora.train_model(args, model, sets["train"], sets["valid"], Registro(f))
