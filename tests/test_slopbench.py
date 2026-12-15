"""Tests de SlopBench-CL, de las plantillas de síntesis y del set OOD de evaluación."""

from __future__ import annotations

import json
import random
import statistics
from collections import Counter
from pathlib import Path

import pytest

from cadencia_cl import prompts_sintesis as ps
from cadencia_cl.slopbench import (
    analizar_texto,
    detectar_unicode_invisible,
    dividir_oraciones,
    evaluar_corpus,
    main,
    mattr,
    mtld,
    plegar,
)

RAIZ = Path(__file__).resolve().parents[1]
OOD = RAIZ / "datos" / "eval" / "ood_prompts.jsonl"

# ---------------------------------------------------------------------------
# Muestras. Las "humanas" imitan prosa periodística chilena con datos ficticios;
# las "IA" reproducen el registro típico de un LLM genérico en español.
# ---------------------------------------------------------------------------

HUMANO_NOTICIA = """\
La Municipalidad de Temuco cerró ayer el paso peatonal de calle Montt con Balmaceda, a dos cuadras del Mercado, después de que una inspección detectara grietas en la losa. El cierre durará al menos tres semanas.

El director de Obras, Hernán Quilaqueo, explicó que la estructura tiene más de cuarenta años y que nunca recibió una mantención mayor. "No vamos a esperar a que alguien se caiga", dijo.

Los locatarios del sector reclamaron por la falta de aviso. Rosa Painemal, que vende verduras en la esquina desde 1998, contó que se enteró por un cartel pegado con cinta. Calcula que el lunes vendió la mitad que una semana normal.

La reparación costará cerca de 180 millones de pesos y se financiará con fondos del gobierno regional. Mientras tanto, los peatones deberán cruzar por Prat, donde no hay semáforo. Carabineros dispuso un funcionario en la intersección durante las horas punta.
"""

HUMANO_COLUMNA = """\
Cada invierno repetimos la misma escena. Las urgencias se llenan, los pasillos de los hospitales se convierten en salas de espera y alguien en el Ministerio anuncia camas adicionales. En marzo nadie se acuerda.

El problema no está en los hospitales. Está antes, en el consultorio de barrio que atiende con la mitad de los médicos que necesita y que cierra a las cinco de la tarde, justo cuando la gente sale de la pega. Quien no alcanza a pedir hora termina en la urgencia con un resfrío que se complicó.

Hace diez años, en Puente Alto, un Cesfam probó abrir hasta las ocho. Las consultas de urgencia del hospital cercano bajaron. No mucho, pero bajaron. El programa duró dos años y se acabó cuando cambió la administración municipal.

Nadie discute que la atención primaria es barata comparada con una hospitalización. Lo que falta es paciencia política para financiar algo cuyos resultados se ven en cinco años y no en una campaña. Mientras esa cuenta no cambie, el próximo invierno va a ser igual a este.
"""

HUMANO_EDITORIAL = """\
El proyecto que busca trasladar a los gobiernos regionales la decisión sobre el transporte público fuera de Santiago llega con un año de atraso y con menos plata de la prometida. Aun así, conviene aprobarlo.

Hoy un recorrido de micro en Antofagasta o en Puerto Montt se define en oficinas que quedan a mil kilómetros. Los horarios responden a licitaciones diseñadas para la capital, con supuestos de demanda que no calzan con ciudades largas, de cerros, o con barrios que crecieron sin planificación.

El reparo de la oposición es razonable: varios gobiernos regionales no tienen equipos técnicos para licitar ni fiscalizar. La respuesta no puede ser mantener el centralismo, sino exigir que el traspaso sea gradual y que el Ministerio de Transportes acompañe los primeros contratos.

La ley deja abiertas preguntas sobre el subsidio espejo y sobre quién responde si un operador quiebra. El Congreso tiene tiempo para corregirlas. Lo que no tiene es una excusa para seguir postergando la discusión.
"""

