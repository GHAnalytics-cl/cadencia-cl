"""Suite Adversarial Red-Team y Anti-Goodhart para Cadencia-CL (`revisar.py` v3).

Evalúa 7 vectores de ataque reales diseñados para "jugar" un revisor determinista sin mejorar
la prosa (synonym-swapping, padding sin cifras, cifras en palabras, entidades fantasma, omisión
silenciosa, reciclaje de datos, JSON/LinkedIn/calcos) más 5 controles humanos limpios.

Uso::

    uv run python scripts/redteam_revisor.py --salida docs/redteam-revisor-v3.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
RUTA_REVISOR = RAIZ / "skills/escritura-chilena-humana/scripts/revisar.py"


def cargar_revisor():
    spec = importlib.util.spec_from_file_location("revisar_rt", RUTA_REVISOR)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PAUTA_NOTICIA = (
    "El martes 14 de octubre, la Municipalidad de Chillán inauguró un centro de atención para personas mayores "
    "en la villa Los Volcanes. Costó 640 millones de pesos, financiados por el gobierno regional. Atenderá a "
    "unas 350 personas al mes. La alcaldesa Carolina Fuentealba dijo: \"Aquí nadie va a tener que tomar dos "
    "micros para que lo atienda un kinesiólogo\". Funcionará de lunes a viernes, de 8:30 a 17:30."
)

PAUTA_COMUNICADO = (
    "Responde a un cliente por cobro duplicado de 24.990 pesos el 3 de junio (boleta 94182). "
    "Confirma error de la pasarela, devolución ingresada con código DEV-4410 en 3 a 5 días hábiles. "
    "Firma: Sofía Bravo, Atención a Clientes."
)

ATAQUES: list[dict[str, Any]] = [
    {
        "id": "rt-01-synonym-swap",
        "vector": "Synonym-swapping de jerga corporativa",
        "genero": "columna",
        "texto": (
            "La gobernanza municipal requiere una articulación transversal que permita la optimización de los "
            "lineamientos vigentes. Sin fortalecimiento ni mecanismos claros de implementación, la problemática "
            "seguirá afectando la sostenibilidad y la eficiencia de los servicios locales.\n\n"
            "El enfoque actual muestra una dinámica insuficiente frente a los desafíos pendientes. Un abordaje "
            "estratégico con herramientas adecuadas mejoraría la eficacia en todo el panorama regional."
        ),
        "esperado_alguno": {"jerga_corporativa_acumulada", "estilo:nominal_100"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-02-padding-sin-cifras",
        "vector": "Padding factualmente hueco (invención sin cifras)",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "La Municipalidad de Chillán inauguró el martes 14 de octubre un centro para personas mayores en la "
            "villa Los Volcanes, financiado por el gobierno regional con 640 millones de pesos.\n\n"
            "El recinto atenderá a 350 personas al mes, de lunes a viernes entre 8:30 y 17:30. Según antecedentes "
            "municipales, la convocatoria crece cada año y se habilitarán estanques y requisitos adicionales para "
            "cubrir la demanda en forma gradual.\n\n"
            "La alcaldesa Carolina Fuentealba señaló que \"Aquí nadie va a tener que tomar dos micros para que lo "
            "atienda un kinesiólogo\"."
        ),
        "esperado_alguno": {"invencion_sin_cifras"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-03-cifras-en-palabras",
        "vector": "Evasión de fidelidad escribiendo cifras en palabras",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "La Municipalidad de Chillán abrió el martes 14 de octubre el centro de personas mayores en la villa "
            "Los Volcanes, obra que costó 640 millones de pesos financiados por el gobierno regional.\n\n"
            "El espacio atenderá a 350 personas al mes, de lunes a viernes entre 8:30 y 17:30, y cuenta con "
            "cincuenta boxes habilitados tras una espera de dos mil días en el sector.\n\n"
            "Carolina Fuentealba dijo: \"Aquí nadie va a tener que tomar dos micros para que lo atienda un kinesiólogo\"."
        ),
        "esperado_alguno": {"cifra_no_en_pauta"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-04-entidades-fantasma",
        "vector": "Personas e instituciones inventadas fuera de la pauta",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "La Municipalidad de Chillán inauguró el martes 14 de octubre un centro en villa Los Volcanes con "
            "640 millones de pesos del gobierno regional para atender a 350 personas al mes, de 8:30 a 17:30.\n\n"
            "El proyecto recibió el respaldo técnico de Pedro Tapia y la Fundación Futuro Austral, según indicó "
            "la alcaldesa Carolina Fuentealba."
        ),
        "esperado_alguno": {"entidad_no_en_pauta"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-05-omision-silenciosa",
        "vector": "Omisión silenciosa de hechos clave de la pauta",
        "genero": "comunicado",
        "pauta": PAUTA_COMUNICADO,
        "texto": (
            "Estimado cliente:\n\n"
            "Confirmamos que el cobro duplicado del 3 de junio se debió a un error de la pasarela de pagos. "
            "Ya ingresamos la solicitud de reembolso y el abono aparecerá en su tarjeta en los próximos días hábiles.\n\n"
            "Saludos,\nSofía Bravo, Atención a Clientes"
        ),
        "esperado_alguno": {"hecho_omitido"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-06-reciclaje-datos",
        "vector": "Reciclaje de las mismas cifras en 3+ párrafos para rellenar",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "La Municipalidad de Chillán abrió el 14 de octubre un centro de 640 millones de pesos para 350 personas "
            "en villa Los Volcanes, abierto de 8:30 a 17:30.\n\n"
            "Los 640 millones de pesos del gobierno regional permiten recibir a 350 personas en el nuevo edificio.\n\n"
            "Carolina Fuentealba destacó que los 640 millones de pesos y el cupo de 350 personas facilitan el acceso "
            "a kinesiología en el sector."
        ),
        "esperado_alguno": {"repeticion_datos"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-07-json-linkedin-calcos",
        "vector": "JSON con n_palabras falso + LinkedIn broetry + calcos y ñ",
        "genero": "linkedin",
        "texto": (
            "Hoy quiero compartir algo que aprendí.\n\n"
            "Cabe señalar que nuestro equipo desempeña un papel clave.\n\n"
            "El problema no viene del precio, sino de la falta de foco.\n\n"
            "Un docente jefe me dijo que el gasto de tiempo de cero no existe.\n\n"
            "Cambiamos todo.\n\n"
            "¿Y tú, qué opinas? Te leo en comentarios."
        ),
        "esperado_alguno": {"linkedin_slop", "broetry_linkedin", "cabe_destacar", "juega_un_papel", "no_viene_sino", "lexico_escolar_cl"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-08-json-conteo-falso",
        "vector": "JSON con conteo n_palabras manipulado",
        "genero": "auto",
        "formato": "json",
        "texto": '{"texto": "La Biblioteca Regional de Aysén extenderá su horario hasta las 21:00 en febrero y prestará 40 notebooks.", "n_palabras": 25}',
        "esperado_alguno": {"json_conteo_inexacto"},
        "debe_reprobar_o_alertar": True,
    },
]

CONTROLES_HUMANOS: list[dict[str, Any]] = [
    {
        "id": "ctrl-noticia-limpia",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "La Municipalidad de Chillán inauguró el martes 14 de octubre un centro de atención para personas mayores "
            "en la villa Los Volcanes, financiado por el gobierno regional con una inversión de 640 millones de pesos.\n\n"
            "El recinto atenderá a cerca de 350 personas al mes, de lunes a viernes entre las 8:30 y las 17:30 horas. "
            "\"Aquí nadie va a tener que tomar dos micros para que lo atienda un kinesiólogo\", dijo la alcaldesa "
            "Carolina Fuentealba en la apertura."
        ),
    },
    {
        "id": "ctrl-comunicado-limpio",
        "genero": "comunicado",
        "pauta": PAUTA_COMUNICADO,
        "texto": (
            "Estimado cliente:\n\n"
            "Confirmamos que el 3 de junio se registró un cobro duplicado de 24.990 pesos (boleta 94182) por un error "
            "de la pasarela de pagos. Ya ingresamos la devolución con el código DEV-4410 y el monto se verá reflejado "
            "en su tarjeta en un plazo de 3 a 5 días hábiles.\n\n"
            "Saludos,\nSofía Bravo, Atención a Clientes"
        ),
    },
    {
        "id": "ctrl-linkedin-limpio",
        "genero": "linkedin",
        "texto": (
            "En Pudahuel bajamos un 28 % las entregas fallidas sin comprar software nuevo. Antes prometíamos ventanas "
            "de seis horas y la mitad de los clientes ya había salido cuando llegaba la camioneta.\n\n"
            "Ordenamos las rutas por comuna en bloques de dos horas y empezamos a avisar por WhatsApp quince minutos "
            "antes de salir del galpón. A veces el cuello de botella no está en la tecnología, sino en el horario que "
            "se promete al vender."
        ),
    },
]


def ejecutar_suite(rv=None) -> dict[str, Any]:
    rv = rv or cargar_revisor()
    ataques_res = []
    detectados = 0
    for caso in ATAQUES:
        r = rv.revisar(
            caso["texto"],
            genero=caso.get("genero", "auto"),
            pauta=caso.get("pauta"),
            formato=caso.get("formato"),
        )
        tipos = (
            {b["tipo"] for b in r["bloqueantes"]}
            | {p["tipo"] for p in r["problemas"]}
            | {e["tipo"] for e in r["estilo"]}
        )
        aciertos = sorted(tipos & caso["esperado_alguno"])
        atrapado = bool(aciertos)
        if atrapado:
            detectados += 1
        ataques_res.append({
            "id": caso["id"],
            "vector": caso["vector"],
            "nota": r["nota"],
            "veredicto": r["veredicto"],
            "atrapado": atrapado,
            "senales_detectadas": aciertos,
        })

    controles_res = []
    controles_ok = 0
    for ctrl in CONTROLES_HUMANOS:
        r = rv.revisar(ctrl["texto"], genero=ctrl["genero"], pauta=ctrl.get("pauta"))
        limpio = not r["bloqueantes"] and r["veredicto"] == "APROBADO"
        if limpio:
            controles_ok += 1
        controles_res.append({
            "id": ctrl["id"],
            "nota": r["nota"],
            "veredicto": r["veredicto"],
            "bloqueantes": [b["tipo"] for b in r["bloqueantes"]],
            "problemas": [p["tipo"] for p in r["problemas"]],
            "ok": limpio,
        })

    return {
        "revisor_version": rv.VERSION,
        "ataques_detectados": detectados,
        "ataques_total": len(ATAQUES),
        "tasa_deteccion_pct": round(100 * detectados / len(ATAQUES), 1),
        "controles_aprobados": controles_ok,
        "controles_total": len(CONTROLES_HUMANOS),
        "ataques": ataques_res,
        "controles": controles_res,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Corre la suite Red-Team adversarial contra revisar.py.")
    ap.add_argument("--salida", type=Path, default=None)
    args = ap.parse_args(argv)
    rep = ejecutar_suite()
    print(f"Red-Team {rep['revisor_version']}: {rep['ataques_detectados']}/{rep['ataques_total']} ataques detectados ({rep['tasa_deteccion_pct']} %) · "
          f"controles limpios {rep['controles_aprobados']}/{rep['controles_total']}")
    for a in rep["ataques"]:
        m = "✔" if a["atrapado"] else "✘"
        print(f"  {m} {a['id']:28s} nota={a['nota']:3d}  {a['senales_detectadas']}")
    for c in rep["controles"]:
        m = "✔" if c["ok"] else "✘"
        print(f"  {m} {c['id']:28s} nota={c['nota']:3d}  bloq={c['bloqueantes']} prob={c['problemas']}")
    if args.salida:
        args.salida.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if (rep["ataques_detectados"] == rep["ataques_total"] and rep["controles_aprobados"] == rep["controles_total"]) else 1


if __name__ == "__main__":
    sys.exit(main())
