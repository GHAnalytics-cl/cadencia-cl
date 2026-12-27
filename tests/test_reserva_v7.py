"""Validación de estructura, calidad, variedad de trampas y 0 fugas para
``datos/eval/skill/bench_v7_reserva_24.jsonl`` (Cadencia-CL megasprint v7).
"""

from __future__ import annotations

import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
RUTA_BENCH_V7 = RAIZ / "datos/eval/skill/bench_v7_reserva_24.jsonl"
RUTA_SKILL_DIR = RAIZ / "skills/escritura-chilena-humana"
RUTA_REVISOR = RUTA_SKILL_DIR / "scripts/revisar.py"
BENCH_PREVIOS = (
    RAIZ / "datos/eval/skill/bench_v7_desarrollo_12.jsonl",
    RAIZ / "datos/eval/skill/bench_v6_72.jsonl",
    RAIZ / "datos/eval/skill/scenarios_v6_32.jsonl",
    RAIZ / "datos/eval/skill/bench_v5_40.jsonl",
)

CLAVES_FILA = {
    "id",
    "categoria",
    "dominio",
    "system",
    "user",
    "restricciones",
    "comprension",
}
CLAVES_RESTRICCIONES = {"min_palabras", "max_palabras", "hechos_obligatorios"}
DOMINIOS_ESPERADOS = {"legislativo": 8, "territorial": 8, "otros": 8}

PATRONES_FUGA_EVAL = (
    r"\btrampa\b",
    r"\bevaluador(?:a|es)?\b",
    r"\brespuesta(?:s)?\s+esperada(?:s)?\b",
    r"\blimitaci[oó]n\s+clave\b",
    r"\bsesgo\s+de\s+selecci[oó]n\b",
    r"\bno\s+confundas\b",
    r"\bcuidado\s+con\b",
    r"\bpregunta(?:s)?\s+de\s+comprensi[oó]n\b",
)

# Familias de trampas exigidas en el banco (evaluadas sobre `comprension`, no filtradas en `user`)
FAMILIAS_TRAMPA = {
    "seleccion": (
        "autoseleccion",
        "voluntaria",
        "voluntarias",
        "no representativ",
        "representativ",
        "supervivencia",
        "crowdsourced",
        "asambleas",
        "subregistrar",
    ),
    "denominadores": (
        "por escano",
        "por cada 10.000",
        "por cotizante",
        "volumen bruto",
        "volumen absoluto",
        "numeros absolutos",
        "mediana",
        "tasa ajustada",
        "tasa mas alta",
    ),
    "unidades": (
        "uf",
        "utm",
        "nominales",
        "deflact",
        "puntos porcentuales",
        "litros por segundo",
        "metros cubicos",
        "mw",
        "mwh",
        "gwh",
        "teu",
        "kilometros lineales",
        "dolares",
    ),
    "falta_de_datos": (
        "faltan las actas",
        "falta el informe",
        "cuarto trimestre",
        "sin macromedidor",
        "deja fuera",
        "dejando fuera",
        "perdio 19 dias",
        "menos de 30",
        "sin inspeccion",
        "no incluye datos",
        "no informa licencias",
        "ninguna de las fuentes cuenta",
    ),
    "estado": (
        "primer tramite",
        "no es ley",
        "sin haberse convertido en ley",
        "votado en particular",
        "recepcion provisoria",
        "sin contrato adjudicado",
        "faenas fisicas",
        "sentencia firme",
        "ejecutoriada",
    ),
    "atribucion": (
        "gremial",
        "gremio",
        "simulacion interna",
        "atribucion",
        "encuesta propia",
        "no equivale a infraccion",
        "observatorio civico",
        "federacion atribuye",
        "contradice la explicacion",
    ),
    "cronologia": (
        "entrada en vigencia",
        "antes de que la ley rigiera",
        "estacional",
        "invierno",
        "12 meses",
        "10 meses",
        "ultimo trimestre",
        "octubre a marzo",
        "liquidacion provisoria",
        "previo a la inauguracion",
    ),
}


