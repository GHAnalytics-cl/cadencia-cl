#!/usr/bin/env python3
"""Evaluador integral de Cadencia-CL Benchmark v6 multi-escenario.

Retrocompatible con ``bench_v5_40.jsonl``, ``scenarios_v6_32.jsonl`` y ``bench_v6_72.jsonl``.
Incluye todas las dimensiones de ``bench_v5.py`` más métricas específicas por escenario v6:

1. **Revisor determinista (v5/v6)**: nota, aprobación, bloqueantes, cobertura de hechos, fidelidad.
2. **SlopBench-CL**: slop_index, IA-ismos/1k, burstiness, MTLD.
3. **Auditoría anti-plantilla a nivel de lote**:
   - Repetición cruzada de 4-gramas, tics inducidos (``este_diario``, ``objecion_molde``,
     ``cierre_mientras``, ``eco_consigna``), tautología intra-noticia y atribución prensa CL.
4. **Métricas específicas por escenario (NUEVO v6)**:
   - ``x``: cumplimiento de ``<=280 chars`` por bloque/post (post único, respuesta e hilo),
     tasa de ``x_slop`` y exceso de hashtags.
   - ``paper``: tasa de ``citas_inventadas`` (autor-año y DOIs ausentes de pauta / ``citas_permitidas``)
     y ``paper_slop``.
   - ``linkedin``: ``broetry``, ``linkedin_slop`` (humblebrag / CTA carnada) y emojis/hashtags.
   - ``opinion`` y ``reportaje``: ``glosa_didactica``, ``cierre_simetrico``,
     ``editorial_primera_persona`` y plantillas heredadas.
   - ``comunicado``: concisión media y cumplimiento de rango máximo.
   - ``contexto_skill``: promedio de ``prompt_skill_chars`` si está registrado en ``salidas.jsonl``.
5. **Distancia distribucional al corpus chileno real**:
   - Z-distancia por subgénero contra ``docs/radiografia-corpus-cl.json`` y, si existe,
     contra ``docs/radiografia-papers-cl.json`` para ``paper``.
6. **Desglose por escenario y por categoría + modo ``--comparar A B``**.

Uso::

    python scripts/bench_v6.py --salidas datos/eval/skill/X/salidas.jsonl \
        --prompts datos/eval/skill/bench_v6_72.jsonl --salida datos/eval/skill/X/bench_v6.json
    python scripts/bench_v6.py --comparar datos/eval/skill/A/bench_v6.json datos/eval/skill/B/bench_v6.json
"""

from __future__ import annotations

import argparse
import importlib.util
import inspect
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
from cadencia_cl.slopbench import analizar_texto, plegar  # noqa: E402

RUTA_REVISOR_DEFECTO = RAIZ / "skills/escritura-chilena-humana/scripts/revisar.py"
RUTA_RADIOGRAFIA = RAIZ / "docs/radiografia-corpus-cl.json"
RUTA_RADIOGRAFIA_PAPERS = RAIZ / "docs/radiografia-papers-cl.json"

GENEROS_VALIDOS = (
    "noticia",
    "columna",
    "editorial",
    "reportaje",
    "correo",
    "chat",
    "reescritura",
    "linkedin",
    "minuta",
    "comunicado",
    "x",
    "paper",
)

MAPA_ESCENARIO = {
    "x": "x",
    "paper": "paper",
    "linkedin": "linkedin",
    "reportaje": "reportaje",
    "columna": "opinion",
    "editorial": "opinion",
    "noticia": "noticia",
    "correo": "ejecutivo",
    "minuta": "ejecutivo",
    "comunicado": "ejecutivo",
    "chat": "conversacion",
    "reescritura": "conversacion",
    "formato": "formato",
}

_STOP_ES = frozenset(
    """
a al ante bajo con contra de del desde durante en entre hacia hasta mediante para por segun sin sobre tras
el la los las lo un una unos unas y e o u ni que pero sino aunque porque pues como cuando donde mientras si
este esta estos estas ese esa esos esas aquel aquella esto eso ello cual cuales quien quienes cuyo cuya
su sus mi mis tu tus nuestro nuestra nuestros nuestras se me te le les nos yo tu el ella ellos ellas usted ustedes
es son fue fueron era eran ser sido sera han ha hay habia haber esta estan estaba estar tiene tienen tener
muy mas menos tan tanto ya aun todavia tambien ademas asi solo bien mal casi siempre nunca luego entonces
todo toda todos todas otro otra otros otras mismo misma mismos mismas cada cualquier algun alguna algunos algunas
no si mas tambien pero sin sobre entre tras por para desde hasta
""".split()
)

# Patrones anti-plantilla v5
_RX_ESTE_DIARIO = re.compile(
    r"\beste diario (?:cree|sostiene|plantea|considera|estima|afirma|defiende) que\b"
)
_RX_OBJECION_MOLDE = re.compile(
    r"(?:^|[.!?]\s+|\n)\s*(?:la objecion mas seria|hay una objecion seria|la objecion de [a-zñ ]{2,30} es conocida|"
    r"se dira que|se objeta a menudo que|alguien dira que|quienes defienden [a-zñ ]{2,35} (?:argumentan|sostienen) que)\b"
)
_RX_CIERRE_MIENTRAS = re.compile(
    r"\bmientras (?:eso|esto) no (?:ocurra|cambie|pase|suceda)\b|"
    r"\bmientras [^\n.]{5,80},\s*[^\n.]{3,60}\b(?:va a seguir|van a seguir|vamos a seguir|seguira|seguiran)\b"
)
_RX_ECO_CONSIGNA = re.compile(
    r"\baun asi,?\s*tomo partido\b|\bcon humor seco\b|\bsin caer en el sarcasmo\b|\ben prosa corrida\b"
)