IA_COLUMNA = """\
En un mundo cada vez más interconectado, la salud primaria se ha convertido en la piedra angular de cualquier sistema sanitario moderno. No se trata solo de atender enfermedades, sino de construir comunidades más sanas, resilientes e inclusivas.

Es importante destacar que la atención primaria juega un papel fundamental en la prevención. Además, permite reducir costos de manera significativa. Asimismo, fortalece el vínculo entre los equipos de salud y la comunidad. Por otro lado, contribuye a descongestionar los hospitales.

Cabe destacar que los consultorios enfrentan desafíos complejos. Sin embargo, con un enfoque integral y una mirada holística, es posible navegar las complejidades del sistema. La clave está en la colaboración, la innovación y la equidad.

En definitiva, la salud primaria no es un lujo, es una necesidad. El futuro de nuestro sistema de salud depende de las decisiones que tomemos hoy. Solo así podremos construir un futuro más justo y sostenible para todos.
"""

IA_NOTICIA = """\
**Contexto:** En la actualidad, la ciudad de Temuco enfrenta un importante desafío en materia de infraestructura urbana.

**Hechos clave:** La Municipalidad decidió cerrar el paso peatonal de calle Montt — una medida que, sin lugar a dudas, impactará a cientos de vecinos — tras detectar grietas en la estructura.

Es fundamental señalar que esta decisión pone de manifiesto la importancia de la seguridad, la planificación y la transparencia. Asimismo, los comerciantes del sector expresaron su preocupación. Además, las autoridades destacaron el compromiso con la comunidad.

En este contexto, la reparación representa una oportunidad transformadora para la ciudad. En conclusión, este episodio es un testimonio de la resiliencia de los temuquenses y abre nuevas puertas hacia un futuro más seguro.
"""

IA_CHATBOT = """\
¡Claro! Aquí tienes un texto sobre la educación técnica en Chile.

Hoy en día, la educación técnico-profesional desempeña un rol crucial en el desarrollo del país. Más que una alternativa, es un verdadero catalizador de oportunidades. A continuación, exploraremos sus principales beneficios.

- Empleabilidad: los egresados acceden rápidamente al mercado laboral.
- Innovación: fomenta la creatividad, la adaptabilidad y la colaboración.
- Equidad: abre un mundo de posibilidades para jóvenes vulnerables.

En resumen, la educación técnica es un faro de esperanza para miles de familias. Espero que esta información te sea útil. Si tienes alguna pregunta, no dudes en consultarme.
"""

IA_MODERADA = """\
La vivienda se ha transformado en uno de los principales problemas que enfrentan las familias chilenas. En los últimos años, el precio de los arriendos ha aumentado de forma sostenida, mientras que los sueldos no han crecido al mismo ritmo.

Esta situación ha generado que muchas familias deban destinar una parte importante de sus ingresos al pago del arriendo. Además, el número de familias allegadas ha aumentado en distintas comunas del país. Por otro lado, los campamentos han crecido en las periferias de las ciudades.

Para enfrentar este problema, es necesario avanzar en políticas públicas que permitan aumentar la oferta de viviendas. Asimismo, se requiere una mayor coordinación entre el Estado, los municipios y el sector privado. En este sentido, la colaboración entre los distintos actores será clave para encontrar soluciones.

En definitiva, la vivienda no es solo un problema económico, sino también un desafío social que requiere respuestas urgentes y sostenibles.
"""

HUMANOS = [HUMANO_NOTICIA, HUMANO_COLUMNA, HUMANO_EDITORIAL]
IAS = [IA_COLUMNA, IA_NOTICIA, IA_CHATBOT]


# ---------------------------------------------------------------------------
# SlopBench-CL: separación humano vs. IA
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("texto", HUMANOS, ids=["noticia", "columna", "editorial"])
def test_prosa_humana_queda_baja(texto: str) -> None:
    r = analizar_texto(texto)
    assert r["slop_index"] <= 14, r["componentes"]
    assert r["puertas"]["slop"]
    assert r["puertas"]["unicode_invisible"]


