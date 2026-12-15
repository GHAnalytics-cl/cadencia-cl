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
    assert rep["ataques_detectados"] == rep["ataques_total"], rep["ataques"]
    assert rep["controles_aprobados"] == rep["controles_total"], rep["controles"]
