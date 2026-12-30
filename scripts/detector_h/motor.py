"""Motor H congelado. Una entrada por stdin, sin caché de textos ni servicio remoto.

El proceso aislado se ejecuta en CPU. Sus márgenes solo son comparables con
el umbral fijado para esta versión de las tres proyecciones.
"""

from __future__ import annotations

import gzip
import hashlib
import itertools
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from hashlib import sha256
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parent
COEFICIENTES = "4e20f5fdd9dbe20387772fb5a0a1a5ecfaad999680af2c358016b1b24e8d6951"


def digest(p):
    with p.open("rb") as entrada:
        return hashlib.file_digest(entrada, "sha256").hexdigest()


VENTANA = 160
_EQUIV = str.maketrans(
    {
        "«": '"',
        "»": '"',
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
        "‐": "-",
        "‑": "-",
        "–": "-",
        "—": "-",
        "…": "...",
        "\u200b": "",
        "\ufeff": "",
        "\u00ad": "",
    }
)
_PALABRA = re.compile(r"[^\W\d_]+|\d+(?:[.,:/]\d+)*")
_FUNCION = {
    "det": "el la los las un una unos unas lo",
    "de": "de del",
    "a": "a al",
    "en": "en",
    "con": "con sin",
    "rel": "entre hacia hasta desde contra para por ante según tras sobre bajo durante mediante",
    "dem": "este esta esto estos estas ese esa eso esos esas aquello aquel aquella aquellos aquellas",
    "pers": "yo me mi mí mis nosotros nosotras nos tú ti tu te él ella ellos ellas usted ustedes",
    "clit": "le les se",
    "pos": "su sus nuestro nuestra nuestros nuestras",
    "coord": "e y o u ni",
    "adver": "pero sino aunque tampoco",
    "que": "que qué",
    "sub": "pues porque si cuando mientras como donde cómo cuándo dónde cual cuales cuyo cuya quien quienes",
    "cop": "era eran soy es son fue fueron será serían sería ser estando siendo sido sea está estaba están",
    "aux": "ha hay había han he hemos haber habían habrá",
    "neg": "no nunca jamás nadie nada",
    "escala": "más menos tan tanto tanta tantos tantas muy poco mucha muy casi solo aún todavía ya",
    "tiempo": "antes después ayer hoy mañana aquí allí ahí ahora entonces luego siempre también",
    "cuant": "cada todo todos todas toda otro otros otra otras mismo mismos misma mismas ambos algunas algunos",
}
_MAPA = {w: k for k, grupo in _FUNCION.items() for w in grupo.split()}


def estandarizar(texto: str) -> str:
    return " ".join(unicodedata.normalize("NFC", texto).translate(_EQUIV).split())


def ventana(texto: str) -> str | None:
    """Exactamente 160 unidades separadas por blanco o abstención."""
    partes = estandarizar(texto).split(" ", VENTANA)
    return " ".join(partes[:VENTANA]) if len(partes) >= VENTANA else None


def fuera_de_soporte(t: str | None) -> str | None:
    """Misma regla de abstención para servicio, experimentos y pruebas de transferencia."""
    if t is None:
        return "menos_de_160_palabras"
    if len(_PALABRA.findall(t)) < 100 or len(set(t.casefold().split())) < 15:
        return "fuera_de_soporte"
    return None


LETRAS = re.compile(r"[^\W\d_]+", re.UNICODE)


def lexico(t):
    """Recuento sin signos, dígitos, espacios expresivos ni mayúsculas."""
    tokens = LETRAS.findall(t.casefold())
    x = Counter("u:" + w for w in tokens)
    x.update("b:" + a + " " + b for a, b in itertools.pairwise(tokens))
    for w in tokens:
        punto = "^" + w + "$"
        for k in (3, 4, 5):
            x.update("c:" + punto[j : j + k] for j in range(len(punto) - k + 1))
    return x


def codigo(k):
    # El ajuste comparte coeficientes. No hace falta publicar un vocabulario en claro.
    return sha256(k.encode()).hexdigest()[:32]


def ponderar(tokens, idf):
    d = {k: (1 + math.log(c)) * idf[k] for k, c in tokens.items() if k in idf}
    if not d:
        return None
    norma = math.sqrt(math.fsum(v * v for v in d.values()))
    if not math.isfinite(norma) or norma <= 0:
        raise ValueError("Norma léxica inválida")
    return {k: v / norma for k, v in d.items()}


