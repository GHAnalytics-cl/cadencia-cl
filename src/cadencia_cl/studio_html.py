"""Generador de informe visual interactivo (HTML autónomo, cero dependencias externas).

Produce un tablero editorial interactivo que muestra:
- Medidor de nota (0–100), veredicto, estado de fidelidad y perfil estilométrico usado.
- Mapa de calor oración por oración con anotaciones de clichés, registro, fidelidad y ritmo.
- Curva SVG de largo de oraciones (burstiness) contra la banda real de prensa chilena pre-2022.
- Comparativa de rasgos contra percentiles p10–p90 humanos chilenos.
- Panel de fidelidad contra la pauta (cifras, citas, entidades, omisiones) y diff opcional
  entre dos borradores (ronda 1 → ronda 2).
"""

from __future__ import annotations

import html
import json
from typing import Any


def _color_nota(nota: int, bloqueantes: int) -> str:
    if bloqueantes > 0 or nota < 65:
        return "#f87171"
    if nota < 80:
        return "#fbbf24"
    return "#34d399"


def _svg_curva_ritmo(oraciones: list[str], tokenizar) -> str:
    largos = [len(tokenizar(o)) for o in oraciones]
    if not largos:
        return "<p class='muted'>Sin oraciones para graficar.</p>"
    w, h = 620, 175
    pad_l, pad_r, pad_t, pad_b = 38, 16, 16, 26
    gw = w - pad_l - pad_r
    gh = h - pad_t - pad_b
    ymax = max(45, max(largos) + 5)

    def x_pos(i: int) -> float:
        if len(largos) == 1:
            return pad_l + gw / 2
        return pad_l + gw * i / (len(largos) - 1)

    def y_pos(v: float) -> float:
        return pad_t + gh * (1.0 - min(v, ymax) / ymax)

    # Banda humana típica de prensa chilena pre-2022 (14–38 palabras)
    y_hi = y_pos(38)
    y_lo = y_pos(14)
    pts = " ".join(f"{x_pos(i):.1f},{y_pos(v):.1f}" for i, v in enumerate(largos))
    circles = []
    for i, v in enumerate(largos):
        c = "#34d399" if 8 <= v <= 40 else "#fbbf24"
        circles.append(
            f"<circle cx='{x_pos(i):.1f}' cy='{y_pos(v):.1f}' r='4' fill='{c}' stroke='#0d1321' stroke-width='1.5'>"
            f"<title>Oración {i + 1}: {v} palabras</title></circle>"
        )
    grid = []
    for tick in (0, 15, 30, 45):
        if tick > ymax:
            continue
        yt = y_pos(tick)
        grid.append(
            f"<line x1='{pad_l}' y1='{yt:.1f}' x2='{w - pad_r}' y2='{yt:.1f}' stroke='#1e293b' stroke-dasharray='3 3'/>"
            f"<text x='{pad_l - 6}' y='{yt + 4:.1f}' fill='#64748b' font-size='10' text-anchor='end'>{tick}</text>"
        )
    return (
        f"<svg viewBox='0 0 {w} {h}' class='chart-svg' role='img' aria-label='Curva de largo de oraciones'>"
        f"<rect x='{pad_l}' y='{y_hi:.1f}' width='{gw}' height='{y_lo - y_hi:.1f}' fill='#34d399' opacity='0.09'/>"
        f"{''.join(grid)}"
        f"<polyline fill='none' stroke='#38bdf8' stroke-width='2.2' points='{pts}'/>"
        f"{''.join(circles)}"
        f"<text x='{w - pad_r}' y='{y_hi + 12:.1f}' fill='#34d399' font-size='10' text-anchor='end'>banda prensa CL (14–38 pal.)</text>"
        f"<text x='{pad_l}' y='{h - 6}' fill='#64748b' font-size='10'>Oración 1</text>"
        f"<text x='{w - pad_r}' y='{h - 6}' fill='#64748b' font-size='10' text-anchor='end'>Oración {len(largos)}</text>"
        "</svg>"
    )


