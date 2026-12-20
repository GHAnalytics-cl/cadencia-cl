"""Pruebas unitarias exhaustivas de Sprint C:
- Bradley-Terry Elo (MM iterativo + bootstrap determinista IC 95 %)
- Correlación Humanos vs Jueces LLM (`scripts/correlacion_arena.py`)
- Exportador de datos Arena + guard anti-copyright (`scripts/exportar_arena_datos.py`)
- Consolidación y esquema de `docs/leaderboard-v5.json` (`scripts/consolidar_leaderboard_v5.py`)
"""

from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]


def _cargar(nombre: str, rel_path: str):
    ruta = RAIZ / rel_path
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cl = _cargar("consolidar_leaderboard_v5_test", "scripts/consolidar_leaderboard_v5.py")
ca = _cargar("correlacion_arena_test", "scripts/correlacion_arena.py")
ea = _cargar("exportar_arena_datos_test", "scripts/exportar_arena_datos.py")


# ---------------------------------------------------------------------------
# 1. Bradley-Terry Elo + Bootstrap CI 95 %
# ---------------------------------------------------------------------------


class TestBradleyTerryElo:
    def test_transitividad_y_centrado_en_1500(self):
        duelos = (
            [("A", "B", "a")] * 16
            + [("A", "B", "b")] * 4
            + [("B", "C", "a")] * 16
            + [("B", "C", "b")] * 4
            + [("A", "C", "a")] * 19
            + [("A", "C", "b")] * 1
        )
        elos = cl.bradley_terry_elo(duelos)
        assert elos["A"] > elos["B"] > elos["C"]
        media = sum(elos.values()) / len(elos)
        assert math.isclose(media, 1500.0, abs_tol=1e-6)
        # Diferencia A-B ~ B-C por construcción simétrica
        assert math.isclose(elos["A"] - elos["B"], elos["B"] - elos["C"], abs_tol=15.0)

    def test_simetria_exacta(self):
        duelos_1 = [("A", "B", "a")] * 14 + [("A", "B", "b")] * 6
        duelos_2 = [("B", "A", "a")] * 14 + [("B", "A", "b")] * 6
        e1 = cl.bradley_terry_elo(duelos_1)
        e2 = cl.bradley_terry_elo(duelos_2)
        assert math.isclose(e1["A"], e2["B"], abs_tol=1e-6)
        assert math.isclose(e1["B"], e2["A"], abs_tol=1e-6)
        assert math.isclose((e1["A"] + e1["B"]) / 2.0, 1500.0, abs_tol=1e-6)

        # Registro idéntico -> exactamente 1500.0 para ambos
        duelos_eq = [("A", "B", "a")] * 10 + [("A", "B", "b")] * 10
        e_eq = cl.bradley_terry_elo(duelos_eq)
        assert math.isclose(e_eq["A"], 1500.0, abs_tol=1e-6)
        assert math.isclose(e_eq["B"], 1500.0, abs_tol=1e-6)

    def test_empates_consistentes(self):
        duelos_empate = [("A", "B", "empate")] * 12
        e_emp = cl.bradley_terry_elo(duelos_empate)
        assert math.isclose(e_emp["A"], 1500.0, abs_tol=1e-6)
        assert math.isclose(e_emp["B"], 1500.0, abs_tol=1e-6)

        # A gana 10 a C, B empata 10 con C, A empata 10 con B -> A > B > C
        duelos_mix = (
            [("A", "C", "a")] * 10
            + [("B", "C", "empate")] * 10
            + [("A", "B", "empate")] * 10
        )
        e_mix = cl.bradley_terry_elo(duelos_mix)
        assert e_mix["A"] > e_mix["B"] > e_mix["C"]

    def test_regularizacion_victoria_total_sin_infinitos(self):
        duelos = [("A", "B", "a")] * 20
        elos = cl.bradley_terry_elo(duelos, reg=0.25)
        assert math.isfinite(elos["A"]) and math.isfinite(elos["B"])
        assert elos["A"] > 1500.0 > elos["B"]
        assert math.isclose((elos["A"] + elos["B"]) / 2.0, 1500.0, abs_tol=1e-6)

    def test_bootstrap_determinista_y_estrechamiento_ic95(self):
        duelos_chico = [("A", "B", "a")] * 14 + [("A", "B", "b")] * 6
        duelos_grande = duelos_chico * 5  # 100 duelos con misma proporción

        r1 = cl.bootstrap_bradley_terry(duelos_chico, n_bootstrap=300, semilla=2026)
        r2 = cl.bootstrap_bradley_terry(duelos_chico, n_bootstrap=300, semilla=2026)
        assert r1 == r2  # determinista al 100 %

        for m in ("A", "B"):
            lo, hi = r1[m]["ci95"]
            assert lo <= r1[m]["elo"] <= hi

        r_grande = cl.bootstrap_bradley_terry(duelos_grande, n_bootstrap=300, semilla=2026)
        ancho_chico = r1["A"]["ci95"][1] - r1["A"]["ci95"][0]
        ancho_grande = r_grande["A"]["ci95"][1] - r_grande["A"]["ci95"][0]
        assert ancho_grande < ancho_chico


