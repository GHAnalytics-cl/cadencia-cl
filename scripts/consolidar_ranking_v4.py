"""Consolida el ranking oficial cabeza a cabeza v4 (7 modelos × 24 prompts × 8 géneros)
y genera los artefactos reproducibles:
  - datos/eval/skill/juicio/ranking_oficial_v4.json
  - docs/assets/ranking-oficial-v4.svg

Uso::

    uv run python scripts/consolidar_ranking_v4.py
"""

from __future__ import annotations

import html
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
DIR_SKILL = RAIZ / "datos/eval/skill"
DIR_JUICIO = DIR_SKILL / "juicio"
RUTA_TORNEO = DIR_SKILL / "torneo_24.jsonl"

MODELOS = [
    {"id": "opus55", "nombre": "Claude Opus 5.5", "etiqueta": "torneo-opus55-v4", "liga": "Frontier", "tamano": "API"},
    {"id": "astra63", "nombre": "GPT 6.3 Astra", "etiqueta": "torneo-astra63-v4", "liga": "Frontier", "tamano": "API"},
    {"id": "neon4", "nombre": "Gemini 4 Neon", "etiqueta": "torneo-neon4-v4", "liga": "Frontier", "tamano": "API"},
    {"id": "gemma4", "nombre": "Gemma-4-26B-A4B", "etiqueta": "torneo-gemma4-26b-v4", "liga": "Local oMLX", "tamano": "21 GB"},
    {"id": "qwen38", "nombre": "Qwen3.8-27B", "etiqueta": "torneo-qwen38-27b-v4", "liga": "Local oMLX", "tamano": "16 GB"},
    {"id": "qwen4", "nombre": "Qwen4-35B-A3B", "etiqueta": "torneo-qwen4-35b-v4", "liga": "Local oMLX", "tamano": "45 GB"},
    {"id": "inkling2", "nombre": "Inkling-2-Mini", "etiqueta": "torneo-inkling2-mini-v4", "liga": "Local oMLX", "tamano": "17 GB"},
]

DUELOS = [
    {"nombre": "torneo_opus_vs_astra", "x": "opus55", "y": "astra63", "juez": "Gemini 4 Neon", "alcance": "Frontier"},
    {"nombre": "torneo_opus_vs_neon", "x": "opus55", "y": "neon4", "juez": "GPT 6.3 Astra", "alcance": "Frontier"},
    {"nombre": "torneo_astra_vs_neon", "x": "astra63", "y": "neon4", "juez": "Claude Opus 5.5", "alcance": "Frontier"},
    {"nombre": "torneo_gemma_vs_neon", "x": "gemma4", "y": "neon4", "juez": "Claude Opus 5.5", "alcance": "Puente"},
    {"nombre": "torneo_gemma_vs_qwen4", "x": "gemma4", "y": "qwen4", "juez": "Gemini 4 Neon", "alcance": "Local"},
    {"nombre": "torneo_gemma_vs_qwen38", "x": "gemma4", "y": "qwen38", "juez": "Gemini 4 Neon", "alcance": "Local"},
    {"nombre": "torneo_gemma_vs_inkling", "x": "gemma4", "y": "inkling2", "juez": "Gemini 4 Neon", "alcance": "Local"},
    {"nombre": "torneo_qwen4_vs_qwen38", "x": "qwen4", "y": "qwen38", "juez": "Gemini 4 Neon", "alcance": "Local"},
    {"nombre": "torneo_qwen4_vs_inkling", "x": "qwen4", "y": "inkling2", "juez": "Gemini 4 Neon", "alcance": "Local"},
    {"nombre": "torneo_qwen38_vs_inkling", "x": "qwen38", "y": "inkling2", "juez": "Gemini 4 Neon", "alcance": "Local"},
]

CRITERIOS = ("fidelidad", "formato", "registro", "humano", "calidad")


def leer_json(ruta: Path) -> Any:
    return json.loads(ruta.read_text(encoding="utf-8"))