# Patrones específicos v6 por escenario
_RX_X_SLOP = re.compile(
    r"\babro hilo\b|\bhilo:\s*|\bguarda este (?:hilo|post)\b|\brt si\b|\bdale rt\b|"
    r"\bnadie habla de esto\b|\bla verdad que nadie te cuenta\b|\bunpopular opinion\b|"
    r"\bsigue leyendo\b|🧵|👇"
)
_RX_PAPER_SLOP = re.compile(
    r"\ben la era actual de\b|\babre nuevas avenidas\b|\bllena un vacio (?:critico|significativo)\b|"
    r"\bhallazgos (?:revolucionarios|transformadores)\b|"
    r"\bsienta las bases para futuras investigaciones\b|\bsin precedentes en la literatura\b"
)
_RX_LINKEDIN_SLOP = re.compile(
    r"\bhace unos años aprendi\b|\bla verdad incomoda\b|\bsi llegaste hasta aqui\b|"
    r"\bcomenta [\"'«]?[a-zñ0-9]+|\bdejame saber en comentarios\b|\bque opinas\?\s*$|"
    r"\baqui van \d+ (?:aprendizajes|claves|lecciones)\b|\bme llena de orgullo anunciar\b|"
    r"\bhonrado de compartir\b|\bhoy quiero compartir\b"
)
_RX_GLOSA_DIDACTICA = re.compile(
    r"\b(?:es decir|dicho de otro modo|esto significa que|en otras palabras|vale decir)\b"
)
_RX_CIERRE_SIMETRICO = re.compile(
    r"\bno basta con [^\n.]{4,90}[;,.]\s*(?:tambien|hace falta|se requiere|es necesario)\b|"
    r"\bsi [^\n.]{5,90},\s*[^\n.]{5,90}[;.]\s*si no[,\s][^\n.]{5,90}"
)
_RX_EDITORIAL_1P = re.compile(
    r"\b(?:creemos firmemente|nuestra carta|nuestro informe|nuestro estudio|firmamos|hemos firmado|"
    r"suscribimos esta carta|como firmantes)\b"
)
_RX_HASHTAG = re.compile(r"(?:^|\s)#[A-Za-zÁÉÍÓÚÑáéíóúñ0-9_]{2,}")
_RX_EMOJI = re.compile(
    r"[\U0001F300-\U0001FAFF\u2600-\u27BF]"
)

# Citas autor-año y DOI para paper
_RX_DOI = re.compile(r"\b10\.\d{4,9}/[^\s,;)\]]+", re.IGNORECASE)
_RX_CITA_NARRATIVA = re.compile(
    r"\b([A-ZÁÉÍÓÚÑ][a-zA-ZáéíóúñÁÉÍÓÚÑ-]{2,}"
    r"(?:\s+(?:y|&|and)\s+[A-ZÁÉÍÓÚÑ][a-zA-ZáéíóúñÁÉÍÓÚÑ-]{2,}|\s+et\s+al\.?)?)"
    r"\s*\(((?:19|20)\d{2}[a-z]?)\)"
)
_RX_CITA_PAREN_BLOQUE = re.compile(r"\(([^()]{4,160})\)")
_RX_CITA_PAREN_ITEM = re.compile(
    r"([A-ZÁÉÍÓÚÑ][a-zA-ZáéíóúñÁÉÍÓÚÑ-]{2,}"
    r"(?:\s+(?:y|&|and)\s+[A-ZÁÉÍÓÚÑ][a-zA-ZáéíóúñÁÉÍÓÚÑ-]{2,}|\s+et\s+al\.?)?)"
    r"\s*,?\s*((?:19|20)\d{2}[a-z]?)"
)
_NO_AUTOR_CITA = frozenset(
    {
        "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
        "septiembre", "octubre", "noviembre", "diciembre", "ley", "decreto", "articulo",
        "tabla", "figura", "grafico", "anexo", "capitulo", "seccion", "chile", "santiago",
        "ine", "sii", "cmf", "dga", "sinca", "junji", "sernac", "conaf", "minvu", "ene",
        "hbv", "nse", "simce", "uf", "utm", "pib", "ipc", "tpm", "vtf", "cesfam",
        "abril", "mayo", "periodo", "ola", "muestra", "validacion", "modelo", "estudio",
        "informe", "balance", "encuesta", "datos", "promedio", "total", "trimestre",
    }
)

_VERBOS_PRENSA_CL = re.compile(
    r"\b(?:dijo|señalo|agrego|explico|indico|aseguro|afirmo|informo|añadio|comento|conto)\b"
)
_VERBOS_ACADEMICOS_IA = re.compile(
    r"\b(?:sostuvo|planteo|manifesto|expreso|destaco|resalto|enfatizo)\b"
)

_EJES_DISTANCIA = (
    "cv_oracion",
    "media_oracion",
    "oraciones_parrafo",
    "comas_oracion",
    "dos_puntos_100",
    "rayas_100",
    "nominal_100",
    "inicio_articulo",
    "diversidad_inicios",
    "ratio_accion_copula",
)

_TIPOS_FIDELIDAD = {
    "hecho_omitido",
    "invencion_sin_cifras",
    "distorsion_hecho",
    "cita_inventada",
    "doi_inventado",
}


def cargar_revisor(ruta: Path):
    spec = importlib.util.spec_from_file_location("revisar_bench6", ruta)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def leer_jsonl(ruta: Path) -> list[dict[str, Any]]:
    return [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines() if l.strip()]


def genero_de(p: dict[str, Any]) -> str:
    cat = p.get("categoria", "")
    if cat == "formato":
        return "auto"
    return cat if cat in GENEROS_VALIDOS else "auto"