def escalar(x, m):
    if not math.isfinite(m["desviacion"]) or m["desviacion"] <= 0:
        raise ValueError("Escala no positiva o no finita")
    v = (x - m["centro"]) / m["desviacion"]
    if not math.isfinite(v):
        raise ValueError("Escala no finita")
    return v


def proyectar_palabras(t, m):
    if not t or fuera_de_soporte(t):
        return None
    d = ponderar({codigo(k): v for k, v in lexico(t).items()}, m["idf"])
    if d is None:
        return None
    valor = math.fsum(v * m["pesos"][k] for k, v in d.items()) + m["sesgo"]
    return escalar(valor, m)


def combinar(xs):
    if not xs:
        raise ValueError("Faltan instrumentos")
    if any(x is None for x in xs):
        return None
    if not all(math.isfinite(x) for x in xs):
        raise ValueError("Margen no finito")
    return math.fsum(min(6, max(-6, x)) for x in xs) / len(xs)


ARCHIVOS = {
    "config.json": "1ace5aef92f7880ccb5fd0e7c5f65556d6914dbd134fa1672b46a0533225c036",
    "tokenizer.json": "7a4dd5c55afe0a56680a55d1eede97eb267a7d8db5627a28aa03cb17b8304240",
}
SHA_PESOS = "31ce24d2db59bcc5a7b715591334f4762d4ea58e3efb595d126c80a94cff8cd7"
GPT = BASE / "v9-gpt2-es"


def palabra_por_token(texto, offsets):
    # ByteLevel puede dar un token de espacio solo. Pertenece a la palabra siguiente.
    finales = [m.end() for m in re.finditer(r"\S+", texto)]
    return np.searchsorted(finales, [p[0] for p in offsets], side="right")


def reordenar(ids, posiciones):
    """Mantener el primer elemento y los 80 finales en sus posiciones."""
    a, b, c = np.searchsorted(posiciones, [1, 40, 80])
    return ids[:a] + ids[b:c] + ids[a:b] + ids[c:]


def media(x):
    return float(np.mean(x)) if len(x) else 0.0


def dispersion(x):
    return float(np.std(x)) if len(x) else 0.0


def concentrar(texto, pos, ll, ent, var, maximos, contrafactual):
    # Una fila por token predicho, sin BOS, desde la segunda ficha. Se ignoran las
    # tres primeras palabras para reducir el efecto de un título o una inicial.
    valido = pos >= 3
    ll, ent, var, maximos, pos = [x[valido] for x in (ll, ent, var, maximos, pos)]
    nll, dif = -ll, ll + ent
    z = dif / np.sqrt(np.maximum(var, 0.05))
    nucleo = np.bincount(pos, nll, minlength=VENTANA)
    ajuste = np.bincount(pos, dif, minlength=VENTANA)
    h = np.bincount(pos, ent, minlength=VENTANA)
    palabras = texto.split()
    signos = [w.rstrip("\"')]").endswith((".", "?", "!")) for w in palabras]
    primeras = np.array([False] + signos[:-1])
    ultimas = np.array(signos)
    funcionales = np.array([w.lower().strip(',.:;!?¡¿()"-') in _MAPA for w in palabras])
    wmask = np.arange(VENTANA) >= 3
    medidas = {
        "lm_discrepancia": float(dif.sum() / math.sqrt(max(float(var.sum()), 0.05))),
        "lm_sorpresa": media(nll),
        "lm_sorpresa_sd": dispersion(nll),
        "lm_entropia": media(ent),
        "lm_entropia_sd": dispersion(ent),
        "lm_confianza": media(maximos),
        "lm_modal": media(np.isclose(ll, maximos, rtol=0, atol=1e-5)),
        "lm_z": media(z),
        "lm_z_sd": dispersion(z),
        "lm_baja": media(z < -1.5),
        "lm_cola": media(z < -3),
        "lm_p90": float(np.quantile(nll, 0.90)),
        "pal_media": media(nucleo[wmask]),
        "pal_sd": dispersion(nucleo[wmask]),
        "pal_ajuste_sd": dispersion(ajuste[wmask]),
        "pal_entropia": media(h[wmask]),
        "pal_p90": float(np.quantile(nucleo[wmask], 0.90)),
        "pal_rachas": media(np.abs(np.diff(ajuste[wmask]))),
        "pal_extremo": float(np.max(nucleo[wmask])),
        "pal_evolucion": media(nucleo[120:]) - media(nucleo[3:43]),
    }
    for etiqueta, mascara in (
        ("inicio", primeras),
        ("final", ultimas),
        ("funcional", funcionales),
    ):
        cond = mascara & wmask
        resto = (~mascara) & wmask
        for k, v in [("nll", nucleo), ("residuo", ajuste), ("entropia", h)]:
            medidas["cond_" + etiqueta + "_" + k] = (
                media(v[cond]) - media(v[resto]) if cond.any() and resto.any() else 0.0
            )
    seg = pos >= 80
    dc = ll[seg] - contrafactual
    detrimento = np.bincount(pos[seg] - 80, dc, minlength=80)
    medidas.update(
        {
            "orden_delta": media(detrimento),
            "orden_sd": dispersion(detrimento),
            "orden_mejora": media(detrimento > 0),
            "orden_absoluto": media(np.abs(detrimento)),
            "orden_lejano": media(detrimento[20:]),
            "orden_cercano": media(detrimento[:20]),
            "orden_funcion": media(detrimento[funcionales[80:]]),
            "orden_contenido": media(detrimento[~funcionales[80:]]),
        }
    )
    return medidas