# ---------------------------------------------------------------------------
# 2. Correlación Humanos vs Jueces LLM y Modo Turing (`correlacion_arena.py`)
# ---------------------------------------------------------------------------


class TestCorrelacionArena:
    def test_pearson_y_spearman_perfectos_y_monotonos(self):
        xs = [1.0, 2.0, 3.0, 4.0, 5.0]
        ys_lin = [10.0, 20.0, 30.0, 40.0, 50.0]
        p_lin = ca.correlacion_con_pvalor(xs, ys_lin, metodo="pearson")
        s_lin = ca.correlacion_con_pvalor(xs, ys_lin, metodo="spearman")
        assert p_lin["coeficiente"] == 1.0
        assert s_lin["coeficiente"] == 1.0
        assert p_lin["metodo_p"] == "exacto"
        # Con n=5, 2 de 120 permutaciones tienen |r| == 1 -> p = 2/120 = 0.016667
        assert math.isclose(p_lin["p_valor"], 2.0 / 120.0, abs_tol=1e-5)
        assert math.isclose(s_lin["p_valor"], 2.0 / 120.0, abs_tol=1e-5)

        # Correlación negativa perfecta
        ys_neg = [50.0, 40.0, 30.0, 20.0, 10.0]
        assert ca.correlacion_con_pvalor(xs, ys_neg, metodo="pearson")["coeficiente"] == -1.0
        assert ca.correlacion_con_pvalor(xs, ys_neg, metodo="spearman")["coeficiente"] == -1.0

        # Relación estrictamente monótona no lineal: Spearman == 1.0, Pearson < 1.0
        ys_exp = [1.0, 2.0, 4.0, 16.0, 256.0]
        p_exp = ca.correlacion_con_pvalor(xs, ys_exp, metodo="pearson")
        s_exp = ca.correlacion_con_pvalor(xs, ys_exp, metodo="spearman")
        assert s_exp["coeficiente"] == 1.0
        assert 0.5 < p_exp["coeficiente"] < 0.95

        # Empates en rangos Spearman
        assert ca.rangos_promedio([10.0, 20.0, 20.0, 30.0]) == [1.0, 2.5, 2.5, 4.0]

        # n > 7 usa permutación Monte Carlo determinista
        xs_8 = [float(i) for i in range(1, 9)]
        ys_8 = [float(i * 3 + 1) for i in range(1, 9)]
        mc1 = ca.correlacion_con_pvalor(xs_8, ys_8, metodo="pearson", n_perm=500, semilla=99)
        mc2 = ca.correlacion_con_pvalor(xs_8, ys_8, metodo="pearson", n_perm=500, semilla=99)
        assert mc1 == mc2
        assert mc1["metodo_p"] == "permutacion_mc"
        assert mc1["coeficiente"] == 1.0
        assert mc1["p_valor"] < 0.01

    def test_cohen_kappa_exacto(self):
        ac, kap = ca.cohen_kappa(["m1", "m2", "m1", "empate"], ["m1", "m2", "m1", "empate"])
        assert ac == 100.0
        assert kap == 1.0

        # Caso analítico conocido: 8/10 acuerdo, 50/50 marginales -> p_o=0.8, p_e=0.5, kappa=0.6
        a = ["m1"] * 5 + ["m2"] * 5
        b = ["m1"] * 4 + ["m2"] * 1 + ["m1"] * 1 + ["m2"] * 4
        ac2, kap2 = ca.cohen_kappa(a, b, clases=("m1", "m2"))
        assert ac2 == 80.0
        assert math.isclose(kap2, 0.6, abs_tol=1e-4)

        # Desacuerdo total equilibrado -> kappa = -1.0
        ac3, kap3 = ca.cohen_kappa(["m1", "m2", "m1", "m2"], ["m2", "m1", "m2", "m1"], clases=("m1", "m2"))
        assert ac3 == 0.0
        assert math.isclose(kap3, -1.0, abs_tol=1e-4)

    def test_turing_evasion_paridad_y_ic_wilson(self):
        # 20 votos Turing repartidos en 4 géneros (5 por género)
        votos = []
        generos = ("noticia", "columna", "editorial", "reportaje")
        for g_idx, gen in enumerate(generos):
            for i in range(5):
                pid = f"t2-{gen}-{i+1:02d}"
                # Alternamos humano_side entre 'a' y 'b'
                h_side = "a" if i % 2 == 0 else "b"
                ia_side = "b" if h_side == "a" else "a"
                # 3 de 5 evaden: i=0 (IA pasa por humano), i=1 (empate), i=2 (IA pasa por humano)
                # 2 de 5 detectados: i=3, i=4 (cual_es_humano == h_side)
                if i in (0, 2):
                    cual_h = ia_side
                elif i == 1:
                    cual_h = "empate"
                else:
                    cual_h = h_side
                # Paridad editorial: 4 de 5 (i=0,1,2 gana IA; i=3 empate; i=4 gana humano)
                if i in (0, 1, 2):
                    gan = ia_side
                elif i == 3:
                    gan = "empate"
                else:
                    gan = h_side
                votos.append({
                    "prompt_id": pid,
                    "modelo_a": "humano" if h_side == "a" else "bench5-opus55-v5",
                    "modelo_b": "bench5-opus55-v5" if h_side == "a" else "humano",
                    "ganador": gan,
                    "mas_humano": None,
                    "modo": "turing",
                    "cual_es_humano": cual_h,
                    "humano_side": h_side,
                })

        rep = ca.analizar_correlacion(votos, [], n_bootstrap=50)
        tu = rep["turing"]
        assert tu["n_votos"] == 20
        assert tu["evasion_turing_pct"] == 60.0  # 12/20
        assert tu["paridad_editorial_pct"] == 80.0  # 16/20
        assert tu["ia_pasa_por_humano"] == 8
        assert tu["indistinguible"] == 4
        assert tu["humano_identificado"] == 8

        # Validar IC 95 % Wilson exacto para 12/20 y 16/20
        assert tu["evasion_ic95_wilson"] == ca.ic_wilson_95(12, 20)
        assert tu["paridad_ic95_wilson"] == ca.ic_wilson_95(16, 20)
        assert 0.0 <= tu["evasion_ic95_wilson"][0] < 60.0 < tu["evasion_ic95_wilson"][1] <= 100.0
        assert 0.0 <= tu["paridad_ic95_wilson"][0] < 80.0 < tu["paridad_ic95_wilson"][1] <= 100.0

        for gen in generos:
            dg = tu["por_genero"][gen]
            assert dg["n_votos"] == 5
            assert dg["evasion_turing_pct"] == 60.0
            assert dg["paridad_editorial_pct"] == 80.0
        assert "bench5-opus55-v5" in tu["por_modelo"]

    def test_pipeline_completo_arena_vs_jueces_y_metricas(self, tmp_path: Path):
        # 4 modelos con orden claro M1 > M2 > M3 > M4 tanto en humanos como en jueces LLM
        modelos = ["m1", "m2", "m3", "m4"]
        duelos_llm = []
        votos_h = []
        pares = [("m1", "m2"), ("m2", "m3"), ("m3", "m4"), ("m1", "m3"), ("m2", "m4"), ("m1", "m4")]
        pid_idx = 0
        for strong, weak in pares:
            for k in range(5):
                pid_idx += 1
                pid = f"ood-columna-{pid_idx:02d}"
                # 4 de 5 gana strong, 1 gana weak
                g_llm = "a" if k < 4 else "b"
                duelos_llm.append({
                    "prompt_id": pid,
                    "categoria": "columna",
                    "modelo_a": strong,
                    "modelo_b": weak,
                    "ganador": g_llm,
                    "juez": "astra",
                    "fuente": "test_astra_resultado.json",
                })
                # Voto humano invirtiendo orden A/B para verificar normalización de lados
                votos_h.append({
                    "prompt_id": pid,
                    "modelo_a": weak,
                    "modelo_b": strong,
                    "ganador": "b" if k < 4 else "a",
                    "mas_humano": "b" if k < 4 else "a",
                    "modo": "arena",
                    "cual_es_humano": None,
                    "humano_side": None,
                })

        # Leaderboard sintético perfectamente alineado con M1 > M2 > M3 > M4
        lb_doc = {
            "modelos": [
                {"id": "m1", "nota_revisor": 99.0, "slopbench_cl": 5.0, "fast_detectgpt_media": 0.3, "fast_detectgpt_p90_pct": 85.0},
                {"id": "m2", "nota_revisor": 95.0, "slopbench_cl": 6.5, "fast_detectgpt_media": 0.6, "fast_detectgpt_p90_pct": 72.0},
                {"id": "m3", "nota_revisor": 90.0, "slopbench_cl": 8.0, "fast_detectgpt_media": 1.1, "fast_detectgpt_p90_pct": 55.0},
                {"id": "m4", "nota_revisor": 84.0, "slopbench_cl": 10.5, "fast_detectgpt_media": 1.6, "fast_detectgpt_p90_pct": 40.0},
            ]
        }

        rep = ca.analizar_correlacion(votos_h, duelos_llm, leaderboard_doc=lb_doc, n_bootstrap=100, semilla=2026)

        assert rep["correlacion_elo_humano_vs_llm"]["pearson"]["coeficiente"] == 1.0
        assert rep["correlacion_elo_humano_vs_llm"]["spearman"]["coeficiente"] == 1.0
        assert rep["acuerdo_item_a_item"]["por_juez"]["astra"]["acuerdo_pct"] == 100.0
        assert rep["acuerdo_item_a_item"]["por_juez"]["astra"]["kappa_cohen"] == 1.0

        cm = rep["correlacion_elo_humano_vs_metricas"]
        assert cm["nota_revisor"]["spearman"]["coeficiente"] == 1.0
        assert cm["fast_detectgpt_p90_pct"]["spearman"]["coeficiente"] == 1.0
        assert cm["slopbench_cl"]["spearman"]["coeficiente"] == -1.0
        assert cm["fast_detectgpt_media"]["spearman"]["coeficiente"] == -1.0

        # Probar CLI con JSONL + JSON array y archivo de juicio real en tmp_path
        votos_jsonl = tmp_path / "votos_a.jsonl"
        votos_jsonl.write_text("\n".join(json.dumps(v) for v in votos_h[:15]) + "\n", encoding="utf-8")
        votos_json = tmp_path / "votos_b.json"
        votos_json.write_text(json.dumps(votos_h[15:]), encoding="utf-8")
        lb_path = tmp_path / "lb.json"
        lb_path.write_text(json.dumps(lb_doc), encoding="utf-8")
        out_path = tmp_path / "corr_out.json"

        rc = ca.main([
            "--votos", str(votos_jsonl), str(votos_json),
            "--juicios-dir", str(tmp_path),
            "--leaderboard", str(lb_path),
            "--bootstrap", "50",
            "--salida", str(out_path),
        ])
        assert rc == 0
        assert out_path.is_file()
        loaded = json.loads(out_path.read_text(encoding="utf-8"))
        assert loaded["resumen_entrada"]["n_votos_arena"] == 30
        assert loaded["correlacion_elo_humano_vs_metricas"]["nota_revisor"]["spearman"]["coeficiente"] == 1.0


