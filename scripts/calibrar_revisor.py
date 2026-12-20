"""Calibra la firma estadística del revisor de la Skill (``revisar.py``).

1. Léxico: log-odds con prior de Dirichlet informativo (Monroe et al., 2008) entre
   prosa humana chilena pre-2022 y textos de LLM escritos sobre las MISMAS pautas
   (``datos/calibracion/ia/train_*.jsonl``), así el tema queda controlado.
2. Modelo: regresión logística L2 sobre rasgos estandarizados contra la distribución
   humana (z = (x - media_humana) / desv_humana), con clases balanceadas.
3. Escribe el bloque ``CALIBRACION`` dentro de ``revisar.py`` y un reporte de
   validación (AUC y tasas de aprobación por fuente) sobre datos retenidos.

Uso::

    uv run python scripts/calibrar_revisor.py [--escribir]
"""

from __future__ import annotations

import argparse
import glob
import importlib.util
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]

# Palabras funcionales: discriminan (la IA usa más «una», «sin», «cuando») pero no dan un consejo
# accionable y son fáciles de trampear, así que quedan fuera del léxico. El estilo sintáctico lo
# capturan los demás rasgos.
FUNCIONALES = frozenset("""
a al ante bajo con contra de del desde durante en entre hacia hasta mediante para por segun sin sobre tras
el la los las lo un una unos unas y e o u ni que pero sino aunque porque pues como cuando donde mientras si
este esta estos estas ese esa esos esas aquel aquella esto eso ello cual cuales quien quienes cuyo cuya
su sus mi mis tu tus nuestro nuestra nuestros nuestras se me te le les nos yo tu el ella ellos ellas usted ustedes
es son fue fueron era eran ser sido sera han ha hay habia haber esta estan estaba estar tiene tienen tener
muy mas menos tan tanto ya aun todavia tambien ademas asi solo bien mal casi siempre nunca luego entonces
todo toda todos todas otro otra otros otras mismo misma mismos mismas cada cualquier algun alguno alguna algunos
algunas varios varias mucho mucha muchos muchas poco poca pocos pocas parte vez veces no si
""".split())
# Palabras temáticas o de coyuntura (p. ej. pandemia/elecciones 2021-2022 o sustantivos de
# materia legítima): no son tics de estilo y filtran sesgo temático del corpus de calibración.
TEMATICAS = frozenset("""
vacuna vacunas pandemia covid virus contagios cuarentena
eleccion elecciones candidato candidatos candidata candidatas presidente presidenta presidencial
constitucion constitucional convencion plebiscito congreso senado diputados parlamento voto votos
politica politico politicos politicas gobierno estado pais paises nacion nacional
chilena chileno chilenas chilenos chile santiago
crisis economia economico economica economicos reforma reformas ley leyes proyecto proyectos
salud educacion vivienda trabajo empleo seguridad delincuencia migracion pensiones
empresa empresas mercado mercados banco industria sector sectores
personas persona gente mujeres hombres familias familia jovenes niños adultos
abogado abogada director directora ministro ministra alcalde alcaldesa
encuesta encuestas libro libros medio medios prensa diario diarios
año años mes meses dia dias semana semanas decada decadas tiempo siglo
""".split())
# Muletillas vagas o palabras genéricas que aparecían pro-humano en log-odds pero son
# explotables vía Goodhart stuffing («importante», «tema», «cierto», «situación», etc.).
MULETILLAS_VAGAS = frozenset("""
importante importantes tema temas completamente cierto cierta ciertos ciertas
situacion situaciones efectos efecto hacer tenemos hemos cosas cosa gran manera
bastante hace haciendo hecho tal mejor mejores ver decir poner ido haya podran
the and of for with this that
""".split())
RUTA_REVISOR = RAIZ / "skills/escritura-chilena-humana/scripts/revisar.py"