def _marcar_texto_heatmap(texto: str, resultado: dict[str, Any]) -> str:
    lineas = texto.splitlines()
    por_linea: dict[int, list[dict[str, Any]]] = {}
    for item in resultado.get("bloqueantes", []):
        if "linea" in item and item.get("capa", "cuerpo") == "cuerpo":
            por_linea.setdefault(item["linea"], []).append({**item, "_nivel": "bloq"})
    for item in resultado.get("problemas", []):
        if "linea" in item and item.get("capa", "cuerpo") == "cuerpo":
            por_linea.setdefault(item["linea"], []).append({**item, "_nivel": "prob"})

    bloques = []
    for idx, linea in enumerate(lineas, start=1):
        hallazgos = por_linea.get(idx, [])
        if not linea.strip():
            bloques.append("<div class='line-gap'></div>")
            continue
        cls = "hm-line"
        if any(h["_nivel"] == "bloq" for h in hallazgos):
            cls += " hm-bloq"
        elif hallazgos:
            cls += " hm-prob"
        tags = ""
        if hallazgos:
            pills = []
            for h in hallazgos[:4]:
                pcls = "pill-bloq" if h["_nivel"] == "bloq" else "pill-prob"
                tip = html.escape(h.get("consejo", ""))
                pills.append(f"<span class='pill {pcls}' title='{tip}'>{html.escape(h['tipo'])}</span>")
            tags = "<div class='hm-tags'>" + "".join(pills) + "</div>"
        bloques.append(
            f"<div class='{cls}'><span class='ln'>{idx}</span>"
            f"<div class='hm-body'><p>{html.escape(linea)}</p>{tags}</div></div>"
        )
    return "\n".join(bloques)


def _tabla_rasgos(resultado: dict[str, Any], calibracion: dict[str, Any]) -> str:
    rasgos = resultado.get("rasgos") or {}
    perfil = resultado.get("perfil_usado") or "prensa"
    perfiles = calibracion.get("perfiles") or {}
    modelo = (perfiles.get(perfil) or {}).get("rasgos") or calibracion.get("rasgos") or {}
    claves = [
        ("cv_oracion", "Burstiness (CV oración)"),
        ("media_oracion", "Palabras / oración"),
        ("comas_oracion", "Comas / oración"),
        ("dos_puntos_100", "Dos puntos / 100p"),
        ("rayas_100", "Rayas (—) / 100p"),
        ("diversidad_inicios", "Diversidad de inicios"),
        ("inicio_articulo", "Inicio con El/La"),
        ("nominal_100", "Nominalizaciones / 100p"),
        ("lexico_ia", "Léxico comodín IA"),
        ("ratio_accion_copula", "Acción / cópula"),
    ]
    rows = []
    for k, label in claves:
        if k not in rasgos:
            continue
        val = rasgos[k]
        prm = modelo.get(k) or {}
        lo, hi = prm.get("p10"), prm.get("p90")
        if lo is not None and hi is not None:
            en_rango = lo <= val <= hi
            badge = "<span class='ok'>en rango CL</span>" if en_rango else "<span class='warn'>fuera p10–p90</span>"
            rango_txt = f"{lo} – {hi}"
        else:
            badge = "<span class='muted'>informativo</span>"
            rango_txt = "—"
        rows.append(
            f"<tr><td>{html.escape(label)}</td><td class='mono'>{val:.3f}</td>"
            f"<td class='mono muted'>{rango_txt}</td><td>{badge}</td></tr>"
        )
    return "\n".join(rows)