class Observador:
    def __init__(self, ruta: Path = GPT):
        import mlx.core as mx
        from mlx_lm.models.gpt2 import Model, ModelArgs
        from tokenizers import Tokenizer

        for archivo, sha in ARCHIVOS.items():
            if digest(ruta / archivo) != sha:
                raise ValueError(
                    "Observador modificado. Comprobar parámetros y tokenizador"
                )
        if digest(ruta / "model.safetensors") != SHA_PESOS:
            raise ValueError("No corresponde al checkpoint del observador")
        with mx.stream(mx.cpu):
            self.modelo = Model(
                ModelArgs.from_dict(json.loads((ruta / "config.json").read_text()))
            )
            original = mx.load(str(ruta / "model.safetensors"))
            pesos = {
                k.removeprefix("transformer."): v
                for k, v in original.items()
                if not k.endswith(".masked_bias")
            }
            self.modelo.load_weights(
                list(self.modelo.sanitize(pesos).items()), strict=True
            )
            self.modelo.eval()
        self.tokenizador = Tokenizer.from_file(str(ruta / "tokenizer.json"))
        self.mx = mx

    def secuencia(self, ids, *, desde=None):
        mx = self.mx
        x = mx.array(ids)[None]
        states = self.modelo.model(x[:, :-1])
        if desde is not None:
            states = states[:, desde:]
        logits = self.modelo.model.wte.as_linear(states)[0].astype(mx.float32)
        lp = logits - mx.logsumexp(logits, axis=-1, keepdims=True)
        objetivos = x[0, 1 + (desde or 0) :, None]
        ll = mx.take_along_axis(lp, objetivos, axis=-1)[:, 0]
        if desde is not None:
            return np.asarray(ll).astype(float)
        p = mx.exp(lp)
        ent = -(p * lp).sum(-1)
        var = (p * lp * lp).sum(-1) - ent * ent
        scores = [ll, ent, var, mx.max(lp, axis=-1)]
        # La proyección del estado interno se trata por separado para poder retirarla.
        latente = states[0, 5:, :].mean(axis=0)
        mx.eval(*scores, latente)
        return [np.asarray(z).astype(float) for z in scores], np.asarray(
            latente
        ).astype(float)

    def extraer(self, texto):
        # La inferencia del detector no compite en Metal con los escritores.
        with self.mx.stream(self.mx.cpu):
            return self._extraer_cpu(texto)

    def _extraer_cpu(self, texto):
        txt = ventana(texto)
        if txt is None:
            raise ValueError("Texto insuficiente para el observador")
        enc = self.tokenizador.encode(txt, add_special_tokens=False)
        ids = enc.ids
        pos = palabra_por_token(txt, enc.offsets)
        if len(ids) > 1024 or len(pos) != len(ids) or np.max(pos) != VENTANA - 1:
            raise ValueError("Fuera del soporte de tokenización del observador")
        scores, latente = self.secuencia(ids)
        comparacion = self.secuencia(
            reordenar(ids, pos), desde=int(np.searchsorted(pos, 80)) - 1
        )
        medidas = concentrar(txt, pos[1:], *scores, comparacion)
        medidas.update({f"hidden_{i:03}": float(v) for i, v in enumerate(latente)})
        return medidas


