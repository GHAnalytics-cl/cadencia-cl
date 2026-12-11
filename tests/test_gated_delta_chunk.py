"""Pruebas de equivalencia numérica (forward y backward) para chunk_gated_delta_ops."""

from __future__ import annotations

import mlx.core as mx
from cadencia_cl.gated_delta_chunk import _REF_GATED_DELTA_OPS, chunk_gated_delta_ops


def test_forward_y_estado_exactos_con_padding_y_estado_inicial():
    mx.random.seed(7)
    B, T, Hk, Hv, D = 2, 137, 4, 8, 32
    q = mx.random.normal((B, T, Hk, D)) * 0.2
    k = mx.random.normal((B, T, Hk, D)) * 0.2
    v = mx.random.normal((B, T, Hv, D)) * 0.2
    g = mx.sigmoid(mx.random.normal((B, T, Hv)) + 2.0)
    beta = mx.sigmoid(mx.random.normal((B, T, Hv)))
    state0 = mx.random.normal((B, Hv, D, D)) * 0.1

    y_ref, s_ref = _REF_GATED_DELTA_OPS(q, k, v, g, beta, state=state0)
    y_chk, s_chk = chunk_gated_delta_ops(q, k, v, g, beta, state=state0)
    mx.eval(y_ref, s_ref, y_chk, s_chk)

    assert mx.abs(y_ref - y_chk).max().item() < 1e-5
    assert mx.abs(s_ref - s_chk).max().item() < 1e-5


def test_backward_gradientes_exactos():
    mx.random.seed(11)
    B, T, Hk, Hv, D = 1, 95, 2, 4, 32
    q = mx.random.normal((B, T, Hk, D)) * 0.2
    k = mx.random.normal((B, T, Hk, D)) * 0.2
    v = mx.random.normal((B, T, Hv, D)) * 0.2
    g = mx.sigmoid(mx.random.normal((B, T, Hv)) + 1.5)
    beta = mx.sigmoid(mx.random.normal((B, T, Hv)))

    def loss_ref(q_, k_, v_, g_, b_):
        y, _ = _REF_GATED_DELTA_OPS(q_, k_, v_, g_, b_)
        return (y * y).mean()

    def loss_chk(q_, k_, v_, g_, b_):
        y, _ = chunk_gated_delta_ops(q_, k_, v_, g_, b_)
        return (y * y).mean()

    grads_ref = mx.grad(loss_ref, argnums=(0, 1, 2, 3, 4))(q, k, v, g, beta)
    grads_chk = mx.grad(loss_chk, argnums=(0, 1, 2, 3, 4))(q, k, v, g, beta)
    mx.eval(grads_ref, grads_chk)

    for gr, gc in zip(grads_ref, grads_chk, strict=True):
        assert mx.abs(gr - gc).max().item() < 1e-6


def test_fallback_con_mascara():
    mx.random.seed(3)
    B, T, H, D = 1, 70, 2, 16
    q = mx.random.normal((B, T, H, D)) * 0.2
    k = mx.random.normal((B, T, H, D)) * 0.2
    v = mx.random.normal((B, T, H, D)) * 0.2
    g = mx.sigmoid(mx.random.normal((B, T, H)) + 1.0)
    beta = mx.sigmoid(mx.random.normal((B, T, H)))
    mask = mx.ones((B, T), dtype=mx.bool_)
    y_ref, s_ref = _REF_GATED_DELTA_OPS(q, k, v, g, beta, mask=mask)
    y_chk, s_chk = chunk_gated_delta_ops(q, k, v, g, beta, mask=mask)
    mx.eval(y_ref, s_ref, y_chk, s_chk)
    assert mx.abs(y_ref - y_chk).max().item() == 0.0
    assert mx.abs(s_ref - s_chk).max().item() == 0.0


def test_llaves_colineales_sin_overflow_ni_nan():
    """Caso adversario que desborda potencias A^k: llaves idénticas con g=1, beta=1."""
    B, T, H, D = 1, 128, 2, 32
    u = mx.ones((B, T, H, D), dtype=mx.float32) / (D ** 0.5)
    v = mx.ones((B, T, H, D), dtype=mx.float32) * 0.5
    g = mx.ones((B, T, H), dtype=mx.float32)
    beta = mx.ones((B, T, H), dtype=mx.float32)
    y_ref, s_ref = _REF_GATED_DELTA_OPS(u, u, v, g, beta)
    y_chk, s_chk = chunk_gated_delta_ops(u, u, v, g, beta)
    mx.eval(y_ref, s_ref, y_chk, s_chk)
    assert mx.all(mx.isfinite(y_chk)).item()
    assert mx.abs(y_ref - y_chk).max().item() < 1e-5
    assert mx.abs(s_ref - s_chk).max().item() < 1e-5
