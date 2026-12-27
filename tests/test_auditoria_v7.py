"""Reproduce el cotejo de los lectores sin darles la clave."""
import importlib.util
import json
from pathlib import Path
import shutil

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("auditoria_v7", ROOT / "scripts/auditoria_v7.py")
auditoria = importlib.util.module_from_spec(spec)
spec.loader.exec_module(auditoria)


def test_lotes_sin_claves_y_veredictos_completos(tmp_path):
    auditoria.preparar(tmp_path, 71227)
    clave = auditoria.leer(tmp_path / "clave.jsonl")
    for lado in (0, 1):
        lote = auditoria.leer(tmp_path / f"lote-{lado}.jsonl")
        assert len(lote) == len({clave[k]["par"] for k in lote}) == 36
        assert all(set(f) == {"id", "fuente", "texto"} for f in lote.values())
        shutil.copy(auditoria.BASE / f"lectura-v7/respuestas-{lado}.jsonl", tmp_path)
    assert auditoria.resolver(tmp_path) == json.loads((ROOT / "docs/auditoria-v7.json").read_text(encoding="utf-8"))
    (tmp_path / "respuestas-0.jsonl").write_text("")
    with pytest.raises(ValueError, match="IDs incorrectos"):
        auditoria.resolver(tmp_path)
