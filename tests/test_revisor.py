"""Tests del revisor determinista empaquetado con la Skill (skills/.../scripts/revisar.py)."""

from __future__ import annotations

import ast
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

RUTA = Path(__file__).resolve().parents[1] / "skills/escritura-chilena-humana/scripts/revisar.py"


@pytest.fixture(scope="module")
def rv():
    spec = importlib.util.spec_from_file_location("revisar_test", RUTA)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


HUMANO = (
    "La Municipalidad de Ovalle abrió el lunes 9 de junio un nuevo centro de atención para adultos mayores "
    "en la población Limarí, con una inversión de 210 millones de pesos.\n\n"
    "En su primer día atendió a 64 personas, según informó la alcaldesa, Marta Díaz. \"Esperábamos la mitad\", dijo.\n\n"
    "El recinto funcionará de lunes a viernes, de 8:30 a 17:30. Por ahora no hay atención los fines de semana, "
    "aunque el municipio evalúa abrir los sábados desde agosto (si se aprueba el presupuesto regional).\n\n"
    "Quienes quieran inscribirse deben llevar su carnet y una boleta de servicios."
)

IA = (
    "En un mundo cada vez más interconectado, la atención de los adultos mayores juega un papel fundamental. "
    "No se trata solo de un servicio, se trata de un compromiso con la comunidad.\n\n"
    "Cabe destacar que el nuevo centro representa un avance significativo, generando así un impacto positivo "
    "y evidenciando la importancia de la colaboración.\n\n"
    "En conclusión, solo así podremos construir un futuro más justo y sostenible para todos."
)


