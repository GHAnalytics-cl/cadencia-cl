"""Recolector asíncrono y respetuoso de textos chilenos pre-IA (hasta 2024 / pre-2024).

Extrae noticias, columnas de opinión, editoriales, reportajes/crónicas y ensayos desde
25 medios e instituciones chilenas con API WordPress pública, priorizando publicaciones
anteriores a noviembre de 2022 (pre-ChatGPT) y complementando con 2022-11 a 2023-12
(estrictamente pre-2024 en las fuentes v5).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import html as html_lib
import json
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup
import httpx

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) CadenciaCL-Research/0.2 (+https://github.com/GHAnalytics-cl/cadencia-cl)"

PRE_IA_INICIO = "2015-01-01T00:00:00"
PRE_IA_FIN = "2022-10-31T23:59:59"
SUPLEMENTO_INICIO = "2022-11-01T00:00:00"
SUPLEMENTO_FIN = "2024-12-31T23:59:59"
SUPLEMENTO_FIN_PRE24 = "2023-12-31T23:59:59"


@dataclass(frozen=True)
class FuenteWP:
    nombre: str
    base_api: str
    categorias_genero: dict[int, str]
    cuota_pre22: int
    cuota_2324: int
    excluir_categorias: tuple[int, ...] = ()
    requiere_html_pagina: bool = False
    selector_html: str = "article"
    suplemento_fin: str = SUPLEMENTO_FIN
    quitar_selectores: tuple[str, ...] = field(
        default_factory=lambda: (
            "script",
            "style",
            "aside",
            "nav",
            "figure",
            "figcaption",
            ".noimprimir",
            ".cajaAutorBarraIzq",
            ".sharedaddy",
            ".related-posts",
            ".newsletter",
        )
    )


FUENTES_CHILE: tuple[FuenteWP, ...] = (
    FuenteWP(
        nombre="ciper",
        base_api="https://www.ciperchile.cl/wp-json/wp/v2",
        categorias_genero={
            725: "columna",
            1321: "ensayo",
            1: "noticia",
            3: "noticia",
        },
        cuota_pre22=2400,
        cuota_2324=600,
        excluir_categorias=(3433, 3432, 428),  # TV, audio, cables
        requiere_html_pagina=True,
        selector_html="div.col-lg-9 > div.row.position-relative > div.col-lg-9",
    ),
    FuenteWP(
        nombre="exante",
        base_api="https://www.ex-ante.cl/wp-json/wp/v2",
        categorias_genero={
            690: "columna",
            65: "noticia",
            85: "noticia",
            3: "noticia",
        },
        cuota_pre22=2000,
        cuota_2324=1000,
        excluir_categorias=(1491, 1),  # afteroffice, internacional
        requiere_html_pagina=True,
        selector_html="article",
    ),
    FuenteWP(
        nombre="ellibero",
        base_api="https://ellibero.cl/wp-json/wp/v2",
        categorias_genero={
            15540: "columna",
            26893: "columna",
            11100: "noticia",
            15371: "noticia",
            15532: "editorial",
        },
        cuota_pre22=2500,
        cuota_2324=500,
        excluir_categorias=(15529, 27929, 3720, 15376, 16707),  # avisos legales, BCI, citaciones, internacional
        requiere_html_pagina=False,
    ),
    FuenteWP(
        nombre="elciudadano",
        base_api="https://www.elciudadano.com/wp-json/wp/v2",
        categorias_genero={
            42: "noticia",  # Chile
            8: "noticia",   # Política
        },
        cuota_pre22=2000,
        cuota_2324=500,
        excluir_categorias=(33877, 131855, 743, 1520, 13389),  # México, Puebla, Mundo, Latam, Tendencias
        requiere_html_pagina=False,
    ),
    FuenteWP(
        nombre="elquintopoder",
        base_api="https://www.elquintopoder.cl/wp-json/wp/v2",
        categorias_genero={
            21: "columna",
            24: "columna",
            14: "columna",
            13: "columna",
            23: "columna",
            17: "columna",
            10: "columna",
            11: "editorial",
        },
        cuota_pre22=2500,
        cuota_2324=500,
        excluir_categorias=(16,),  # Internacional
        requiere_html_pagina=False,
    ),
    FuenteWP(
        nombre="cepchile",
        base_api="https://www.cepchile.cl/wp-json/wp/v2",
        categorias_genero={
            31: "columna",
            741: "ensayo",
        },
        cuota_pre22=1400,
        cuota_2324=400,
        excluir_categorias=(1, 32, 748),  # eventos, podcast, entrevistas
        requiere_html_pagina=True,
        selector_html=".single-content, article",
    ),
    FuenteWP(
        nombre="lyd",
        base_api="https://lyd.org/wp-json/wp/v2",
        categorias_genero={
            2256: "columna",
            7: "columna",
            18: "ensayo",
            46: "ensayo",
            6: "editorial",
        },
        cuota_pre22=1600,
        cuota_2324=400,
        excluir_categorias=(68,),  # economía internacional
        requiere_html_pagina=False,
    ),
    FuenteWP(
        nombre="espaciopublico",
        base_api="https://espaciopublico.cl/wp-json/wp/v2",
        categorias_genero={
            46: "columna",
            49: "noticia",
            48: "editorial",
        },
        cuota_pre22=1200,
        cuota_2324=300,
        requiere_html_pagina=False,
    ),
    FuenteWP(
        nombre="palabrapublica",
        base_api="https://palabrapublica.uchile.cl/wp-json/wp/v2",
        categorias_genero={
            4: "columna",
            70: "editorial",
            2: "ensayo",
            68: "ensayo",
            5: "ensayo",
        },
        cuota_pre22=700,
        cuota_2324=250,
        excluir_categorias=(76,),  # entrevistas
        requiere_html_pagina=False,
    ),
    FuenteWP(
        nombre="fen_uah",
        base_api="https://fen.uahurtado.cl/wp-json/wp/v2",
        categorias_genero={
            33: "ensayo",
            50: "ensayo",
            3: "noticia",
        },
        cuota_pre22=900,
        cuota_2324=300,
        requiere_html_pagina=False,
    ),
    FuenteWP(
        nombre="malaespina",
        base_api="https://www.malaespinacheck.cl/wp-json/wp/v2",
        categorias_genero={
            764: "noticia",
            765: "noticia",
            6: "ensayo",
            767: "ensayo",
        },
        cuota_pre22=1000,
        cuota_2324=500,
        excluir_categorias=(766,),  # Mundo
        requiere_html_pagina=False,
    ),
    # --- Expansión v5: 14 nuevas fuentes chilenas estrictamente pre-2024 ---
    FuenteWP(
        nombre="revistasantiago",
        base_api="https://revistasantiago.cl/wp-json/wp/v2",
        categorias_genero={
            409: "reportaje",  # Sociedad
            3: "ensayo",       # Pensamiento
            4: "ensayo",       # Literatura
            5: "ensayo",       # Historia
            6: "ensayo",       # Cultura
            10: "columna",     # Críticas
            11: "columna",     # Libros
            17: "columna",     # Política
            13: "columna",     # Cine y televisión
        },
        cuota_pre22=1000,
        cuota_2324=250,
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="puroperiodismo",
        base_api="https://www.puroperiodismo.cl/wp-json/wp/v2",
        categorias_genero={
            3240: "reportaje",  # Reportajes
            3243: "reportaje",  # Especiales
            3399: "reportaje",  # crónica
            79: "columna",      # Opinión
            51: "ensayo",       # Análisis de Prensa
            41: "noticia",      # Actualidad
        },
        cuota_pre22=500,
        cuota_2324=100,
        excluir_categorias=(1420, 43, 3325),  # Entrevistas, Multimedia, Radar semanal
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="mensaje",
        base_api="https://www.mensaje.cl/wp-json/wp/v2",
        categorias_genero={
            7677: "ensayo",   # Enfoques Políticos y Sociales
            7680: "ensayo",   # Ciencia y Medioambiente
            7: "columna",     # Cultura
            7681: "columna",  # Integración y Diversidad
        },
        cuota_pre22=1600,
        cuota_2324=350,
        excluir_categorias=(7682, 7686, 7685, 7683),  # Teología, Podcast, Videos, Cartas
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="elrancaguino",
        base_api="https://www.elrancaguino.cl/wp-json/wp/v2",
        categorias_genero={
            663: "reportaje",  # Reportajes
            208: "editorial",  # Editorial
            226: "columna",    # Columnas
            215: "columna",    # Opinión
            122: "noticia",    # Actualidad
            212: "noticia",    # Política
        },
        cuota_pre22=2000,
        cuota_2324=350,
        excluir_categorias=(17, 171, 250),  # Deportes, Policial, Empresas
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="elobservador",
        base_api="https://www.observador.cl/wp-json/wp/v2",
        categorias_genero={
            23: "columna",   # Opinión
            184: "noticia",  # Actualidad
            137: "noticia",  # Valparaíso
            132: "noticia",  # Quillota
            135: "noticia",  # Petorca
        },
        cuota_pre22=1600,
        cuota_2324=300,
        excluir_categorias=(28, 29),  # Deportes, Policial
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="laprensaaustral",
        base_api="https://laprensaaustral.cl/wp-json/wp/v2",
        categorias_genero={
            549: "editorial",  # Editorial
            546: "columna",    # Columnas
            525: "noticia",    # Crónica
            530: "noticia",    # Nacional
        },
        cuota_pre22=1600,
        cuota_2324=300,
        excluir_categorias=(538, 542),  # Deportes, Internacional
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="ladiscusion",
        base_api="https://www.ladiscusion.cl/wp-json/wp/v2",
        categorias_genero={
            244: "editorial",  # Editorial
            276: "columna",    # Cultura
            226: "noticia",    # Economía
            259: "noticia",    # Política
            232: "noticia",    # Ñuble
        },
        cuota_pre22=1400,
        cuota_2324=300,
        excluir_categorias=(241, 272, 280),  # Deporte, Internacional, Cartas
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="elperiodista",
        base_api="https://www.elperiodista.cl/wp-json/wp/v2",
        categorias_genero={
            21: "columna",    # Opinion
            34: "reportaje",  # Salud y Sociedad
            31: "columna",    # Cultura
            36: "noticia",    # Economía
            30: "noticia",    # Nacional
        },
        cuota_pre22=1600,
        cuota_2324=300,
        excluir_categorias=(51, 35),  # Internacional, Deportes
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="elclarin",
        base_api="https://www.elclarin.cl/wp-json/wp/v2",
        categorias_genero={
            38: "reportaje",  # Crónicas de un país anormal
            37: "columna",    # Columnistas
            36: "columna",    # Opinión e identidades
            24: "noticia",    # Poder y Política
            23: "noticia",    # Chile al Día
        },
        cuota_pre22=1500,
        cuota_2324=300,
        excluir_categorias=(29, 829),  # Política Global, Latam
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="fppchile",
        base_api="https://www.fppchile.org/wp-json/wp/v2",
        categorias_genero={
            4: "columna",   # Columnas
            5: "columna",   # Opinión
            56: "ensayo",   # Artículos
        },
        cuota_pre22=1200,
        cuota_2324=250,
        excluir_categorias=(6, 10, 9),  # Actividades, Entrevistas, Cartas
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="elregionalista",
        base_api="https://regionalista.cl/wp-json/wp/v2",
        categorias_genero={
            4: "reportaje",    # Reportajes
            8: "reportaje",    # Crónicas
            472: "editorial",  # Editorial
            6: "columna",      # Columnas
            7: "ensayo",       # Artículos
            3: "noticia",      # Noticias
        },
        cuota_pre22=900,
        cuota_2324=200,
        excluir_categorias=(473, 2274),  # Entrevistas, Avisos Legales
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="diarioantofagasta",
        base_api="https://www.diarioantofagasta.cl/wp-json/wp/v2",
        categorias_genero={
            2162: "columna",  # Pauta Política
            3: "columna",     # Cultura
            553: "noticia",   # Antofagasta
            1: "noticia",     # Nacional
        },
        cuota_pre22=1100,
        cuota_2324=250,
        excluir_categorias=(233, 1156, 231),  # Deportes, Policial, Videos
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="ojoentinta",
        base_api="https://www.ojoentinta.com/wp-json/wp/v2",
        categorias_genero={
            138: "reportaje",  # Reportajes
            46: "ensayo",      # Artículos
            93: "columna",     # Reseña
        },
        cuota_pre22=300,
        cuota_2324=60,
        excluir_categorias=(4, 84, 996),  # Podcast, Entrevistas, Audiovisual
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
    FuenteWP(
        nombre="revistahiedra",
        base_api="https://revistahiedra.cl/wp-json/wp/v2",
        categorias_genero={
            14: "editorial",  # Editorial
            25: "columna",    # Opinión
            6: "columna",     # Críticas
        },
        cuota_pre22=400,
        cuota_2324=60,
        excluir_categorias=(906, 45, 905),  # HiedraFM, Entrevistas, HiedraTV
        requiere_html_pagina=False,
        suplemento_fin=SUPLEMENTO_FIN_PRE24,
    ),
)

FUENTES_V5_NOMBRES: tuple[str, ...] = (
    "revistasantiago",
    "puroperiodismo",
    "mensaje",
    "elrancaguino",
    "elobservador",
    "laprensaaustral",
    "ladiscusion",
    "elperiodista",
    "elclarin",
    "fppchile",
    "elregionalista",
    "diarioantofagasta",
    "ojoentinta",
    "revistahiedra",
)


def _strip_html_title(raw: str) -> str:
    return BeautifulSoup(html_lib.unescape(raw or ""), "lxml").get_text(" ", strip=True)


def _extract_body_from_page(page_html: str, fuente: FuenteWP) -> str:
    soup = BeautifulSoup(page_html, "lxml")
    container = None
    for sel in [s.strip() for s in fuente.selector_html.split(",")]:
        container = soup.select_one(sel)
        if container is not None:
            break
    if container is None:
        container = soup.select_one("article") or soup.select_one("main")
    if container is None:
        return ""
    for bad in fuente.quitar_selectores:
        for node in container.select(bad):
            node.decompose()
    return str(container)


def _infer_genre(cat_ids: list[int], fuente: FuenteWP) -> str:
    for cid in cat_ids:
        if cid in fuente.categorias_genero:
            return fuente.categorias_genero[cid]
    return next(iter(fuente.categorias_genero.values()))


async def _get_with_retry(
    client: httpx.AsyncClient,
    url: str,
    params: dict[str, Any] | None = None,
    max_retries: int = 4,
) -> httpx.Response | None:
    delay = 1.0
    for attempt in range(max_retries):
        try:
            resp = await client.get(url, params=params)
            if resp.status_code == 200:
                return resp
            if resp.status_code in (400, 404):
                return None
            if resp.status_code in (429, 500, 502, 503, 504):
                await asyncio.sleep(delay * (attempt + 1))
                delay *= 1.8
                continue
            return None
        except (httpx.TimeoutException, httpx.TransportError):
            await asyncio.sleep(delay * (attempt + 1))
            delay *= 1.8
    return None


def _cargar_ids_existentes(ruta: Path) -> set[str]:
    vistos: set[str] = set()
    if not ruta.exists():
        return vistos
    with ruta.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if "id" in obj:
                    vistos.add(str(obj["id"]))
            except json.JSONDecodeError:
                continue
    return vistos


async def recolectar_ventana(
    client: httpx.AsyncClient,
    fuente: FuenteWP,
    after: str,
    before: str,
    cuota: int,
    vistos: set[str],
    salida_path: Path,
    html_sem: asyncio.Semaphore,
    per_page: int = 50,
) -> dict[str, int]:
    """Recolecta hasta `cuota` posts nuevos en una ventana de fechas."""
    stats = {"descargados": 0, "omitidos_existentes": 0, "omitidos_vacios": 0, "paginas": 0}
    if cuota <= 0:
        return stats

    cats_param = ",".join(str(c) for c in fuente.categorias_genero.keys())
    excl_param = ",".join(str(c) for c in fuente.excluir_categorias)
    fields = "id,date,link,title,categories,author" + ("" if fuente.requiere_html_pagina else ",content")

    page = 1
    while stats["descargados"] < cuota:
        params: dict[str, Any] = {
            "per_page": per_page,
            "page": page,
            "after": after,
            "before": before,
            "categories": cats_param,
            "orderby": "date",
            "order": "desc",
            "_fields": fields,
        }
        if excl_param:
            params["categories_exclude"] = excl_param

        resp = await _get_with_retry(client, f"{fuente.base_api}/posts", params=params)
        if resp is None:
            break
        try:
            posts = resp.json()
        except Exception:
            break
        if not isinstance(posts, list) or not posts:
            break
        stats["paginas"] += 1

        pendientes: list[dict[str, Any]] = []
        for p in posts:
            if stats["descargados"] + len(pendientes) >= cuota:
                break
            pid = f"{fuente.nombre}:{p.get('id')}"
            if pid in vistos:
                stats["omitidos_existentes"] += 1
                continue
            cats = [int(c) for c in (p.get("categories") or []) if isinstance(c, int)]
            if fuente.excluir_categorias and any(c in fuente.excluir_categorias for c in cats):
                continue
            pendientes.append(p)

        async def _procesar_post(p: dict[str, Any]) -> dict[str, Any] | None:
            pid = f"{fuente.nombre}:{p.get('id')}"
            link = p.get("link") or ""
            raw_html = (p.get("content") or {}).get("rendered", "") if not fuente.requiere_html_pagina else ""
            if (not raw_html or len(raw_html) < 250) and link:
                async with html_sem:
                    page_resp = await _get_with_retry(client, link)
                    if page_resp is None:
                        return None
                    raw_html = _extract_body_from_page(page_resp.text, fuente)
            if not raw_html or len(raw_html) < 250:
                return None
            cats = [int(c) for c in (p.get("categories") or []) if isinstance(c, int)]
            return {
                "id": pid,
                "fuente": fuente.nombre,
                "url": link,
                "titulo": _strip_html_title((p.get("title") or {}).get("rendered", "")),
                "fecha": p.get("date") or "",
                "categoria": _infer_genre(cats, fuente),
                "categorias_wp": cats,
                "autor": str(p.get("author") or ""),
                "html": raw_html,
            }

        if pendientes:
            resultados = await asyncio.gather(*(_procesar_post(p) for p in pendientes))
            escritos = []
            for rec in resultados:
                if rec is None:
                    stats["omitidos_vacios"] += 1
                    continue
                if rec["id"] in vistos:
                    continue
                vistos.add(rec["id"])
                escritos.append(rec)
            if escritos:
                with salida_path.open("a", encoding="utf-8") as fh:
                    for rec in escritos:
                        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                stats["descargados"] += len(escritos)

        total_pages = int(resp.headers.get("X-WP-TotalPages", "1") or "1")
        if page >= total_pages:
            break
        page += 1
        await asyncio.sleep(0.15)

    return stats


async def recolectar_fuente(
    fuente: FuenteWP,
    out_dir: Path,
    escala: float = 1.0,
    concurrencia_html: int = 6,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    salida_path = out_dir / f"{fuente.nombre}.jsonl"
    vistos = _cargar_ids_existentes(salida_path)
    objetivo_pre22 = max(1, int(fuente.cuota_pre22 * escala))
    objetivo_2324 = max(0, int(fuente.cuota_2324 * escala))

    # Restar ya descargados del presupuesto total para permitir resume limpio
    ya_tiene = len(vistos)
    restante_pre22 = max(0, objetivo_pre22 - ya_tiene)
    excedente_ya = max(0, ya_tiene - objetivo_pre22)
    restante_2324 = max(0, objetivo_2324 - excedente_ya)

    html_sem = asyncio.Semaphore(concurrencia_html)
    limits = httpx.Limits(max_connections=concurrencia_html + 4, max_keepalive_connections=concurrencia_html)
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(18.0, connect=8.0),
        follow_redirects=True,
        limits=limits,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        st_pre22 = await recolectar_ventana(
            client, fuente, PRE_IA_INICIO, PRE_IA_FIN, restante_pre22, vistos, salida_path, html_sem
        )
        st_2324 = await recolectar_ventana(
            client, fuente, SUPLEMENTO_INICIO, fuente.suplemento_fin, restante_2324, vistos, salida_path, html_sem
        )

    resumen = {
        "fuente": fuente.nombre,
        "total_en_disco": len(vistos),
        "nuevos_pre22": st_pre22["descargados"],
        "nuevos_2324": st_2324["descargados"],
        "omitidos_vacios": st_pre22["omitidos_vacios"] + st_2324["omitidos_vacios"],
    }
    print(
        f"[recolector] {fuente.nombre:15s} | total={resumen['total_en_disco']:5d} "
        f"| +pre22={resumen['nuevos_pre22']:4d} | +23-24={resumen['nuevos_2324']:4d} "
        f"| vacios={resumen['omitidos_vacios']:4d}",
        flush=True,
    )
    return resumen


async def recolectar_todas(
    out_dir: Path,
    fuentes_nombres: list[str] | None = None,
    escala: float = 1.0,
    concurrencia_fuentes: int = 5,
    concurrencia_html: int = 6,
) -> list[dict[str, Any]]:
    seleccion = [
        f for f in FUENTES_CHILE if not fuentes_nombres or f.nombre in fuentes_nombres
    ]
    sem = asyncio.Semaphore(concurrencia_fuentes)

    async def _run(f: FuenteWP) -> dict[str, Any]:
        async with sem:
            return await recolectar_fuente(f, out_dir, escala=escala, concurrencia_html=concurrencia_html)

    return await asyncio.gather(*(_run(f) for f in seleccion))