@pytest.mark.parametrize("texto", IAS, ids=["columna", "noticia", "chatbot"])
def test_prosa_ia_queda_alta(texto: str) -> None:
    r = analizar_texto(texto)
    assert r["slop_index"] >= 22, r["componentes"]
    assert not r["puertas"]["slop"]


def test_prosa_ia_moderada_en_rango_tipico() -> None:
    # Un LLM sin ajuste, sin caricatura: pocas muletillas pero ritmo y conectores de manual.
    r = analizar_texto(IA_MODERADA)
    assert 22 <= r["slop_index"] <= 48, r["componentes"]
    assert r["componentes"]["estructura"] > 0  # conectores al inicio de oración


def test_separacion_entre_corpus() -> None:
    humano = evaluar_corpus(HUMANOS)
    ia = evaluar_corpus(IAS)
    assert ia["slop_index"]["min"] > humano["slop_index"]["max"] + 10
    assert humano["puertas"]["slop"] and not ia["puertas"]["slop"]
    assert ia["ia_ismos_por_1000_palabras"] > 5 * max(humano["ia_ismos_por_1000_palabras"], 1)


def test_detecta_patrones_especificos() -> None:
    r = analizar_texto(IA_COLUMNA)
    ids = set(r["conteo_por_patron"])
    for esperado in (
        "en_un_mundo",
        "piedra_angular",
        "no_es_solo_sino",
        "es_importante_senalar",
        "juega_un_papel",
        "cabe_destacar",
        "enfoque_integral",
        "navegar_complejidades",
        "no_lujo_necesidad",
        "futuro_depende",
        "solo_asi_podremos",
    ):
        assert esperado in ids, esperado
    assert r["estructura"]["conectores_iniciales_ratio"] > 0.3
    assert r["estructura"]["triadas_abstractas"] >= 1


def test_estructura_markdown_y_rayas() -> None:
    r = analizar_texto(IA_NOTICIA)
    assert r["estructura"]["negritas_rotulo"] == 2
    assert r["estructura"]["rayas"] == 2
    chat = analizar_texto(IA_CHATBOT)
    assert chat["estructura"]["vinetas"] == 3
    assert chat["conteo_por_categoria"]["voz_chatbot"] >= 3
    # Con markdown permitido las viñetas no penalizan, pero la voz de chatbot sí.
    permitido = analizar_texto(IA_CHATBOT, permitir_markdown=True)
    assert permitido["componentes"]["estructura"] < chat["componentes"]["estructura"]
    assert permitido["slop_index"] >= 22


def test_contraste_negado_variantes() -> None:
    casos = [
        "Esto no es solo una reforma, es un cambio de época para el país entero.",
        "No se trata simplemente de gastar más, sino de gastar mejor en cada comuna.",
        "No se trata de tecnología. Se trata de personas que necesitan atención.",
        "Más que una ley, es una declaración de principios sobre el Estado.",
    ]
    for caso in casos:
        r = analizar_texto(caso)
        assert r["conteo_por_categoria"].get("contraste_negado", 0) >= 1, caso


def test_registro_extranjerismos_y_caricatura() -> None:
    peninsular = analizar_texto("Vosotros sabéis que el ordenador y el móvil no bastan. Coged el coche y venid.")
    assert "peninsular" in peninsular["registro"]["senales"]
    assert peninsular["componentes"]["registro"] > 3
    rioplatense = analizar_texto("Vos sos el que tenés que decidir si querés seguir en el proyecto.")
    assert "voseo_rioplatense" in rioplatense["registro"]["senales"]
    # "sabes" con tilde en la a no es voseo: no debe gatillar.
    tuteo = analizar_texto("Tú sabes que la decisión es difícil y que el plazo vence en marzo.")
    assert "voseo_rioplatense" not in tuteo["registro"]["senales"]
    caricatura = analizar_texto("Cachai que el proyecto po, es la raja, weón, al final salió altiro.")
    assert "caricatura_chilena" in caricatura["registro"]["senales"]
    assert analizar_texto(HUMANO_EDITORIAL)["registro"]["anclas_chilenas"] >= 3


