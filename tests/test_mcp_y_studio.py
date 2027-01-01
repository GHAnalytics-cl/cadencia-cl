"""Tests del servidor MCP (`cadencia-mcp`), del Studio HTML y de la suite Red-Team adversarial."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from cadencia_cl import mcp_server, revisar_cli, studio_html

RAIZ = Path(__file__).resolve().parents[1]


def test_mcp_protocol_initialize_list_and_tools(tmp_path):
    init = mcp_server.manejar_mensaje({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init and init["result"]["serverInfo"]["name"] == "cadencia-cl"

    lst = mcp_server.manejar_mensaje({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    nombres = {t["name"] for t in lst["result"]["tools"]}
    assert {"revisar_texto", "verificar_pauta", "comparar_borradores", "guia_por_genero", "exportar_informe_html"} <= nombres

    # revisar_texto
    call = mcp_server.manejar_mensaje({
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "revisar_texto", "arguments": {
            "texto": (
                "En un mundo cada vez más interconectado, cabe señalar que esto no es solo un trámite, sino "
                "una piedra angular que juega un papel fundamental. En conclusión, solo así podremos construir "
                "un futuro más justo y sostenible para todos."
            ),
            "genero": "columna",
        }},
    })
    assert call and not call["result"]["isError"]
    payload = json.loads(call["result"]["content"][0]["text"])
    assert payload["veredicto"] == "CORREGIR"
    assert payload["perfil_usado"] == "columna"

    # verificar_pauta
    vp = mcp_server.ejecutar_herramienta("verificar_pauta", {
        "texto": "El centro costó 640 millones y atendió a cincuenta personas con Pedro Tapia.",
        "pauta": "El centro en Chillán costó 640 millones y atendió a 350 personas.",
        "genero": "noticia",
    })
    assert vp["veredicto_fidelidad"] == "REVISAR"
    tipos = {a["tipo"] for a in vp["alertas"]}
    assert {"cifra_no_en_pauta", "entidad_no_en_pauta", "hecho_omitido"} <= tipos

    # comparar_borradores
    cmp_res = mcp_server.ejecutar_herramienta("comparar_borradores", {
        "anterior": "En un mundo cada vez más interconectado, cabe señalar que el municipio abrió un centro.",
        "nuevo": "La Municipalidad de Ovalle abrió el lunes un centro comunitario que atiende de lunes a viernes.",
        "genero": "noticia",
    })
    assert cmp_res["delta"] > 0
    assert cmp_res["recomendacion"] == "USAR_NUEVO"

    # guia_por_genero + resources
    guia = mcp_server.ejecutar_herramienta("guia_por_genero", {"genero": "linkedin"})
    assert "LinkedIn" in guia["guia"]
    res_list = mcp_server.manejar_mensaje({"jsonrpc": "2.0", "id": 4, "method": "resources/list"})
    uri = res_list["result"]["resources"][0]["uri"]
    res_read = mcp_server.manejar_mensaje({"jsonrpc": "2.0", "id": 5, "method": "resources/read", "params": {"uri": uri}})
    assert "Escritura chilena humana" in res_read["result"]["contents"][0]["text"]

    # exportar_informe_html
    out_html = tmp_path / "studio.html"
    exp = mcp_server.ejecutar_herramienta("exportar_informe_html", {
        "texto": "La Municipalidad de Ovalle abrió el lunes un nuevo centro comunitario.",
        "salida_html": str(out_html),
        "genero": "noticia",
    })
    assert out_html.is_file()
    html_txt = out_html.read_text(encoding="utf-8")
    assert "Mapa de calor del borrador" in html_txt and "Curva de ritmo" in html_txt
    assert exp["nota"] >= 0


def test_mcp_stdio_roundtrip():
    msgs = (
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}) + "\n"
    )
    proc = subprocess.run(
        [sys.executable, "-m", "cadencia_cl.mcp_server"],
        input=msgs, capture_output=True, text=True,
        env={"PYTHONPATH": str(RAIZ / "src")},
    )
    assert proc.returncode == 0
    lines = [json.loads(l) for l in proc.stdout.splitlines() if l.strip()]
    assert len(lines) == 2
    assert lines[0]["id"] == 1 and lines[1]["id"] == 2


def test_cli_html_flag(tmp_path):
    borr = tmp_path / "b.md"
    borr.write_text(
        "La Municipalidad de Ovalle inauguró el lunes 9 de junio un centro en población Limarí con 210 millones.\n\n"
        "Atenderá a 64 personas de lunes a viernes, de 8:30 a 17:30.",
        encoding="utf-8",
    )
    out = tmp_path / "informe.html"
    rc = revisar_cli.main([str(borr), "--genero", "noticia", "--html", str(out)])
    assert rc == 0
    assert out.is_file() and "Cadencia-CL Studio" in out.read_text(encoding="utf-8")


def test_redteam_suite_100_por_ciento():
    import importlib.util

    spec = importlib.util.spec_from_file_location("rt_test", RAIZ / "scripts/redteam_revisor.py")
    assert spec and spec.loader
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    rep = rt.ejecutar_suite()
    assert rep["ataques_total"] >= 32
    assert rep["controles_total"] >= 10
    assert rep["ataques_detectados"] == rep["ataques_total"], rep["ataques"]
    assert rep["controles_aprobados"] == rep["controles_total"], rep["controles"]
    for c in rep["controles"]:
        assert c["nota"] >= 85 and not c["bloqueantes"], c


def test_mcp_server_solo_biblioteca_estandar():
    import ast

    ruta_mcp = RAIZ / "src/cadencia_cl/mcp_server.py"
    arbol = ast.parse(ruta_mcp.read_text(encoding="utf-8"))
    modulos = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            modulos.update(a.name.split(".")[0] for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            modulos.add(nodo.module.split(".")[0])
    permitidos = {"__future__", "json", "math", "re", "sys", "pathlib", "typing", "cadencia_cl"}
    assert modulos <= permitidos, modulos - permitidos


def test_mcp_v7_version_reportaje_y_alertas_nuevas():
    init = mcp_server.manejar_mensaje({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["version"] == "8.3.0"

    vp = mcp_server.ejecutar_herramienta("verificar_pauta", {
        "texto": "Enviar papeles físicos antes del 18 de octubre al fondo (MIM).",
        "pauta": "Enviar factura en PDF antes del 18 de octubre a pagos@prueba.invalid.",
        "genero": "correo",
    })
    tipos = {a["tipo"] for a in vp["alertas"]}
    assert {"sigla_no_en_pauta", "distorsion_hecho", "hecho_omitido"} <= tipos

    rep = mcp_server.ejecutar_herramienta("revisar_texto", {
        "texto": "En la caleta de Pelluhue operaban 48 botes durante 2023, según explicó el dirigente Luis Morales.",
        "genero": "reportaje",
    })
    assert rep["perfil_usado"] == "reportaje"
    assert rep["version"] == "revisar-cl/8.3.0"


def test_mcp_revisar_mezcla_trato_y_studio_html():
    rv = revisar_cli._cargar_revisor()
    r = mcp_server.ejecutar_herramienta("revisar_texto", {
        "texto": "Estimado cliente:\n\nTe confirmamos que tu boleta está lista. Si necesita más ayuda, escríbanos.\n\nSaludos,\nSoporte",
        "genero": "comunicado",
    })
    assert "mezcla_trato" in {p["tipo"] for p in r["problemas"]}
    txt = "La Municipalidad de Ovalle abrió el lunes un centro en población Limarí."
    res = rv.revisar(txt, genero="noticia")
    html = studio_html.generar_html_informe(txt, res, rv)
    assert "revisar-cl/8.3.0" in html


def test_mcp_v7_escenarios_x_paper_y_resources():
    # listar_escenarios
    esc = mcp_server.ejecutar_herramienta("listar_escenarios", {})
    assert esc["version_skill"] == "8.3.0"
    assert len(esc["escenarios"]) == 11
    assert all(e["disponible"] for e in esc["escenarios"])

    # guia_por_genero lee SKILL.md + references/<escenario>.md
    for genero, archivo_esp in (
        ("x", "references/x.md"),
        ("reportaje_datos", "references/reportaje_datos.md"),
        ("paper", "references/paper.md"),
        ("columna", "references/opinion.md"),
        ("editorial", "references/opinion.md"),
        ("comunicado", "references/ejecutivo.md"),
        ("chat", "references/conversacion.md"),
    ):
        g = mcp_server.ejecutar_herramienta("guia_por_genero", {"genero": genero})
        assert g["archivo"] == archivo_esp
        assert f"<!-- {archivo_esp} -->" in g["guia"]

    # resources/list + resources/read para referencias v7
    rlist = mcp_server.manejar_mensaje({"jsonrpc": "2.0", "id": 10, "method": "resources/list"})
    uris = {r["uri"] for r in rlist["result"]["resources"]}
    assert "cadencia://skill/escritura-chilena-humana" in uris
    assert "cadencia://skill/escritura-chilena-humana/references/x.md" in uris
    assert "cadencia://skill/escritura-chilena-humana/references/paper.md" in uris
    rread = mcp_server.manejar_mensaje({
        "jsonrpc": "2.0", "id": 11, "method": "resources/read",
        "params": {"uri": "cadencia://skill/escritura-chilena-humana/references/paper.md"},
    })
    assert rread["result"]["contents"][0]["text"].strip()

    # revisar_texto con genero="x" y max_chars_post
    largo = (
        "Cuando se revisan los datos de validación Bip! por estación durante los últimos tres años, se observa "
        "que Baquedano, Los Héroes y Tobalaba concentran más del 42 % de las transferencias en hora punta, lo que "
        "demuestra que sin nuevas líneas transversales el tiempo de espera en andén seguirá aumentando cada semestre."
    )
    assert len(largo) > 280
    r_bloq = mcp_server.ejecutar_herramienta("revisar_texto", {"texto": largo, "genero": "x"})
    assert "x_excede_280" in {b["tipo"] for b in r_bloq["bloqueantes"]}
    r_ok = mcp_server.ejecutar_herramienta("revisar_texto", {"texto": largo, "genero": "x", "max_chars_post": 400})
    assert "x_excede_280" not in {b["tipo"] for b in r_ok["bloqueantes"]}

    # verificar_pauta detecta cita_inventada en paper (autor-año y DOI)
    vp = mcp_server.ejecutar_herramienta("verificar_pauta", {
        "texto": "Los hallazgos coinciden con Mendoza (2021) y Paredes et al. (2022) [DOI: 10.4067/S0718-99992023000100042].",
        "pauta": "Solo cita a Valdés (2020) en el análisis de inflación chilena.",
        "genero": "paper",
    })
    assert vp["veredicto_fidelidad"] == "REVISAR"
    assert "cita_inventada" in {a["tipo"] for a in vp["alertas"]}


def test_v4_minuta_rotulos_y_raya_encabezado():
    rv = revisar_cli._cargar_revisor()
    pauta = "Minuta reunión 12 de noviembre (140 a 220 palabras, con viñetas): migrar 140 cuentas al 20 de diciembre (Rodrigo Salgado)."
    texto = (
        "Minuta — Comité comercial, 12 de noviembre\n\n"
        "Acuerdos:\n"
        "- Migrar 140 cuentas antes del 20 de diciembre. Responsable: Rodrigo Salgado."
    )
    r = rv.revisar(texto, genero="minuta", pauta=pauta, permitir_markdown=True)
    assert r["nota"] >= 95 and not r["bloqueantes"]
    assert r["rasgos"]["dos_puntos_100"] == 0
    assert r["rasgos"]["rayas_100"] == 0


def test_v5_calibracion_reporte_cumple_umbrales():
    rep = json.loads((RAIZ / "docs/revisor-calibracion.json").read_text(encoding="utf-8"))
    assert rep["calibracion"] == "cl-2026-12-v5"
    hum = next(f for f in rep["filas"] if f["fuente"] == "HUMANO test (limpio/test)")
    assert hum["n"] == 1513
    assert hum["aprobados_pct"] >= 86.0
    assert hum["nota_media"] >= 91.5
    ia_sin_skill = [
        f for f in rep["filas"]
        if f["fuente"] in ("test:inkling2-mini", "test:qwen4-35b", "test:gemma4-26b-v5", "test:qwen38-27b-v5")
    ]
    assert len(ia_sin_skill) == 4
    assert all(f["aprobados_pct"] == 0.0 for f in ia_sin_skill)
    assert all(f["auc_vs_humano_test"] >= 0.94 for f in ia_sin_skill)


def test_mcp_rechaza_claves_anidadas_repetidas_y_sigue_atendiendo():
    texto = "La comisión sesionó el lunes."
    args = dict(texto=texto, pauta=texto)
    d = mcp_server.ejecutar_herramienta("preparar_cotejo", args)["modelo_dictamen"]
    d["lecturas"][0].update(veredicto="respaldada", razon="Coincide.", citas=[texto])
    msg = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                      "params": {"name": "validar_cotejo", "arguments": dict(args, dictamen=d)}})
    ambiguo = msg.replace('"veredicto":', '"veredicto":"sin_respaldo","veredicto":')
    proceso = subprocess.run(
        [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(RAIZ / 'src')!r}); "
         "from cadencia_cl.mcp_server import main; main()"],
        input=ambiguo + "\n" + msg + "\n", capture_output=True, text=True, check=True)
    rechazo, ok = map(json.loads, proceso.stdout.splitlines())
    assert rechazo["id"] is None and rechazo["error"]["code"] == -32700
    assert json.loads(ok["result"]["content"][0]["text"])["estado"] == "sin_objeciones"