def cargar_revisor():
    spec = importlib.util.spec_from_file_location("revisar", RUTA_REVISOR)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def leer_jsonl(ruta):
    with open(ruta, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def limpiar_humano(t: str) -> str:
    """Quita artefactos del scraping (no de la escritura humana): párrafos u oraciones duplicadas
    (bajada repetida en el cuerpo), líneas finales sin puntuación (créditos, "Para saber más:") y
    marcas como "4 min de lectura"."""
    t = re.sub(r"^\(…\)\s*,?\s*", "", t.strip())
    t = re.sub(r"\b\d+ min(?:utos)? de lectura\b", "", t)
    parrafos, vistos = [], set()
    for par in re.split(r"\n\s*\n", t):
        clave = re.sub(r"\W+", " ", par.lower()).strip()
        if not clave or clave in vistos:
            continue
        vistos.add(clave)
        parrafos.append(par.strip())
    while parrafos and parrafos[-1][-1:] not in ".!?…»\"”)":
        parrafos.pop()
    # Oraciones repetidas dentro del texto (lead duplicado en el primer párrafo)
    salida, vistas = [], set()
    for par in parrafos:
        oraciones = re.split(r"(?<=[.!?])\s+", par)
        nuevas = []
        for o in oraciones:
            k = re.sub(r"\W+", " ", o.lower()).strip()
            ws = k.split()
            gramas = {" ".join(ws[i:i + 12]) for i in range(max(0, len(ws) - 11))}
            if (len(ws) >= 6 and k in vistas) or (gramas & vistas):
                continue
            vistas.add(k)
            vistas.update(gramas)
            nuevas.append(o)
        if nuevas:
            salida.append(" ".join(nuevas))
    return "\n\n".join(salida)


def textos_humanos(ruta):
    return [limpiar_humano(r["texto"]) for r in leer_jsonl(ruta) if len(r["texto"].split()) >= 120]


def textos_ia(patron, raiz=RAIZ):
    salida = []
    for ruta in sorted(glob.glob(str(raiz / patron))):
        for r in leer_jsonl(ruta):
            t = r.get("texto") or r.get("output") or ""
            if len(t.split()) >= 120:
                salida.append((r.get("modelo") or Path(ruta).parent.name, t))
    return salida


# --------------------------------------------------------------------------- léxico

def log_odds(docs_a, docs_b, rv, min_docs=10, alpha0=500.0):
    """z-scores de log-odds (a = IA positivo) con prior informativo y filtro por frecuencia de documento."""
    ca, cb, df_a, df_b = Counter(), Counter(), Counter(), Counter()
    for d in docs_a:
        toks = rv._tokens_lexico(rv.plegar(d))
        ca.update(toks)
        df_a.update(set(toks))
    for d in docs_b:
        toks = rv._tokens_lexico(rv.plegar(d))
        cb.update(toks)
        df_b.update(set(toks))
    total = ca + cb
    n_tot = sum(total.values())
    na, nb = sum(ca.values()), sum(cb.values())
    z = {}
    for w, c in total.items():
        if df_a[w] + df_b[w] < min_docs or len(w) < 3:
            continue
        a_w = alpha0 * c / n_tot
        la = math.log((ca[w] + a_w) / (na + alpha0 - ca[w] - a_w))
        lb = math.log((cb[w] + a_w) / (nb + alpha0 - cb[w] - a_w))
        var = 1.0 / (ca[w] + a_w) + 1.0 / (cb[w] + a_w)
        z[w] = (la - lb) / math.sqrt(var)
    return z


# --------------------------------------------------------------------------- logística

def ajustar_logistica(X, y, l2=1.0, iters=400):
    n, d = X.shape
    w = np.zeros(d)
    b = 0.0
    pesos = np.where(y == 1, 0.5 / y.mean(), 0.5 / (1 - y.mean()))
    for _ in range(iters):
        z = X @ w + b
        p = 1 / (1 + np.exp(-z))
        g = p - y
        gw = X.T @ (pesos * g) / n + l2 * w / n
        gb = np.sum(pesos * g) / n
        s = pesos * p * (1 - p)
        H = (X.T * s) @ X / n + np.eye(d) * l2 / n
        Hb = np.sum(s) / n
        w -= np.linalg.solve(H, gw)
        b -= gb / max(Hb, 1e-6)
    return w, b


def auc(pos, neg):
    """AUC = P(score humano > score IA)."""
    pos, neg = np.asarray(pos), np.asarray(neg)
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    todos = np.concatenate([pos, neg])
    rangos = todos.argsort().argsort() + 1
    return (rangos[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--escribir", action="store_true")
    ap.add_argument("--datos-raiz", type=Path, default=RAIZ, help="raíz donde vive datos/ (útil desde worktrees)")
    ap.add_argument("--l2", type=float, default=0.8)
    ap.add_argument("--lexico-max", type=int, default=400)
    ap.add_argument("--excluir", default="primera_persona_100,cv_parrafo,ratio_accion_copula,anclas_100", help="rasgos a excluir, separados por coma")
    args = ap.parse_args()
    datos_raiz = args.datos_raiz.resolve()

    rv = cargar_revisor()
    rv.CALIBRACION = {"version": "tmp", "intercepto": 0.0, "rasgos": {}, "lexico": {}, "patrones": {}, "umbral_aprobado": 75}

    hum_train = textos_humanos(datos_raiz / "datos/limpio/valid.jsonl")
    hum_test = textos_humanos(datos_raiz / "datos/limpio/test.jsonl")
    ia_train = textos_ia("datos/calibracion/ia/train_*.jsonl", raiz=datos_raiz)
    ia_test = textos_ia("datos/calibracion/ia/test_*.jsonl", raiz=datos_raiz)
    print(f"humano train {len(hum_train)} test {len(hum_test)} · IA train {len(ia_train)} test {len(ia_test)}")

    # Léxico sobre la mitad del train (para no sobreajustar el peso del rasgo léxico).
    rng = random.Random(13)
    idx_h = list(range(len(hum_train)))
    idx_a = list(range(len(ia_train)))
    rng.shuffle(idx_h)
    rng.shuffle(idx_a)
    # Léxico con pares emparejados (mismo brief): humano original vs texto IA, mitad A del train.
    filas_ia = []
    for ruta in sorted(glob.glob(str(datos_raiz / "datos/calibracion/ia/train_*.jsonl"))):
        filas_ia += [r for r in leer_jsonl(ruta) if len(r["texto"].split()) >= 120]
    ids_brief = sorted({r["id"] for r in filas_ia})
    rng_b = random.Random(5)
    rng_b.shuffle(ids_brief)
    mitad_lex = set(ids_brief[: len(ids_brief) // 2])
    lex_a = [r["texto"] for r in filas_ia if r["id"] in mitad_lex]
    lex_h = list({r["id"]: limpiar_humano(r["humano"]) for r in filas_ia if r["id"] in mitad_lex}.values())
    z = log_odds(lex_a, lex_h, rv, min_docs=8)
    # Fuera nombres propios, funcionales y palabras temáticas de coyuntura.
    mayus, total_w = Counter(), Counter()
    for t in lex_a + lex_h:
        for w in re.findall(r"[^\W\d_]+", t):
            k = rv.plegar(w)
            total_w[k] += 1
            if w[0].isupper():
                mayus[k] += 1
    z = {w: v for w, v in z.items() if mayus[w] <= 0.5 * total_w[w] and w not in FUNCIONALES and w not in TEMATICAS and w not in MULETILLAS_VAGAS}
    print(f"léxico: {len(lex_a)} textos IA vs {len(lex_h)} humanos emparejados")
    candidatos = sorted(((w, s) for w, s in z.items() if abs(s) >= 3.0), key=lambda t: -abs(t[1]))[: args.lexico_max]
    lexico = {w: round(max(-3.0, min(3.0, s / 3.0)), 3) for w, s in candidatos}
    print(f"léxico: {len(lexico)} palabras · top IA:", [w for w, s in candidatos if s > 0][:40])
    print("top humano:", [w for w, s in candidatos if s < 0][:40])
    rv.CALIBRACION["lexico"] = lexico

    # Patrones que aparecieron al aplicar la Skill (juicio ciego): raros en humanos y en IA sin Skill.
    INDUCIDOS_POR_SKILL = {
        "a_mi_juicio", "falsa_disyuntiva", "linkedin_slop", "cierre_seguira_siendo",
        "este_diario_anunciado", "objecion_molde", "cierre_mientras_seguira",
        "eco_consigna", "debe_dejar_de_ser", "en_la_misma_linea",
    }
    # Factores por patrón del catálogo: lift = tasa de documentos con el patrón en IA / en humanos.
    def tasas(textos):
        c = Counter()
        for t in textos:
            pl = rv.plegar(rv.enmascarar_citas(t))
            for pid, _cat, _w, rx, _a in rv._COMP_CATALOGO:
                if rx.search(pl):
                    c[pid] += 1
        return c

    ia_patrones = [t for _, t in ia_train]
    for nombre in ("base-qwen35-9b", "base-9b-2k", "base-qwen3-8b"):
        for ruta in glob.glob(str(datos_raiz / f"datos/eval/generaciones/{nombre}/test_outputs.jsonl")):
            ia_patrones += [r.get("output", "") for r in leer_jsonl(ruta) if len(r.get("output", "").split()) >= 120]
    th, ta = tasas(hum_train), tasas(ia_patrones)
    ia_train_n = len(ia_patrones)
    patrones = {}
    print("\npatrón                       hum%    ia%   lift  factor")
    for pid, _cat, _w, _rx, _a in rv._COMP_CATALOGO:
        rh, ra = th[pid] / len(hum_train), ta[pid] / ia_train_n
        lift = (ra + 0.005) / (rh + 0.005)
        if th[pid] + ta[pid] < 8:
            factor = 1.0  # evidencia insuficiente: se mantiene el peso editorial
        else:
            factor = round(max(0.25, min(1.5, math.log2(lift) / 2)) if lift > 1 else 0.25, 2)
        if pid in INDUCIDOS_POR_SKILL and rh < 0.03:
            factor = 1.0  # tic que la propia Skill induce en modelos fuertes; el corpus base no lo ve
        patrones[pid] = factor
        print(f"  {pid:26s} {100*rh:6.1f} {100*ra:6.1f} {lift:6.2f} {factor:6.2f}")
    rv.CALIBRACION["patrones"] = patrones

    excluir = set(filter(None, args.excluir.split(",")))
    nombres = [k for k in rv.extraer_rasgos("Hola. Esto es una prueba.").keys() if k not in excluir]

    def matriz(textos):
        filas_r = [rv.extraer_rasgos(t) for t in textos]
        return np.array([[r[k] for k in nombres] for r in filas_r])

    fit_h = hum_train
    fit_a = [r["texto"] for r in filas_ia if r["id"] not in mitad_lex]
    Xh, Xa = matriz(fit_h), matriz(fit_a)
    mu = Xh.mean(0)
    sd = Xh.std(0) + 1e-9
    X = np.vstack([(Xh - mu) / sd, (Xa - mu) / sd])
    X = np.clip(X, -4, 4)
    y = np.concatenate([np.ones(len(Xh)), np.zeros(len(Xa))])

    # Diagnóstico univariado
    print("\nrasgo                    AUC_univ   media_h   media_ia")
    for j, k in enumerate(nombres):
        a = auc(Xh[:, j], Xa[:, j])
        print(f"  {k:22s} {a:6.3f} {mu[j]:9.3f} {Xa[:, j].mean():9.3f}")

    w, b = ajustar_logistica(X, y, l2=args.l2)
    p10 = np.percentile(Xh, 10, axis=0)
    p90 = np.percentile(Xh, 90, axis=0)
    rasgos = {}
    for j, k in enumerate(nombres):
        rasgos[k] = {"media": round(float(mu[j]), 4), "desv": round(float(sd[j]), 4), "peso": round(float(w[j]), 4),
                     "p10": round(float(p10[j]), 3), "p90": round(float(p90[j]), 3)}
    print("\npesos:", {k: v["peso"] for k, v in sorted(rasgos.items(), key=lambda t: -abs(t[1]["peso"]))})

    rv.CALIBRACION.update({"version": "cl-2026-12-v5", "intercepto": round(float(b), 4), "rasgos": rasgos})

    # Validación con el revisor completo (nota final, sin restricciones de largo).
    def notas(textos):
        return [rv.revisar(t) for t in textos]

    res_h_test = notas(hum_test)
    res_h_train = notas(fit_h)
    por_fuente = defaultdict(list)
    for m, t in ia_test:
        por_fuente["test:" + m].append(t)
    for m, t in ia_train:
        por_fuente["train:" + m].append(t)
    for ruta in sorted(glob.glob(str(datos_raiz / "datos/eval/generaciones/*/*.jsonl"))):
        if "auditoria" in ruta:
            continue
        nombre = Path(ruta).parent.name
        for r in leer_jsonl(ruta):
            t = r.get("output") or r.get("texto") or ""
            if len(t.split()) >= 120 and not t.lstrip().startswith("{"):
                por_fuente["gen:" + nombre].append(t)

    nh = [r["nota"] for r in res_h_test]
    ph = [r["prob_humano"] for r in res_h_test]
    # Umbral: percentil 10 de las notas humanas retenidas, redondeado hacia abajo a múltiplo de 5.
    umbral = int(max(60, min(85, 5 * math.floor(np.percentile(nh, 10) / 5))))
    rv.CALIBRACION["umbral_aprobado"] = umbral
    print(f"\nUMBRAL elegido = {umbral}")

    def resumen(nombre, res):
        n = [r["nota"] for r in res]
        p = [r["prob_humano"] for r in res]
        ap = sum(1 for r in res if r["nota"] >= umbral and not r["bloqueantes"]) / max(len(res), 1)
        return {"fuente": nombre, "n": len(res), "nota_media": round(float(np.mean(n)), 1),
                "nota_p50": round(float(np.median(n)), 1), "prob_humano": round(float(np.mean(p)), 3),
                "aprobados_pct": round(100 * ap, 1),
                "auc_vs_humano_test": round(float(auc(ph, p)), 3)}

    filas = [resumen("HUMANO test (limpio/test)", res_h_test), resumen("HUMANO fit (limpio/valid)", res_h_train)]
    for fuente, textos in sorted(por_fuente.items()):
        filas.append(resumen(fuente, notas(textos)))
    print(f"\n{'fuente':42s} {'n':>4s} {'nota':>6s} {'p50':>6s} {'p_hum':>6s} {'aprob%':>7s} {'AUC':>6s}")
    for f in filas:
        print(f"{f['fuente']:42s} {f['n']:4d} {f['nota_media']:6.1f} {f['nota_p50']:6.1f} {f['prob_humano']:6.3f} "
              f"{f['aprobados_pct']:7.1f} {f['auc_vs_humano_test']:6.3f}")

    # Bloqueantes en humanos (falsos positivos de reglas duras)
    bl = Counter(b["tipo"] for r in res_h_test for b in r["bloqueantes"])
    print("\nbloqueantes en humanos test:", dict(bl))
    cats = Counter(p["tipo"] for r in res_h_test for p in r["problemas"])
    print("problemas frecuentes en humanos test:", cats.most_common(15))

    reporte = {"calibracion": rv.CALIBRACION["version"], "umbral": umbral, "filas": filas,
               "bloqueantes_humanos": dict(bl), "problemas_humanos": cats.most_common(30)}
    (RAIZ / "docs/revisor-calibracion.json").write_text(json.dumps(reporte, ensure_ascii=False, indent=1), encoding="utf-8")

    if args.escribir:
        fuente = RUTA_REVISOR.read_text(encoding="utf-8")
        bloque = "CALIBRACION = " + json.dumps(rv.CALIBRACION, ensure_ascii=False, indent=1, sort_keys=False)
        nuevo = re.sub(r"(# >>> CALIBRACION[^\n]*\n).*?(\n# <<< CALIBRACION)", lambda m: m.group(1) + bloque + m.group(2),
                       fuente, flags=re.S)
        RUTA_REVISOR.write_text(nuevo, encoding="utf-8")
        print("\ncalibración escrita en", RUTA_REVISOR)


if __name__ == "__main__":
    sys.exit(main())
