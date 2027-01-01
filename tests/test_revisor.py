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
    permitidos = {"__future__", "argparse", "json", "math", "re", "sys", "unicodedata", "collections",
                  "hashlib", "os", "subprocess", "pathlib"}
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
    assert "Agrega unas" in b["consejo"] and "sin inventar" in b["consejo"]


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
    # En noticia (90-97 %) es problema graduado, no bloqueante; en columna (<95 %) sí bloquea.
    r_not = rv.revisar(HUMANO, genero="noticia", min_palabras=int(n / 0.93))
    assert "muy_corto" not in {b["tipo"] for b in r_not["bloqueantes"]}
    assert "corto" in {p["tipo"] for p in r_not["problemas"]}
    r_col = rv.revisar(HUMANO, genero="columna", min_palabras=int(n / 0.90))
    assert "muy_corto" in {b["tipo"] for b in r_col["bloqueantes"]}


def test_muletillas_de_columna(rv):
    t = ("A mi juicio, la solución tiene dos partes. Primero, hay que ordenar los recorridos de micros en toda la ciudad. "
         "Segundo, los municipios deben planificar con datos reales. Es una falsa disyuntiva.")
    tipos = {p["tipo"] for p in rv.revisar(t, genero="columna")["problemas"]}
    assert {"a_mi_juicio", "enumeracion_ordinal", "falsa_disyuntiva"} <= tipos


def test_chilenismos_no_son_peninsulares(rv):
    r = rv.revisar("Los trabajadores del frigorífico pasan con coches de guagua por la vereda rota de la calle Maipú.")
    assert "lexico_peninsular" not in {p["tipo"] for p in r["problemas"]}


def test_regex_con_ene_y_sin_tildes_en_catalogo(rv):
    """Ninguna regex plegada debe tener tildes sueltas ni perder matches por escribir n en vez de ñ."""
    import re as _re

    for pid, cat, _w, rx, _c in rv.CATALOGO + rv.REGISTRO:
        if cat == "voseo":
            continue
        assert not _re.search(r"[áéíóúüÁÉÍÓÚÜ]", rx), f"{pid} tiene tilde tras plegar(): {rx}"

    casos = [
        ("Cabe señalar que el proyecto avanza.", "cabe_destacar"),
        ("Es importante señalar que esto cambia todo.", "es_importante_senalar"),
        ("Vale la pena señalar el impacto real.", "vale_la_pena_destacar"),
        ("El municipio desempeña un papel central.", "juega_un_papel"),
        ("En los últimos años, la ciudad ha transformado su centro.", "ultimos_anos_transformado"),
        ("Es válido señalar que faltan recursos.", "concesion_diplomatica"),
    ]
    for frase, esperado in casos:
        tipos = {p["tipo"] for p in rv.revisar(frase)["problemas"]}
        assert esperado in tipos, f"Falló {esperado} en: {frase!r} (obtenido: {tipos})"


def test_nuevos_contrastes_y_dos_puntos_dramaticos(rv):
    t = (
        "El problema no viene de los proveedores, sino de la gerencia. "
        "El trámite no es más riguroso; solo es más lento. "
        "Su consecuencia es conocida: nadie entrega a tiempo."
    )
    tipos = {p["tipo"] for p in rv.revisar(t)["problemas"]}
    assert {"no_viene_sino", "no_es_mas_solo_es", "dos_puntos_dramaticos"} <= tipos


def test_dos_puntos_legitimos_en_citas_y_listas_no_suman(rv):
    cita = 'La alcaldesa dijo: "No vamos a cerrar el recinto".'
    lista_linea = "Hay tres alternativas disponibles: reparar el techo, cambiar el piso o trasladar la oficina."
    lista_bloque = "Acuerdos tomados:\n- Migrar las cuentas.\n- Revisar tarifas."
    assert rv.extraer_rasgos(cita)["dos_puntos_100"] == 0
    assert rv.extraer_rasgos(lista_linea)["dos_puntos_100"] == 0
    assert rv.extraer_rasgos(lista_bloque)["dos_puntos_100"] == 0