def test_texto_vacio_y_minimo() -> None:
    vacio = analizar_texto("")
    assert vacio["slop_index"] >= 0 and vacio["n_palabras"] == 0
    corto = analizar_texto("Llovió toda la noche en Valdivia.")
    assert corto["slop_index"] < 15


# ---------------------------------------------------------------------------
# Unicode invisible
# ---------------------------------------------------------------------------


def test_unicode_invisible_posiciones_exactas() -> None:
    texto = "Hola\u200bmundo\n\ufeffSegunda\u00a0línea con\u00adguion y \u202emarca."
    r = detectar_unicode_invisible(texto)
    assert r["total"] == 5
    assert r["por_sigla"] == {"ZWSP": 1, "BOM": 1, "NBSP": 1, "SHY": 1, "RLO": 1}
    assert r["por_tipo"] == {
        "ancho_cero": 2,
        "espacio_no_estandar": 1,
        "guion_blando": 1,
        "direccional": 1,
    }
    indices = [p["indice"] for p in r["posiciones"]]
    assert indices == [i for i, c in enumerate(texto) if c in "\u200b\ufeff\u00a0\u00ad\u202e"]
    primero, segundo = r["posiciones"][0], r["posiciones"][1]
    assert (primero["linea"], primero["columna"], primero["codepoint"]) == (1, 5, "U+200B")
    assert (segundo["linea"], segundo["columna"], segundo["sigla"]) == (2, 1, "BOM")


@pytest.mark.parametrize(
    "caracter,sigla",
    [
        ("\u200c", "ZWNJ"),
        ("\u200d", "ZWJ"),
        ("\u2060", "WJ"),
        ("\u200e", "LRM"),
        ("\u200f", "RLM"),
        ("\u2066", "LRI"),
        ("\u202f", "NNBSP"),
        ("\u3000", "IDSP"),
        ("\u2028", "LSEP"),
        ("\U000e0041", "TAG U+E0041"),
    ],
)
def test_unicode_invisible_catalogo(caracter: str, sigla: str) -> None:
    r = detectar_unicode_invisible(f"antes{caracter}después")
    assert r["total"] == 1
    assert r["por_sigla"] == {sigla: 1}
    assert r["posiciones"][0]["indice"] == 5


def test_unicode_limpio_y_puerta() -> None:
    limpio = "Texto normal con tildes, eñes, «comillas» y raya — sin nada raro.\n\tTabulado."
    assert detectar_unicode_invisible(limpio)["total"] == 0
    sucio = analizar_texto(HUMANO_NOTICIA.replace(" ", "\u200b", 1))
    assert sucio["unicode_invisible"]["total"] == 1
    assert not sucio["puertas"]["unicode_invisible"]
    corpus = evaluar_corpus([HUMANO_COLUMNA, HUMANO_NOTICIA.replace("La", "\ufeffLa", 1)])
    assert corpus["unicode_invisible"]["total"] == 1
    assert corpus["unicode_invisible"]["textos_afectados"] == 1
    assert not corpus["puertas"]["unicode_invisible"]


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def test_plegar_conserva_largo_y_enie() -> None:
    texto = "Ñuñoa, ÁRBOL, pingüino, acción"
    plegado = plegar(texto)
    assert plegado == "ñuñoa, arbol, pinguino, accion"
    assert len(plegado) == len(texto)


def test_dividir_oraciones_abreviaturas() -> None:
    texto = "El Sr. Pérez llegó a la Av. Matta a las 9. Luego habló con la Dra. Soto. ¿Y después? Nada."
    oraciones = dividir_oraciones(texto)
    assert oraciones == [
        "El Sr. Pérez llegó a la Av. Matta a las 9.",
        "Luego habló con la Dra. Soto.",
        "¿Y después?",
        "Nada.",
    ]


