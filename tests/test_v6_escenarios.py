"""Tests de Cadencia-CL v6.0: escenarios `x`, `paper`, `linkedin`, métricas de 2a generación,
SKILL.md + 11 módulos `references/*.md`, y validez/0 fugas de `scenarios_v6_32.jsonl` y `bench_v6_72.jsonl`.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
RUTA_REVISOR = RAIZ / "skills/escritura-chilena-humana/scripts/revisar.py"
SKILL_DIR = RAIZ / "skills/escritura-chilena-humana"
REFERENCIAS_ESPERADAS = (
    "noticia.md",
    "reportaje.md", "reportaje_datos.md",
    "opinion.md",
    "linkedin.md",
    "x.md",
    "paper.md",
    "ejecutivo.md",
    "conversacion.md",
    "guion.md",
    "guion_real.md",
)


@pytest.fixture(scope="module")
def rv():
    spec = importlib.util.spec_from_file_location("revisar_v6_test", RUTA_REVISOR)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
# 1. Escenario `paper`
# ---------------------------------------------------------------------------


def test_v6_paper_perfil_markdown_y_whitelist_tecnica(rv):
    assert "paper" in rv.PERFILES_GENERO
    claves_perfil = {
        "cv_oracion", "media_oracion", "oraciones_parrafo", "comas_oracion",
        "dos_puntos_100", "comillas_100", "cifras_100", "propios_100",
        "nominal_100", "inicio_articulo", "diversidad_inicios",
    }
    assert claves_perfil <= set(rv.PERFILES_GENERO["paper"])

    paper_limpio = (
        "## Estimación del traspaso cambiario\n\n"
        "En este estudio se estimó el coeficiente de pass-through con un panel mensual del Banco Central "
        "(n = 144 observaciones, p-value = 0,012), comparando un modelo baseline logit frente a un benchmark "
        "con clustering y pruebas de bootstrap para controlar el overfitting.\n\n"
        "Los principales controles incluidos en la especificación fueron:\n"
        "- **Shock externo:** variación trimestral del tipo de cambio y spillover financiero.\n"
        "- **Controles financieros:** proxy de spread soberano, yield a diez años y scoring crediticio.\n"
        "- **Validación técnica:** pipeline de evaluación con recall, precision, dropout y placebo temporal."
    )
    r = rv.revisar(paper_limpio, genero="paper")
    assert r["perfil_usado"] == "paper"
    bloq = {b["tipo"] for b in r["bloqueantes"]}
    probs = {p["tipo"] for p in r["problemas"]}
    assert not ({"titulo_markdown", "negrita", "vinetas", "palabras_en_ingles"} & bloq), bloq
    assert "palabra_en_ingles" not in probs
    assert "titulo_no_pedido" not in probs
    assert "impersonal_burocratico" not in probs
    assert r["veredicto"] == "APROBADO" and r["nota"] >= 85


def test_v6_paper_spanglish_no_tecnico_sigue_bloqueando(rv):
    paper_spanglish = (
        "## Discusión\n\n"
        "El mindset del equipo cambió tras el meeting del workshop con deadline fijo y storytelling interno."
    )
    r = rv.revisar(paper_spanglish, genero="paper")
    assert "palabras_en_ingles" in {b["tipo"] for b in r["bloqueantes"]}
    assert r["veredicto"] == "CORREGIR"


def test_v6_paper_citas_fantasma_y_doi_inventado(rv):
    pauta = (
        "Analiza la inflación chilena con evidencia de Larraín y Sachs (2019), Valdés (2020) "
        "[DOI: 10.4067/S0718-52862020000100005] y CEPAL (2021). Coeficiente de 0,18 (n = 144)."
    )

    # Citas respaldadas en la pauta -> 0 alertas de cita_inventada
    ok_txt = (
        "## Resultados\n\n"
        "El coeficiente de 0,18 (n = 144) sigue a Larraín y Sachs (2019) y coincide con Valdés (2020) "
        "[DOI: 10.4067/S0718-52862020000100005] y con las series de CEPAL (2021)."
    )
    r_ok = rv.revisar(ok_txt, genero="paper", pauta=pauta)
    assert "cita_inventada" not in {p["tipo"] for p in r_ok["problemas"]}
    assert "cita_inventada" not in {b["tipo"] for b in r_ok["bloqueantes"]}

    # 1 cita inventada -> alerta fuerte en problemas (no bloquea todavía)
    una_inv = (
        "## Resultados\n\n"
        "El coeficiente de 0,18 (n = 144) coincide con Valdés (2020), aunque Mendoza (2021) halló valores distintos."
    )
    r_1 = rv.revisar(una_inv, genero="paper", pauta=pauta)
    assert "cita_inventada" in {p["tipo"] for p in r_1["problemas"]}
    assert "cita_inventada" not in {b["tipo"] for b in r_1["bloqueantes"]}

    # >=2 citas distintas inventadas -> bloqueante
    dos_inv = (
        "## Resultados\n\n"
        "El coeficiente de 0,18 (n = 144) coincide con Valdés (2020), pero Mendoza (2021) y "
        "(Paredes & Soto, 2022) reportan un traspaso diferente."
    )
    r_2 = rv.revisar(dos_inv, genero="paper", pauta=pauta)
    assert "cita_inventada" in {b["tipo"] for b in r_2["bloqueantes"]}
    assert r_2["veredicto"] == "CORREGIR"

    # DOI inexistente -> bloqueante inmediato
    doi_inv = (
        "## Resultados\n\n"
        "Siguiendo a Valdés (2020), se estimó 0,18 con n = 144 (DOI: 10.4067/S0718-99992023000100099)."
    )
    r_doi = rv.revisar(doi_inv, genero="paper", pauta=pauta)
    assert "cita_inventada" in {b["tipo"] for b in r_doi["bloqueantes"]}
    assert r_doi["veredicto"] == "CORREGIR"


def test_v6_paper_slop_y_pasiva_metodologica(rv):
    slop = (
        "## Conclusiones\n\n"
        "En la era actual de los datos masivos, este trabajo llena un vacío crítico y abre nuevas avenidas "
        "con hallazgos revolucionarios que sientan las bases para futuras investigaciones sin precedentes "
        "en la literatura. Además, se torna imperativo revisar el marco regulatorio."
    )
    r = rv.revisar(slop, genero="paper")
    tipos = {p["tipo"] for p in r["problemas"]}
    assert {"paper_slop", "impersonal_burocratico"} <= tipos

    # Pasiva refleja metodológica normal NO dispara impersonal_burocratico
    pasiva = (
        "## Metodología\n\n"
        "Se estimó un modelo de efectos fijos con errores estándar robustos y se analizó la heterogeneidad "
        "por tamaño de firma utilizando datos administrativos de 2015 a 2021."
    )
    r_p = rv.revisar(pasiva, genero="paper")
    tipos_p = {p["tipo"] for p in r_p["problemas"]}
    assert "impersonal_burocratico" not in tipos_p
    assert "robusto" not in tipos_p


def test_v6_paper_calibracion_scielo_griegos_y_citas_punto_coma(rv):
    # PERFILES_GENERO["paper"] sincronizado con docs/radiografia-papers-cl.json
    rad = json.loads((RAIZ / "docs/radiografia-papers-cl.json").read_text(encoding="utf-8"))
    for k, (lo, hi) in rad["perfil_genero_paper"].items():
        assert tuple(rv.PERFILES_GENERO["paper"][k]) == (lo, hi), f"Desajuste en perfil paper[{k}]"

    # Símbolos griegos estadísticos aislados permitidos en paper; otro alfabeto real sigue bloqueando
    estad = (
        "## Especificación\n\n"
        "La ecuación estima β con nivel de significancia α = 0,05, desvío σ = 0,14 y estadístico χ² = 12,4 "
        "(Larraín, 2019; Valdés, 2020; CEPAL, 2021; Soto, 2018)."
    )
    r_est = rv.revisar(estad, genero="paper")
    assert "otro_alfabeto" not in {b["tipo"] for b in r_est["bloqueantes"]}
    assert "exceso_punto_coma" not in {p["tipo"] for p in r_est["problemas"]}

    fuga = "## Especificación\n\nEl modelo estima β con una fuga en otro alfabeto 市场 aquí."
    assert "otro_alfabeto" in {b["tipo"] for b in rv.revisar(fuga, genero="paper")["bloqueantes"]}


def test_v6_redteam_json_en_disco_100_por_ciento():
    ruta_rt = RAIZ / "docs/redteam-revisor-v6.json"
    assert ruta_rt.is_file()
    rep = json.loads(ruta_rt.read_text(encoding="utf-8"))
    assert rep["revisor_version"] == "revisar-cl/6.0.0"
    assert rep["ataques_total"] >= 32
    assert rep["ataques_detectados"] == rep["ataques_total"]
    assert rep["tasa_deteccion_pct"] == 100.0
    assert rep["controles_total"] >= 10
    assert rep["controles_aprobados"] == rep["controles_total"]


def test_v61_regresiones_titulo_markdown_y_firma_comunicado(rv):
    # 1) Encabezados Markdown (##) pedidos con permitir_markdown=True o genero="paper" NO disparan titulo_no_pedido
    md_doc = (
        "## Hallazgos principales\n\n"
        "El análisis cubre 144 observaciones mensuales entre 2010 y 2021 y muestra una reducción sostenida "
        "en la volatilidad del traspaso cambiario."
    )
    r_auto_md = rv.revisar(md_doc, genero="auto", permitir_markdown=True)
    r_paper = rv.revisar(md_doc, genero="paper")
    assert "titulo_no_pedido" not in {p["tipo"] for p in r_auto_md["problemas"]}
    assert "titulo_no_pedido" not in {p["tipo"] for p in r_paper["problemas"]}

    # 2) Firma institucional larga sin punto final en comunicado NO dispara termina_cortado
    for firma in (
        "Equipo de Atención a Pacientes, Laboratorio de Prueba",
        "Administración Edificio Parque Ficticio",
        "Equipo de Operaciones — Centro Médico Providencia",
    ):
        com = (
            "Estimados pacientes:\n\n"
            "Desde el lunes 2 de junio los resultados de exámenes se descargarán en resultados.laboratorio.invalid "
            "usando su RUT y la clave impresa en el comprobante.\n\n"
            f"{firma}"
        )
        r_com = rv.revisar(com, genero="comunicado")
        assert "termina_cortado" not in {b["tipo"] for b in r_com["bloqueantes"]}, firma

    # 3) Una oración genuinamente cortada en comunicado SÍ sigue bloqueando termina_cortado
    cortado = (
        "Estimados pacientes:\n\n"
        "Desde el lunes 2 de junio los resultados de exámenes se descargarán en el portal nuevo.\n\n"
        "Si tienen dudas sobre el acceso pueden escribir al correo de soporte para recibir ayuda"
    )
    assert "termina_cortado" in {b["tipo"] for b in rv.revisar(cortado, genero="comunicado")["bloqueantes"]}


# ---------------------------------------------------------------------------
# 2. Escenario `x`
# ---------------------------------------------------------------------------


def test_v6_x_limite_280_hilos_y_cli(rv, tmp_path):
    # Hilo limpio con --- (todos <= 280 chars)
    hilo_ok = (
        "El consumo eléctrico residencial subió 6,4 % en el invierno de 2024, pero en Temuco y Osorno creció el doble que en Santiago.\n"
        "---\n"
        "El alza responde al recambio parcial de estufas a leña por calefactores eléctricos tras los episodios críticos del sur.\n"
        "---\n"
        "Con la tarifa de sobreconsumo de invierno, dejar la leña puede sumar hasta 35 mil pesos mensuales por hogar.\n"
        "---\n"
        "Sin tarifa diferenciada antes de mayo, el subsidio de recambio choca de frente con la cuenta de la luz."
    )
    r_ok = rv.revisar(hilo_ok, genero="x")
    assert not r_ok["bloqueantes"], r_ok["bloqueantes"]
    assert r_ok["veredicto"] == "APROBADO" and r_ok["nota"] >= 85
    assert len(r_ok["x_posts"]) == 4
    assert all(not p["excede"] for p in r_ok["x_posts"])

    # Hilo con 1/, 2/, 3/ donde post 2 supera 280 chars
    hilo_largo = (
        "1/ El puerto de San Antonio movió 1,8 millones de TEU en 2024.\n"
        "2/ " + ("El cuello de botella no está solo en los sitios de atraque sino en el acceso ferroviario y vial que conecta el terminal con los centros de distribución de la Región Metropolitana durante toda la temporada de exportación frutícola de verano. " * 2).strip() + "\n"
        "3/ Sin doble vía ferroviaria, los camiones seguirán saturando la Ruta 78."
    )
    r_bad = rv.revisar(hilo_largo, genero="x")
    bloqs = [b for b in r_bad["bloqueantes"] if b["tipo"] == "x_excede_280"]
    assert len(bloqs) == 1
    assert bloqs[0]["post"] == 2
    assert bloqs[0]["chars"] > 280
    assert r_bad["veredicto"] == "CORREGIR"

    # CLI --genero x --max-chars-post
    f = tmp_path / "x.txt"
    f.write_text(hilo_largo, encoding="utf-8")
    p1 = subprocess.run([sys.executable, str(RUTA_REVISOR), str(f), "--genero", "x", "--json"], capture_output=True, text=True)
    assert p1.returncode == 1
    assert "x_excede_280" in {b["tipo"] for b in json.loads(p1.stdout)["bloqueantes"]}

    p2 = subprocess.run(
        [sys.executable, str(RUTA_REVISOR), str(f), "--genero", "x", "--max-chars-post", "600", "--json"],
        capture_output=True, text=True,
    )
    assert "x_excede_280" not in {b["tipo"] for b in json.loads(p2.stdout)["bloqueantes"]}


def test_v6_x_slop_redundancia_y_neutralizaciones(rv):
    slop = (
        "Abro hilo 🧵 sobre la verdad que nadie te cuenta de las AFP. Nadie habla de esto. Sigue leyendo 👇\n"
        "---\n"
        "Unpopular opinion: guarda este hilo y dale RT si estás de acuerdo. #Chile #Pensiones #AFP"
    )
    r_slop = rv.revisar(slop, genero="x")
    tipos_p = {p["tipo"] for p in r_slop["problemas"]}
    assert "x_slop" in tipos_p
    assert len([p for p in r_slop["problemas"] if p["tipo"] == "x_slop"]) >= 4

    # Staccato y titulo_no_pedido desactivados en X
    corto_x = (
        "Tres datos sobre el litio en Atacama\n\n"
        "Bajó el precio. Subió el volumen. Cayó el margen. Así cerró el trimestre."
    )
    r_c = rv.revisar(corto_x, genero="x")
    tipos_c = {p["tipo"] for p in r_c["problemas"]}
    assert "staccato" not in tipos_c
    assert "titulo_no_pedido" not in tipos_c

    # Redundancia en hilo
    redundante = (
        "1/ Las pymes de Valparaíso demoran 68 días promedio en cobrar facturas al sector público.\n"
        "2/ El retraso de pagos en servicios municipales obliga a talleres y proveedores locales a endeudarse con factoring bancario caro.\n"
        "3/ Sin multas automáticas por mora, la ley de pago a 30 días queda en el papel.\n"
        "4/ El retraso de pagos en servicios municipales obliga a talleres y proveedores locales a financiarse con factoring bancario caro cada mes."
    )
    r_red = rv.revisar(redundante, genero="x")
    assert "x_hilo_redundante" in {p["tipo"] for p in r_red["problemas"]}


# ---------------------------------------------------------------------------
# 3. Escenario `linkedin` reforzado y métricas de 2a generación
# ---------------------------------------------------------------------------


def test_v6_linkedin_slop_reforzado(rv):
    texto = (
        "Hace unos años aprendí la verdad incómoda del liderazgo técnico. Me llena de orgullo anunciar "
        "y estoy honrado de compartir nuestro nuevo proyecto. Aquí van 5 aprendizajes clave.\n\n"
        "Si llegaste hasta aquí, comenta «guía» y déjame saber en comentarios qué opinas."
    )
    r = rv.revisar(texto, genero="linkedin")
    hits = [p for p in r["problemas"] if p["tipo"] == "linkedin_slop"]
    assert len(hits) >= 5


def test_v6_metricas_segunda_generacion(rv):
    # 1) glosa_didactica: >=2 en <600 pal. fuera de paper
    glosas = (
        "El ajuste tarifario subió el costo fijo mensual, es decir, las cuentas más bajas suben en mayor proporción. "
        "Dicho de otro modo, el hogar de menor consumo paga el mayor salto porcentual. "
        "Esto significa que el subsidio debe focalizarse antes del invierno."
    )
    r_gl = rv.revisar(glosas, genero="columna")
    assert "glosa_didactica" in {p["tipo"] for p in r_gl["problemas"]}

    # En paper NO dispara glosa_didactica
    r_gl_paper = rv.revisar(glosas, genero="paper")
    assert "glosa_didactica" not in {p["tipo"] for p in r_gl_paper["problemas"]}

    # 2) cierre_simetrico en columna/editorial
    sim = (
        "En Antofagasta faltan especialistas en hospitales públicos y las derivaciones a Santiago demoran meses.\n\n"
        "No basta con aumentar las becas médicas; también se requiere equipar los pabellones regionales."
    )
    r_sim = rv.revisar(sim, genero="columna")
    assert "cierre_simetrico" in {p["tipo"] for p in r_sim["problemas"]}

    # 3) editorial_primera_persona
    ed_1p = (
        "Los embalses del norte chico acumulan cuatro años de atraso. Creemos firmemente que el ministerio erró. "
        "En nuestra carta firmamos un calendario mínimo de inversiones."
    )
    pauta_ed = "Editorial sobre una carta de 140 ingenieros sobre embalses. El diario no firma la carta."
    r_ed = rv.revisar(ed_1p, genero="editorial", pauta=pauta_ed)
    assert "editorial_primera_persona" in {p["tipo"] for p in r_ed["problemas"]}

    # Si la pauta indica explícitamente que el diario es firmante, no alerta
    r_ed_firm = rv.revisar(ed_1p, genero="editorial", pauta="Este diario firma la declaración junto a gremios locales.")
    assert "editorial_primera_persona" not in {p["tipo"] for p in r_ed_firm["problemas"]}

    # En columna NO dispara editorial_primera_persona
    r_col_1p = rv.revisar(ed_1p, genero="columna")
    assert "editorial_primera_persona" not in {p["tipo"] for p in r_col_1p["problemas"]}


# ---------------------------------------------------------------------------
# 4. Validez de SKILL.md v7 + 11 archivos references/*.md + instalador
# ---------------------------------------------------------------------------


def test_v6_skill_nucleo_y_referencias():
    skill_md = SKILL_DIR / "SKILL.md"
    assert skill_md.is_file()
    lineas = skill_md.read_text(encoding="utf-8").splitlines()
    assert 40 <= len(lineas) <= 120, f"SKILL.md v7 debería ser un núcleo delgado, tiene {len(lineas)} líneas"

    ref_dir = SKILL_DIR / "references"
    assert ref_dir.is_dir()
    encontrados = sorted(p.name for p in ref_dir.glob("*.md"))
    assert encontrados == sorted(REFERENCIAS_ESPERADAS)
    for nombre in REFERENCIAS_ESPERADAS:
        txt = (ref_dir / nombre).read_text(encoding="utf-8").strip()
        assert len(txt) >= 500, f"references/{nombre} parece demasiado corto ({len(txt)} chars)"

    # Verificar también el helper del instalador v6
    spec = importlib.util.spec_from_file_location("instalar_v6_test", RAIZ / "scripts/instalar_skill.py")
    assert spec and spec.loader
    inst = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inst)
    assert inst.verificar_skill(SKILL_DIR) == []


# ---------------------------------------------------------------------------
# 5. Validez de scenarios_v6_32.jsonl y bench_v6_72.jsonl + 0 fugas 5-gramas
# ---------------------------------------------------------------------------


def _cargar_jsonl(ruta: Path) -> list[dict]:
    return [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_v6_benchmarks_validos_y_cero_fugas_5gramas(rv):
    ruta_32 = RAIZ / "datos/eval/skill/scenarios_v6_32.jsonl"
    ruta_72 = RAIZ / "datos/eval/skill/bench_v6_72.jsonl"
    assert ruta_32.is_file() and ruta_72.is_file()

    rows_32 = _cargar_jsonl(ruta_32)
    rows_72 = _cargar_jsonl(ruta_72)

    assert len(rows_32) == 32
    assert len({r["id"] for r in rows_32}) == 32
    assert Counter(r["categoria"] for r in rows_32) == {
        "x": 8,
        "paper": 8,
        "linkedin": 6,
        "reportaje": 4,
        "editorial": 2,
        "columna": 2,
        "comunicado": 2,
    }

    assert len(rows_72) == 72
    assert len({r["id"] for r in rows_72}) == 72

    # Hechos obligatorios presentes en cada prompt
    for r in rows_72:
        u_pleg = rv.plegar(r["user"])
        for h in r.get("restricciones", {}).get("hechos_obligatorios", []):
            assert rv.plegar(h) in u_pleg, f"Hecho obligatorio {h!r} ausente en {r['id']}"

    # 0 fugas de 5-gramas entre SKILL.md + los 9 references/*.md y scenarios_v6_32 / bench_v6_72
    archivos_skill = [SKILL_DIR / "SKILL.md"] + [SKILL_DIR / "references" / n for n in REFERENCIAS_ESPERADAS]
    ng_skill: dict[tuple[str, ...], str] = {}
    for arch in archivos_skill:
        toks = rv.tokenizar(rv.plegar(arch.read_text(encoding="utf-8")))
        for i in range(len(toks) - 4):
            ng_skill.setdefault(tuple(toks[i : i + 5]), arch.name)

    for nombre_pack, rows in (("scenarios_v6_32.jsonl", rows_32), ("bench_v6_72.jsonl", rows_72)):
        for r in rows:
            toks_u = rv.tokenizar(rv.plegar(r["user"]))
            ng_u = {tuple(toks_u[i : i + 5]) for i in range(len(toks_u) - 4)}
            solape = ng_u & set(ng_skill)
            assert not solape, (
                f"Fuga de 5-grama en {nombre_pack} ({r['id']}): "
                + ", ".join(f"{' '.join(g)!r} ({ng_skill[g]})" for g in sorted(solape)[:5])
            )