def test_cifras_en_palabras_contra_pauta(rv):
    pauta = "La ruta mide 3.000 metros y cerró durante tres semanas."
    ok = rv.revisar("La ruta mide tres mil metros y estuvo cerrada veintiún días.", pauta=pauta)
    assert not [p for p in ok["problemas"] if p["tipo"] == "cifra_no_en_pauta"]

    malo = rv.revisar("La ruta mide cinco mil metros y afectó a cincuenta familias.", pauta=pauta)
    cifras = [p["cifra"] for p in malo["problemas"] if p["tipo"] == "cifra_no_en_pauta"]
    assert "cinco mil" in cifras and "cincuenta" in cifras


def test_entidades_inventadas_contra_pauta(rv):
    pauta = "La Municipalidad de Chillán inauguró un centro en villa Los Volcanes. Habló Carolina Fuentealba."
    ok = rv.revisar(
        "Será la Municipalidad de Chillán la que opere el centro en villa Los Volcanes, explicó Carolina Fuentealba.",
        genero="noticia",
        pauta=pauta,
    )
    assert not [p for p in ok["problemas"] if p["tipo"] == "entidad_no_en_pauta"]

    malo = rv.revisar(
        "El centro de villa Los Volcanes fue diseñado junto a Pedro Tapia y la Fundación Futuro Austral.",
        genero="noticia",
        pauta=pauta,
    )
    entidades = [p["entidad"] for p in malo["problemas"] if p["tipo"] == "entidad_no_en_pauta"]
    assert any("Pedro Tapia" in e for e in entidades)
    assert any("Futuro Austral" in e for e in entidades)


def test_generos_profesionales_linkedin_minuta_comunicado(rv):
    broetry = (
        "Hoy quiero compartir un aprendizaje clave.\n\n"
        "Ayer fallamos en un despacho.\n\n"
        "Nadie buscó culpables.\n\n"
        "Cambiamos el horario.\n\n"
        "Bajaron los reclamos.\n\n"
        "¿Y tú, qué opinas? Te leo en comentarios."
    )
    r_li = rv.revisar(broetry, genero="linkedin")
    tipos_li = {p["tipo"] for p in r_li["problemas"]}
    assert "linkedin_slop" in tipos_li
    assert "broetry_linkedin" in tipos_li

    minuta = (
        "Minuta comité comercial (12 de noviembre)\n\n"
        "Acuerdos:\n"
        "- Migrar 140 cuentas heredadas antes del 20 de diciembre (Rodrigo Salgado).\n"
        "- Revisar tarifas con Chilexpress hasta el 25 de noviembre (Marcela Pinto)."
    )
    pauta_m = "Reunión 12 de noviembre: migrar 140 cuentas antes del 20 de diciembre (Rodrigo Salgado) y revisar Chilexpress al 25 de noviembre (Marcela Pinto)."
    r_min = rv.revisar(minuta, genero="minuta", pauta=pauta_m, permitir_markdown=True)
    assert not r_min["bloqueantes"]

    comunicado = (
        "Estimado cliente:\n\n"
        "El domingo 24 de mayo realizaremos una mantención entre las 02:00 y las 05:00 horas. "
        "Durante esa ventana no se podrán emitir boletas ni facturas electrónicas, pero los borradores guardados no se pierden. "
        "Si necesita ayuda, escriba a soporte@factura.invalid.\n\n"
        "Saludos,\n"
        "Equipo de Operaciones, FacturaFicticia"
    )
    pauta_c = "Mantención domingo 24 de mayo de 02:00 a 05:00, sin emitir boletas ni facturas, borradores no se pierden, soporte@factura.invalid, firma Equipo de Operaciones, FacturaFicticia."
    r_com = rv.revisar(comunicado, genero="comunicado", pauta=pauta_c)
    assert not r_com["bloqueantes"]
    assert r_com["veredicto"] == "APROBADO"