# ---------------------------------------------------------------------------
# 3. Exportador Arena + Guard anti-copyright (`exportar_arena_datos.py`)
# ---------------------------------------------------------------------------


class TestExportadorArenaYCopyright:
    def test_guard_rechaza_ids_hum_y_t2_y_calibracion(self):
        base_ok = {
            "prompts": [{"id": "ood-columna-01", "categoria": "columna", "user": "pauta"}],
            "modelos": [{"id": "bench5-opus55-v5"}],
            "respuestas": {"ood-columna-01": {"bench5-opus55-v5": {"texto": "hola"}}},
        }
        ea.validar_higiene_copyright(base_ok, prompts_permitidos={"ood-columna-01"})

        malo_hum = {
            "prompts": [{"id": "hum-noticia-01", "categoria": "noticia", "user": "pauta"}],
            "modelos": [{"id": "bench5-opus55-v5"}],
            "respuestas": {},
        }
        with pytest.raises(ValueError, match="hum-noticia-01"):
            ea.validar_higiene_copyright(malo_hum)

        malo_t2 = {
            "prompts": [{"id": "ood-columna-01", "categoria": "columna", "user": "pauta"}],
            "modelos": [{"id": "bench5-opus55-v5"}],
            "respuestas": {"t2-columna-01": {"bench5-opus55-v5": {"texto": "texto"}}},
        }
        with pytest.raises(ValueError, match="t2-columna-01"):
            ea.validar_higiene_copyright(malo_t2)

        malo_modelo = {
            "prompts": [{"id": "ood-columna-01", "categoria": "columna", "user": "pauta"}],
            "modelos": [{"id": "humano-pre2022"}],
            "respuestas": {},
        }
        with pytest.raises(ValueError, match="humano-pre2022"):
            ea.validar_higiene_copyright(malo_modelo)

        malo_ruta = {
            "prompts": [{"id": "ood-columna-01", "categoria": "columna", "user": "datos/calibracion/test.jsonl"}],
            "modelos": [{"id": "bench5-opus55-v5"}],
            "respuestas": {},
        }
        with pytest.raises(ValueError, match="datos/calibracion/"):
            ea.validar_higiene_copyright(malo_ruta)

    def test_archivos_arena_exportados_validos_y_limpios(self):
        ruta_lb = RAIZ / "arena/src/data/leaderboard.json"
        ruta_corpus = RAIZ / "arena/src/data/arena_corpus.json"
        assert ruta_lb.is_file(), "Debe existir arena/src/data/leaderboard.json"
        assert ruta_corpus.is_file(), "Debe existir arena/src/data/arena_corpus.json"

        lb = json.loads(ruta_lb.read_text(encoding="utf-8"))
        corpus = json.loads(ruta_corpus.read_text(encoding="utf-8"))

        # Guard anti-copyright sobre el corpus real exportado
        prompts_reales = {
            json.loads(l)["id"]
            for l in (RAIZ / "datos/eval/skill/bench_v5_40.jsonl").read_text(encoding="utf-8").splitlines()
            if l.strip()
        }
        ea.validar_higiene_copyright(corpus, prompts_permitidos=prompts_reales)

        assert corpus["n_prompts"] == 40
        assert len(corpus["prompts"]) == 40
        assert len(corpus["generos"]) == 11
        assert corpus["n_modelos"] >= 4
        assert corpus["revisor_version"] == "revisar-cl/5.0.0"

        ids_modelos_corpus = {m["id"] for m in corpus["modelos"]}
        for esperado in ("bench5-opus55-v5", "bench5-opus55-v4", "bench5-gemma4-v5", "bench5-gemma4-v4"):
            assert esperado in ids_modelos_corpus

        # Cada prompt tiene respuestas precalculadas para todos los modelos
        for p in corpus["prompts"]:
            pid = p["id"]
            assert pid in corpus["respuestas"]
            for mid in ids_modelos_corpus:
                item = corpus["respuestas"][pid][mid]
                assert item["texto"].strip()
                assert item["palabras"] > 0
                assert item["nota_revisor"] is not None
                if not p["restricciones"].get("formato_json"):
                    assert item["slopbench_cl"] is not None
                    assert item["burstiness_cv"] is not None

        # Validar esquema de leaderboard.json de Arena
        assert lb["n_prompts"] == 40
        assert len(lb["generos"]) == 11
        assert "track_b_v2" in lb
        assert "duelos_llm" in lb and len(lb["duelos_llm"]) >= 80
        assert "matriz_duelos" in lb and len(lb["matriz_duelos"]) >= 2