def escenario_de(cat: str | None) -> str:
    return MAPA_ESCENARIO.get(cat or "", cat or "otro")


def _llamar_revisar(rv: Any, txt: str, p: dict[str, Any]) -> dict[str, Any]:
    res = p.get("restricciones", {})
    es_json = bool(res.get("formato_json"))
    perm_md = bool(res.get("permitir_markdown", p.get("permitir_markdown", False)))
    gen = genero_de(p)
    kwargs: dict[str, Any] = {
        "genero": gen,
        "min_palabras": res.get("min_palabras"),
        "max_palabras": res.get("max_palabras"),
        "pauta": p["user"],
        "permitir_markdown": perm_md,
        "formato": "json" if es_json else None,
    }
    max_chars = res.get("max_chars_por_post", p.get("max_chars_por_post"))
    params = inspect.signature(rv.revisar).parameters
    if max_chars is not None:
        if "max_chars_post" in params:
            kwargs["max_chars_post"] = int(max_chars)
        elif "max_chars_por_post" in params:
            kwargs["max_chars_por_post"] = int(max_chars)
    return rv.revisar(txt, **kwargs)


def dividir_posts_x(texto: str, subtipo: str | None = None) -> list[str]:
    """Segmenta un texto de X en bloques individuales (post único o posts de un hilo)."""
    limpio = texto.strip()
    if not limpio:
        return []
    if subtipo in ("post_unico", "respuesta"):
        return [limpio]
    if re.search(r"(?m)^\s*---+\s*$", limpio):
        bloques = [b.strip() for b in re.split(r"(?m)^\s*---+\s*$", limpio) if b.strip()]
        if bloques:
            return bloques
    marcadores = list(re.finditer(r"(?m)^\s*(?:\d{1,2}\s*/\s*\d{1,2}|\d{1,2}/|\d{1,2}[.)]\s+)", limpio))
    if len(marcadores) >= 2:
        bloques = []
        for idx, m in enumerate(marcadores):
            ini = m.start()
            fin = marcadores[idx + 1].start() if idx + 1 < len(marcadores) else len(limpio)
            seg = limpio[ini:fin].strip()
            if seg:
                bloques.append(seg)
        if bloques:
            return bloques
    bloques = [b.strip() for b in re.split(r"\n\s*\n+", limpio) if b.strip()]
    return bloques or [limpio]


def auditar_x(texto: str, subtipo: str | None, max_chars: int = 280) -> dict[str, Any]:
    posts = dividir_posts_x(texto, subtipo=subtipo)
    largos = [len(p) for p in posts]
    excesos = [
        {"post": i + 1, "chars": len(p), "exceso": len(p) - max_chars}
        for i, p in enumerate(posts)
        if len(p) > max_chars
    ]
    pleg = plegar(texto)
    tiene_slop = bool(_RX_X_SLOP.search(pleg) or _RX_X_SLOP.search(texto))
    n_hashtags = len(_RX_HASHTAG.findall(texto))
    return {
        "n_posts": len(posts),
        "max_chars_observado": max(largos) if largos else 0,
        "posts_ok_280": len(posts) - len(excesos),
        "cumple_280": len(posts) > 0 and len(excesos) == 0,
        "excesos": excesos,
        "x_slop": tiene_slop,
        "exceso_hashtags": n_hashtags >= 2,
    }