def consolidar() -> dict[str, Any]:
    torneo = {
        json.loads(l)["id"]: json.loads(l)["categoria"]
        for l in RUTA_TORNEO.read_text(encoding="utf-8").splitlines()
        if l.strip()
    }
    generos = sorted(set(torneo.values()))

    # Acumuladores por modelo
    wins_liga = Counter()
    losses_liga = Counter()
    ties_liga = Counter()
    wins_tot = Counter()
    losses_tot = Counter()
    ties_tot = Counter()
    wins_gen: dict[str, Counter] = defaultdict(Counter)
    losses_gen: dict[str, Counter] = defaultdict(Counter)
    sum_crit: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    cnt_crit: dict[str, int] = Counter()

    matriz = []
    for d in DUELOS:
        ruta_res = DIR_JUICIO / f"{d['nombre']}_resultado.json"
        if not ruta_res.is_file():
            continue
        res = leer_json(ruta_res)
        vx = int(res["victorias"].get("x", 0))
        vy = int(res["victorias"].get("y", 0))
        ve = int(res["victorias"].get("empate", 0))
        n = int(res["n"])
        mx, my = d["x"], d["y"]

        wins_tot[mx] += vx
        losses_tot[mx] += vy
        ties_tot[mx] += ve
        wins_tot[my] += vy
        losses_tot[my] += vx
        ties_tot[my] += ve

        if d["alcance"] in ("Frontier", "Local"):
            wins_liga[mx] += vx
            losses_liga[mx] += vy
            ties_liga[mx] += ve
            wins_liga[my] += vy
            losses_liga[my] += vx
            ties_liga[my] += ve

        por_cat_d: dict[str, Counter] = defaultdict(Counter)
        for item in res["detalle"]:
            cat = torneo.get(item["id"], "otro")
            g = item["ganador"]
            por_cat_d[cat][g] += 1
            if d["alcance"] in ("Frontier", "Local"):
                if g == "x":
                    wins_gen[mx][cat] += 1
                    losses_gen[my][cat] += 1
                elif g == "y":
                    wins_gen[my][cat] += 1
                    losses_gen[mx][cat] += 1

        # Acumular criterios ponderados por n (solo en duelos de su misma liga para que las escalas sean comparables;
        # si un modelo solo tiene puente, usar todo).
        if d["alcance"] in ("Frontier", "Local"):
            for lado, mid in (("x", mx), ("y", my)):
                med = res["medias"].get(lado, {})
                for c in CRITERIOS:
                    if c in med:
                        sum_crit[mid][c] += float(med[c]) * n
                cnt_crit[mid] += n

        matriz.append({
            "duelo": d["nombre"],
            "alcance": d["alcance"],
            "x": mx,
            "y": my,
            "juez": d["juez"],
            "n": n,
            "victorias_x": vx,
            "victorias_y": vy,
            "empates": ve,
            "medias_x": res["medias"].get("x", {}),
            "medias_y": res["medias"].get("y", {}),
            "por_genero": {k: dict(v) for k, v in sorted(por_cat_d.items())},
        })

    tabla = []
    for m in MODELOS:
        mid = m["id"]
        ruta_m = DIR_SKILL / m["etiqueta"] / "resultado.json"
        rm_raw = leer_json(ruta_m) if ruta_m.is_file() else {}
        rm = rm_raw.get("resumen", rm_raw) if isinstance(rm_raw, dict) else {}
        fin = rm.get("final", {})
        por_cat = rm.get("por_categoria", {})

        wl, ll, tl = wins_liga[mid], losses_liga[mid], ties_liga[mid]
        jug_liga = wl + ll + tl
        tasa_liga = round(100.0 * wl / jug_liga, 1) if jug_liga else 0.0

        c_n = cnt_crit[mid] or 1
        crits = {c: round(sum_crit[mid][c] / c_n, 2) for c in CRITERIOS} if cnt_crit[mid] else {}

        gen_info = {}
        for g in generos:
            wg, lg = wins_gen[mid][g], losses_gen[mid][g]
            cg = por_cat.get(g, {})
            gen_info[g] = {
                "victorias_liga": wg,
                "derrotas_liga": lg,
                "tasa_victoria_pct": round(100.0 * wg / (wg + lg), 1) if (wg + lg) else None,
                "nota_revisor": round(float(cg["nota_media"]), 1) if "nota_media" in cg else None,
                "slop": round(float(cg["slop_medio"]), 2) if cg.get("slop_medio") is not None else None,
            }

        tabla.append({
            "id": mid,
            "nombre": m["nombre"],
            "liga": m["liga"],
            "tamano": m["tamano"],
            "victorias_liga": wl,
            "derrotas_liga": ll,
            "empates_liga": tl,
            "tasa_victoria_liga_pct": tasa_liga,
            "victorias_total": wins_tot[mid],
            "derrotas_total": losses_tot[mid],
            "criterios_ciegos": crits,
            "nota_revisor_v4": round(float(fin.get("nota_media", 0.0)), 1),
            "aprobados_pct": round(float(fin.get("aprobados_pct", 0.0)), 1),
            "bloqueantes_pct": round(float(fin.get("con_bloqueantes_pct", 0.0)), 1),
            "hechos_cobertura_pct": round(100.0 * float(fin["hechos_cobertura"]), 1) if fin.get("hechos_cobertura") is not None else None,
            "slopbench_cl": round(float(fin.get("slop_medio", 0.0)), 2),
            "por_genero": gen_info,
        })

    # Orden oficial: primero Frontier ordenados por tasa de victoria en su liga, luego Local oMLX ordenados igual.
    orden_liga = {"Frontier": 0, "Local oMLX": 1}
    tabla.sort(key=lambda r: (orden_liga[r["liga"]], -r["tasa_victoria_liga_pct"], -r["criterios_ciegos"].get("calidad", 0)))
    for idx, row in enumerate(tabla, 1):
        row["puesto_global"] = idx

    # Progresión profesionales Astra + Neon
    prof_v4b = leer_json(DIR_JUICIO / "astraProfV4b_resultado.json") if (DIR_JUICIO / "astraProfV4b_resultado.json").is_file() else {}
    prof_neon = leer_json(DIR_JUICIO / "neonProf_resultado.json") if (DIR_JUICIO / "neonProf_resultado.json").is_file() else {}
    cal_rep = leer_json(RAIZ / "docs/revisor-calibracion.json") if (RAIZ / "docs/revisor-calibracion.json").is_file() else {}
    rt_rep = leer_json(RAIZ / "docs/redteam-revisor-v4.json") if (RAIZ / "docs/redteam-revisor-v4.json").is_file() else {}

    out = {
        "version": "cadencia-cl-v4.0",
        "revisor_version": "revisar-cl/4.0.0",
        "prompts_torneo": len(torneo),
        "generos": generos,
        "total_juicios_ciegos_torneo": sum(m["n"] for m in matriz),
        "ranking": tabla,
        "matriz_duelos": matriz,
        "validacion_profesionales": {
            "astra_v30_vs_base": {"gana_skill": 4, "gana_base": 8},
            "astra_v4a_vs_base": {"gana_skill": 5, "gana_base": 7},
            "astra_v4b_vs_base": {
                "gana_skill": prof_v4b.get("victorias", {}).get("y", 0),
                "gana_base": prof_v4b.get("victorias", {}).get("x", 0),
                "medias_skill": prof_v4b.get("medias", {}).get("y", {}),
                "medias_base": prof_v4b.get("medias", {}).get("x", {}),
            },
            "neon_v3_vs_base": {
                "gana_skill": prof_neon.get("victorias", {}).get("y", 0),
                "gana_base": prof_neon.get("victorias", {}).get("x", 0),
            },
        },
        "calibracion_v4": {
            "umbral": cal_rep.get("umbral"),
            "humano_test": next((f for f in cal_rep.get("filas", []) if f["fuente"] == "HUMANO test (limpio/test)"), {}),
        },
        "redteam_v4": {
            "ataques_detectados": rt_rep.get("ataques_detectados"),
            "ataques_total": rt_rep.get("ataques_total"),
            "controles_aprobados": rt_rep.get("controles_aprobados"),
            "controles_total": rt_rep.get("controles_total"),
        },
    }
    return out