def generar_html_informe(
    texto: str,
    resultado: dict[str, Any],
    rv,
    *,
    titulo: str = "Cadencia-CL Studio · Informe Editorial",
    texto_anterior: str | None = None,
    resultado_anterior: dict[str, Any] | None = None,
) -> str:
    """Devuelve un documento HTML autónomo con diagnóstico completo del borrador."""
    nota = int(resultado["nota"])
    bloq = resultado.get("bloqueantes") or []
    probs = resultado.get("problemas") or []
    estilo = resultado.get("estilo") or []
    color = _color_nota(nota, len(bloq))
    h_html = ""
    if "detector_h" in resultado:
        aviso = html.escape(rv.mensaje_h(resultado["detector_h"]))
        h_html = f'<section class="card"><h2>Procedencia experimental</h2><p>{aviso}</p></section>'
    veredicto = html.escape(resultado["veredicto"])
    color_veredicto = color if veredicto == "APROBADO" else "#f87171"
    perfil = html.escape(str(resultado.get("perfil_usado") or "prensa"))
    oraciones = rv.dividir_oraciones(texto)
    curva_svg = _svg_curva_ritmo(oraciones, rv.tokenizar)
    heatmap_html = _marcar_texto_heatmap(texto, resultado)
    rasgos_html = _tabla_rasgos(resultado, rv.CALIBRACION)

    def _lista_items(items: list[dict[str, Any]], cls: str) -> str:
        if not items:
            return "<p class='muted'>Ninguno.</p>"
        out = []
        for it in items:
            capa = f"{html.escape(str(it['capa']))} · " if it.get("capa") else ""
            ln = f"L{html.escape(str(it['linea']))} · " if "linea" in it else ""
            pen = f"−{it['penalizacion']:g}" if "penalizacion" in it else ""
            frag = f"<div class='frag'>{html.escape(str(it.get('fragmento', '')))}</div>" if it.get("fragmento") else ""
            fuente = f"<div class='muted'>Fuente · {html.escape(str(it['fuente']))}</div>" if it.get("fuente") else ""
            out.append(
                f"<div class='issue {cls}'><div class='issue-head'>"
                f"<span class='mono'>{capa}{ln}{html.escape(it['tipo'])}</span>"
                f"<span class='mono pen'>{pen}</span></div>"
                f"{frag}{fuente}<div class='advice'>{html.escape(it.get('consejo', ''))}</div></div>"
            )
        return "\n".join(out)

    estado = resultado.get("estado_fidelidad", "sin_verificar")
    alertas = resultado.get("alertas_fidelidad") or []
    probs = [p for p in probs if p not in alertas]
    mensajes = {
        "sin_verificar": ("muted", "Sin verificar", "El puntaje de estilo no acredita los hechos."),
        "pendiente": ("warn", "Pendiente de revisión", "Contrasta las alertas con las fuentes antes de publicar."),
        "sin_alertas": ("ok", "Sin alertas", "El control automático solo cubre las comprobaciones disponibles."),
    }
    clase, etiqueta, ayuda = mensajes.get(estado, mensajes["sin_verificar"])
    largo = {True: "En rango", False: "Fuera de rango", None: "Sin rango solicitado"}[resultado.get("cumple_largo")]
    estado_estilo = "Aprobado" if resultado.get("estilo_aprobado", veredicto == "APROBADO") else "Por revisar"
    capas = resultado.get("palabras_capas") or {}
    resumen = {True: "En rango", False: "Fuera de rango", None: ""}[resultado.get("cumple_largo_resumen")]
    conteo = " · ".join(f"{html.escape(k.capitalize())} {int(n)}" for k, n in capas.items())
    if resumen:
        conteo = " · ".join(filter(None, (conteo, f"Resumen {resumen.lower()}")))
    fidelidad_html = (
        "<section class='card'>"
        f"<h2>Fidelidad · <span class='{clase}'>{etiqueta}</span></h2>"
        f"<p>{ayuda}</p>"
        f"<p class='muted'>Estilo · {estado_estilo} &nbsp; Largo · {largo}</p>"
        + (f"<p>Palabras por pieza · {conteo}</p>" if conteo else "")
        + (_lista_items(alertas, "prob") if alertas else "")
        + "</section>"
    )
    diff_html = ""
    if resultado_anterior is not None and texto_anterior is not None:
        delta = nota - int(resultado_anterior["nota"])
        signo = "+" if delta >= 0 else ""
        diff_html = (
            "<section class='card'>"
            "<h2>Comparativa de iteración (borrador anterior → actual)</h2>"
            f"<div class='kpi-row'>"
            f"<div class='kpi'><span class='kpi-label'>Nota anterior</span><span class='kpi-val mono'>{resultado_anterior['nota']}/100</span></div>"
            f"<div class='kpi'><span class='kpi-label'>Nota actual</span><span class='kpi-val mono'>{nota}/100</span></div>"
            f"<div class='kpi'><span class='kpi-label'>Cambio de nota</span><span class='kpi-val mono'>{signo}{delta}</span></div>"
            f"<div class='kpi'><span class='kpi-label'>Bloqueantes</span><span class='kpi-val mono'>{len(resultado_anterior.get('bloqueantes', []))} → {len(bloq)}</span></div>"
            f"<div class='kpi'><span class='kpi-label'>Problemas</span><span class='kpi-val mono'>{len(resultado_anterior.get('problemas', []))} → {len(resultado.get('problemas', []))}</span></div>"
            f"<div class='kpi'><span class='kpi-label'>Alertas de fidelidad</span><span class='kpi-val mono'>{len(resultado_anterior.get('alertas_fidelidad', []))} → {len(alertas)}</span></div>"
            "</div><p>Conserva las correcciones comprobadas aunque baje la nota.</p></section>"
        )

    cobertura = resultado.get("cobertura_pauta")
    cob_html = ""
    if isinstance(cobertura, dict):
        cub = cobertura.get("cubiertos", 0)
        tot = cobertura.get("total", 0)
        pct = round(100 * cub / tot) if tot else 100
        falt = cobertura.get("faltantes") or []
        falt_txt = ", ".join(html.escape(str(x)) for x in falt[:12]) or "ninguno"
        cob_html = (
            "<section class='card'>"
            f"<h2>Cobertura de pauta ({cub}/{tot} · {pct}%)</h2>"
            f"<p class='muted'>Hechos clave detectados en la pauta que faltan en el texto: <strong>{falt_txt}</strong></p>"
            "</section>"
        )

    datos_json = html.escape(json.dumps(resultado, ensure_ascii=False, indent=2))
    d = resultado.get("desglose") or {}
    return f"""<!doctype html>
<html lang="es-CL">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{html.escape(titulo)}</title>
<style>
  :root {{ --bg:#0b1120; --card:#131c31; --border:#1e293b; --fg:#f8fafc; --muted:#94a3b8; --ok:#34d399; --warn:#fbbf24; --bad:#f87171; --sky:#38bdf8; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:24px; background:var(--bg); color:var(--fg); font:14px/1.55 -apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif; }}
  .wrap {{ max-width:1180px; margin:0 auto; display:grid; gap:18px; }}
  header {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:16px; background:var(--card); border:1px solid var(--border); border-radius:14px; padding:20px 24px; }}
  .score-box {{ display:flex; align-items:center; gap:16px; }}
  .score-ring {{ width:78px; height:78px; border-radius:50%; border:5px solid {color}; display:flex; flex-direction:column; align-items:center; justify-content:center; background:#0d1321; }}
  .score-num {{ font:700 24px/1 ui-monospace,SFMono-Regular,Menlo,monospace; color:{color}; }}
  .score-sub {{ font-size:10px; color:var(--muted); }}
  .badge {{ display:inline-block; padding:4px 10px; border-radius:999px; font-weight:700; font-size:12px; background:{color_veredicto}22; color:{color_veredicto}; border:1px solid {color_veredicto}55; }}
  .grid-2 {{ display:grid; grid-template-columns:1.15fr 0.85fr; gap:18px; }}
  @media (max-width:900px) {{ .grid-2 {{ grid-template-columns:1fr; }} }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:18px 20px; min-width:0; overflow-wrap:anywhere; }}
  h1 {{ margin:0 0 4px; font-size:20px; }}
  h2 {{ margin:0 0 12px; font-size:15px; color:#e2e8f0; letter-spacing:0.2px; }}
  .muted {{ color:var(--muted); }}
  .mono {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; }}
  .kpi-row {{ display:flex; flex-wrap:wrap; gap:12px; }}
  .kpi {{ background:#0d1321; border:1px solid var(--border); border-radius:8px; padding:10px 14px; min-width:120px; }}
  .kpi-label {{ display:block; font-size:11px; color:var(--muted); }}
  .kpi-val {{ font-size:16px; font-weight:700; }}
  .ok {{ color:var(--ok); }} .warn {{ color:var(--warn); }} .bad {{ color:var(--bad); }}
  .chart-svg {{ width:100%; height:auto; display:block; }}
  .hm-line {{ display:flex; gap:10px; padding:6px 8px; border-radius:6px; border-left:3px solid transparent; }}
  .hm-bloq {{ background:#f8717118; border-left-color:var(--bad); }}
  .hm-prob {{ background:#fbbf2414; border-left-color:var(--warn); }}
  .line-gap {{ height:8px; }}
  .ln {{ width:24px; flex:none; color:#475569; font:12px/1.6 ui-monospace,monospace; text-align:right; }}
  .hm-body p {{ margin:0; white-space:pre-wrap; }}
  .hm-tags {{ margin-top:4px; display:flex; flex-wrap:wrap; gap:6px; }}
  .pill {{ font:11px/1.2 ui-monospace,monospace; padding:2px 7px; border-radius:999px; cursor:help; }}
  .pill-bloq {{ background:#f8717130; color:#fecaca; }}
  .pill-prob {{ background:#fbbf2428; color:#fde68a; }}
  .issue {{ background:#0d1321; border:1px solid var(--border); border-left:3px solid var(--warn); border-radius:8px; padding:10px 12px; margin-bottom:8px; }}
  .issue.bloq {{ border-left-color:var(--bad); }}
  .issue.firma {{ border-left-color:var(--sky); }}
  .issue-head {{ display:flex; justify-content:space-between; font-size:12px; font-weight:700; margin-bottom:4px; }}
  .pen {{ color:var(--warn); }}
  .frag {{ font-size:12px; color:#cbd5e1; background:#131c31; padding:4px 8px; border-radius:4px; margin:4px 0; }}
  .advice {{ font-size:13px; color:#e2e8f0; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ text-align:left; padding:7px 8px; border-bottom:1px solid var(--border); }}
  th {{ color:var(--muted); font-size:11px; text-transform:uppercase; letter-spacing:0.6px; }}
  details pre {{ background:#0d1321; padding:12px; border-radius:8px; overflow:auto; max-height:320px; font-size:11.5px; color:#cbd5e1; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>{html.escape(titulo)}</h1>
      <div class="muted">Revisor <span class="mono">{html.escape(str(resultado.get('version', '')))}</span> · calibración <span class="mono">{html.escape(str(resultado.get('calibracion', '')))}</span> · perfil <span class="mono">{perfil}</span></div>
    </div>
    <div class="score-box">
      <div class="score-ring"><span class="score-num">{nota}</span><span class="score-sub">/ 100</span></div>
      <div>
        <div class="badge">{veredicto}</div>
        <div class="muted" style="margin-top:6px;font-size:12px;">p(humano) <strong>{resultado.get('prob_humano', 0):.2f}</strong> · {resultado.get('palabras', 0)} palabras · {resultado.get('oraciones', 0)} oraciones</div>
        <div class="muted" style="font-size:12px;">firma {d.get('firma_estadistica', 0):+.0f} · clichés {d.get('cliches_y_estructura', 0):+.0f} · bloq {d.get('bloqueantes', 0):+.0f}</div>
      </div>
    </div>
  </header>

  {h_html}
  {fidelidad_html}
  {diff_html}
  {cob_html}

  <div class="grid-2">
    <section class="card">
      <h2>Mapa de calor del borrador</h2>
      {heatmap_html}
    </section>
    <div style="display:grid;gap:18px;align-content:start;">
      <section class="card">
        <h2>Bloqueantes ({len(bloq)})</h2>
        {_lista_items(bloq, 'bloq')}
      </section>
      <section class="card">
        <h2>Clichés y estructura ({len(probs)})</h2>
        {_lista_items(probs[:18], 'prob')}
      </section>
      <section class="card">
        <h2>Firma estadística ({len(estilo)})</h2>
        {_lista_items(estilo[:8], 'firma')}
      </section>
    </div>
  </div>

  <div class="grid-2">
    <section class="card">
      <h2>Curva de ritmo (burstiness por oración)</h2>
      {curva_svg}
    </section>
    <section class="card">
      <h2>Comparativa vs. prensa chilena pre-2022 ({perfil})</h2>
      <table>
        <thead><tr><th>Rasgo</th><th>Texto</th><th>p10–p90 CL</th><th>Estado</th></tr></thead>
        <tbody>{rasgos_html}</tbody>
      </table>
    </section>
  </div>

  <section class="card">
    <details><summary style="cursor:pointer;font-weight:700;">Ver JSON completo del diagnóstico</summary>
      <pre>{datos_json}</pre>
    </details>
  </section>
</div>
</body>
</html>
"""