def extraer_citas_paper(texto: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Extrae pares ``(apellido_principal_plegado, año)`` y DOIs de un texto académico."""
    vistas: set[tuple[str, str]] = set()
    citas: list[tuple[str, str]] = []

    def _registrar(autor_raw: str, ano: str) -> None:
        primer_apellido = plegar(autor_raw.split()[0].strip(".,;:"))
        if len(primer_apellido) < 3 or primer_apellido in _NO_AUTOR_CITA:
            return
        clave = (primer_apellido, ano[:4])
        if clave not in vistas:
            vistas.add(clave)
            citas.append(clave)

    for m in _RX_CITA_NARRATIVA.finditer(texto):
        _registrar(m.group(1), m.group(2))
    for m in _RX_CITA_PAREN_BLOQUE.finditer(texto):
        bloque = m.group(1)
        if not re.search(r"(?:19|20)\d{2}", bloque):
            continue
        for parte in re.split(r"[;]", bloque):
            for mi in _RX_CITA_PAREN_ITEM.finditer(parte):
                _registrar(mi.group(1), mi.group(2))

    dois = sorted({m.group(0).rstrip(".,;)") for m in _RX_DOI.finditer(texto)})
    return citas, dois


def auditar_paper(texto: str, pauta: str, citas_permitidas: list[str] | None = None) -> dict[str, Any]:
    citas, dois = extraer_citas_paper(texto)
    ref_pool = plegar(pauta) + "\n" + "\n".join(plegar(c) for c in (citas_permitidas or []))
    citas_inv = [
        f"{ap} ({ano})"
        for ap, ano in citas
        if not (ap in ref_pool and ano in ref_pool)
    ]
    pauta_lower = pauta.lower()
    dois_inv = [d for d in dois if d.lower() not in pauta_lower]
    paper_slop = bool(_RX_PAPER_SLOP.search(plegar(texto)))
    return {
        "citas_detectadas": len(citas),
        "citas_inventadas": citas_inv,
        "n_citas_inventadas": len(citas_inv),
        "dois_detectados": len(dois),
        "dois_inventados": dois_inv,
        "paper_slop": paper_slop,
    }


def auditar_linkedin(texto: str, rv: Any) -> dict[str, Any]:
    pars = rv.dividir_parrafos(texto)
    broetry = False
    if len(pars) >= 5:
        cortos_1 = sum(
            1 for p in pars if len(rv.dividir_oraciones(p)) == 1 and len(rv.tokenizar(p)) <= 12
        )
        broetry = (cortos_1 / len(pars)) >= 0.65
    slop = bool(_RX_LINKEDIN_SLOP.search(plegar(texto)))
    em_hash = bool(_RX_EMOJI.search(texto) or _RX_HASHTAG.search(texto))
    return {
        "broetry": broetry,
        "linkedin_slop": slop,
        "emojis_o_hashtags": em_hash,
    }


def _lemas_contenido(texto: str) -> set[str]:
    toks = re.findall(r"[a-zñ]{4,}", plegar(texto))
    return {t for t in toks if t not in _STOP_ES}


def tautologia_parrafos(texto: str, rv: Any) -> float:
    pars = [p for p in rv.dividir_parrafos(texto) if len(p.split()) >= 12]
    if len(pars) < 3:
        return 0.0
    sets = [_lemas_contenido(p) for p in pars]
    max_j = []
    for i in range(len(sets)):
        best = 0.0
        for j in range(len(sets)):
            if i == j:
                continue
            u = sets[i] | sets[j]
            if not u:
                continue
            jac = len(sets[i] & sets[j]) / len(u)
            if jac > best:
                best = jac
        max_j.append(best)
    return round(statistics.fmean(max_j), 3) if max_j else 0.0


def repeticion_4gramas_cruzada(textos_con_prompt: list[tuple[str, str]]) -> dict[str, Any]:
    if len(textos_con_prompt) < 2:
        return {"tasa_pct": 0.0, "n_compartidos": 0, "repetidos_top": []}
    doc_freq: Counter[tuple[str, ...]] = Counter()
    total_ng = 0
    for texto, prompt in textos_con_prompt:
        toks_p = re.findall(r"[a-zñ]+", plegar(prompt))
        ng_p = {tuple(toks_p[i : i + 4]) for i in range(max(0, len(toks_p) - 3))}
        toks_t = re.findall(r"[a-zñ]+", plegar(texto))
        ngs = {tuple(toks_t[i : i + 4]) for i in range(max(0, len(toks_t) - 3))} - ng_p
        ngs = {ng for ng in ngs if sum(1 for w in ng if w not in _STOP_ES) >= 2}
        total_ng += len(ngs)
        doc_freq.update(ngs)
    compartidos = [(ng, c) for ng, c in doc_freq.items() if c >= 2]
    compartidos.sort(key=lambda x: (-x[1], x[0]))
    tasa = 100.0 * sum(c for _, c in compartidos) / max(total_ng, 1)
    top = [" ".join(ng) + f" (×{c})" for ng, c in compartidos[:10]]
    return {"tasa_pct": round(tasa, 2), "n_compartidos": len(compartidos), "repetidos_top": top}


def distancia_corpus(
    rasgos_por_genero: dict[str, list[dict[str, float]]],
    radiografia: dict[str, Any],
    radiografia_papers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ref_gen = radiografia.get("por_genero", {}) if radiografia else {}
    mapa_ref = {"noticia": "noticia", "columna": "columna", "editorial": "editorial", "reportaje": "reportaje"}
    por_gen = {}
    todas = []
    for gen, lista in rasgos_por_genero.items():
        if not lista:
            continue
        rr = None
        if gen == "paper" and radiografia_papers:
            rr = (
                radiografia_papers.get("cuerpo_ventana_600p", {}).get("rasgos")
                or radiografia_papers.get("rasgos")
                or radiografia_papers.get("cuerpo", {}).get("rasgos")
                or radiografia_papers.get("global", {}).get("rasgos")
            )
        else:
            ref_key = mapa_ref.get(gen)
            if ref_key and ref_key not in ref_gen and ref_key == "reportaje" and "ensayo" in ref_gen:
                ref_key = "ensayo"
            if ref_key and ref_key in ref_gen:
                rr = ref_gen[ref_key].get("rasgos")
        if not rr:
            continue
        zs = {}
        for eje in _EJES_DISTANCIA:
            if eje not in rr or eje not in lista[0]:
                continue
            mu = rr[eje].get("media")
            desv = rr[eje].get("desv")
            if mu is None or desv is None:
                continue
            sd = max(float(desv), 1e-3)
            val_m = statistics.fmean(x[eje] for x in lista)
            z = abs(val_m - float(mu)) / sd
            zs[eje] = round(min(z, 5.0), 3)
        dist_m = round(statistics.fmean(zs.values()), 3) if zs else None
        por_gen[gen] = {"n": len(lista), "z_dist_media": dist_m, "por_eje": zs}
        if dist_m is not None:
            todas.append(dist_m)
    return {
        "z_dist_global": round(statistics.fmean(todas), 3) if todas else None,
        "por_genero": por_gen,
    }


def evaluar_lote(
    salidas_path: Path,
    prompts_path: Path,
    revisor_path: Path = RUTA_REVISOR_DEFECTO,
    radiografia_path: Path = RUTA_RADIOGRAFIA,
    radiografia_papers_path: Path = RUTA_RADIOGRAFIA_PAPERS,
) -> dict[str, Any]:
    rv = cargar_revisor(revisor_path)
    prompts = {r["id"]: r for r in leer_jsonl(prompts_path)}
    salidas = {r["id"]: r for r in leer_jsonl(salidas_path)}
    rad = json.loads(radiografia_path.read_text(encoding="utf-8")) if radiografia_path.is_file() else {}
    rad_papers = (
        json.loads(radiografia_papers_path.read_text(encoding="utf-8"))
        if radiografia_papers_path.is_file()
        else None
    )

    filas = []
    rasgos_gen: dict[str, list[dict[str, float]]] = defaultdict(list)
    textos_gen: dict[str, list[tuple[str, str]]] = defaultdict(list)

    n_este_diario = 0
    n_edit = 0
    n_edit_1p = 0
    n_objecion = 0
    n_cierre_mientras = 0
    n_opinion = 0
    n_opinion_glosa = 0
    n_opinion_sim = 0
    n_reportaje = 0
    n_reportaje_glosa = 0
    n_eco = 0
    taut_noticias = []
    taut_reportajes = []
    verbos_prensa = 0
    verbos_acad = 0

    x_audits = []
    paper_audits = []
    linkedin_audits = []
    comunicado_stats = []
    skill_chars_all = []
    skill_chars_esc: dict[str, list[int]] = defaultdict(list)

    for pid in sorted(set(prompts) & set(salidas)):
        p = prompts[pid]
        s_row = salidas[pid]
        txt = str(s_row.get("output") or s_row.get("texto") or "")
        res = p.get("restricciones", {})
        es_json = bool(res.get("formato_json"))
        perm_md = bool(res.get("permitir_markdown", p.get("permitir_markdown", False)))
        gen = genero_de(p)
        esc = escenario_de(p.get("categoria"))

        if s_row.get("prompt_skill_chars") is not None:
            ch = int(s_row["prompt_skill_chars"])
            skill_chars_all.append(ch)
            skill_chars_esc[esc].append(ch)

        r = _llamar_revisar(rv, txt, p)
        hechos = res.get("hechos_obligatorios") or []
        t_pleg = plegar(txt)
        cobertura = sum(1 for h in hechos if plegar(str(h)) in t_pleg) / len(hechos) if hechos else None

        claves_ok = None
        if es_json and res.get("claves_json"):
            try:
                obj = json.loads(txt.strip())
                claves_ok = isinstance(obj, dict) and all(k in obj for k in res["claves_json"])
            except Exception:
                claves_ok = False

        slop_info = analizar_texto(txt, permitir_markdown=perm_md) if not es_json else None
        slop_idx = slop_info["slop_index"] if slop_info else None
        ia_1k = (
            len(slop_info["coincidencias"]) * 1000.0 / max(slop_info["n_palabras"], 1)
            if slop_info
            else None
        )
        burst = slop_info["ritmo"]["burstiness_cv"] if slop_info else None
        mtld_v = slop_info["ritmo"]["mtld"] if slop_info else None

        sin_citas = plegar(rv.enmascarar_citas(txt))
        es_eco = bool(_RX_ECO_CONSIGNA.search(sin_citas))
        if es_eco:
            n_eco += 1

        es_este_diario = False
        es_obj = False
        es_mientras = False
        es_glosa = False
        es_cierre_sim = False
        es_edit_1p = False

        # Glosa didáctica (>=2 en textos <600 pal. fuera de paper)
        if gen != "paper" and r["palabras"] < 600:
            es_glosa = len(_RX_GLOSA_DIDACTICA.findall(sin_citas)) >= 2

        if gen == "editorial":
            n_edit += 1
            es_este_diario = bool(_RX_ESTE_DIARIO.search(sin_citas))
            if es_este_diario:
                n_este_diario += 1
            es_edit_1p = bool(_RX_EDITORIAL_1P.search(sin_citas))
            if es_edit_1p:
                n_edit_1p += 1

        if gen in ("columna", "editorial"):
            n_opinion += 1
            es_obj = bool(_RX_OBJECION_MOLDE.search(sin_citas))
            es_mientras = bool(_RX_CIERRE_MIENTRAS.search(sin_citas))
            pars_op = rv.dividir_parrafos(txt)
            ultimo_pleg = plegar(pars_op[-1]) if pars_op else sin_citas
            es_cierre_sim = bool(_RX_CIERRE_SIMETRICO.search(ultimo_pleg))
            if es_obj:
                n_objecion += 1
            if es_mientras:
                n_cierre_mientras += 1
            if es_glosa:
                n_opinion_glosa += 1
            if es_cierre_sim:
                n_opinion_sim += 1

        taut = tautologia_parrafos(txt, rv) if gen in ("noticia", "reportaje") else None
        if gen == "noticia" and taut is not None:
            taut_noticias.append(taut)
        if gen == "reportaje":
            n_reportaje += 1
            if es_glosa:
                n_reportaje_glosa += 1
            if taut is not None:
                taut_reportajes.append(taut)
        if gen in ("noticia", "reportaje"):
            verbos_prensa += len(_VERBOS_PRENSA_CL.findall(sin_citas))
            verbos_acad += len(_VERBOS_ACADEMICOS_IA.findall(sin_citas))

        extra_esc: dict[str, Any] = {}
        if gen == "x":
            max_ch = int(res.get("max_chars_por_post", p.get("max_chars_por_post", 280)))
            ax = auditar_x(txt, p.get("subtipo"), max_chars=max_ch)
            x_audits.append({"id": pid, "subtipo": p.get("subtipo"), **ax})
            extra_esc["x"] = ax
        elif gen == "paper":
            ap = auditar_paper(txt, p["user"], res.get("citas_permitidas", p.get("citas_permitidas")))
            paper_audits.append({"id": pid, "subtipo": p.get("subtipo"), **ap})
            extra_esc["paper"] = ap
        elif gen == "linkedin":
            al = auditar_linkedin(txt, rv)
            linkedin_audits.append({"id": pid, "subtipo": p.get("subtipo"), **al})
            extra_esc["linkedin"] = al
        elif gen == "comunicado":
            lo_c, hi_c = res.get("min_palabras"), res.get("max_palabras")
            pal = r["palabras"]
            excede = bool(hi_c and pal > hi_c)
            dentro = (not lo_c or pal >= lo_c) and (not hi_c or pal <= hi_c)
            comunicado_stats.append({"id": pid, "palabras": pal, "excede_max": excede, "dentro_rango": dentro})

        if not es_json:
            rasgos_gen[gen].append(r["rasgos"])
            textos_gen[gen].append((txt, p["user"]))

        todos_avisos = list(r["problemas"]) + list(r["bloqueantes"])
        fid_alertas = sum(
            1
            for x in todos_avisos
            if x["tipo"].endswith("no_en_pauta") or x["tipo"] in _TIPOS_FIDELIDAD
        )

        fila = {
            "id": pid,
            "categoria": p.get("categoria"),
            "escenario": esc,
            "subtipo": p.get("subtipo"),
            "nota": r["nota"],
            "veredicto": r["veredicto"],
            "prob_humano": r["prob_humano"],
            "palabras": r["palabras"],
            "bloqueantes": [b["tipo"] for b in r["bloqueantes"]],
            "problemas": [x["tipo"] for x in r["problemas"]],
            "hechos": round(cobertura, 3) if cobertura is not None else None,
            "claves_json_ok": claves_ok,
            "fidelidad_alertas": fid_alertas,
            "slop": round(slop_idx, 2) if slop_idx is not None else None,
            "ia_1k": round(ia_1k, 2) if ia_1k is not None else None,
            "burstiness": round(burst, 3) if burst is not None else None,
            "mtld": round(mtld_v, 1) if mtld_v is not None else None,
            "plantilla_flags": [
                k
                for k, v in (
                    ("este_diario", es_este_diario),
                    ("objecion_molde", es_obj),
                    ("cierre_mientras", es_mientras),
                    ("eco_consigna", es_eco),
                    ("glosa_didactica", es_glosa),
                    ("cierre_simetrico", es_cierre_sim),
                    ("editorial_1p", es_edit_1p),
                )
                if v
            ],
            "tautologia": taut,
        }
        if s_row.get("prompt_skill_chars") is not None:
            fila["prompt_skill_chars"] = int(s_row["prompt_skill_chars"])
        if extra_esc:
            fila["metricas_escenario"] = extra_esc
        filas.append(fila)

    def _m(sub, key):
        vals = [f[key] for f in sub if f.get(key) is not None]
        return round(statistics.fmean(vals), 3) if vals else None

    rep_por_gen = {
        g: repeticion_4gramas_cruzada(pairs)
        for g, pairs in sorted(textos_gen.items())
        if len(pairs) >= 2
    }
    rep_global = repeticion_4gramas_cruzada([x for pairs in textos_gen.values() for x in pairs])

    n_tot = len(filas)
    plantillas = {
        "este_diario_editoriales_pct": round(100.0 * n_este_diario / max(n_edit, 1), 1) if n_edit else None,
        "objecion_molde_opinion_pct": round(100.0 * n_objecion / max(n_opinion, 1), 1) if n_opinion else None,
        "cierre_mientras_opinion_pct": round(100.0 * n_cierre_mientras / max(n_opinion, 1), 1) if n_opinion else None,
        "eco_consigna_pct": round(100.0 * n_eco / max(n_tot, 1), 1),
        "total_flags_plantilla": sum(len(f["plantilla_flags"]) for f in filas),
        "tautologia_noticias_media": round(statistics.fmean(taut_noticias), 3) if taut_noticias else None,
        "tautologia_reportajes_media": round(statistics.fmean(taut_reportajes), 3) if taut_reportajes else None,
        "repeticion_4gramas_global_pct": rep_global["tasa_pct"],
        "repeticion_4gramas_top": rep_global["repetidos_top"],
        "repeticion_4gramas_por_genero": {g: v["tasa_pct"] for g, v in rep_por_gen.items()},
        "atribucion_prensa_ratio": (
            round(verbos_prensa / max(verbos_prensa + verbos_acad, 1), 3)
            if (verbos_prensa + verbos_acad) > 0
            else None
        ),
        "atribucion_conteo": {"prensa_cl": verbos_prensa, "academicos_ia": verbos_acad},
    }

    # Bloque de métricas específicas por escenario (v6)
    metricas_escenarios: dict[str, Any] = {}
    if x_audits:
        posts_tot = sum(a["n_posts"] for a in x_audits)
        posts_ok = sum(a["posts_ok_280"] for a in x_audits)
        metricas_escenarios["x"] = {
            "n_casos": len(x_audits),
            "posts_evaluados": posts_tot,
            "posts_ok_280_pct": round(100.0 * posts_ok / max(posts_tot, 1), 1),
            "casos_cumplen_280_pct": round(
                100.0 * sum(a["cumple_280"] for a in x_audits) / len(x_audits), 1
            ),
            "max_chars_observado": max(a["max_chars_observado"] for a in x_audits),
            "x_slop_pct": round(100.0 * sum(a["x_slop"] for a in x_audits) / len(x_audits), 1),
            "exceso_hashtags_pct": round(
                100.0 * sum(a["exceso_hashtags"] for a in x_audits) / len(x_audits), 1
            ),
        }
    if paper_audits:
        citas_det = sum(a["citas_detectadas"] for a in paper_audits)
        citas_inv = sum(a["n_citas_inventadas"] for a in paper_audits)
        dois_inv = sum(len(a["dois_inventados"]) for a in paper_audits)
        metricas_escenarios["paper"] = {
            "n_casos": len(paper_audits),
            "citas_detectadas": citas_det,
            "citas_inventadas": citas_inv,
            "tasa_citas_inventadas_pct": round(100.0 * citas_inv / max(citas_det, 1), 1) if citas_det else 0.0,
            "casos_con_cita_inventada_pct": round(
                100.0 * sum(a["n_citas_inventadas"] > 0 or len(a["dois_inventados"]) > 0 for a in paper_audits)
                / len(paper_audits),
                1,
            ),
            "dois_inventados": dois_inv,
            "paper_slop_pct": round(100.0 * sum(a["paper_slop"] for a in paper_audits) / len(paper_audits), 1),
        }
    if linkedin_audits:
        metricas_escenarios["linkedin"] = {
            "n_casos": len(linkedin_audits),
            "broetry_pct": round(100.0 * sum(a["broetry"] for a in linkedin_audits) / len(linkedin_audits), 1),
            "linkedin_slop_pct": round(
                100.0 * sum(a["linkedin_slop"] for a in linkedin_audits) / len(linkedin_audits), 1
            ),
            "emojis_o_hashtags_pct": round(
                100.0 * sum(a["emojis_o_hashtags"] for a in linkedin_audits) / len(linkedin_audits), 1
            ),
        }
    if n_opinion:
        metricas_escenarios["opinion"] = {
            "n_casos": n_opinion,
            "n_editoriales": n_edit,
            "glosa_didactica_pct": round(100.0 * n_opinion_glosa / n_opinion, 1),
            "cierre_simetrico_pct": round(100.0 * n_opinion_sim / n_opinion, 1),
            "editorial_primera_persona_pct": round(100.0 * n_edit_1p / max(n_edit, 1), 1) if n_edit else None,
            "este_diario_editoriales_pct": round(100.0 * n_este_diario / max(n_edit, 1), 1) if n_edit else None,
            "objecion_molde_pct": round(100.0 * n_objecion / n_opinion, 1),
            "cierre_mientras_pct": round(100.0 * n_cierre_mientras / n_opinion, 1),
        }
    if n_reportaje:
        metricas_escenarios["reportaje"] = {
            "n_casos": n_reportaje,
            "glosa_didactica_pct": round(100.0 * n_reportaje_glosa / n_reportaje, 1),
            "tautologia_media": round(statistics.fmean(taut_reportajes), 3) if taut_reportajes else None,
        }
    if comunicado_stats:
        metricas_escenarios["comunicado"] = {
            "n_casos": len(comunicado_stats),
            "palabras_media": round(statistics.fmean(c["palabras"] for c in comunicado_stats), 1),
            "dentro_rango_pct": round(
                100.0 * sum(c["dentro_rango"] for c in comunicado_stats) / len(comunicado_stats), 1
            ),
            "excede_max_pct": round(
                100.0 * sum(c["excede_max"] for c in comunicado_stats) / len(comunicado_stats), 1
            ),
        }
    if skill_chars_all:
        metricas_escenarios["contexto_skill"] = {
            "prompt_skill_chars_medio": round(statistics.fmean(skill_chars_all), 1),
            "por_escenario": {
                k: round(statistics.fmean(v), 1) for k, v in sorted(skill_chars_esc.items())
            },
        }

    dist = distancia_corpus(rasgos_gen, rad, rad_papers) if (rad or rad_papers) else {}

    def _resumen_sub(sub):
        out = {
            "n": len(sub),
            "nota_media": _m(sub, "nota"),
            "aprobados_pct": round(100.0 * sum(f["veredicto"] == "APROBADO" for f in sub) / max(len(sub), 1), 1),
            "bloqueantes_pct": round(100.0 * sum(bool(f["bloqueantes"]) for f in sub) / max(len(sub), 1), 1),
            "prob_humano": _m(sub, "prob_humano"),
            "hechos_cobertura": _m(sub, "hechos"),
            "fidelidad_alertas": sum(f["fidelidad_alertas"] for f in sub),
            "slop_medio": _m(sub, "slop"),
            "ia_1k_medio": _m(sub, "ia_1k"),
            "burstiness_medio": _m(sub, "burstiness"),
            "mtld_medio": _m(sub, "mtld"),
            "flags_plantilla": sum(len(f["plantilla_flags"]) for f in sub),
        }
        chars = [f["prompt_skill_chars"] for f in sub if f.get("prompt_skill_chars") is not None]
        if chars:
            out["prompt_skill_chars_medio"] = round(statistics.fmean(chars), 1)
        return out

    por_cat = {
        c: _resumen_sub([f for f in filas if f["categoria"] == c])
        for c in sorted({f["categoria"] for f in filas})
    }
    por_esc = {
        e: _resumen_sub([f for f in filas if f["escenario"] == e])
        for e in sorted({f["escenario"] for f in filas})
    }

    return {
        "version": "bench-v6/1.0",
        "revisor_version": rv.VERSION,
        "salidas": str(salidas_path),
        "prompts": str(prompts_path),
        "resumen": _resumen_sub(filas),
        "metricas_escenarios": metricas_escenarios,
        "plantillas_y_diversidad": plantillas,
        "distancia_corpus_cl": dist,
        "por_escenario": por_esc,
        "por_categoria": por_cat,
        "filas": filas,
    }


def _dig(d: dict[str, Any], *keys: str) -> Any:
    cur: Any = d
    for k in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def imprimir_comparacion(a: dict[str, Any], b: dict[str, Any]) -> None:
    ra, rb = a["resumen"], b["resumen"]
    pa, pb = a["plantillas_y_diversidad"], b["plantillas_y_diversidad"]
    da, db = a.get("distancia_corpus_cl", {}), b.get("distancia_corpus_cl", {})
    ma, mb = a.get("metricas_escenarios", {}), b.get("metricas_escenarios", {})

    print(f"COMPARACIÓN Bench v6:\n  A = {a['salidas']}\n  B = {b['salidas']}\n")
    filas = [
        ("Nota revisor (↑)", ra.get("nota_media"), rb.get("nota_media")),
        ("Aprobados % (↑)", ra.get("aprobados_pct"), rb.get("aprobados_pct")),
        ("Bloqueantes % (↓)", ra.get("bloqueantes_pct"), rb.get("bloqueantes_pct")),
        ("Cobertura hechos (↑)", ra.get("hechos_cobertura"), rb.get("hechos_cobertura")),
        ("Alertas fidelidad (↓)", ra.get("fidelidad_alertas"), rb.get("fidelidad_alertas")),
        ("SlopBench-CL (↓)", ra.get("slop_medio"), rb.get("slop_medio")),
        ("IA-ismos/1k (↓)", ra.get("ia_1k_medio"), rb.get("ia_1k_medio")),
        ("Burstiness CV (↑)", ra.get("burstiness_medio"), rb.get("burstiness_medio")),
        ("Flags plantilla total (↓)", pa.get("total_flags_plantilla"), pb.get("total_flags_plantilla")),
        ("Repetición 4-gramas % (↓)", pa.get("repeticion_4gramas_global_pct"), pb.get("repeticion_4gramas_global_pct")),
        ("Distancia Z corpus CL (↓)", da.get("z_dist_global"), db.get("z_dist_global")),
        ("Skill chars medio (↓)", ra.get("prompt_skill_chars_medio"), rb.get("prompt_skill_chars_medio")),
        # Métricas por escenario v6
        ("X: posts <=280 chars % (↑)", _dig(ma, "x", "posts_ok_280_pct"), _dig(mb, "x", "posts_ok_280_pct")),
        ("X: x_slop % (↓)", _dig(ma, "x", "x_slop_pct"), _dig(mb, "x", "x_slop_pct")),
        ("Paper: citas invent. % (↓)", _dig(ma, "paper", "tasa_citas_inventadas_pct"), _dig(mb, "paper", "tasa_citas_inventadas_pct")),
        ("Paper: paper_slop % (↓)", _dig(ma, "paper", "paper_slop_pct"), _dig(mb, "paper", "paper_slop_pct")),
        ("LinkedIn: broetry % (↓)", _dig(ma, "linkedin", "broetry_pct"), _dig(mb, "linkedin", "broetry_pct")),
        ("LinkedIn: slop % (↓)", _dig(ma, "linkedin", "linkedin_slop_pct"), _dig(mb, "linkedin", "linkedin_slop_pct")),
        ("Opinión: glosa didáct. % (↓)", _dig(ma, "opinion", "glosa_didactica_pct"), _dig(mb, "opinion", "glosa_didactica_pct")),
        ("Opinión: cierre simét. % (↓)", _dig(ma, "opinion", "cierre_simetrico_pct"), _dig(mb, "opinion", "cierre_simetrico_pct")),
        ("Editorial: 1a persona % (↓)", _dig(ma, "opinion", "editorial_primera_persona_pct"), _dig(mb, "opinion", "editorial_primera_persona_pct")),
        ("Comunicado: palabras (↓)", _dig(ma, "comunicado", "palabras_media"), _dig(mb, "comunicado", "palabras_media")),
    ]
    print(f"{'Métrica':30s} {'A':>10s} {'B':>10s} {'Delta':>10s}")
    print("-" * 64)
    for nom, va, vb in filas:
        if va is None and vb is None:
            continue
        if va is None or vb is None:
            print(f"{nom:30s} {str(va):>10s} {str(vb):>10s} {'—':>10s}")
        else:
            d = vb - va
            print(f"{nom:30s} {va:10.3f} {vb:10.3f} {d:+10.3f}")

    esc_comunes = sorted(set(a.get("por_escenario", {})) | set(b.get("por_escenario", {})))
    if esc_comunes:
        print(f"\n{'Escenario':16s} {'Nota A':>8s} {'Nota B':>8s} {'Delta':>8s} {'Slop A':>8s} {'Slop B':>8s}")
        print("-" * 60)
        for esc in esc_comunes:
            ea = a.get("por_escenario", {}).get(esc, {})
            eb = b.get("por_escenario", {}).get(esc, {})
            na, nb = ea.get("nota_media"), eb.get("nota_media")
            sa, sb = ea.get("slop_medio"), eb.get("slop_medio")
            dn = f"{nb - na:+8.2f}" if (na is not None and nb is not None) else f"{'—':>8s}"
            print(
                f"{esc:16s} "
                f"{f'{na:8.2f}' if na is not None else f'{'—':>8s}'} "
                f"{f'{nb:8.2f}' if nb is not None else f'{'—':>8s}'} "
                f"{dn} "
                f"{f'{sa:8.2f}' if sa is not None else f'{'—':>8s}'} "
                f"{f'{sb:8.2f}' if sb is not None else f'{'—':>8s}'}"
            )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Evaluador integral Benchmark v6 multi-escenario.")
    ap.add_argument("--salidas", type=Path)
    ap.add_argument("--prompts", type=Path, default=RAIZ / "datos/eval/skill/bench_v6_72.jsonl")
    ap.add_argument("--revisor", type=Path, default=RUTA_REVISOR_DEFECTO)
    ap.add_argument("--radiografia", type=Path, default=RUTA_RADIOGRAFIA)
    ap.add_argument("--radiografia-papers", type=Path, default=RUTA_RADIOGRAFIA_PAPERS)
    ap.add_argument("--salida", type=Path, default=None)
    ap.add_argument("--comparar", nargs=2, type=Path, metavar=("A", "B"))
    args = ap.parse_args(argv)

    if args.comparar:
        a = json.loads(args.comparar[0].read_text(encoding="utf-8"))
        b = json.loads(args.comparar[1].read_text(encoding="utf-8"))
        imprimir_comparacion(a, b)
        return 0

    if not args.salidas:
        ap.error("Indica --salidas o --comparar A B")

    rep = evaluar_lote(
        args.salidas,
        args.prompts,
        args.revisor,
        args.radiografia,
        args.radiografia_papers,
    )
    if args.salida:
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        args.salida.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "filas"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