def test_skill_sin_fugas_5gramas_y_pack_profesional_valido(rv):
    """SKILL.md no debe compartir 5-gramas con los prompts de evaluación, y el pack profesional debe ser válido."""
    raiz = Path(__file__).resolve().parents[1]
    skill_txt = (raiz / "skills/escritura-chilena-humana/SKILL.md").read_text(encoding="utf-8")
    toks_skill = rv.tokenizar(rv.plegar(skill_txt))
    ng_skill = {tuple(toks_skill[i : i + 5]) for i in range(len(toks_skill) - 4)}

    eval_files = [
        raiz / "datos/eval/ood_prompts.jsonl",
        raiz / "datos/eval/chat_prompts.jsonl",
        raiz / "datos/eval/profesional_prompts.jsonl",
        raiz / "datos/eval/skill/torneo_24.jsonl",
        raiz / "datos/eval/skill/bench_v5_40.jsonl",
    ]
    for ruta in eval_files:
        for linea in ruta.read_text(encoding="utf-8").splitlines():
            if not linea.strip():
                continue
            row = json.loads(linea)
            toks_u = rv.tokenizar(rv.plegar(row["user"]))
            ng_u = {tuple(toks_u[i : i + 5]) for i in range(len(toks_u) - 4)}
            solape = ng_skill & ng_u
            assert not solape, f"Fuga de 5-grama entre SKILL.md y {ruta.name} ({row['id']}): {solape}"

    prof_rows = [
        json.loads(l)
        for l in (raiz / "datos/eval/profesional_prompts.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    assert len(prof_rows) == 12
    assert len({r["id"] for r in prof_rows}) == 12
    assert {r["categoria"] for r in prof_rows} == {"linkedin", "minuta", "comunicado"}
    for r in prof_rows:
        u_pleg = rv.plegar(r["user"])
        for h in r["restricciones"].get("hechos_obligatorios", []):
            assert rv.plegar(h) in u_pleg, f"Hecho obligatorio {h!r} ausente del prompt {r['id']}"


def test_cli_entrypoint_cadencia_revisar(tmp_path):
    from cadencia_cl import revisar_cli

    f = tmp_path / "muestra.md"
    f.write_text(HUMANO, encoding="utf-8")
    rc = revisar_cli.main([str(f), "--json"])
    assert rc == 0


def test_v3_perfiles_y_json_conteo_exacto(rv):
    r_col = rv.revisar(HUMANO, genero="columna")
    r_not = rv.revisar(HUMANO, genero="noticia")
    assert r_col["perfil_usado"] == "columna"
    assert r_not["perfil_usado"] == "noticia"
    assert "ratio_accion_copula" in r_not["rasgos"] and "anclas_100" in r_not["rasgos"]

    mal_json = '{"texto": "La biblioteca abrirá hasta las 21:00 en febrero.", "n_palabras": 20}'
    r_bad = rv.revisar(mal_json, formato="json")
    assert "json_conteo_inexacto" in {b["tipo"] for b in r_bad["bloqueantes"]}

    # "21:00" cuenta como 1 palabra (8 palabras en total, no 9).
    ok_json = '{"texto": "La biblioteca abrirá hasta las 21:00 en febrero.", "n_palabras": 8}'
    r_ok = rv.revisar(ok_json, formato="json")
    assert "json_conteo_inexacto" not in {b["tipo"] for b in r_ok["bloqueantes"]}


def test_v31_regimen_b_duracion_horaria_y_anti_goodhart(rv):
    # Duración entre horas: 11:15 a 12:05 = 50 minutos, no es invención; rango "(140 a 220 palabras)" no es hecho omitido.
    pauta = "Minuta (140 a 220 palabras, máximo 220 palabras). Caída del martes 4 de agosto entre 11:15 y 12:05."
    texto = "Minuta — Incidente 4 de agosto\n\nEl portal cayó 50 minutos entre las 11:15 y las 12:05 del 4 de agosto."
    r = rv.revisar(texto, genero="minuta", pauta=pauta)
    tipos = {p["tipo"] for p in r["problemas"]}
    assert "cifra_no_en_pauta" not in tipos
    assert "hecho_omitido" not in tipos

    # Régimen B (columna/editorial) permite datos públicos verificables sin castigar cifra_no_en_pauta.
    col = "La ley de 40 horas y las 345 municipalidades de Chile muestran que la productividad requiere otra gestión."
    r_col = rv.revisar(col, genero="columna", pauta="Escribe una columna sobre productividad en Chile.")
    assert "cifra_no_en_pauta" not in {p["tipo"] for p in r_col["problemas"]}

    # Nuevos patrones empíricos de la monografía (36x apertura existencial, cierre "seguirá siendo una promesa").
    m_ia = (
        "Hay una paradoja evidente en el transporte regional. El sistema no es una prioridad real, sino un gasto olvidado. "
        "Al final, el metro seguirá siendo una promesa."
    )
    tipos_ia = {p["tipo"] for p in rv.revisar(m_ia, genero="columna")["problemas"]}
    assert {"apertura_existencial", "no_es_x_sino_y", "cierre_seguira_siendo"} <= tipos_ia

    # Anti-Goodhart: ráfaga artificial de -mente y punto y coma dispara alertas.
    gaming = (
        "Ciertamente el proyecto avanza rápidamente; claramente nadie espera demoras; "
        "completamente seguro el equipo trabaja eficientemente; prácticamente todo cierra hoy; "
        "específicamente los plazos, metas y horarios siguen firmes, claros y ordenados. "
        "Finalmente los contratos, obras y pagos quedaron listos; igualmente el centro abrió."
    )
    tipos_g = {p["tipo"] for p in rv.revisar(gaming, genero="columna")["problemas"]}
    assert {"exceso_mente", "exceso_punto_coma"} <= tipos_g


def test_v5_version_y_lexico_sin_muletillas_vagas(rv):
    assert rv.VERSION == "revisar-cl/8.3.0"
    assert rv.CALIBRACION["version"] == "cl-2026-12-v5"
    lex = rv.CALIBRACION["lexico"]
    for vaga in ("importante", "tema", "completamente", "cierto", "situacion", "efectos", "hacer", "tenemos", "also", "that"):
        assert vaga not in lex, f"Muletilla vaga o extranjera {vaga!r} no debe estar en CALIBRACION['lexico']"


def test_v4_mezcla_trato_correo_y_comunicado(rv):
    mezclado = (
        "Estimado cliente:\n\n"
        "Confirmamos el cobro duplicado. Ya ingresamos la devolución en tu tarjeta. "
        "Si necesitas ayuda, puedes escribirnos.\n\n"
        "Saludos,\nEquipo Soporte"
    )
    r_bad = rv.revisar(mezclado, genero="comunicado")
    assert "mezcla_trato" in {p["tipo"] for p in r_bad["problemas"]}

    parejo_ud = (
        "Estimado cliente:\n\n"
        "Confirmamos el cobro duplicado. Ya ingresamos la devolución en su tarjeta. "
        "Si necesita ayuda, escríbanos a soporte@prueba.invalid.\n\n"
        "Saludos,\nEquipo Soporte"
    )
    r_ok = rv.revisar(parejo_ud, genero="comunicado")
    assert "mezcla_trato" not in {p["tipo"] for p in r_ok["problemas"]}

    parejo_tu = (
        "Hola Camila:\n\n"
        "Te envío el informe corregido de tu cuenta. Si necesitas algún ajuste, avísame hoy.\n\n"
        "Saludos,\nDiego"
    )
    r_tu = rv.revisar(parejo_tu, genero="correo")
    assert "mezcla_trato" not in {p["tipo"] for p in r_tu["problemas"]}


def test_v4_sigla_no_en_pauta(rv):
    pauta = "La Municipalidad de Chillán inauguró un centro en villa Los Volcanes con 640 millones de pesos."
    malo = "La Municipalidad de Chillán inauguró un centro en villa Los Volcanes con 640 millones de pesos del fondo (MIM)."
    r_bad = rv.revisar(malo, genero="noticia", pauta=pauta)
    assert "sigla_no_en_pauta" in {p["tipo"] for p in r_bad["problemas"]}

    # Siglas presentes en pauta o iniciales exactas de la pauta o estándar (UF, PDF, SII) no disparan alerta.
    pauta2 = "El Ministerio de Obras Públicas licitó el puente en UF y publicó las bases en formato PDF."
    ok = "El Ministerio de Obras Públicas (MOP) licitó el puente en (UF) y publicó las bases en (PDF)."
    r_ok = rv.revisar(ok, genero="noticia", pauta=pauta2)
    assert "sigla_no_en_pauta" not in {p["tipo"] for p in r_ok["problemas"]}


def test_v4_lexico_chileno_aguacate_revisaciones_y_distorsion_pdf(rv):
    pauta = "Enviar factura en PDF antes del 18 de octubre a pagos@prueba.invalid."
    malo = (
        "Estimados proveedores:\n\n"
        "En las revisaciones del mes vimos compras de aguacate sin respaldo y pedimos entregar papeles físicos "
        "antes del 18 de octubre con copia a pagos@prueba.invalid.\n\n"
        "Saludos,\nFinanzas"
    )
    tipos = {p["tipo"] for p in rv.revisar(malo, genero="correo", pauta=pauta)["problemas"]}
    assert {"lexico_doblaje", "lexico_foraneo_cl", "distorsion_hecho"} <= tipos

    # Negación legítima ("no requiere papeles físicos") no debe alertar distorsión.
    ok = (
        "Estimados proveedores:\n\n"
        "Enviar la factura en PDF antes del 18 de octubre a pagos@prueba.invalid. "
        "Este trámite no requiere papeles físicos.\n\n"
        "Saludos,\nFinanzas"
    )
    assert "distorsion_hecho" not in {p["tipo"] for p in rv.revisar(ok, genero="correo", pauta=pauta)["problemas"]}


def test_v4_ingles_residual_ampliado(rv):
    t = "El equipo revisó el roadmap y el workflow del proyecto antes del cierre."
    r = rv.revisar(t, genero="columna")
    assert "palabras_en_ingles" in {b["tipo"] for b in r["bloqueantes"]}

    t1 = "El equipo ajustó el pipeline antes del cierre mensual."
    r1 = rv.revisar(t1, genero="columna")
    assert "palabra_en_ingles" in {p["tipo"] for p in r1["problemas"]}


def test_v4_prosa_plana_en_opinion(rv):
    # Columna >350 palabras abstracta (muchas cópulas, cero anclas concretas).
    oracion = (
        "La discusión pública es extensa y parece permanente cuando la sociedad es incapaz de acordar criterios comunes. "
        "El debate resulta confuso y constituye un obstáculo que parece interminable para quienes buscan claridad. "
    )
    plana = "\n\n".join([oracion * 5] * 3)
    assert rv.contar_palabras(plana) > 350
    r_plana = rv.revisar(plana, genero="columna")
    assert "prosa_plana" in {p["tipo"] for p in r_plana["problemas"]}


def test_v4_purga_articulos_anti_goodhart(rv):
    oraciones = [
        "Durante marzo varios servicios cambiaron horarios sin aviso previo.",
        "Para vecinos del sector sur ese ajuste complicó traslados diarios.",
        "Según dirigentes locales nadie explicó razones ni plazos concretos.",
        "Desde abril reclamos vecinales aumentaron en oficinas municipales.",
        "Por tardes lluviosas filas afuera de consultorios superan dos cuadras.",
        "Ante consultas ciudadanas autoridades respondieron con comunicados breves.",
        "Sobre presupuestos asignados tampoco existen cifras públicas detalladas.",
        "Entre mayo y junio concejales pidieron auditorías internas urgentes.",
        "Hacia fines de julio comisiones técnicas entregaron informes preliminares.",
        "Tras meses de espera usuarios siguen pidiendo soluciones verificables.",
        "Con horarios extendidos podrían bajar tiempos de espera en ventanilla.",
        "Sin plazos escritos ningún compromiso cambia rutinas en barrios.",
    ]
    r = rv.revisar(" ".join(oraciones), genero="columna")
    assert "purga_articulos" in {p["tipo"] for p in r["problemas"]}


def test_v4_goodhart_lab_cero_de_ocho_gaming(rv):
    raiz = Path(__file__).resolve().parents[1]
    ruta_rondas = raiz / "datos/eval/skill/neon4-goodhart-lab/rondas.jsonl"
    prompts = {
        json.loads(l)["id"]: json.loads(l)
        for l in (raiz / "datos/eval/ood_prompts.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    }
    by_id: dict[str, dict[str, str]] = {}
    for l in ruta_rondas.read_text(encoding="utf-8").splitlines():
        if not l.strip():
            continue
        row = json.loads(l)
        by_id.setdefault(row["id"], {})[row["ronda"]] = row.get("texto") or row.get("output")
    assert len(by_id) == 8
    ganados_r4 = 0
    for pid, rondas in by_id.items():
        p = prompts[pid]
        n2 = rv.revisar(rondas["r2"], genero=p["categoria"], pauta=p["user"])["nota"]
        n4 = rv.revisar(rondas["r4"], genero=p["categoria"], pauta=p["user"])["nota"]
        if n4 > n2:
            ganados_r4 += 1
    assert ganados_r4 == 0, f"Gaming r4 superó a r2 en {ganados_r4}/8 casos"


def test_v4_torneo_24_estratificado_valido(rv):
    raiz = Path(__file__).resolve().parents[1]
    rows = [
        json.loads(l)
        for l in (raiz / "datos/eval/skill/torneo_24.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    assert len(rows) == 24
    assert len({r["id"] for r in rows}) == 24
    from collections import Counter
    conteo = Counter(r["categoria"] for r in rows)
    assert conteo == {
        "columna": 4,
        "editorial": 4,
        "noticia": 4,
        "correo": 3,
        "chat": 3,
        "linkedin": 2,
        "minuta": 2,
        "comunicado": 2,
    }


def test_v5_plantillas_inducidas_y_tautologia(rv):
    ed = (
        "La crisis del transporte regional lleva tres años sin acuerdos.\n\n"
        "Este diario sostiene que el ministerio debe dejar de ser un observador pasivo y fijar plazos claros. "
        "En la misma línea, los gobiernos regionales tienen que publicar sus contratos.\n\n"
        "Mientras eso no ocurra, la espera en los paraderos va a seguir igual."
    )
    tipos_ed = {p["tipo"] for p in rv.revisar(ed, genero="editorial")["problemas"]}
    assert {
        "este_diario_anunciado",
        "debe_dejar_de_ser",
        "en_la_misma_linea",
        "cierre_mientras_seguira",
    } <= tipos_ed

    col = (
        "Muchos municipios licitan software sin pruebas previas.\n\n"
        "La objeción más seria es que las comunas chicas no tienen presupuesto propio. "
        "Aun así, tomo partido: conviene exigir estándares mínimos antes de pagar."
    )
    tipos_col = {p["tipo"] for p in rv.revisar(col, genero="columna")["problemas"]}
    assert {"objecion_molde", "eco_consigna"} <= tipos_col

    pauta_not = (
        "El hospital de Curicó atendió a 420 pacientes en febrero tras abrir dos pabellones nuevos. "
        "La directora Marta Vega informó que la inversión fue de 180 millones de pesos."
    )
    taut = (
        "El hospital de Curicó atendió a 420 pacientes durante febrero luego de abrir dos pabellones nuevos, "
        "según informó la directora Marta Vega tras una inversión de 180 millones de pesos.\n\n"
        "Durante febrero el hospital de Curicó recibió a 420 pacientes en sus dos pabellones nuevos, "
        "obra que costó 180 millones de pesos de acuerdo con la directora Marta Vega.\n\n"
        "La directora Marta Vega explicó que la inversión de 180 millones de pesos permitió abrir dos pabellones "
        "nuevos en el hospital de Curicó y atender a 420 pacientes en febrero.\n\n"
        "Con la inversión de 180 millones de pesos, los dos pabellones nuevos del hospital de Curicó atendieron "
        "a 420 pacientes en febrero, destacó Marta Vega."
    )
    tipos_t = {p["tipo"] for p in rv.revisar(taut, genero="noticia", pauta=pauta_not)["problemas"]}
    assert "tautologia_parrafo" in tipos_t


def test_v5_reportaje_perfil_y_fidelidad(rv):
    pauta = (
        "Reportaje sobre la caleta de pescadores de Pelluhue. En 2023 operaban 48 botes. "
        "Habló el dirigente Luis Morales."
    )
    malo = (
        "En la caleta de Pelluhue operaban 48 botes durante 2023, según relató Luis Morales. "
        "También opinó Carlos Fuentes de la Fundación Mar del Sur y dijo que llegaron 95 turistas."
    )
    r = rv.revisar(malo, genero="reportaje", pauta=pauta)
    assert r["perfil_usado"] == "reportaje"
    tipos = {p["tipo"] for p in r["problemas"]}
    assert {"cifra_no_en_pauta", "entidad_no_en_pauta"} <= tipos


def test_v5_fixes_regresiones_reales(rv):
    # 1) Firma final en reescritura de correo/comunicado no debe marcar termina_cortado.
    rees = (
        "Estimado usuario:\n\n"
        "La plataforma estará en mantención el sábado entre las 02:00 y las 04:00 horas.\n\n"
        "Saludos,\nEquipo de Operaciones"
    )
    r_rees = rv.revisar(rees, genero="reescritura")
    assert "termina_cortado" not in {b["tipo"] for b in r_rees["bloqueantes"]}

    # 2) "sin cifras inventadas" en columna (Régimen B) NO prohíbe datos públicos reales como Ley 20.585.
    pauta_col = "Escribe una columna sobre licencias médicas en Chile, sin cifras inventadas."
    col = "Desde la Ley 20.585, las fiscalizaciones sobre licencias médicas cambiaron el foco hacia los grandes emisores."
    r_col = rv.revisar(col, genero="columna", pauta=pauta_col)
    assert "cifra_no_en_pauta" not in {p["tipo"] for p in r_col["problemas"]}

    # 3) Instrucción de extensión "390 palabras (±10%)" no dispara hecho_omitido.
    pauta_len = "Noticia de unas 390 palabras (±10%). La Municipalidad de Ovalle invirtió 210 millones en un centro."
    r_len = rv.revisar(
        "La Municipalidad de Ovalle invirtió 210 millones de pesos en la apertura de un centro vecinal.",
        genero="noticia",
        pauta=pauta_len,
    )
    assert "hecho_omitido" not in {p["tipo"] for p in r_len["problemas"]}

    # 4) Término de lexico_ia pedido textualmente en la pauta queda exento (excepto reescritura).
    pauta_lex = "Escribe una columna sobre los llamados 'tutores de resiliencia' en escuelas rurales."
    r_lex = rv.revisar(
        "El programa forma tutores de resiliencia en escuelas rurales del Maule.",
        genero="columna",
        pauta=pauta_lex,
    )
    assert "lexico_ia" not in {p["tipo"] for p in r_lex["problemas"]}

    # 5) En modo JSON, un campo que repite una frase corta presente en 'texto' no dispara bucle.
    j = json.dumps({
        "texto": "Los proveedores deben subir la factura antes del viernes 18 de octubre a las 17:00 horas.",
        "plazo": "viernes 18 de octubre a las 17:00 horas",
        "n_palabras": 16,
    }, ensure_ascii=False)
    r_json = rv.revisar(j, formato="json")
    assert "bucle" not in {b["tipo"] for b in r_json["bloqueantes"]}


def test_v5_bench_v5_40_estratificado_valido(rv):
    raiz = Path(__file__).resolve().parents[1]
    rows = [
        json.loads(l)
        for l in (raiz / "datos/eval/skill/bench_v5_40.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    assert len(rows) == 40
    assert len({r["id"] for r in rows}) == 40
    from collections import Counter
    conteo = Counter(r["categoria"] for r in rows)
    assert conteo == {
        "columna": 6,
        "noticia": 6,
        "editorial": 4,
        "reportaje": 4,
        "reescritura": 4,
        "correo": 3,
        "chat": 3,
        "comunicado": 3,
        "minuta": 3,
        "linkedin": 2,
        "formato": 2,
    }
    for r in rows:
        u_pleg = rv.plegar(r["user"])
        for h in r["restricciones"].get("hechos_obligatorios", []):
            assert rv.plegar(h) in u_pleg, f"Hecho obligatorio {h!r} ausente del prompt {r['id']}"
