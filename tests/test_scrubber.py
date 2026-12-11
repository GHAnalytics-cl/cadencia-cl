import json
import random

import pytest

from cadencia_cl import scrubber as sc


def articulo(i, texto=None):
    rng = random.Random(i)
    words = [f"palabra{rng.randrange(10000)}" for _ in range(180)]
    return {"id": str(i), "fecha": "2018-01-10", "titulo": "Una noticia", "fuente": "Diario",
            "autor": "Ana Pérez", "categoria": "noticias",
            "texto": texto or " ".join(words[:90]) + "\n\n" + " ".join(words[90:])}


def test_estructura_y_ruido():
    html = """<article><p>Por Ana Pérez</p><time>21:34</time><p>Santiago.— La <b>primera</b> frase.</p>
    <p>Lea también: Otro artículo</p><figure><figcaption>Foto de otra historia</figcaption></figure>
    <blockquote><p>«Una cita con <i>énfasis</i>».</p></blockquote><script>ruido</script>
    <blockquote class="twitter-tweet">un tuit</blockquote><div class="newsletter">Suscribirse</div>
    <p>11/05/2018 | 12:34 hrs.</p><p>Ana Pérez</p></article>"""
    assert sc.limpiar_texto(html, "Ana Pérez", html=True) == "La primera frase.\n\n«Una cita con énfasis»."


def test_unicode():
    for c in "\u200b\u200c\u200d\ufeff\u00ad\u2060\u2066\u202e\u034f\ufe0f\U000e0100\0":
        assert sc.normalizar_unicode("a" + c + "b") == "ab"
        with pytest.raises(AssertionError):
            sc.assert_cero_unicode_invisible(c)
    assert sc.normalizar_unicode("a\u00a0b\u202fc\r\nd") == "a b c\nd"
    sc.assert_cero_unicode_invisible("Énfasis\n\nchileno")


@pytest.mark.parametrize(("fecha", "periodo"), [
    ("2010-01-01", "pre_2022_11"), ("2022-10-31T23:59:59-03:00", "pre_2022_11"),
    ("01/11/2022", "2022_11_a_2024"), ("2024-12-31", "2022_11_a_2024")])
def test_periodos(fecha, periodo):
    assert sc.fecha_periodo(fecha)[1] == periodo


@pytest.mark.parametrize("fecha", ["2009-12-31", "2025-01-01", "", "2024-02-30", "2023-05-31 ayer"])
def test_fecha_rechazada(fecha):
    with pytest.raises(ValueError, match="fecha_"):
        sc.fecha_periodo(fecha)


@pytest.mark.parametrize("agencia", ["EFE", "AFP", "Reuters", "Associated Press", "AP", "Europa Press",
                                     "BBC Mundo", "DW", "Sputnik", "RT"])
def test_agencia(agencia):
    with pytest.raises(ValueError, match="agencia"):
        sc.limpiar_articulo(articulo(1) | {"autor": f"Juan / {agencia}"})


def test_agencia_en_dateline_pero_mencion_permitida():
    base = articulo(2)
    with pytest.raises(ValueError, match="agencia"):
        sc.limpiar_articulo(base | {"texto": "Santiago, 10 ene (EFE).- " + base["texto"]})
    assert sc.limpiar_articulo(base | {"texto": "La periodista de Reuters fue al encuentro. " + base["texto"]})


def test_muro_recorte_y_links():
    base = articulo(1)
    with pytest.raises(ValueError, match="muro_texto"):
        sc.limpiar_articulo(base | {"texto": "palabra " * 351})
    with pytest.raises(ValueError, match="link_crudo"):
        sc.limpiar_articulo(base | {"texto": base["texto"] + " www.sitio.cl"})
    fila = sc.limpiar_articulo(base | {"texto": base["texto"] + "\n\n" + base["texto"]}, max_palabras=200)
    assert fila["texto"] == base["texto"] and fila["recortado"]


@pytest.mark.parametrize("lsh", [True, False])
def test_dedup_determinista_y_auditoria(tmp_path, lsh, monkeypatch):
    if not lsh:
        monkeypatch.setattr(sc, "MinHashLSH", None)
    rows = [articulo(i) | {"categoria": "noticia" if i % 2 else "ensayo"} for i in range(40)]
    copia = rows[0] | {"id": "42", "fecha": "2024-01-01"}
    variante = copia | {"id": "43", "texto": copia["texto"].replace("palabra", "otro", 1)}
    raw = tmp_path / "crudo.jsonl"
    out = tmp_path / "limpio"
    def run(rows):
        raw.write_text("".join(json.dumps(r)+"\n" for r in rows))
        return sc.procesar(raw, out, valid=.1, test=.1)
    stats = run(rows + [copia, variante])
    assert stats["rechazos"] == {"duplicado_exacto": 1, "duplicado_cercano": 1}
    assert stats["particiones"] == {"train": 32, "valid": 4, "test": 4}
    export = {p.name: p.read_bytes() for p in out.iterdir()}
    assert run([variante, copia] + rows[::-1]) == stats
    assert export == {p.name: p.read_bytes() for p in out.iterdir()}
    partes = {k: [json.loads(s) for s in (out / f"{k}.jsonl").read_text().splitlines()]
              for k in ("train", "valid", "test")}
    sc.verificar_particiones(partes)
    partes["test"].append(sc.limpiar_articulo(variante))
    with pytest.raises(ValueError, match="Solapamiento"):
        sc.verificar_particiones(partes)


def test_particiones_pequenas():
    partes = sc.particionar([sc.limpiar_articulo(articulo(i)) for i in range(3)])
    assert all(len(filas) == 1 for filas in partes.values())
