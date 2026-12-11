import json
import math
from pathlib import Path
import subprocess
import sys

import mlx.core as mx
from mlx.utils import tree_flatten
from mlx_lm.models.qwen3_5 import Model, ModelArgs
from mlx_lm.tuner.datasets import ChatDataset
import numpy as np
import pytest
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import ByteLevel, WhitespaceSplit
from transformers import GPT2TokenizerFast, PreTrainedTokenizerFast
import yaml

from cadencia_cl.dpo_mlx import _cargar_cache, dpo_loss, huella_modelo
from cadencia_cl.sft_mlx import (batch_tokens, cargar_bf16, cargar_config, logps_respuesta,
                                 secuencia_respuesta, sin_razonamiento)

ROOT = Path(__file__).resolve().parents[1]


def test_dpo_formula_y_gradiente():
    w, l, rw, rl, n = (mx.array(x) for x in ([-3., -8.], [-6., -5.], [-5., -6.], [-4., -4.], [2, 3]))
    score = dpo_loss(w, l, rw, rl, n, beta=.1, rpo_alpha=.05)
    want = (math.log1p(math.exp(-.4)) + .05*3/2 + math.log1p(math.exp(.1)) + .05*8/3) / 2
    assert score.item() == pytest.approx(want)
    assert all(g < 0 for g in mx.grad(lambda x: dpo_loss(x, l, rw, rl, n))(w).tolist())
    assert dpo_loss(w, l, w, l, n, rpo_alpha=0).item() == pytest.approx(math.log(2))


def test_logps_excluye_prompt_y_padding_incluye_eos():
    logits = np.array([[0,1,3,2], [2,-2,1,0], [2,4,0,1], [-1,3,2,0]], dtype=np.float32)
    def model(x):
        return mx.array(logits)[x]
    seq = [([1, 2, 3], 2), ([2, 0, 1, 3], 2)]
    lp, n = logps_respuesta(model, *batch_tokens(seq))
    logp = logits - np.log(np.exp(logits).sum(axis=1, keepdims=True))
    np.testing.assert_allclose(lp.tolist(), [logp[2,3], logp[0,1]+logp[1,3]], rtol=1e-6)
    assert n.tolist() == [1, 2]


def tokenizer_minimo():
    vocab = {s: i for i, s in enumerate("UNK EOS SYSTEM USER ASSISTANT PENSAR Chile Uno Dos Tres Cuatro Fin Puerto".split())}
    raw = Tokenizer(WordLevel(vocab=vocab, unk_token="UNK"))
    raw.pre_tokenizer = WhitespaceSplit()
    tok = PreTrainedTokenizerFast(tokenizer_object=raw, unk_token="UNK", eos_token="EOS")
    tok.chat_template = (
        "{% for m in messages %}{{ m.role|upper }} "
        "{% if m.role == 'assistant' and enable_thinking %}PENSAR {% endif %}"
        "{{ m.content }} EOS {% endfor %}"
        "{% if add_generation_prompt %}ASSISTANT {% if enable_thinking %}PENSAR {% endif %}{% endif %}"
    )
    return tok


def test_offset_se_valida_contenido():
    tok = sin_razonamiento(tokenizer_minimo())
    row = {"messages": [{"role": "user", "content": "Chile"}, {"role": "assistant", "content": "Puerto Fin"}]}
    ds = ChatDataset([row], tok, mask_prompt=True)
    ids, offset = secuencia_respuesta(ds, row, 64)
    assert tok.decode(ids[offset:]) == "Puerto Fin EOS"
    class Desalineado(ChatDataset):
        def process(self, r):
            tokens, n = super().process(r)
            return tokens, n+1
    with pytest.raises(ValueError, match="Offset"):
        secuencia_respuesta(Desalineado([row], tok, mask_prompt=True), row, 64)


def _base_pequena(path):
    path.mkdir()
    vocab = {t: i for i, t in enumerate(["<|endoftext|>", *sorted(ByteLevel.alphabet())])}
    (path/"vocab.json").write_text(json.dumps(vocab))
    (path/"merges.txt").write_text("#version: 0.2\n")
    tok = GPT2TokenizerFast(vocab=vocab, merges=[], vocab_file=str(path/"vocab.json"), merges_file=str(path/"merges.txt"))
    tok.chat_template = (
        "{% for m in messages %}{{ m.role }}: {{ m.content }}{{ eos_token }}{% endfor %}"
        "{% if add_generation_prompt %}assistant: {% endif %}"
    )
    tok.save_pretrained(path)
    text = dict(model_type="qwen3_5_text", vocab_size=320, hidden_size=64, intermediate_size=64,
                num_hidden_layers=2, num_attention_heads=2, num_key_value_heads=1, head_dim=32,
                linear_num_value_heads=1, linear_num_key_heads=1, linear_key_head_dim=32,
                linear_value_head_dim=32, full_attention_interval=2, dtype="bfloat16")
    config = dict(model_type="qwen3_5", text_config=text)
    (path/"config.json").write_text(json.dumps(config))
    mx.random.seed(11)
    model = Model(ModelArgs.from_dict(config))
    weights = {k: v.astype(mx.bfloat16) for k, v in tree_flatten(model.parameters())}
    mx.save_safetensors(str(path/"model.safetensors"), weights)


