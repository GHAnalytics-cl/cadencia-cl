"""La señal H nunca cambia la decisión editorial, aun sin pesos ni MLX."""

import hashlib
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from cadencia_cl import mcp_server, revisar_cli, studio_html

RAIZ = Path(__file__).resolve().parents[1]
MOTOR = RAIZ / "scripts/detector_h/motor.py"
TEXTO = " ".join(f"palabra{i}" for i in range(160))
UMBRAL = 2.9342750911906195


def cargar(archivo):
    spec = importlib.util.spec_from_file_location(archivo.stem, archivo)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def rv(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return revisar_cli._cargar_revisor()


@pytest.fixture
def motor(rv, tmp_path):
    base = tmp_path / ".local/share/cadencia-cl/h-1"
    (base / "venv/bin").mkdir(parents=True)
    (base / "venv/bin/python").touch()
    (base / "motor.py").write_bytes(MOTOR.read_bytes())
    return base


def test_integridad_de_la_distribucion(rv):
    assert hashlib.sha256(MOTOR.read_bytes()).hexdigest() == rv._MOTOR_H
    assert rv._UMBRAL_H == UMBRAL
    m = cargar(MOTOR)
    pesos = m.cargar()
    assert set(pesos) == {"contexto", "prediccion", "lexico"}
    assert len(pesos["lexico"]["pesos"]) == 51316
    assert pesos["lexico"]["pesos"].keys() == pesos["lexico"]["idf"].keys()
    assert math.isfinite(m.proyectar_palabras(m.ventana(TEXTO), pesos["lexico"]))
    for nombre, dim in [("contexto", 768), ("prediccion", 805)]:
        w = pesos[nombre]
        assert (
            len(w["pesos"])
            == len(w["media"])
            == len(w["sd"])
            == len(w["divisor"])
            == dim
        )
        assert all(s > 0 for s in w["sd"] + w["divisor"])
    columnas = pesos["prediccion"]["columnas"]
    assert (
        len(columnas) == 805
        and len([k for k in columnas if k.startswith("hidden_")]) == 768
    )
    assert m.combinar([6, -9, 3]) == 1
    assert m.combinar([6, None, 3]) is None


def test_formato_y_ventana():
    m = cargar(MOTOR)
    assert m.ventana("«valor» " + TEXTO) == '"valor" ' + TEXTO.rsplit(" ", 1)[0]
    assert m.fuera_de_soporte(m.ventana("eco " * 160))
    assert m.ventana("fin " * 159) is None


@pytest.mark.parametrize(
    "valor,estado",
    [
        (math.nextafter(UMBRAL, math.inf), "senal"),
        (UMBRAL, "sin_senal"),
        (0.0, "sin_senal"),
        (None, "abstencion"),
    ],
)
def test_aislado_del_veredicto(rv, motor, valor, estado, monkeypatch):
    def invocar(cmd, **kwargs):
        assert cmd[1:3] == ["-I", "-B"]
        assert kwargs["input"] == TEXTO.encode()
        assert kwargs["env"]["HF_HUB_OFFLINE"] == "1"
        assert kwargs["env"]["VECLIB_MAXIMUM_THREADS"] == "2"
        assert kwargs["timeout"] == 30
        return subprocess.CompletedProcess(cmd, 0, json.dumps(valor).encode())

    monkeypatch.setattr(subprocess, "run", invocar)
    args = {"texto": TEXTO + " fuera de la ventana", "pauta": "Pauta privada"}
    original = rv.revisar(**args)
    resultado = mcp_server.ejecutar_herramienta("revisar_texto", args, rv)
    h = resultado["detector_h"]
    assert h["estado"] == estado
    informe = studio_html.generar_html_informe(args["texto"], resultado, rv)
    assert rv.mensaje_h(h) in informe
    resultado.pop("detector_h")
    assert resultado == original
    assert (
        mcp_server.ejecutar_herramienta(
            "revisar_texto", dict(args, detector_h=False), rv
        )
        == original
    )


@pytest.mark.parametrize(
    "codigo,salida,motivo",
    [
        (75, b"", "ocupado"),
        (1, b"secreto", "fallo_motor"),
        (0, b"malformado", "fallo_motor"),
        (0, b"NaN", "resultado_invalido"),
        (0, b"9.0", "resultado_invalido"),
        (0, b"true", "resultado_invalido"),
        (0, b'{"texto":"no devolver"}', "resultado_invalido"),
        (None, b"", "tiempo_agotado"),
    ],
)
def test_respaldo(rv, motor, monkeypatch, codigo, salida, motivo):
    def error(cmd, **kw):
        if codigo is None:
            raise subprocess.TimeoutExpired(cmd, 30)
        return subprocess.CompletedProcess(cmd, codigo, salida)

    monkeypatch.setattr(subprocess, "run", error)
    res = rv.revisar(TEXTO, detector_h=True)
    h = res.pop("detector_h")
    assert h["estado"] == "abstencion" and h["motivo"] == motivo
    assert "margen" not in h and res == rv.revisar(TEXTO)


def test_no_lanzar_innecesariamente(rv, motor, monkeypatch):
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **kw: pytest.fail("Se llamó al motor")
    )
    assert rv._medir_h("uno " * 159)["motivo"] == "menos_de_160_palabras"
    assert rv._medir_h("x" * 65537 + " " + TEXTO)["motivo"] == "fuera_de_soporte"
    (motor / "motor.py").write_text("raise RuntimeError")
    assert rv._medir_h(TEXTO)["motivo"] == "motor_incompatible"


def test_cli_sin_modelo_aislada(rv):
    def ejecutar(*opciones):
        r = subprocess.run(
            [sys.executable, "-I", "-S", rv.__file__, "-", "--json", *opciones],
            check=False,
            input=TEXTO,
            capture_output=True,
            text=True,
        )
        return r.returncode, json.loads(r.stdout)

    codigo, resultado = ejecutar()
    h = resultado.pop("detector_h")
    assert h["motivo"] == "sin_instalar"
    assert (codigo, resultado) == ejecutar("--sin-h")


def test_instalacion_fallida_conserva_la_anterior(tmp_path, monkeypatch):
    inst = cargar(MOTOR.with_name("instalar.py"))
    monkeypatch.setattr(inst, "BASE", tmp_path)
    monkeypatch.setattr(inst.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(inst.platform, "system", lambda: "Darwin")
    previa = tmp_path / "anterior"
    previa.mkdir()
    (tmp_path / "h-1").symlink_to(previa)
    with pytest.raises(FileNotFoundError):
        inst.instalar(tmp_path / "sin_pesos", offline=True)
    assert (tmp_path / "h-1").resolve() == previa
    assert not list(tmp_path.glob("motor-h-*"))
