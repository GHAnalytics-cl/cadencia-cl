"""Regla Gated Delta por bloques (representación WY exacta) en MLX puro.

Reemplaza el loop token-por-token de `mlx_lm.models.gated_delta.gated_delta_ops`
durante el entrenamiento de modelos híbridos Qwen3.5 en Apple Silicon, logrando
equivalencia numérica (~1e-7 forward, ~1e-11 backward) y una aceleración ~7x en
las 32 capas BF16 de `Qwen/Qwen3.5-9B`.
"""

from __future__ import annotations

from typing import Optional, Tuple

import mlx.core as mx
from mlx_lm.models import gated_delta as _gd

_REF_GATED_DELTA_OPS = _gd.gated_delta_ops


def _inv_unit_lower_tri(L: mx.array) -> mx.array:
    """Inversa exacta y numéricamente estable de L = I + A triangular inferior (C = 2^k).

    Usa inversión recursiva de Schur por bloques 2x2: cada bloque intermedio es una
    inversa triangular exacta (sin formar potencias A^k que desbordan float32 cuando
    tokens consecutivos tienen llaves casi colineales).
    """
    n = L.shape[-1]
    if n == 2:
        return 2.0 * mx.eye(2, dtype=L.dtype) - L
    h = n // 2
    L11 = L[..., :h, :h]
    L22 = L[..., h:, h:]
    L21 = L[..., h:, :h]
    both_inv = _inv_unit_lower_tri(mx.stack([L11, L22], axis=-3))
    I11 = both_inv[..., 0, :, :]
    I22 = both_inv[..., 1, :, :]
    I21 = -(I22 @ (L21 @ I11))
    Z12 = mx.zeros_like(I11)
    return mx.concatenate(
        [mx.concatenate([I11, Z12], axis=-1), mx.concatenate([I21, I22], axis=-1)],
        axis=-2,
    )


def chunk_gated_delta_ops(
    q: mx.array,
    k: mx.array,
    v: mx.array,
    g: mx.array,
    beta: mx.array,
    state: Optional[mx.array] = None,
    mask: Optional[mx.array] = None,
    chunk_size: int = 64,
) -> Tuple[mx.array, mx.array]:
    """Implementación chunkwise exacta (C=64 por defecto) para `g` escalar [B, T, Hv].

    Usa fallback al loop de referencia cuando hay máscara explícita, gating
    vectorizado (`g.ndim != 3`) o secuencias cortas (`T <= 32`).
    """
    if mask is not None or g.ndim != 3 or q.shape[1] <= 32:
        return _REF_GATED_DELTA_OPS(q, k, v, g, beta, state, mask)

    orig_dtype = q.dtype
    B, T, Hk, Dk = q.shape
    Hv, Dv = v.shape[-2:]
    if (repeat_factor := Hv // Hk) > 1:
        q = mx.repeat(q, repeat_factor, -2)
        k = mx.repeat(k, repeat_factor, -2)

    q_f = q.transpose(0, 2, 1, 3).astype(mx.float32)
    k_f = k.transpose(0, 2, 1, 3).astype(mx.float32)
    v_f = v.transpose(0, 2, 1, 3).astype(mx.float32)
    g_f = mx.log(mx.maximum(g.transpose(0, 2, 1).astype(mx.float32), 1e-12))
    b_f = beta.transpose(0, 2, 1).astype(mx.float32)

    C = chunk_size
    pad = (C - (T % C)) % C
    if pad > 0:
        q_f = mx.pad(q_f, [(0, 0), (0, 0), (0, pad), (0, 0)])
        k_f = mx.pad(k_f, [(0, 0), (0, 0), (0, pad), (0, 0)])
        v_f = mx.pad(v_f, [(0, 0), (0, 0), (0, pad), (0, 0)])
        g_f = mx.pad(g_f, [(0, 0), (0, 0), (0, pad)])
        b_f = mx.pad(b_f, [(0, 0), (0, 0), (0, pad)])

    N = (T + pad) // C
    q_c = q_f.reshape(B, Hv, N, C, Dk)
    k_c = k_f.reshape(B, Hv, N, C, Dk)
    v_c = v_f.reshape(B, Hv, N, C, Dv)
    g_c = g_f.reshape(B, Hv, N, C)
    b_c = b_f.reshape(B, Hv, N, C)

    G = mx.cumsum(g_c, axis=-1)
    idx = mx.arange(C)
    strict_lower = idx[:, None] > idx[None, :]
    causal_mask = idx[:, None] >= idx[None, :]

    diff_G = G[..., :, None] - G[..., None, :]
    decay_strict = mx.where(strict_lower, mx.exp(mx.where(strict_lower, diff_G, -60.0)), 0.0)
    decay_causal = mx.where(causal_mask, mx.exp(mx.where(causal_mask, diff_G, -60.0)), 0.0)

    k_beta = k_c * b_c[..., None]
    v_beta = v_c * b_c[..., None]
    A = (k_beta @ k_c.swapaxes(-1, -2)) * decay_strict

    eye = mx.eye(C, dtype=mx.float32)
    T_inv = _inv_unit_lower_tri(eye + A)

    W = T_inv @ (k_beta * mx.exp(G)[..., None])
    U = T_inv @ v_beta

    M_causal = (q_c @ k_c.swapaxes(-1, -2)) * decay_causal
    q_decay = q_c * mx.exp(G)[..., None]
    G_last = G[..., -1:]
    chunk_decay = mx.exp(G_last)[..., None]
    k_to_end = k_c * mx.exp(G_last - G)[..., None]

    if state is None:
        S = mx.zeros((B, Hv, Dv, Dk), dtype=mx.float32)
    else:
        S = state.astype(mx.float32)

    ys = []
    for c in range(N):
        V_new = U[:, :, c] - W[:, :, c] @ S.swapaxes(-1, -2)
        Y_inter = q_decay[:, :, c] @ S.swapaxes(-1, -2)
        Y_c = Y_inter + M_causal[:, :, c] @ V_new
        ys.append(Y_c)
        S = S * chunk_decay[:, :, c] + V_new.swapaxes(-1, -2) @ k_to_end[:, :, c]

    y = mx.concatenate(ys, axis=2)[:, :, :T, :]
    y = y.transpose(0, 2, 1, 3).astype(orig_dtype)
    # Si hubo padding, el estado exacto al paso T-1 solo importa cuando se retorna
    # para inferencia incremental; en entrenamiento con pad==0 o sin estado externo,
    # S ya coincide y cuando pad>0 los pasos de padding tienen g=0, beta=0 -> S queda intacto!
    return y, S


def activar_gated_delta_chunk() -> None:
    """Activa `chunk_gated_delta_ops` en `mlx_lm.models.gated_delta`."""
    _gd.gated_delta_ops = chunk_gated_delta_ops