def test_solo_biblioteca_estandar():
    arbol = ast.parse(RUTA.read_text(encoding="utf-8"))
    modulos = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            modulos.update(a.name.split(".")[0] for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            modulos.add(nodo.module.split(".")[0])
    permitidos = {"__future__", "argparse", "json", "math", "re", "sys", "unicodedata", "collections"}
    assert modulos <= permitidos, modulos - permitidos


def test_determinista(rv):
    a = rv.revisar(IA)
    b = rv.revisar(IA)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_humano_mejor_que_ia(rv):
    h, i = rv.revisar(HUMANO), rv.revisar(IA)
    assert h["nota"] > i["nota"] + 20
    tipos = {p["tipo"] for p in i["problemas"]}
    assert {"en_un_mundo", "juega_un_papel", "cabe_destacar", "solo_asi_podremos"} <= tipos


def test_rapido(rv):
    texto = (HUMANO + "\n\n") * 6
    t0 = time.perf_counter()
    rv.revisar(texto)
    assert time.perf_counter() - t0 < 1.0


@pytest.mark.parametrize(
    "texto,tipo",
    [
        ("# Título\n\nTexto normal de prueba que sigue.", "titulo_markdown"),
        ("Un texto con **negritas** en medio.", "negrita"),
        ("Intro:\n\n- uno\n- dos\n- tres.", "vinetas"),
        ("¡Claro! Aquí va el texto que pediste sobre la feria.", "voz_de_asistente"),
        ("El texto termina bien. Espero que esto te sea útil.", "voz_de_asistente"),
        ("La feria abrió el lunes.\n\nPor: Juan Pérez", "firma_o_relleno_web"),
        ("La feria abrió el lunes y vendió mucho", "termina_cortado"),
        ("La feria abrió​ el lunes.", "unicode_invisible"),
        ("La feria abrió el lunes en el centro 市场 de la ciudad.", "otro_alfabeto"),
        ("La feria tuvo mucho feedback and insights de los vecinos.", "palabras_en_ingles"),
        ("La feria abrió el lunes 🎉 en el centro.", "emoji"),
    ],
)
def test_bloqueantes(rv, texto, tipo):
    r = rv.revisar(texto)
    assert tipo in {b["tipo"] for b in r["bloqueantes"]}
    assert r["veredicto"] == "CORREGIR"


def test_largo(rv):
    r = rv.revisar(HUMANO, min_palabras=200)
    assert "muy_corto" in {b["tipo"] for b in r["bloqueantes"]}
    r = rv.revisar(HUMANO, max_palabras=50)
    assert "muy_largo" in {b["tipo"] for b in r["bloqueantes"]}


def test_bucle(rv):
    frase = "la comuna necesita más buses nocturnos para la gente que vuelve tarde"
    r = rv.revisar(f"{frase}. {frase}. {frase}. Fin del texto.")
    tipos = {b["tipo"] for b in r["bloqueantes"]}
    assert "bucle" in tipos or "oracion_repetida" in tipos


def test_nombre_propio_en_ingles_no_bloquea(rv):
    r = rv.revisar("Lo publicó The Clinic y lo citó el Journal of Economics el martes pasado en Santiago.")
    assert "palabras_en_ingles" not in {b["tipo"] for b in r["bloqueantes"]}


def test_cliche_dentro_de_cita_no_penaliza(rv):
    con_cita = 'El alcalde dijo: "este centro juega un papel fundamental para los vecinos". La obra costó 210 millones.'
    sin_cita = "El centro juega un papel fundamental para los vecinos. La obra costó 210 millones."
    tipos_cita = {p["tipo"] for p in rv.revisar(con_cita)["problemas"]}
    tipos_sin = {p["tipo"] for p in rv.revisar(sin_cita)["problemas"]}
    assert "juega_un_papel" not in tipos_cita
    assert "juega_un_papel" in tipos_sin


def test_fidelidad_cifras_y_citas(rv):
    pauta = "El centro costó 210 millones de pesos y atendió a 64 personas. La alcaldesa dijo: 'esperábamos la mitad'."
    texto = 'El centro costó 210 millones y atendió a 85 personas. "Es el mejor centro de toda la región", dijo la alcaldesa.'
    r = rv.revisar(texto, pauta=pauta)
    tipos = [p["tipo"] for p in r["problemas"]]
    assert "cifra_no_en_pauta" in tipos
    assert "cita_no_en_pauta" in tipos
    assert [p["cifra"] for p in r["problemas"] if p["tipo"] == "cifra_no_en_pauta"] == ["85"]


def test_cifras_con_formato_chileno(rv):
    pauta = "Hubo 18400 clientes afectados y un tramo de 1.2 kilómetros."
    r = rv.revisar("El corte afectó a 18.400 clientes en un tramo de 1,2 kilómetros.", pauta=pauta)
    assert "cifra_no_en_pauta" not in {p["tipo"] for p in r["problemas"]}


def test_json(rv):
    ok = rv.revisar('{"titular": "Corte de agua en Lampa", "bajada": "Afecta a 12 sectores desde el lunes."}', formato="json")
    assert not ok["bloqueantes"]
    malo = rv.revisar('```json\n{"titular": "x"\n```', formato="json")
    tipos = {b["tipo"] for b in malo["bloqueantes"]}
    assert "json_en_bloque_de_codigo" in tipos and "json_invalido" in tipos


def test_registro_chileno(rv):
    r = rv.revisar("Vosotros sabéis que el alquiler del ordenador sale caro. Hay que coger el autobús temprano.")
    tipos = {p["tipo"] for p in r["problemas"]}
    assert {"vosotros", "alquiler", "lexico_peninsular", "coger", "lexico_doblaje"} <= tipos


def test_cli_json_y_codigo_salida(tmp_path):
    f = tmp_path / "t.md"
    f.write_text(IA, encoding="utf-8")
    p = subprocess.run([sys.executable, str(RUTA), str(f), "--json"], capture_output=True, text=True)
    assert p.returncode == 1
    datos = json.loads(p.stdout)
    assert datos["veredicto"] == "CORREGIR"
    p2 = subprocess.run([sys.executable, str(RUTA), "-"], input=HUMANO, capture_output=True, text=True)
    assert "NOTA" in p2.stdout


def test_horas_no_son_dos_puntos(rv):
    assert rv.extraer_rasgos("Abre de 8:30 a 17:30, de lunes a viernes.")["dos_puntos_100"] == 0
    assert rv.extraer_rasgos("La razón es simple: no hay plata.")["dos_puntos_100"] > 0


def test_aritmetica_de_la_pauta_no_es_invencion(rv):
    pauta = "Había 85 trabajadores y 30 fueron trasladados. El arriendo baja de 650 mil a 450 mil pesos."
    r = rv.revisar("Quedan 55 trabajadores. Te ahorras 200 mil pesos al mes.", pauta=pauta)
    assert not [p for p in r["problemas"] if p["tipo"] == "cifra_no_en_pauta"]


def test_sin_citas_en_pauta_no_se_castiga_no_citar(rv):
    texto = HUMANO.replace("«", "").replace("»", "").replace('"', "")
    sin = rv.revisar(texto, pauta="Escribe una columna sobre el transporte en Talca.")
    con = rv.revisar(texto)
    assert sin["prob_humano"] >= con["prob_humano"]


def test_muy_corto_dice_cuanto_falta(rv):
    r = rv.revisar(HUMANO, min_palabras=2000, max_palabras=2400)
    b = [b for b in r["bloqueantes"] if b["tipo"] == "muy_corto"][0]
    assert "Agrega unas" in b["consejo"] and "no da para más" in b["consejo"]


def test_saludo_y_asunto_no_son_dos_puntos(rv):
    assert rv.extraer_rasgos("Asunto: reunión\n\nEstimada Paula:\n\nTe escribo por la reunión del jueves.")["dos_puntos_100"] == 0


def test_hora_con_punto_y_porcentaje(rv):
    pauta = "Atiende de 8:30 a 17:30. El 60 % de las 120 becas irá a mujeres."
    r = rv.revisar("Atiende de 8.30 a 17.30 y 72 becas irán a mujeres.", pauta=pauta)
    assert not [p for p in r["problemas"] if p["tipo"] == "cifra_no_en_pauta"]


def test_un_palabra_corto_no_bloquea(rv):
    n = rv.contar_palabras(HUMANO)
    r = rv.revisar(HUMANO, min_palabras=n + 1)
    assert "muy_corto" not in {b["tipo"] for b in r["bloqueantes"]}
    assert "casi_corto" in {p["tipo"] for p in r["problemas"]}


def test_antitesis_con_coma_y_pregunta_en_noticia(rv):
    r = rv.revisar("La Clave Única no es una llave, es un candado. ¿Quiénes pueden postular? Los mayores de 60.", genero="noticia")
    tipos = {p["tipo"] for p in r["problemas"]}
    assert {"no_es_x_coma_es_y", "pregunta_en_noticia"} <= tipos


def test_corto_fiel_no_bloquea(rv):
    n = rv.contar_palabras(HUMANO)
    r = rv.revisar(HUMANO, min_palabras=int(n / 0.85))
    assert "muy_corto" not in {b["tipo"] for b in r["bloqueantes"]}
    assert "corto" in {p["tipo"] for p in r["problemas"]}


def test_muletillas_de_columna(rv):
    t = ("A mi juicio, la solución tiene dos partes. Primero, hay que ordenar los recorridos de micros en toda la ciudad. "
         "Segundo, los municipios deben planificar con datos reales. Es una falsa disyuntiva.")
    tipos = {p["tipo"] for p in rv.revisar(t, genero="columna")["problemas"]}
    assert {"a_mi_juicio", "enumeracion_ordinal", "falsa_disyuntiva"} <= tipos


def test_chilenismos_no_son_peninsulares(rv):
    r = rv.revisar("Los trabajadores del frigorífico pasan con coches de guagua por la vereda rota de la calle Maipú.")
    assert "lexico_peninsular" not in {p["tipo"] for p in r["problemas"]}