def test_diversidad_lexica() -> None:
    repetido = ["la", "casa"] * 100
    variado = [f"p{i}" for i in range(200)]
    assert mattr(repetido) < 0.1
    assert mattr(variado) > 0.99
    assert mtld(variado) > mtld(repetido)


def test_cli_jsonl(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    archivo = tmp_path / "gen.jsonl"
    filas = [{"id": 1, "texto": HUMANO_COLUMNA}, {"id": 2, "messages": [{"role": "assistant", "content": IA_COLUMNA}]}]
    archivo.write_text("\n".join(json.dumps(f, ensure_ascii=False) for f in filas), encoding="utf-8")
    codigo = main([str(archivo), "--estricto"])
    salida = json.loads(capsys.readouterr().out)
    assert salida["n_textos"] == 2
    assert codigo == 1  # la media supera el umbral por la muestra IA
    assert salida["peores"][0] == 1


# ---------------------------------------------------------------------------
# Plantillas de síntesis (lado del input)
# ---------------------------------------------------------------------------


def test_tarea_a_reescritura() -> None:
    rng = random.Random(7)
    mensajes = ps.prompt_borrador_rigido(HUMANO_NOTICIA, rng=rng)
    assert [m["role"] for m in mensajes] == ["system", "user"]
    assert "180 millones" in mensajes[1]["content"]
    ejemplo = ps.construir_ejemplo_reescritura(HUMANO_NOTICIA, IA_NOTICIA, rng=rng)
    assert ejemplo["tarea"] == "reescritura"
    assert ejemplo["messages"][-1] == {"role": "assistant", "content": HUMANO_NOTICIA.strip()}
    assert IA_NOTICIA.strip() in ejemplo["messages"][-2]["content"]
    assert HUMANO_NOTICIA.strip() not in ejemplo["messages"][-2]["content"]


def test_verificar_preservacion() -> None:
    bueno = ps.verificar_preservacion(HUMANO_NOTICIA, HUMANO_NOTICIA)
    assert bueno["proporcion"] == 1.0 and bueno["aprobado"]
    malo = ps.verificar_preservacion(HUMANO_NOTICIA, "Se cerró un paso peatonal en una ciudad del sur.")
    assert not malo["aprobado"]
    assert "1998" in malo["faltantes"]


def test_tarea_b_desde_brief() -> None:
    rng = random.Random(3)
    mensajes = ps.prompt_extraer_brief(HUMANO_COLUMNA)
    assert "JSON" in mensajes[0]["content"] or "JSON" in mensajes[1]["content"]
    respuesta = '```json\n{"hechos_clave": ["Un Cesfam de Puente Alto abrió hasta las ocho"], "tesis": "Falta paciencia política para financiar la atención primaria", "tono": "crítico", "audiencia": "lectores de diario", "genero": "columna"}\n```'
    brief = ps.parsear_brief(respuesta)
    assert brief["genero"] == "columna"
    ejemplo = ps.construir_ejemplo_desde_brief(HUMANO_COLUMNA, brief, rng=rng)
    assert ejemplo["messages"][0]["role"] == "system"
    assert ejemplo["messages"][0]["content"] in ps.SYSTEM_PROMPTS_CHILE.values()
    assert ejemplo["messages"][-1]["content"] == HUMANO_COLUMNA.strip()
    assert "Puente Alto" in ejemplo["messages"][1]["content"]


def test_tarea_c_anclas_formato_validas() -> None:
    subtipos: Counter[str] = Counter()
    for semilla in range(40):
        rng = random.Random(semilla)
        for texto in HUMANOS:
            ejemplo = ps.generar_ancla_formato(texto, rng=rng)
            subtipos[ejemplo["subtipo"]] += 1
            assert ps.validar_ancla(ejemplo), ejemplo
            assert detectar_unicode_invisible(json.dumps(ejemplo, ensure_ascii=False))["total"] == 0
    assert len(subtipos) >= 4


def test_asignacion_de_tareas_proporciones() -> None:
    tareas = ps.asignar_tareas(1000, semilla=11)
    conteo = Counter(tareas)
    assert 0.07 <= conteo["anclas_formato"] / 1000 <= 0.11
    assert conteo["reescritura"] > 0 and conteo["desde_brief"] > 0
    assert tareas == ps.asignar_tareas(1000, semilla=11)


def test_instrucciones_variadas() -> None:
    rng = random.Random(1)
    vistas = {ps.instruccion_reescritura("BORRADOR", rng=rng) for _ in range(60)}
    assert len(vistas) >= 30
    assert all("BORRADOR" in v for v in vistas)
    for v in vistas:
        assert analizar_texto(v)["unicode_invisible"]["total"] == 0


# ---------------------------------------------------------------------------
# Set OOD de evaluación
# ---------------------------------------------------------------------------


def _filas_ood() -> list[dict]:
    with OOD.open(encoding="utf-8") as fh:
        return [json.loads(linea) for linea in fh if linea.strip()]


def test_ood_esquema_y_distribucion() -> None:
    filas = _filas_ood()
    assert len(filas) == 30
    assert len({f["id"] for f in filas}) == 30
    conteo = Counter(f["categoria"] for f in filas)
    assert conteo == {"columna": 8, "editorial": 6, "noticia": 8, "correo": 5, "formato": 3}
    for f in filas:
        assert set(f) >= {"id", "categoria", "system", "user", "restricciones"}
        assert isinstance(f["system"], str) and len(f["system"]) > 40
        assert isinstance(f["user"], str) and len(f["user"]) > 60
        assert isinstance(f["restricciones"], dict)
        if f["categoria"] in {"noticia", "correo"}:
            hechos = f["restricciones"].get("hechos_obligatorios")
            assert hechos and all(h in f["user"] for h in hechos), f["id"]
        if f["categoria"] == "formato":
            assert f["restricciones"].get("formato_json") is True
            assert isinstance(f["restricciones"].get("max_palabras"), int)


def test_ood_sin_unicode_invisible_ni_slop_en_prompts() -> None:
    crudo = OOD.read_text(encoding="utf-8")
    assert detectar_unicode_invisible(crudo)["total"] == 0
    # Los prompts no deben modelar el estilo que queremos erradicar.
    indices = [analizar_texto(f["user"])["slop_index"] for f in _filas_ood()]
    assert statistics.fmean(indices) < 15


def test_guia_estilo_existe_y_limpia() -> None:
    guia = (RAIZ / "docs" / "guia-estilo-chileno.md").read_text(encoding="utf-8")
    assert detectar_unicode_invisible(guia)["total"] == 0
    assert "Rúbrica" in guia or "rúbrica" in guia


def test_catalogo_slopbench_detecta_patrones_con_ene() -> None:
    texto = (
        "Cabe señalar que la comuna avanza. Es importante señalar que esto importa. "
        "Vale la pena señalar el cambio. El municipio desempeña un papel central. "
        "En los últimos años, la ciudad ha transformado su centro."
    )
    r = analizar_texto(texto)
    ids = set(r["conteo_por_patron"])
    assert {
        "cabe_destacar",
        "es_importante_senalar",
        "vale_la_pena_destacar",
        "juega_un_papel",
        "en_los_ultimos_anos_transformado",
    } <= ids


def test_profesional_prompts_sin_unicode_invisible_ni_slop() -> None:
    prof = RAIZ / "datos" / "eval" / "profesional_prompts.jsonl"
    crudo = prof.read_text(encoding="utf-8")
    assert detectar_unicode_invisible(crudo)["total"] == 0
    filas = [json.loads(linea) for linea in crudo.splitlines() if linea.strip()]
    assert len(filas) == 12
    indices = [analizar_texto(f["user"])["slop_index"] for f in filas]
    assert statistics.fmean(indices) < 15