def test_cli_sft_fusion_precalculo_dpo_y_fusion(tmp_path):
    base, ref, final = (tmp_path / s for s in ("base", "pi_ref", "final"))
    _base_pequena(base)
    pairs = []
    for i, palabra in enumerate(["Uno", "Dos", "Tres", "Cuatro"]):
        pairs.append(dict(id=i, messages=[dict(role="user", content="Chile " + palabra)],
                          chosen="Puerto " + palabra, rejected="Fin", source_type="on_policy"))
    for data in ("sft", "dpo"):
        folder = tmp_path/data
        folder.mkdir()
        for split, rows in [("train", pairs[:3]), ("valid", pairs[3:])]:
            if data == "sft":
                rows = [dict(messages=[*r["messages"], dict(role="assistant", content=r["chosen"])]) for r in rows]
            (folder/f"{split}.jsonl").write_text("".join(json.dumps(r)+"\n" for r in rows))
    def run(*args):
        subprocess.run([sys.executable, *map(str, args)], check=True, cwd=ROOT)
    def config(stage, modelo):
        cfg = cargar_config(ROOT/f"config/{stage}_qwen35_9b.yaml")
        cfg.update(model=str(modelo), data=str(tmp_path/stage), adapter_path=str(tmp_path/(stage+"-lora")),
                   grad_accumulation_steps=2, save_every=1, steps_per_eval=1,
                   steps_per_report=1, max_seq_length=64, learning_rate=.0001)
        cfg["lora_parameters"].update(rank=2, scale=2.)
        cfgpath = tmp_path/f"{stage}.yaml"
        if stage == "dpo":
            cfg["reference_data"] = str(tmp_path/"cache")
        cfgpath.write_text(yaml.safe_dump(cfg))
        return cfg, cfgpath
    def fuse(modelo, adaptador, out):
        run("-m", "mlx_lm", "fuse", "--model", modelo, "--adapter-path", adaptador, "--save-path", out)

    sft, sp = config("sft", base)
    run("scripts/entrenar_sft.py", "--config", sp)
    sft_adapter_cfg = json.loads((Path(sft["adapter_path"])/"adapter_config.json").read_text())
    assert sft_adapter_cfg["optimizer_config"]["adamw"]["bias_correction"] is True
    fuse(base, sft["adapter_path"], ref)
    cfg, cp = config("dpo", ref)
    run("scripts/precomputar_ref_dpo.py", "--config", cp)
    raw = json.loads((tmp_path/"cache/train.jsonl").read_text().splitlines()[0])
    model, tok = cargar_bf16(ref)
    with pytest.raises(ValueError, match="obsoleta"):
        _cargar_cache(dict(raw, chosen="Uno"), tok, cfg, huella_modelo(ref))
    run("scripts/entrenar_dpo.py", "--config", cp)
    ad = Path(cfg["adapter_path"])
    adapter_cfg = json.loads((ad/"adapter_config.json").read_text())
    assert adapter_cfg["fine_tune_type"] == "lora" and adapter_cfg["num_layers"] == -1
    weights = mx.load(str(ad/"adapters.safetensors"))
    assert weights and all("linear_attn" not in k and k.endswith(("lora_a", "lora_b")) for k in weights)
    assert any("self_attn.q_proj" in k for k in weights)
    registros = [json.loads(s) for s in (ad/"metricas_dpo.jsonl").read_text().splitlines()]
    assert [r["pares"] for r in registros if r["tipo"] == "train"] == [2, 1]
    assert [r["step"] for r in registros if r["tipo"] == "valid"] == [0, 1, 2]
    assert registros[0]["loss_dpo"] == pytest.approx(math.log(2), abs=1e-5)
    assert registros[0]["margen"] == pytest.approx(0, abs=1e-5)
    for row in registros:
        assert row["margen"] == pytest.approx(
            cfg["beta"] * (row["chosen_logp_delta"] - row["rejected_logp_delta"]), abs=1e-5)
    assert registros[0]["chosen_logp_delta"] == pytest.approx(0, abs=1e-5)
    assert registros[0]["rejected_logp_delta"] == pytest.approx(0, abs=1e-5)
    fuse(ref, ad, final)
    fused, _ = cargar_bf16(final)
    origen, ajustado = (dict(tree_flatten(m.parameters())) for m in (model, fused))
    assert any(not mx.array_equal(origen[k], ajustado[k]).item() for k in origen)
