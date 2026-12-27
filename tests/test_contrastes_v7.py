"""Integridad del banco sintético. No presupone que el revisor detecte cada contraste."""

import json
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
import re
import unicodedata


BANCO = Path(__file__).resolve().parents[1] / "datos/eval/skill/contrastes_v7.jsonl"
FAMILIAS = ("unidad", "universo", "negacion", "estado", "fecha", "atribucion")


def _leer():
    return [json.loads(linea) for linea in BANCO.read_text(encoding="utf-8").splitlines()]


def test_contrastes_v7_cobertura_y_esquema():
    casos = _leer()
    assert Counter(c["familia"] for c in casos) == {familia: 10 for familia in FAMILIAS}
    assert {c["id"] for c in casos} == {
        f"v7-{familia}-{n:02d}" for familia in FAMILIAS for n in range(1, 11)
    }
    for caso in casos:
        assert set(caso) == {"id", "familia", "pauta", "correcto", "incorrecto"}
        assert caso["id"].startswith(f"v7-{caso['familia']}-")
        for texto in caso.values():
            assert isinstance(texto, str) and texto and texto == texto.strip(), caso["id"]
            assert unicodedata.is_normalized("NFC", texto), caso["id"]
            assert not any(c in texto for c in "\r\n\t"), caso["id"]


def test_contrastes_v7_ediciones_distintas_y_acotadas():
    vistos = set()
    for caso in _leer():
        for campo in ("pauta", "correcto", "incorrecto"):
            texto = caso[campo]
            assert texto not in vistos, caso["id"]
            vistos.add(texto)
            assert texto.endswith("."), caso["id"]
        assert 1 <= len(re.split(r"\. +", caso["pauta"])) <= 3, caso["id"]
        # Evita que una variante se reemplace accidentalmente por otra historia.
        similitud = SequenceMatcher(None, caso["correcto"], caso["incorrecto"]).ratio()
        assert similitud >= 0.70, caso["id"]


def test_contrastes_v7_sin_cifras_ni_nombres_nuevos():
    # Solo entidades escritas con mayúscula en mitad de oración. La comprobación
    # de atribución y de los números escritos con palabras es editorial.
    for caso in _leer():
        pauta = caso["pauta"]
        cifras = set(re.findall(r"\d+(?:[.,:]\d+)*", pauta))
        palabras = set(re.findall(r"\w+", pauta))
        for campo in ("correcto", "incorrecto"):
            texto = caso[campo]
            assert set(re.findall(r"\d+(?:[.,:]\d+)*", texto)) <= cifras, caso["id"]
            nombres = set(re.findall(r"\b[A-ZÁÉÍÓÚÑ]\w*", texto.split(" ", 1)[1]))
            assert nombres <= palabras, (caso["id"], nombres - palabras)