# ---------------------------------------------------------------------------
# 4. Estructura y consistencia de `docs/leaderboard-v5.json`
# ---------------------------------------------------------------------------


class TestLeaderboardV5Docs:
    def test_estructura_y_metricas_obligatorias(self):
        ruta = RAIZ / "docs/leaderboard-v5.json"
        assert ruta.is_file(), "Debe existir docs/leaderboard-v5.json"
        doc = json.loads(ruta.read_text(encoding="utf-8"))

        assert doc["version"] == "leaderboard-v5/1.0"
        assert doc["n_prompts"] == 40
        assert len(doc["generos"]) == 11
        assert set(doc["generos"]) == set(cl.CATEGORIAS_BENCH5)
        assert doc["n_modelos"] == 9
        assert doc["n_modelos_con_elo"] == 8
        assert doc["total_duelos_ciegos"] == 400
        assert doc["bradley_terry_params"]["bootstrap_remuestreos"] == 1000

        por_id = {m["id"]: m for m in doc["modelos"]}
        # Release candidates excluidos por defecto
        assert "bench5-gemma4-v5rc1" not in por_id
        assert "bench5-gemma4-v5rc2" not in por_id

        esperados_9 = (
            "bench5-opus55-v5",
            "bench5-astra63-v5",
            "bench5-neon4-v5",
            "bench5-opus55-v4",
            "bench5-gemma4-v5",
            "bench5-inkling2-v5",
            "bench5-qwen38-v5",
            "bench5-gemma4-v4",
            "bench5-gemma4-base",
        )
        campos_obligatorios = (
            "id",
            "nombre",
            "liga",
            "skill_version",
            "tamano",
            "nota_revisor",
            "aprobados_pct",
            "slopbench_cl",
            "ia_ismos_1k",
            "burstiness_cv",
            "flags_plantilla",
            "tautologia_noticias",
            "rep_4gramas_pct",
            "z_dist_corpus_cl",
            "hechos_cobertura",
            "fidelidad_alertas",
            "fast_detectgpt_media",
            "fast_detectgpt_p90_pct",
            "elo_bt",
            "elo_ci95",
            "por_categoria",
        )
        for mid in esperados_9:
            assert mid in por_id
            m = por_id[mid]
            for campo in campos_obligatorios:
                assert campo in m, f"Falta campo {campo} en {mid}"
            assert m["liga"] in ("frontier", "local")
            assert set(m["por_categoria"].keys()) == set(cl.CATEGORIAS_BENCH5)
            assert m["nota_revisor"] is not None
            assert m["slopbench_cl"] is not None
            assert m["z_dist_corpus_cl"] is not None
            assert m["fast_detectgpt_media"] is not None
            assert m["fast_detectgpt_p90_pct"] is not None

        assert por_id["bench5-gemma4-base"]["skill_version"] == "sin Skill (Base)"

        # Opus v5 vence a Opus v4 y Gemma v5 vence a Gemma Base en Elo BT
        op5 = por_id["bench5-opus55-v5"]
        op4 = por_id["bench5-opus55-v4"]
        assert op5["elo_bt"] is not None and op4["elo_bt"] is not None
        assert op5["elo_bt"] > op4["elo_bt"]
        assert op5["elo_ci95"][0] <= op5["elo_bt"] <= op5["elo_ci95"][1]
        assert op4["elo_ci95"][0] <= op4["elo_bt"] <= op4["elo_ci95"][1]
        assert por_id["bench5-gemma4-v5"]["elo_bt"] > por_id["bench5-gemma4-base"]["elo_bt"]

        # Modelos sin duelos A/B aún presentes sin fallar (elo_bt: None)
        assert por_id["bench5-gemma4-v4"]["duelos_n"] == 0
        assert por_id["bench5-gemma4-v4"]["elo_bt"] is None
        assert por_id["bench5-gemma4-v4"]["elo_ci95"] is None

        # Correlaciones Elo BT vs métricas objetivas
        cm = doc["correlacion_elo_vs_metricas"]
        for met in ("nota_revisor", "slopbench_cl", "fast_detectgpt_p90_pct", "burstiness_cv", "z_dist_corpus_cl"):
            assert met in cm
            assert cm[met]["n_modelos"] == 8
            assert cm[met]["pearson"]["coeficiente"] is not None
            assert cm[met]["spearman"]["coeficiente"] is not None

        # Track B-v2 completo y libre de texto con copyright
        tb2 = doc["track_b_v2"]
        assert tb2["disponible"] is True
        assert tb2["medios_distintos"] == 19
        assert tb2["resultados_turing"]["n_veredictos_totales"] == 160
        assert "datos/calibracion/" not in json.dumps(tb2, ensure_ascii=False)