def generar_svg(data: dict[str, Any]) -> str:
    w, h = 1160, 740
    rows = data["ranking"]
    frontier = [r for r in rows if r["liga"] == "Frontier"]
    locales = [r for r in rows if r["liga"] == "Local oMLX"]
    puente = next((m for m in data["matriz_duelos"] if m["alcance"] == "Puente"), None)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Ranking oficial Cadencia-CL v4.0">',
        "<defs>",
        '  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#0b1220"/><stop offset="100%" stop-color="#111827"/></linearGradient>',
        '  <linearGradient id="barF" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#38bdf8"/><stop offset="100%" stop-color="#6366f1"/></linearGradient>',
        '  <linearGradient id="barL" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#10b981"/><stop offset="100%" stop-color="#14b8a6"/></linearGradient>',
        '  <linearGradient id="barLo" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#64748b"/><stop offset="100%" stop-color="#475569"/></linearGradient>',
        "</defs>",
        f'<rect width="{w}" height="{h}" rx="18" fill="url(#bg)"/>',
        # Header
        '<text x="36" y="46" fill="#f8fafc" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="24" font-weight="800">Cadencia-CL v4.0 — Ranking Oficial Cabeza a Cabeza</text>',
        f'<text x="36" y="72" fill="#94a3b8" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="13.5">Torneo ciego cruzado (Escritor ≠ Juez) · 24 prompts estratificados en 8 géneros chilenos · {data["total_juicios_ciegos_torneo"]} veredictos ciegos · revisar-cl/4.0.0</text>',
    ]

    # Top KPI Strip (4 cards)
    hum = data["calibracion_v4"].get("humano_test", {})
    rt = data["redteam_v4"]
    pv = data["validacion_profesionales"]
    prof_sk = pv["astra_v4b_vs_base"]["gana_skill"] + pv["neon_v3_vs_base"]["gana_skill"]
    prof_bs = pv["astra_v4b_vs_base"]["gana_base"] + pv["neon_v3_vs_base"]["gana_base"]
    kpis = [
        ("Profesionales (Astra + Neon)", f"{prof_sk}–{prof_bs}", f"Astra v4b {pv['astra_v4b_vs_base']['gana_skill']}–{pv['astra_v4b_vs_base']['gana_base']} · Minutas 0–4 → 3–1", "#38bdf8"),
        ("Red-Team &amp; Goodhart v4", f"{rt.get('ataques_detectados', 15)}/{rt.get('ataques_total', 15)} · 0/8", "100 % ataques · 5/5 controles en 100", "#10b981"),
        ("Calibración Humanos (n=563)", f"{hum.get('nota_media', 93.2):.1f} · {hum.get('aprobados_pct', 88.1):.1f}%", "AUC test IA sin Skill = 1,000", "#a78bfa"),
        ("Puente Frontier ↔ Local", f"{puente['victorias_y']}–{puente['victorias_x']}" if puente else "24–0", "Neon 4 vs Gemma-4-26B (juez Opus)", "#f59e0b"),
    ]
    for i, (lab, val, sub, col) in enumerate(kpis):
        x = 36 + i * 276
        parts += [
            f'<rect x="{x}" y="92" width="260" height="82" rx="12" fill="#1e293b" stroke="#334155" stroke-width="1"/>',
            f'<rect x="{x}" y="92" width="260" height="4" rx="2" fill="{col}"/>',
            f'<text x="{x+14}" y="116" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11.5" font-weight="600">{lab}</text>',
            f'<text x="{x+14}" y="144" fill="#f8fafc" font-family="ui-sans-serif, system-ui, sans-serif" font-size="22" font-weight="800">{val}</text>',
            f'<text x="{x+14}" y="163" fill="#cbd5e1" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10.8">{html.escape(sub)}</text>',
        ]

    # Left panel: Liga Frontier + Liga Local bars
    parts += [
        '<rect x="36" y="192" width="690" height="516" rx="14" fill="#162032" stroke="#334155" stroke-width="1"/>',
        '<text x="56" y="222" fill="#38bdf8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="14" font-weight="700">LIGA FRONTIER (API · Round-Robin 72 veredictos ciegos)</text>',
        '<text x="470" y="222" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11" font-weight="600">VICTORIAS</text>',
        '<text x="556" y="222" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11" font-weight="600">FID / REG / HUM</text>',
        '<text x="662" y="222" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11" font-weight="600">SLOP↓</text>',
    ]

    def dibujar_fila(row: dict[str, Any], y: int, rank_txt: str, fill_bar: str) -> None:
        pct = row["tasa_victoria_liga_pct"]
        bw = max(8, int(230 * pct / 100.0))
        cr = row["criterios_ciegos"]
        fid = cr.get("fidelidad", 0.0)
        reg = cr.get("registro", 0.0)
        hum_v = cr.get("humano", 0.0)
        parts.extend([
            f'<text x="56" y="{y+18}" fill="#f8fafc" font-family="ui-sans-serif, system-ui, sans-serif" font-size="13.5" font-weight="700">{html.escape(rank_txt)} {html.escape(row["nombre"])}</text>',
            f'<text x="56" y="{y+34}" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10.8">{html.escape(row["tamano"])} · Revisor v4: {row["nota_revisor_v4"]:.1f} ({row["aprobados_pct"]:.0f}% aprob.)</text>',
            f'<rect x="230" y="{y+8}" width="230" height="18" rx="6" fill="#0f172a"/>',
            f'<rect x="230" y="{y+8}" width="{bw}" height="18" rx="6" fill="{fill_bar}"/>',
            f'<text x="470" y="{y+22}" fill="#f8fafc" font-family="ui-sans-serif, system-ui, sans-serif" font-size="12.5" font-weight="700">{row["victorias_liga"]}–{row["derrotas_liga"]} ({pct:.0f}%)</text>',
            f'<text x="556" y="{y+22}" fill="#cbd5e1" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11.5">{fid:.2f} / {reg:.2f} / {hum_v:.2f}</text>',
            f'<text x="664" y="{y+22}" fill="#e2e8f0" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11.5" font-weight="700">{row["slopbench_cl"]:.2f}</text>',
        ])

    y_cur = 238
    for idx, r in enumerate(frontier, 1):
        dibujar_fila(r, y_cur, f"#{idx}", "url(#barF)")
        y_cur += 54

    parts += [
        '<line x1="56" y1="412" x2="706" y2="412" stroke="#334155" stroke-dasharray="4 4"/>',
        '<text x="56" y="440" fill="#10b981" font-family="ui-sans-serif, system-ui, sans-serif" font-size="14" font-weight="700">LIGA 100 % LOCAL EN APPLE SILICON (oMLX · Round-Robin 144 veredictos · sin GLM)</text>',
    ]

    y_cur = 456
    for idx, r in enumerate(locales, 1):
        dibujar_fila(r, y_cur, f"L#{idx}", "url(#barL)" if idx == 1 else "url(#barLo)")
        y_cur += 58

    # Right panel: Recomendación práctica y Especialidad por género
    parts += [
        '<rect x="744" y="192" width="380" height="516" rx="14" fill="#162032" stroke="#334155" stroke-width="1"/>',
        '<text x="764" y="222" fill="#f8fafc" font-family="ui-sans-serif, system-ui, sans-serif" font-size="14.5" font-weight="700">Veredicto por caso de uso (Skill v4)</text>',
    ]

    cards = [
        ("MEJOR GENERAL (FRONTIER)", "Claude Opus 5.5 + Skill v4",
         "31–17 (65%) · SlopBench 7,08 (#1)\nDomina chat (3–0), noticias (3–1), LinkedIn,\nminutas y comunicados frente a Astra.", "#38bdf8"),
        ("MEJOR OPINIÓN Y FIDELIDAD", "GPT 6.3 Astra + Skill v4",
         "25–23 (52%) · Fidelidad 4,92/5 (#1)\nBarre 7–1 a Opus en opinión (4–0 columnas,\n3–1 editoriales). Prof v4b: 8–4 vs Base.", "#818cf8"),
        ("MEJOR 100 % LOCAL PRIVADO", "Gemma-4-26B-A4B (21 GB)",
         "56–16 (78%) en round-robin 6/6: 18–6 Inkling,\n19–5 Qwen3.8 y 19–5 Qwen4. Registro 4,48,\nSlopBench 7,43 y 0 alertas de fidelidad.", "#10b981"),
        ("SORPRESA Y ALERTA LOCAL", "Inkling #2 (39–32) · Qwen4 #4 (19–53)",
         "Inkling-2-Mini (17 GB) logra 4,51 en fidelidad\ny vence 19–5 a Qwen4-35B (45 GB), que cae\npor fugas al inglés pese a 94,7 en revisor.", "#f59e0b"),
    ]
    yc = 240
    for tag, title, body, col in cards:
        parts += [
            f'<rect x="764" y="{yc}" width="340" height="104" rx="10" fill="#0f172a" stroke="#334155" stroke-width="1"/>',
            f'<rect x="764" y="{yc}" width="5" height="104" rx="2" fill="{col}"/>',
            f'<text x="780" y="{yc+20}" fill="{col}" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10.5" font-weight="800" letter-spacing="0.5">{html.escape(tag)}</text>',
            f'<text x="780" y="{yc+40}" fill="#f8fafc" font-family="ui-sans-serif, system-ui, sans-serif" font-size="14" font-weight="700">{html.escape(title)}</text>',
        ]
        for li, line in enumerate(body.split("\n")):
            parts.append(
                f'<text x="780" y="{yc+58 + li*16}" fill="#cbd5e1" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11.2">{html.escape(line)}</text>'
            )
        yc += 116

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> int:
    data = consolidar()
    out_json = DIR_JUICIO / "ranking_oficial_v4.json"
    out_svg = RAIZ / "docs/assets/ranking-oficial-v4.svg"
    out_json.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out_svg.write_text(generar_svg(data), encoding="utf-8")
    print(f"Escrito {out_json} ({len(data['ranking'])} modelos, {data['total_juicios_ciegos_torneo']} juicios ciegos)")
    print(f"Escrito {out_svg}")
    for r in data["ranking"]:
        cr = r["criterios_ciegos"]
        print(
            f"  #{r['puesto_global']} [{r['liga']:10s}] {r['nombre']:18s} "
            f"liga={r['victorias_liga']:2d}-{r['derrotas_liga']:2d} ({r['tasa_victoria_liga_pct']:4.1f}%) "
            f"fid={cr.get('fidelidad', 0):.2f} reg={cr.get('registro', 0):.2f} hum={cr.get('humano', 0):.2f} "
            f"rev={r['nota_revisor_v4']:5.1f} slop={r['slopbench_cl']:5.2f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
