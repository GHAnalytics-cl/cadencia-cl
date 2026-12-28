"""Escenario `guion`: lectura de formatos, duración hablada, fidelidad oral y moldes de video."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from cadencia_cl import mcp_server

RAIZ = Path(__file__).resolve().parents[1]
RUTA = RAIZ / "skills/escritura-chilena-humana/scripts/revisar.py"


@pytest.fixture(scope="module")
def rv():
    spec = importlib.util.spec_from_file_location("revisar_guion_test", RUTA)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PAUTA = (
    "Elba Rojas, 71 años, tejedora de Quemchi. En 1998 empezó a anotar puntos en un cuaderno. Llegó a 43. "
    "En julio de 2021 una inundación lo dejó ilegible. Reparar la casa costó $12.870.000. "
    'Dijo: "Los otros tres están en alguna chomba, hay que encontrarla".'
)
GUION = """[IMAGEN: Un cuaderno abierto se seca junto a la estufa]
[TEXTO: Quemchi, Chiloé]
Elba reconoce su letra, pero ya no puede leerla.
[PAUSA 2 s]
[IMAGEN: Manos separan páginas pegadas]
Ahí tenía anotados cuarenta y tres puntos de tejido. Arreglar la casa costó casi trece millones de pesos.
El cuaderno no tenía arreglo.
"""


def tipos(r):
    return {x["tipo"] for x in r["problemas"] + r["bloqueantes"]}


@pytest.mark.parametrize("texto,n", [
    ("1987", 5), ("2019", 3), ("23:40", 2), ("$47.850.000", 8), ("11,3%", 5), ("412", 2), ("cien pesos", 2), ("1.000", 1), ("100", 1),
])
def test_cifras_cuentan_como_se_dicen(rv, texto, n):
    assert rv.palabras_habladas(texto) == n


def test_mide_solo_la_voz_y_suma_pausas(rv):
    r = rv.revisar(GUION, genero="guion", pauta=PAUTA)
    g = r["guion"]
    assert "IMAGEN" not in g["voz"] and "Manos" not in g["voz"] and "Quemchi" not in g["voz"]
    assert g["pausas"] == 2 and g["textos_en_pantalla"] == 1
    assert g["segundos"] == pytest.approx(g["palabras_habladas"] / 150 * 60 + 2, abs=0.1)
    assert r["veredicto"] == "APROBADO" and r["estado_fidelidad"] == "sin_alertas", tipos(r)


@pytest.mark.parametrize("texto", [
    "| Tiempo | Imagen | Voz | Texto en pantalla |\n|---|---|---|---|\n| 0:00–0:05 | Horno | Perdí plata el primer mes. | Talca, 2016 |\n| 0:05–0:09 | Pan | Hacía doscientas hallullas. | |",
    "IMAGEN: Horno\nTEXTO EN PANTALLA: Talca, 2016\nVOZ EN OFF: Perdí plata el primer mes.\n\nIMAGEN:\nPan sobre la mesa\nVOZ (JORGE): Hacía doscientas hallullas.",
    "**0:00–0:05**\n**Imagen:** Horno\n**Texto en pantalla:** Talca, 2016\n**Voz:** Perdí plata el primer mes.\n\n### Escena 2\n**Voz:** Hacía doscientas hallullas.",
    "[IMAGEN: Horno\nencendido]\n[TEXTO: Talca, 2016]\nJORGE (a cámara): Perdí plata el primer mes.\nJORGE: Hacía doscientas hallullas.",
])
def test_lee_los_formatos_habituales(rv, texto):
    g = rv.leer_guion(texto)
    assert " ".join(g["voz"].split()) == "Perdí plata el primer mes. Hacía doscientas hallullas."
    assert [t for _, t in g["pantalla"]] == ["Talca, 2016"]


def test_duracion_larga_bloquea_y_corta_solo_avisa(rv):
    largo = "\n".join(f"Elba volvió a la casa y encontró el cuaderno en el cajón número {n}." for n in ("dos", "tres", "cuatro", "cinco", "seis", "siete"))
    assert "guion_excede_duracion" in tipos(rv.revisar(largo, genero="guion", segundos=20))
    corto = rv.revisar(GUION, genero="guion", segundos=60)
    assert "guion_corto" in tipos(corto) and not corto["bloqueantes"]
    assert rv.revisar(GUION, genero="guion", segundos=17)["guion"]["cumple_duracion"] is True


def test_solo_acotaciones_no_es_guion(rv):
    assert "guion_sin_voz" in tipos(rv.revisar("[IMAGEN: Una casa]\n[SONIDO: Lluvia]", genero="guion"))


@pytest.mark.parametrize("frase,alerta", [
    ("Costó casi trece millones de pesos.", False),
    ("Costó más de doce millones de pesos.", False),
    ("Costó más de trece millones de pesos.", True),
    ("Costó casi veinte millones de pesos.", True),
    ("Costó trece millones de pesos.", True),
    ("Costó casi 13 millones de pesos.", False),
    ("Costó 12,87 millones de pesos.", False),
    ("Costó 15 millones de pesos.", True),
    ("Costó 12 millones 870 mil pesos.", False),
    ("Costó doce millones ochocientos setenta mil pesos.", False),
    ("Costó 12 millones 780 mil pesos.", True),
])
def test_redondeo_oral_respaldado_o_falso(rv, frase, alerta):
    r = rv.revisar("Elba miró la casa. " + frase, genero="guion", pauta=PAUTA)
    assert ("cifra_no_en_pauta" in tipos(r)) is alerta


@pytest.mark.parametrize("frase,alerta", [("seis millones y medio", False), ("6 millones y medio", False), ("siete millones y medio", True)])
def test_millones_y_medio(rv, frase, alerta):
    r = rv.revisar(f"Le ofrecieron {frase} de pesos por el bote.", genero="guion", pauta="Le ofrecieron $6.500.000 por el bote.")
    assert ("cifra_no_en_pauta" in tipos(r)) is alerta


def test_hora_hablada_y_seleccion_de_hechos(rv):
    pauta = "El 14 de agosto de 2023, a las 23:40, Hernán Pizarro terminaba su recorrido de 26 kilómetros."
    r = rv.revisar("Son las doce menos veinte. Hernán Pizarro termina su recorrido.", genero="guion", pauta=pauta)
    assert not {"cifra_no_en_pauta", "hecho_omitido"} & tipos(r)
    inventado = rv.revisar("Hernán Pizarro llamó a su esposa, Carmen Valdebenito.", genero="guion", pauta=pauta)
    assert "entidad_no_en_pauta" in tipos(inventado)


def test_etapa_judicial(rv):
    pauta = "Mauricio Lara fue formalizado por presunta apropiación indebida. No hay sentencia."
    assert "etapa_judicial_omitida" in tipos(rv.revisar("Mauricio Lara sacó la plata y no volvió.", genero="guion", pauta=pauta))
    assert "etapa_judicial_omitida" not in tipos(
        rv.revisar("Mauricio Lara está formalizado. No hay sentencia.", genero="guion", pauta=pauta))


@pytest.mark.parametrize("texto,tipo", [
    ("Hola, hoy les voy a contar algo. Elba perdió su cuaderno.", "guion_molde"),
    ("Elba guardó el cuaderno. Lo que pasó después te sorprenderá.", "guion_molde"),
    ("Elba abrió el cajón. Todo cambió cuando vio el agua.", "guion_molde"),
    ("Elba teje de nuevo. Porque al final, lo importante es la familia.", "guion_moraleja"),
    ("Elba teje de nuevo. Suscríbete para más historias.", "guion_cta_no_pedido"),
    ("Costó $12.870.000 y subió 20%.", "guion_cifra_escrita"),
    ("Sin luz. Sin agua. Sin ayuda. Sin casa. Elba esperó.", "guion_rafaga"),
    ("[TEXTO: Una tejedora de Quemchi perdió en una noche los puntos que le enseñó su madre]\nElba teje.", "guion_texto_en_pantalla_largo"),
])
def test_moldes(rv, texto, tipo):
    assert tipo in tipos(rv.revisar(texto, genero="guion"))


def test_cta_pedido_se_acepta(rv):
    r = rv.revisar("Elba teje de nuevo. Suscríbete para más historias.", genero="guion", pauta="Historia de Elba. Cierra con llamado a la acción.")
    assert "guion_cta_no_pedido" not in tipos(r)


def test_segundos_solo_en_guion(rv):
    with pytest.raises(ValueError):
        rv.revisar("Hola.", genero="noticia", segundos=60)
    with pytest.raises(ValueError):
        rv.revisar("Hola.", genero="guion", segundos=0)


def test_linea_apunta_al_original(rv):
    r = rv.revisar(GUION + "\n[IMAGEN: Mar]\nCostó $300 y ya.", genero="guion")
    p = next(x for x in r["problemas"] if x["tipo"] == "guion_cifra_escrita")
    assert p["linea"] == GUION.count("\n") + 3


def test_cli_solo_voz_y_mcp(rv, tmp_path):
    f = tmp_path / "g.md"
    f.write_text(GUION, encoding="utf-8")
    voz = subprocess.run([sys.executable, str(RUTA), str(f), "--genero", "guion", "--solo-voz"], capture_output=True, text=True, check=True).stdout
    assert voz.startswith("Elba reconoce") and "[" not in voz
    p = subprocess.run([sys.executable, str(RUTA), str(f), "--genero", "guion", "--segundos", "18", "--json"], capture_output=True, text=True)
    assert json.loads(p.stdout)["guion"]["segundos_objetivo"] == 18
    r = mcp_server.ejecutar_herramienta("revisar_texto", {"texto": GUION, "genero": "guion", "segundos": 17, "ppm": 150})
    assert r["guion"]["cumple_duracion"] is True
    guia = mcp_server.ejecutar_herramienta("guia_por_genero", {"genero": "guion"})
    assert guia["escenario"] == "guion" and "De la idea a la historia" in guia["guia"]
    real = mcp_server.ejecutar_herramienta("guia_por_genero", {"genero": "guion", "hechos_reales": True})
    assert real["archivo"] == "references/guion_real.md" and "ordenar y callar" in real["guia"]
    html = tmp_path / "g.html"
    mcp_server.ejecutar_herramienta("exportar_informe_html", {"texto": GUION, "genero": "guion", "segundos": 18, "salida_html": str(html)})
    assert html.stat().st_size > 1000


def test_escena_actuada_mide_por_tiempos_marcados(rv):
    escena = "[0:00–0:30]\nIMAGEN: Cocina.\nROSA: ¿Dónde están?\n\n[0:30–1:00]\nIMAGEN: La mesa vacía.\nPEDRO: Donde siempre.\n"
    r = rv.revisar(escena, genero="guion", segundos=60)
    assert r["guion"]["cumple_duracion"] is True and "guion_corto" not in tipos(r)
    assert rv.revisar(escena, genero="guion", segundos=120)["guion"]["cumple_duracion"] is False


def test_avisa_demasiadas_tomas(rv):
    frase = "IMAGEN: Elba {}.\nVOZ: Elba busca el cuaderno en otro cajón.\n"
    muchas = "".join(frase.format(n) for n in range(14))
    pocas = "".join(frase.format(n) if n % 2 else "VOZ: Elba sigue buscando su cuaderno.\n" for n in range(14))
    assert "guion_muchos_planos" in tipos(rv.revisar(muchas, genero="guion", segundos=60))
    r = rv.revisar(pocas, genero="guion", segundos=60)
    assert r["guion"]["planos"] == 7 and "guion_muchos_planos" not in tipos(r)


def test_banco_congelado():
    filas = [json.loads(x) for x in (RAIZ / "datos/eval/skill/bench_guion_26.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len({f["id"] for f in filas}) == 26
    assert sum(f["particion"] == "reserva" for f in filas) == 20
    assert all(f["categoria"] == "guion" and f["restricciones"]["segundos"] == f["segundos"] for f in filas)


@pytest.mark.parametrize("banco,ronda,versiones,jueces", [
    ("bench_guion_b_12", "b", ("v8", "v81"), ("astra", "neon")),
    ("bench_guion_c_8", "c", ("v8", "v81"), ("astra", "neon")),
    ("bench_guion_d_14", "d", ("v81", "neon"), ("astra", "sonnet")),
    ("bench_guion_e_12", "e", ("v81", "combinada"), ("astra", "sonnet")),
])
def test_rondas_completas(banco, ronda, versiones, jueces):
    base = RAIZ / "datos/eval/skill"

    def leer(ruta):
        return {json.loads(x)["id"] for x in ruta.read_text(encoding="utf-8").splitlines()}

    ids = leer(base / f"{banco}.jsonl")
    assert len(ids) == int(banco.rsplit("_", 1)[1])
    for version in versiones:
        assert leer(base / f"piloto-guion/{ronda}_{version}.jsonl") == ids
    for juez in jueces:
        assert leer(base / f"juicio/guion_{ronda}_{juez}_veredictos.jsonl") == ids


def test_marcas_de_tiempo_optimistas(rv):
    bloque = "[0:00–0:04]\nVOZ: Elba volvió a la casa esa misma tarde y encontró el cuaderno mojado en el cajón de abajo.\n\n[0:04–0:20]\nVOZ: Lo secó."
    p = next(x for x in rv.revisar(bloque, genero="guion")["problemas"] if x["tipo"] == "guion_tiempo_no_calza")
    assert p["linea"] == 1 and "L4" not in p["fragmento"]
    tabla = "| Tiempo | Voz |\n|---|---|\n| 0:00–0:20 | Elba secó el cuaderno. |\n| 0:20–0:22 | Tardó una semana entera en separar las páginas pegadas. |"
    p = next(x for x in rv.revisar(tabla, genero="guion")["problemas"] if x["tipo"] == "guion_tiempo_no_calza")
    assert p["linea"] == 4


def test_libreto_de_cine_separa_accion_y_dialogo(rv):
    texto = ("INT. COCINA. NOCHE\n\nROSA (50) lava una taza. La puerta se abre.\n\nPEDRO\n(casi sin voz)\nPerdí las llaves.\n\n"
             "Rosa no se da vuelta.\n\nROSA\nEstán en la mesa.\nDonde siempre.\n\nCORTE A NEGRO.\n")
    g = rv.leer_guion(texto)
    assert " ".join(g["voz"].split()) == "Perdí las llaves. Están en la mesa. Donde siempre."
    assert g["formato"] == "libreto" and g["hablantes"] == ["PEDRO", "ROSA"]
    r = rv.revisar(texto, genero="guion", segundos=60)
    assert "guion_corto" not in tipos(r) and r["guion"]["cumple_duracion"] is None
