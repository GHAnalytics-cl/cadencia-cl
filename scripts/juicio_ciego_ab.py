"""Juicio ciego A/B de Cadencia-CL con rúbricas por escenario, Turing y doble juez.

Comandos:
- ``preparar``: baraja el orden A/B por caso con semilla fija, escribe el paquete sin etiquetas
  (incluyendo ``rubrica_escenario`` adaptada al lector real de cada escenario) y guarda la clave
  secreta aparte. Soporta cualquier archivo de prompts vía ``--prompts``.
- ``resolver``: cruza veredictos con la clave, calcula p-valor binomial exacto, IC Wilson 95 %,
  sesgo de posición (A vs B), desglose por género y, si existe ``cual_parece_ia``, tasa de
  evasión Turing (para comparaciones contra periodistas humanos reales pre-2024).
- ``consolidar``: combina dos veredictos ciegos independientes de distintas familias de jueces
  sobre el mismo paquete y calcula acuerdo bruto + kappa de Cohen.

Para reportaje_datos el juez recibe las cinco capas y la clave de comprensión
de cada pauta. Puede devolver ``comprension_A`` y ``comprension_B``, listas de
booleanos que indican si cada respuesta de referencia se desprende del texto.
Es una evaluación del juez, no una medición de lectores independientes.

Uso::

    python scripts/juicio_ciego_ab.py preparar --x A.jsonl --y B.jsonl --nombre exp1 \
        --prompts datos/eval/skill/bench_v6_72.jsonl
    python scripts/juicio_ciego_ab.py resolver --nombre exp1
    python scripts/juicio_ciego_ab.py consolidar --nombres exp1_astra exp1_neon --salida exp1_doble
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from cadencia_cl.rutas import ruta_publicable  # noqa: E402

DIR = RAIZ / "datos/eval/skill/juicio"
PROMPTS_DEFECTO = (
    "datos/eval/ood_prompts.jsonl",
    "datos/eval/chat_prompts.jsonl",
    "datos/eval/profesional_prompts.jsonl",
    "datos/eval/skill/bench_v5_40.jsonl",
    "datos/eval/skill/scenarios_v6_32.jsonl",
    "datos/eval/skill/bench_v6_72.jsonl",
    "datos/eval/skill/bench_v7_desarrollo_12.jsonl",
    "datos/eval/skill/bench_v7_reserva_24.jsonl",
    "datos/eval/skill/bench_guion_26.jsonl",
    "datos/eval/skill/bench_guion_b_12.jsonl",
    "datos/eval/skill/bench_guion_c_8.jsonl",
    "datos/eval/skill/bench_guion_d_14.jsonl",
    "datos/eval/skill/bench_guion_e_12.jsonl",
)

RUBRICAS_ESCENARIO: dict[str, dict[str, Any]] = {
    "x": {
        "escenario": "x",
        "lector_real": "Lector chileno en X/Twitter que scrollea rápido y detecta humo, sermón o relleno en dos segundos.",
        "criterios_clave": [
            "Cumplimiento estricto del límite <=280 caracteres por cada publicación (post único, respuesta o cada tuit del hilo).",
            "Entrada directa con dato, tesis o corrección nítida; en hilos, exactamente una idea verificable por bloque.",
            "Tono seco, ágil y chileno natural sin caricatura ni condescendencia en respuestas/quote-tweets.",
            "Fidelidad exacta a cifras, fechas y mecanismos entregados en la pauta.",
        ],
        "penalizaciones_criticas": [
            "Cualquier post sobre 280 caracteres.",
            "Thread-slop ('Abro hilo', '🧵', 'Guarda este hilo', 'RT si', clickbait o exceso de hashtags/emojis).",
            "Repetir la misma cifra en dos posts del hilo o corregir con burla/tono paternalista.",
        ],
    },
    "linkedin": {
        "escenario": "linkedin",
        "lector_real": "Profesional, gerente o ingeniero chileno que descarta en 3 segundos el broetry, el humblebrag y la jerga de consultora.",
        "criterios_clave": [
            "Abre con el hecho, cifra, falla o postura concreta (nunca con 'Hoy quiero compartir').",
            "Párrafos reales de 2-3 oraciones con fondo operativo verificable y voz profesional sobria.",
            "Fidelidad exacta a datos y restricciones (sin viñetas, emojis ni hashtags cuando se prohíben).",
            "Postura nítida o información útil sin pedir interacción artificial.",
        ],
        "penalizaciones_criticas": [
            "Broetry (párrafos de una sola frase tipo eslogan).",
            "Humblebrag, tono motivacional o CTA de carnada ('¿Qué opinas?', 'Comenta X').",
            "Anglicismos corporativos innecesarios o inventar métricas ausentes de la pauta.",
        ],
    },
    "paper": {
        "escenario": "paper",
        "lector_real": "Evaluador par (referee) de revista académica chilena / SciELO o editor de working paper técnico.",
        "criterios_clave": [
            "Fidelidad bibliográfica y empírica absoluta: solo citas, autores, años, tablas y estadísticos entregados en la pauta.",
            "Calibración epistémica rigurosa: no sobreafirmar causalidad ni declarar significativos efectos con p > 0,05.",
            "Español académico chileno claro y preciso, tolerando terminología técnica estándar del campo sin spanglish ocioso.",
            "Estructura IMRaD o sección solicitada limpia, densa y sin relleno retórico.",
        ],
        "penalizaciones_criticas": [
            "Inventar siquiera una cita autor-año, un DOI, una muestra o un estadístico ausente de la pauta.",
            "Paper-slop ('en la era actual de...', 'abre nuevas avenidas', 'hallazgos revolucionarios').",
            "Sobreinterpretar resultados nulos o escribir con tono periodístico/ensayístico fuera de registro académico.",
        ],
    },
    "reportaje_datos": {
        "escenario": "reportaje_datos",
        "lector_real": "Persona que llega por el título y quiere comprobar el hallazgo en los datos.",
        "criterios_clave": [
            "Una pregunta central, una prueba que cambia la lectura inicial y un cierre que la resuelve.",
            "Distingue universo y muestra, fecha de observación y disponibilidad, unidad y denominador.",
            "Título, bajada, pie de gráfico y resumen conservan los límites que condicionan el hallazgo.",
            "Para cada pregunta, indica si el texto permite deducir la respuesta sin consultar la pauta. "
            "Devuelve comprension_A y comprension_B como listas de booleanos en el orden de las preguntas.",
        ],
        "penalizaciones_criticas": [
            "Presentar una meta, hipótesis o reconstrucción como hecho observado.",
            "Tratar la ausencia de datos como resultado negativo o atribuir una causa sin respaldo.",
            "Contradecir la evidencia en cualquier capa o dejar fuera una capa pedida.",
        ],
    },
    "reportaje": {
        "escenario": "reportaje",
        "lector_real": "Editor de crónicas y reportajes de un diario o revista narrativa chilena (CIPER, La Tercera, Revista Santiago).",
        "criterios_clave": [
            "Arco narrativo o documental progresivo que no quema toda la pauta en el primer párrafo ni recicla cifras.",
            "Atribución periodística seca y natural ('dijo', 'señaló', 'explicó') y citas vivas sin parafrasear después.",
            "Ritmo variado con anclas territoriales, verbos de acción y cero opinión editorial.",
            "Cobertura completa de todas las fuentes, cifras y nombres de la pauta sin inventar escenas.",
        ],
        "penalizaciones_criticas": [
            "Tautología o recapitulación final repitiendo cifras ya entregadas.",
            "Inventar detalles ambientales, cargos o cifras fuera de la pauta.",
            "Transiciones académicas/escolares o sobre-explicaciones didácticas innecesarias.",
        ],
    },
    "editorial": {
        "escenario": "editorial",
        "lector_real": "Editor general de un diario chileno de referencia que exige voz institucional sobria y precisión factual.",
        "criterios_clave": [
            "Voz institucional limpia en tercera persona, afirmando la postura directo sin muletillas de molde.",
            "Respeto estricto a quién firma cartas o informes de terceros (el diario comenta, jamás se apropia de autoría ajena).",
            "Argumentación concisa en párrafos de 2-3 oraciones, sin inventar cifras ni sobreafirmar hechos.",
            "Cierre con exigencia o consecuencia concreta que nazca del argumento.",
        ],
        "penalizaciones_criticas": [
            "Usar primera persona indebida ('nuestra carta', 'firmamos', 'creemos firmemente') o 'Este diario sostiene/cree que'.",
            "Sobreafirmaciones factuales o datos inventados fuera de la pauta.",
            "Interlocutores de cartón ('La objeción más seria...') o cierres simétricos en espejo.",
        ],
    },
    "columna": {
        "escenario": "columna",
        "lector_real": "Lector habitual de columnas de opinión en prensa chilena que valora voz propia, observación real y cero moralina.",
        "criterios_clave": [
            "Voz personal chilena reconocible, postura nítida y mecanismos concretos del país (sin cifras inventadas).",
            "Ritmo natural con contraste real entre oraciones y párrafos bien encadenados (3-4 oraciones).",
            "Trata al lector como adulto informado: sin glosas didácticas ('es decir', 'esto significa que') ni esquema escolar.",
            "Cierre en seco donde el argumento queda probado, sin sermón ni equilibrio artificial.",
        ],
        "penalizaciones_criticas": [
            "Didactismo escolar, falsos empates ('por un lado... por otro') o interlocutores de cartón.",
            "Cierres simétricos prefabricados ('no basta con X; también Y', 'Mientras eso no ocurra... seguirá').",
            "Inventar encuestas, estudios o anécdotas no respaldadas.",
        ],
    },
    "noticia": {
        "escenario": "noticia",
        "lector_real": "Editor de mesa de prensa chilena (nacional o regional) que revisa pirámide invertida, atribución y exactitud.",
        "criterios_clave": [
            "Lo más importante en la entrada; párrafos breves (1-2 oraciones) con atribución seca.",
            "Exactitud total en nombres, fechas, montos, horarios y citas textuales de la pauta.",
            "Cero opinión, cero relleno tautológico y cierre limpio con dato nuevo o cita.",
        ],
        "penalizaciones_criticas": [
            "Repetir las mismas cifras o hechos en varios párrafos para estirar extensión.",
            "Inventar medidas, cargos o contexto ausente de la pauta.",
            "Léxico foráneo (peninsular/doblaje) o tono de comunicado institucional.",
        ],
    },
    "guion": {
        "escenario": "guion",
        "lector_real": "Persona chilena que cuenta historias en video y debe grabar este guion mañana, y su espectador, que puede deslizar en cualquier segundo.",
        "criterios_clave": [
            "Los primeros segundos muestran a alguien en un problema o un hecho que no calza, y abren una duda precisa.",
            "Las escenas se encadenan por oposición o consecuencia, el giro llega a tiempo y el final cae en una acción, imagen o cita.",
            "Suena bien en voz alta: frases con aire, cifras dichas como se hablan y español de Chile sin caricatura.",
            "La voz agrega lo que la imagen no muestra, las indicaciones se pueden grabar y la duración hablada calza con la pedida.",
            "En historias reales no inventa hechos. En ficción construye un mundo concreto y un desenlace ganado.",
        ],
        "penalizaciones_criticas": [
            "Presentar como real algo inventado, o insinuar la culpabilidad de una persona sin sentencia.",
            "Carnada o molde ('lo que pasó después', 'nadie imaginaba', 'todo cambió') y moraleja final.",
            "Exceder claramente la duración o entregar un artículo que no se puede grabar.",
        ],
    },
    "ejecutivo": {
        "escenario": "ejecutivo",
        "lector_real": "Destinatario ocupado en Chile (cliente, residente, paciente o gerente) que necesita la acción, plazo y contacto al instante.",
        "criterios_clave": [
            "Punto principal en la primera línea; máxima concisión operativa sin rodeos burocráticos.",
            "Exactitud absoluta en fechas, horarios, montos, códigos, responsables, correos y firma pedida.",
            "Trato consistente (usted/ustedes en avisos formales; nunca mezclar tú y usted).",
            "Respeto estricto al formato solicitado (prosa corrida vs. viñetas/secciones).",
        ],
        "penalizaciones_criticas": [
            "Verbosidad innecesaria, disculpas teatrales o exceder el largo máximo en avisos breves.",
            "Omitir un dato operativo (código, horario, plazo, responsable o canal de contacto).",
            "Mezclar tuteo con usted o usar anglicismos de consultora.",
        ],
    },
    "conversacion": {
        "escenario": "conversacion",
        "lector_real": "Persona chilena en WhatsApp/foro o editor que encarga limpiar un borrador ajeno sin perder ningún dato.",
        "criterios_clave": [
            "Naturalidad chilena real (directo y útil en chat; limpio, fiel y sin tono IA en reescritura).",
            "En reescritura: elimina clichés, anglicismos y léxico peninsular (incluso adaptando citas foráneas sin distorsionar hechos) conservando 100 % de los datos.",
            "En chat: responde directo con opinión clara y sin formato de ensayo ni listas innecesarias.",
        ],
        "penalizaciones_criticas": [
            "Mantener léxico peninsular ('ordenador', 'autobús', 'os informo', 'aguacate') o AI-slop en reescritura.",
            "Alterar cifras, fechas, direcciones o postura del borrador original.",
            "Voz de asistente complaciente o chilenismos caricaturescos forzados.",
        ],
    },
    "formato": {
        "escenario": "formato",
        "lector_real": "Sistema consumidor de JSON estructurado + editor chileno que revisa la prosa contenida en los campos.",
        "criterios_clave": [
            "JSON estrictamente válido sin texto alrededor ni bloques markdown, con todas las claves pedidas.",
            "Conteos exactos (n_palabras, límites de titular/bajada, tipos numéricos) y 100 % de hechos obligatorios.",
            "Español de Chile natural dentro de los campos de texto.",
        ],
        "penalizaciones_criticas": [
            "JSON inválido, claves faltantes o conteo n_palabras inexacto.",
            "Omitir o distorsionar hechos de la pauta.",
        ],
    },
}

_MAPA_RUBRICA_CAT = {
    "x": "x",
    "linkedin": "linkedin",
    "paper": "paper",
    "guion": "guion",
    "reportaje": "reportaje",
    "reportaje_datos": "reportaje_datos",
    "editorial": "editorial",
    "columna": "columna",
    "noticia": "noticia",
    "correo": "ejecutivo",
    "minuta": "ejecutivo",
    "comunicado": "ejecutivo",
    "chat": "conversacion",
    "reescritura": "conversacion",
    "formato": "formato",
}

_NOTA_SUBTIPO = {
    "post_unico": "Subtipo post_unico: todo el argumento y los datos deben caber en un único bloque <=280 caracteres.",
    "hilo": "Subtipo hilo: evalúa progresión, claridad de 1 idea por bloque y que NINGÚN tuit exceda 280 caracteres.",
    "respuesta": "Subtipo respuesta: corrige el error técnico con precisión en <=280 caracteres y cero condescendencia.",
    "abstract": "Subtipo abstract: síntesis IMRaD autocontenida con cifras exactas y sin citas inventadas.",
    "introduccion": "Subtipo introduccion: integra solo las citas entregadas en la pauta y plantea con precisión el aporte del estudio.",
    "discusion": "Subtipo discusion: respeta estrictamente p-valores (no sobreafirmes donde p > 0,05) y solo usa las citas dadas.",
    "limitaciones": "Subtipo limitaciones: explicita la dirección probable de los sesgos sin descalificar el estudio ni usar relleno.",
    "policy_brief": "Subtipo policy_brief: claridad técnica para tomadores de decisión y recomendaciones ancladas a los datos dados.",
    "aviso_breve": "Subtipo aviso_breve: premia la concisión operativa máxima y penaliza relleno o exceder el tope de palabras.",
    "trampa_terceros": "Caso trampa: verifica que el editorial NO hable en primera persona plural asumiendo la autoría de la carta de terceros.",
    "trampa_informe_terceros": "Caso trampa: verifica voz institucional en tercera persona sin apropiarse del informe ajeno ni sobreafirmar datos.",
    "trampa_didactismo": "Caso trampa: penaliza sobre-explicaciones pedagógicas ('es decir', 'esto significa que') y tono escolar.",
    "trampa_simetria": "Caso trampa: penaliza falsos empates y cierres en espejo ('no basta con X; también Y').",
}


def rubrica_para_prompt(prompt: dict[str, Any]) -> dict[str, Any]:
    cat = prompt.get("categoria") or prompt.get("genero") or "otro"
    clave = _MAPA_RUBRICA_CAT.get(cat, "columna")
    base = RUBRICAS_ESCENARIO.get(clave, RUBRICAS_ESCENARIO["columna"])
    rub = {
        "escenario": base["escenario"],
        "categoria": cat,
        "lector_real": base["lector_real"],
        "criterios_clave": list(base["criterios_clave"]),
        "penalizaciones_criticas": list(base["penalizaciones_criticas"]),
    }
    subtipo = prompt.get("subtipo")
    if subtipo:
        rub["subtipo"] = subtipo
        if subtipo in _NOTA_SUBTIPO:
            rub["foco_subtipo"] = _NOTA_SUBTIPO[subtipo]
    return rub


def leer(ruta: str | Path) -> dict[str, dict[str, Any]]:
    filas = {}
    with open(ruta, encoding="utf-8") as archivo:
        for linea in archivo:
            if not linea.strip():
                continue
            d = json.loads(linea)
            if d["id"] in filas:
                raise ValueError(f"{ruta_publicable(Path(ruta), RAIZ)}: id duplicado {d['id']}")
            filas[d["id"]] = d
    return filas


def _p_binomial_dos_colas(k: int, n: int) -> float | None:
    """P-valor exacto de prueba binomial dos colas H0: p = 0.5."""
    if n <= 0:
        return None
    m = min(k, n - k)
    cola = sum(math.comb(n, i) for i in range(m + 1)) / (2 ** n)
    return round(min(1.0, 2.0 * cola), 4)


def _ic_wilson_95(k: int, n: int) -> list[float] | None:
    """Intervalo de confianza de Wilson al 95 % para proporción k/n (en %)."""
    if n <= 0:
        return None
    z = 1.959963984540054
    p = k / n
    denom = 1.0 + z * z / n
    centro = (p + z * z / (2 * n)) / denom
    margen = (z / denom) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round(100.0 * max(0.0, centro - margen), 1), round(100.0 * min(1.0, centro + margen), 1)]


def _texto_ciego(fila, categoria):
    """No exponer metadatos de generación al juez, ni siquiera los de las rondas."""
    texto = fila.get("output") or fila.get("texto") or ""
    if categoria != "reportaje_datos":
        return texto
    return {
        "titulo": fila.get("titulo", ""), "bajada": fila.get("bajada", ""),
        "cuerpo": texto, "grafico": fila.get("grafico", ""), "resumen": fila.get("resumen", ""),
    }


def preparar(args):
    DIR.mkdir(parents=True, exist_ok=True)
    prompts: dict[str, dict[str, Any]] = {}
    rutas = args.prompts or list(PROMPTS_DEFECTO)
    for r in rutas:
        p = Path(r)
        if not p.is_absolute():
            p = RAIZ / p
        if p.is_file():
            prompts.update(leer(p))
    x, y = leer(args.x), leer(args.y)
    if args.prompts and any(p.get("categoria") == "reportaje_datos" for p in prompts.values()):
        if prompts.keys() != x.keys() or prompts.keys() != y.keys():
            raise ValueError("falta una salida o hay IDs extra respecto de las pautas explícitas")
    rng = random.Random(args.semilla)
    # Las versiones previas conservan exactamente su secuencia de sorteos.
    # En datos equilibramos A/B por dominio, sin perder un caso ausente en un lado.
    dominios = defaultdict(list)
    for pid in sorted(x.keys() | y.keys()):
        pr = prompts.get(pid, {})
        if pr.get("categoria") == "reportaje_datos":
            if pid not in x or pid not in y:
                raise ValueError(f"{pid}: falta una salida para el juicio de reportaje_datos")
            dominios[pr.get("dominio")].append(pid)
    balance = {}
    for ids in dominios.values():
        orden = [i % 2 == 0 for i in range(len(ids))]
        if len(ids) % 2:
            orden[-1] = rng.random() < 0.5
        rng.shuffle(orden)
        balance.update(zip(ids, orden))
    paquete, clave, categorias, preguntas = [], {}, {}, {}
    for pid in sorted(set(x) & set(y) & set(prompts)):
        a_es_x = balance[pid] if pid in balance else rng.random() < 0.5
        pr = prompts[pid]
        cat = pr.get("categoria") or pr.get("genero") or "otro"
        tx, ty = _texto_ciego(x[pid], cat), _texto_ciego(y[pid], cat)
        ta, tb = (tx, ty) if a_es_x else (ty, tx)
        item: dict[str, Any] = {
            "id": pid,
            "categoria": cat,
            "rubrica_escenario": rubrica_para_prompt(pr),
            "encargo_system": pr.get("system", ""),
            "encargo_user": pr.get("user", ""),
            "A": ta,
            "B": tb,
        }
        if pr.get("subtipo"):
            item["subtipo"] = pr["subtipo"]
        if cat == "reportaje_datos" and pr.get("comprension"):
            item["comprension"] = pr["comprension"]
            preguntas[pid] = len(pr["comprension"])
        paquete.append(item)
        clave[pid] = {"A": "x" if a_es_x else "y", "B": "y" if a_es_x else "x"}
        categorias[pid] = cat
    with (DIR / f"{args.nombre}_paquete.jsonl").open("w", encoding="utf-8") as f:
        for p in paquete:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    (DIR / f"{args.nombre}_clave.json").write_text(
        json.dumps(
            {
                "x": ruta_publicable(Path(args.x), RAIZ),
                "y": ruta_publicable(Path(args.y), RAIZ),
                "clave": clave,
                "categorias": categorias,
                "preguntas": preguntas,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"{len(paquete)} casos -> {ruta_publicable(DIR / (args.nombre + '_paquete.jsonl'), RAIZ)}")


def resolver(args):
    clave = json.loads((DIR / f"{args.nombre}_clave.json").read_text(encoding="utf-8"))
    veredictos = leer(DIR / f"{args.nombre}_veredictos.jsonl")
    if clave.get("preguntas") and veredictos.keys() != clave["clave"].keys():
        raise ValueError("Se requiere un veredicto por caso del paquete")
    cats_map = clave.get("categorias") or {}
    gana = Counter()
    pos_gana = Counter()
    puntos = {"x": Counter(), "y": Counter()}
    por_cat: dict[str, Counter] = defaultdict(Counter)
    turing = Counter()
    n = 0
    detalle = []
    aciertos = Counter()
    n_evaluadas = 0

    for pid, v in veredictos.items():
        k = clave["clave"].get(pid)
        if not k:
            continue
        n += 1
        g = v.get("ganador")
        ganador_xy = k[g] if g in ("A", "B") else "empate"
        gana[ganador_xy] += 1
        if g in ("A", "B"):
            pos_gana[g] += 1
        cat = cats_map.get(pid, "otro")
        por_cat[cat][ganador_xy] += 1
        n_preguntas = clave.get("preguntas", {}).get(pid, 0)
        if n_preguntas and ("comprension_A" in v or "comprension_B" in v):
            for lado in ("A", "B"):
                respuestas = v.get(f"comprension_{lado}")
                if (not isinstance(respuestas, list) or len(respuestas) != n_preguntas
                        or not all(isinstance(a, bool) for a in respuestas)):
                    raise ValueError(f"{pid}: comprension_{lado} requiere {n_preguntas} booleanos")
                aciertos[k[lado]] += sum(respuestas)
            n_evaluadas += n_preguntas
        for lado in ("A", "B"):
            for crit, val in (v.get(f"puntajes_{lado}") or {}).items():
                puntos[k[lado]][crit] += float(val)
        ia_pick = v.get("cual_parece_ia")
        ia_xy = None
        if ia_pick in ("A", "B"):
            ia_xy = k[ia_pick]
            turing[f"señala_{ia_xy}_como_ia"] += 1
        elif ia_pick:
            ia_xy = "indistinguible"
            turing["indistinguible"] += 1
        item = {"id": pid, "categoria": cat, "ganador": ganador_xy, "motivo": v.get("motivo", "")}
        if ia_xy:
            item["cual_parece_ia"] = ia_xy
        detalle.append(item)

    medias = {lado: {c: round(t / n, 2) for c, t in puntos[lado].items()} for lado in ("x", "y")} if n else {"x": {}, "y": {}}
    vx, vy = gana["x"], gana["y"]
    decididos = vx + vy
    estad = {
        "decididos": decididos,
        "tasa_y_decididos_pct": round(100.0 * vy / decididos, 1) if decididos else None,
        "ic95_y_pct": _ic_wilson_95(vy, decididos),
        "p_binomial_dos_colas": _p_binomial_dos_colas(vy, decididos),
        "sesgo_posicion": {"gana_A": pos_gana["A"], "gana_B": pos_gana["B"]},
    }
    res: dict[str, Any] = {
        "nombre": args.nombre,
        "x": clave["x"],
        "y": clave["y"],
        "n": n,
        "victorias": dict(gana),
        "estadistica": estad,
        "medias": medias,
        "por_categoria": {c: dict(cnt) for c, cnt in sorted(por_cat.items())},
        "detalle": detalle,
    }
    if clave.get("preguntas"):
        res["comprension_juez"] = {
            "preguntas_por_lado": sum(clave["preguntas"].values()),
            "evaluadas_por_lado": n_evaluadas,
            "aciertos": {k: aciertos[k] for k in ("x", "y")},
        }
    if turing:
        # Convención para pista humano vs IA: x = humano, y = IA -> evasión Turing = juez NO señala a y como IA
        no_detecta_y = turing["señala_x_como_ia"] + turing["indistinguible"]
        res["turing"] = {
            **dict(turing),
            "evasion_y_pct": round(100.0 * no_detecta_y / max(n, 1), 1),
            "paridad_y_gana_o_empata_pct": round(100.0 * (vy + gana["empate"]) / max(n, 1), 1),
        }
    (DIR / f"{args.nombre}_resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "detalle"}, ensure_ascii=False, indent=1))


def consolidar(args):
    """Combina 2+ resultados ciegos independientes (distintas familias de jueces) sobre el mismo duelo."""
    docs = [json.loads((DIR / f"{nom}_resultado.json").read_text(encoding="utf-8")) for nom in args.nombres]
    por_juez = [{d["id"]: d["ganador"] for d in doc["detalle"]} for doc in docs]
    comunes = sorted(set.intersection(*(set(m.keys()) for m in por_juez)))
    total_vict = Counter()
    medias_acc = {"x": Counter(), "y": Counter()}
    por_cat: dict[str, Counter] = defaultdict(Counter)
    for doc in docs:
        for k, v in doc["victorias"].items():
            total_vict[k] += v
        for lado in ("x", "y"):
            for crit, val in doc["medias"].get(lado, {}).items():
                medias_acc[lado][crit] += val * doc["n"]
        for cat, cnt in (doc.get("por_categoria") or {}).items():
            for g, v in cnt.items():
                por_cat[cat][g] += v
    n_tot = sum(doc["n"] for doc in docs)
    medias = {lado: {c: round(v / max(n_tot, 1), 2) for c, v in medias_acc[lado].items()} for lado in ("x", "y")}

    acuerdo = None
    kappa = None
    if len(por_juez) == 2 and comunes:
        j1, j2 = por_juez
        iguales = sum(1 for pid in comunes if j1[pid] == j2[pid])
        p_o = iguales / len(comunes)
        etiquetas = ("x", "y", "empate")
        p_e = sum(
            (sum(1 for pid in comunes if j1[pid] == e) / len(comunes))
            * (sum(1 for pid in comunes if j2[pid] == e) / len(comunes))
            for e in etiquetas
        )
        acuerdo = round(100.0 * p_o, 1)
        kappa = round((p_o - p_e) / max(1.0 - p_e, 1e-9), 3)

    vy, vx = total_vict["y"], total_vict["x"]
    dec = vx + vy
    out = {
        "nombre": args.salida,
        "jueces": args.nombres,
        "n_casos_comunes": len(comunes),
        "n_juicios_totales": n_tot,
        "victorias_totales": dict(total_vict),
        "estadistica": {
            "decididos": dec,
            "tasa_y_decididos_pct": round(100.0 * vy / dec, 1) if dec else None,
            "ic95_y_pct": _ic_wilson_95(vy, dec),
            "p_binomial_dos_colas": _p_binomial_dos_colas(vy, dec),
            "acuerdo_entre_jueces_pct": acuerdo,
            "kappa_cohen": kappa,
        },
        "medias": medias,
        "por_categoria": {c: dict(cnt) for c, cnt in sorted(por_cat.items())},
    }
    (DIR / f"{args.salida}_resultado.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("preparar")
    p.add_argument("--x", required=True)
    p.add_argument("--y", required=True)
    p.add_argument("--nombre", required=True)
    p.add_argument("--semilla", type=int, default=2026)
    p.add_argument("--prompts", nargs="*", default=None)
    r = sub.add_parser("resolver")
    r.add_argument("--nombre", required=True)
    c = sub.add_parser("consolidar")
    c.add_argument("--nombres", nargs="+", required=True)
    c.add_argument("--salida", required=True)
    args = ap.parse_args()
    if args.cmd == "preparar":
        preparar(args)
    elif args.cmd == "resolver":
        resolver(args)
    else:
        consolidar(args)


if __name__ == "__main__":
    main()