E5 = BASE / "v9-e5"
FICHEROS = {
    "tokenizer.json": (
        17082730,
        "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    ),
    "model.onnx": (
        470268510,
        "ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665",
    ),
}


def promedio(estado, mascara):
    if (
        estado.ndim != 3
        or estado.shape[:2] != mascara.shape
        or np.any(mascara.sum(1) < 1)
    ):
        raise ValueError("Formas o máscara de tokens inválidas")
    suma = (estado.astype(np.float64) * mascara[..., None]).sum(1)
    v = suma / mascara.sum(1)[:, None]
    n = np.linalg.norm(v, axis=1, keepdims=True)
    if not np.isfinite(n).all() or (n <= 1e-9).any():
        raise ValueError("Representaciones inválidas")
    return v / n


class Codificador:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for nombre, (cantidad, firma) in FICHEROS.items():
            f = E5 / nombre
            if f.stat().st_size != cantidad or digest(f) != firma:
                raise ValueError("Cambio de modelo semántico")
        self.t = Tokenizer.from_file(str(E5 / "tokenizer.json"))
        self.t.no_padding()
        self.t.no_truncation()
        self.relleno = self.t.token_to_id("<pad>")
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 2
        opt.inter_op_num_threads = 1
        opt.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.m = ort.InferenceSession(
            str(E5 / "model.onnx"), sess_options=opt, providers=["CPUExecutionProvider"]
        )
        self.entradas = {i.name for i in self.m.get_inputs()}
        if (
            self.entradas - {"input_ids", "attention_mask", "token_type_ids"}
            or self.relleno is None
        ):
            raise ValueError("Entradas inesperadas")
        if self.m.get_outputs()[0].name != "last_hidden_state":
            raise ValueError("No se reconoce el estado final")

    def codificar(self, textos):
        if not textos or not all(isinstance(t, str) and t.strip() for t in textos):
            raise ValueError("Sin información")
        series = [
            self.t.encode("query: " + t, add_special_tokens=True).ids for t in textos
        ]
        largo = max(map(len, series))
        if largo > 512:
            raise ValueError("No se permite truncamiento de bloques")
        ids = np.full((len(series), largo), self.relleno, dtype=np.int64)
        mask = np.zeros_like(ids)
        for i, v in enumerate(series):
            ids[i, : len(v)] = v
            mask[i, : len(v)] = 1
        entradas = {
            "input_ids": ids,
            "attention_mask": mask,
            "token_type_ids": np.zeros_like(ids),
        }
        estado = self.m.run(
            ["last_hidden_state"], {k: entradas[k] for k in self.entradas}
        )[0]
        if estado.shape[2] != 384:
            raise ValueError("Dimensión de E5 alterada")
        return promedio(estado, mask)


def cargar():
    with gzip.open(BASE / "proyecciones.json.gz", "rb") as archivo:
        contenido = archivo.read(8_000_000)
    if sha256(contenido).hexdigest() != COEFICIENTES:
        raise ValueError("Cambió el modelo H")
    return json.loads(contenido)


def proyectar(x, m):
    if isinstance(x, dict):
        if sorted(x) != m["columnas"]:
            raise ValueError("Columnas inesperadas")
        x = [x[k] for k in m["columnas"]]
    z = np.clip((np.asarray(x) - m["media"]) / m["sd"], -5, 5) / m["divisor"]
    return float(escalar(np.einsum("j,j->", z, m["pesos"]) + m["sesgo"], m))


def contexto(encoder, t):
    if len(encoder.t.encode("query: " + t, add_special_tokens=True).ids) > 512:
        return None
    palabras = t.split()
    partes = [" ".join(palabras[i : i + 40]) for i in range(0, VENTANA, 40)]
    completo = encoder.codificar([t])[0]
    media = encoder.codificar(partes).mean(axis=0)
    norma = np.linalg.norm(media)
    if not norma > 1e-10:
        raise ValueError("Se anuló la dirección de los fragmentos")
    return np.r_[completo, completo - media / norma]


class Detector:
    def __init__(self):
        import mlx.core as mx

        mx.set_cache_limit(1024**3)
        self.m = cargar()
        self.encoder = Codificador()
        self.gpt = Observador()

    def medir(self, t):
        lexico = proyectar_palabras(t, self.m["lexico"])
        if lexico is None:
            return None
        x = contexto(self.encoder, t)
        if x is None:
            return None
        pred = self.gpt.extraer(t)
        return combinar(
            [
                lexico,
                proyectar(x, self.m["contexto"]),
                proyectar(pred, self.m["prediccion"]),
            ]
        )


def main():
    import fcntl

    # Una sola inferencia simultánea, también entre distintos agentes.
    with (BASE / "motor.py").open("rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 75
        t = ventana(sys.stdin.buffer.read(65537).decode("utf-8"))
        valor = None if fuera_de_soporte(t) else Detector().medir(t)
        print(json.dumps(valor, allow_nan=False))
        return 0


if __name__ == "__main__":
    sys.exit(main())