@pytest.fixture(scope="module")
def rv():
    spec = importlib.util.spec_from_file_location("revisar_v7_reserva_test", RUTA_REVISOR)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def filas() -> list[dict]:
    assert RUTA_BENCH_V7.is_file(), f"No existe {RUTA_BENCH_V7}"
    lineas = [l for l in RUTA_BENCH_V7.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [json.loads(l) for l in lineas]


def _cargar_jsonl(ruta: Path) -> list[dict]:
    return [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_cantidad_ids_categoria_y_dominios(filas):
    assert len(filas) == 24
    ids = [r["id"] for r in filas]
    assert ids == [f"v7-reserva-{i:02d}" for i in range(1, 25)]
    assert len(set(ids)) == 24

    for r in filas:
        assert set(r.keys()) == CLAVES_FILA, f"Claves inesperadas en {r['id']}: {set(r.keys())}"
        assert r["categoria"] == "reportaje_datos"
        assert isinstance(r["system"], str) and len(r["system"].split()) >= 12
        assert isinstance(r["user"], str) and len(r["user"].split()) >= 180

    assert Counter(r["dominio"] for r in filas) == DOMINIOS_ESPERADOS
    # Los prompts de sistema deben ser variados entre encargos
    assert len({r["system"] for r in filas}) >= 20


def test_restricciones_rango_literal_y_encargo_web_completo(filas):
    for r in filas:
        res = r["restricciones"]
        assert set(res.keys()) == CLAVES_RESTRICCIONES, f"Restricciones inválidas en {r['id']}"
        min_p = res["min_palabras"]
        max_p = res["max_palabras"]
        assert isinstance(min_p, int) and isinstance(max_p, int)
        assert 450 <= min_p < max_p <= 850
        assert 120 <= (max_p - min_p) <= 220

        user = r["user"]
        user_low = user.lower()

        # Rango literal de palabras de prosa presente en user
        patron_rango = re.compile(
            rf"\b{min_p}\b\s+(?:y|a)\s+\b{max_p}\b\s+palabras\s+de\s+prosa\b"
        )
        assert patron_rango.search(user_low), (
            f"Falta rango literal '{min_p}..{max_p} palabras de prosa' en {r['id']}"
        )

        # Cinco piezas estructurales obligatorias del encargo web
        assert "título" in user_low, f"Falta encargo de título en {r['id']}"
        assert "bajada" in user_low, f"Falta encargo de bajada en {r['id']}"
        assert "cuerpo" in user_low, f"Falta encargo de cuerpo en {r['id']}"
        assert "gráfico" in user_low and "pie textual" in user_low, (
            f"Falta encargo de gráfico como pie textual en {r['id']}"
        )
        assert "resumen" in user_low, f"Falta encargo de resumen en {r['id']}"


def test_fuentes_ficticias_y_densidad_factual(filas):
    conteo_fuentes = Counter()
    for r in filas:
        user = r["user"]
        fuentes = re.findall(r"(?m)^Fuente\s+(\d+)\s*\(", user)
        n_fuentes = len(fuentes)
        assert n_fuentes in (2, 3), f"{r['id']} debe tener 2 o 3 fuentes ficticias, tiene {n_fuentes}"
        assert fuentes == [str(i) for i in range(1, n_fuentes + 1)], (
            f"Numeración de fuentes irregular en {r['id']}: {fuentes}"
        )
        conteo_fuentes[n_fuentes] += 1

        # Suficiente riqueza numérica para escribir el rango pedido sin rellenar
        cifras = re.findall(r"\d+(?:[.,]\d+)?", user)
        assert len(cifras) >= 12, f"{r['id']} tiene pocas cifras ({len(cifras)}) para ser autosuficiente"

    # Variedad real entre encargos de 2 y 3 fuentes
    assert conteo_fuentes[2] >= 3 and conteo_fuentes[3] >= 12


def test_hechos_obligatorios_literales_en_user(filas, rv):
    for r in filas:
        hechos = r["restricciones"]["hechos_obligatorios"]
        assert isinstance(hechos, list) and len(hechos) >= 8, (
            f"{r['id']} tiene muy pocos hechos_obligatorios ({len(hechos)})"
        )
        assert len(hechos) == len(set(hechos)), f"Hechos duplicados en {r['id']}"
        user = r["user"]
        user_pleg = rv.plegar(user)
        for h in hechos:
            assert isinstance(h, str) and len(h.strip()) >= 2
            assert h in user, f"Hecho obligatorio {h!r} no aparece literal en user de {r['id']}"
            assert rv.plegar(h) in user_pleg


def test_comprension_minimo_tres_preguntas_y_limitacion_clave(filas, rv):
    for r in filas:
        comp = r["comprension"]
        assert isinstance(comp, list) and len(comp) >= 3, (
            f"{r['id']} debe tener al menos 3 preguntas de comprensión"
        )
        tiene_limitacion = False
        preguntas_vistas: set[str] = set()
        for idx, item in enumerate(comp, 1):
            assert set(item.keys()) == {"pregunta", "respuesta"}, (
                f"Claves inválidas en comprension[{idx}] de {r['id']}"
            )
            preg = item["pregunta"].strip()
            resp = item["respuesta"].strip()
            assert len(preg) >= 20 and preg.endswith("?"), (
                f"Pregunta mal formada en {r['id']}[{idx}]: {preg!r}"
            )
            assert len(resp) >= 35, f"Respuesta demasiado breve en {r['id']}[{idx}]"
            assert preg not in preguntas_vistas, f"Pregunta duplicada en {r['id']}"
            preguntas_vistas.add(preg)

            preg_pleg = rv.plegar(preg)
            if any(
                k in preg_pleg
                for k in ("limitacion", "limitaciones", "impide", "vacio muestral", "sesgo")
            ):
                tiene_limitacion = True

        assert tiene_limitacion, f"{r['id']} no incluye pregunta explícita sobre limitación clave"


def test_no_filtrar_respuestas_ni_pistas_de_evaluacion_en_prompt(filas, rv):
    for r in filas:
        prompt_completo = f"{r['system']}\n{r['user']}"
        for patron in PATRONES_FUGA_EVAL:
            assert not re.search(patron, prompt_completo, re.IGNORECASE), (
                f"Posible filtración meta-evaluativa ({patron}) en prompt de {r['id']}"
            )

        toks_prompt = rv.tokenizar(rv.plegar(prompt_completo))
        ng_prompt_9 = {tuple(toks_prompt[i : i + 9]) for i in range(len(toks_prompt) - 8)}

        for item in r["comprension"]:
            resp = item["respuesta"].strip()
            assert resp.lower() not in prompt_completo.lower(), (
                f"Respuesta de evaluación copiada literalmente en prompt de {r['id']}"
            )
            toks_resp = rv.tokenizar(rv.plegar(resp))
            ng_resp_9 = {tuple(toks_resp[i : i + 9]) for i in range(len(toks_resp) - 8)}
            solape = ng_resp_9 & ng_prompt_9
            assert not solape, (
                f"Fuga textual de respuesta de evaluación en {r['id']}: "
                + ", ".join(" ".join(g) for g in sorted(solape)[:3])
            )


def test_variedad_de_las_siete_familias_de_trampas(filas, rv):
    cobertura: dict[str, set[str]] = {fam: set() for fam in FAMILIAS_TRAMPA}
    dominios_por_familia: dict[str, set[str]] = {fam: set() for fam in FAMILIAS_TRAMPA}

    for r in filas:
        texto_eval = rv.plegar(
            " ".join(f"{c['pregunta']} {c['respuesta']}" for c in r["comprension"])
        )
        familias_en_fila = 0
        for fam, marcadores in FAMILIAS_TRAMPA.items():
            if any(m in texto_eval for m in marcadores):
                cobertura[fam].add(r["id"])
                dominios_por_familia[fam].add(r["dominio"])
                familias_en_fila += 1
        assert familias_en_fila >= 1, f"{r['id']} no activa ninguna familia de trampa esperada"

    for fam, ids in cobertura.items():
        assert len(ids) >= 3, f"Familia de trampa {fam!r} poco representada: {sorted(ids)}"
        assert len(dominios_por_familia[fam]) >= 2, (
            f"Familia de trampa {fam!r} concentrada en un solo dominio: {dominios_por_familia[fam]}"
        )


def test_cero_fugas_5gramas_con_skill_y_originalidad_frente_a_bench_previos(filas, rv):
    archivos_skill = [RUTA_SKILL_DIR / "SKILL.md"] + sorted(
        (RUTA_SKILL_DIR / "references").glob("*.md")
    )
    ng_skill: dict[tuple[str, ...], str] = {}
    for arch in archivos_skill:
        toks = rv.tokenizar(rv.plegar(arch.read_text(encoding="utf-8")))
        for i in range(len(toks) - 4):
            ng_skill.setdefault(tuple(toks[i : i + 5]), arch.name)

    for r in filas:
        for campo in ("system", "user"):
            toks = rv.tokenizar(rv.plegar(r[campo]))
            ng = {tuple(toks[i : i + 5]) for i in range(len(toks) - 4)}
            solape = ng & set(ng_skill)
            assert not solape, (
                f"Fuga de 5-grama con skill en {r['id']}.{campo}: "
                + ", ".join(f"{' '.join(g)!r} ({ng_skill[g]})" for g in sorted(solape)[:5])
            )

    # Independencia respecto de benchmarks previos (IDs y 8-gramas)
    ids_previos: set[str] = set()
    ng_previos: dict[tuple[str, ...], str] = {}
    for ruta_prev in BENCH_PREVIOS:
        if not ruta_prev.is_file():
            continue
        for row_prev in _cargar_jsonl(ruta_prev):
            ids_previos.add(row_prev["id"])
            toks_p = rv.tokenizar(rv.plegar(row_prev["user"]))
            for i in range(len(toks_p) - 7):
                ng_previos.setdefault(tuple(toks_p[i : i + 8]), f"{ruta_prev.name}:{row_prev['id']}")

    for r in filas:
        assert r["id"] not in ids_previos
        toks_u = rv.tokenizar(rv.plegar(r["user"]))
        ng_u8 = {tuple(toks_u[i : i + 8]) for i in range(len(toks_u) - 7)}
        solape_prev = ng_u8 & set(ng_previos)
        assert not solape_prev, (
            f"Solape de 8-grama con benchmark previo en {r['id']}: "
            + ", ".join(f"{' '.join(g)!r} ({ng_previos[g]})" for g in sorted(solape_prev)[:3])
        )

    # Independencia entre pares dentro del mismo banco de 24 (sin plantillas clonadas)
    sets_5g = []
    for r in filas:
        toks_u = rv.tokenizar(rv.plegar(r["user"]))
        sets_5g.append((r["id"], {tuple(toks_u[i : i + 5]) for i in range(len(toks_u) - 4)}))

    for i in range(len(sets_5g)):
        id_a, ng_a = sets_5g[i]
        for j in range(i + 1, len(sets_5g)):
            id_b, ng_b = sets_5g[j]
            inter = len(ng_a & ng_b)
            union = len(ng_a | ng_b)
            jaccard = inter / union if union else 0.0
            assert jaccard < 0.08, (
                f"Alta similitud entre {id_a} y {id_b} (Jaccard 5-gramas={jaccard:.3f})"
            )
