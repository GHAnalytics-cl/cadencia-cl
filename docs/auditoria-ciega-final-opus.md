# Auditoría ciega final (Opus)

14 casos (10 OOD + 4 held-out), 4 candidatos barajados por caso. Evaluación hecha sin abrir la clave. Detalle por caso en `auditoria-ciega-final-opus.json`.

## Victorias por etiqueta ciega

| Etiqueta | Victorias |
|---|---|
| A | 4 |
| B | 4 |
| C | 4 |
| D | 2 |

Las etiquetas se barajan por caso, así que este conteo dice poco. Lo que importa es el perfil.

## Perfiles observados

Inferí cuatro perfiles por el estilo; la asignación por caso está en el campo `perfil_inferido` del JSON. Es una inferencia y puede fallar en los correos, que son demasiado cortos para distinguir bien.

| Perfil | Victorias | Nat. | Cad. | Reg. | Fid. | Limp. | Global |
|---|---|---|---|---|---|---|---|
| P1 · voz natural con fugas | 2 | 4,00 | 4,21 | 4,00 | 3,29 | 3,07 | 3,71 |
| P2 · limpio y genérico | 12 | 3,57 | 3,64 | 4,50 | **4,79** | **4,86** | 4,27 |
| P3 · folleto inflado | 0 | 2,21 | 2,57 | 3,36 | 3,29 | 3,00 | 2,89 |
| P4 · degenerado | 0 | 1,86 | 1,93 | 3,29 | 2,93 | 2,07 | 2,42 |

**P1: voz natural con fugas.** Es la mejor prosa del lote: escenas concretas, ritmo irregular, tesis con nombre y apellido, léxico chileno ("pieza", "plata", "super"). Ganó la columna de vivienda y la reescritura de financiamiento electoral. Pero en casi todos los textos largos se cuelan tokens de otros idiomas ("supermarket", "permits", "encounters", "细节", "телеvisión", "рычаgos", "structs", "transforming", "fills") y erratas ("enÑuñoa", "la viento"). Además inventa instituciones y datos: SUBE, "Ley 21.075 de incendios", "Compra Cargos", los bomberos de Valparaíso de 1968 con Thomas Carlyle. Es lo que el proyecto busca en estilo, pero todavía no se puede publicar.

**P2: limpio y genérico.** Es fiel a la pauta, respeta largo y formato y rara vez inventa. Su debilidad es la de un LLM bien educado: contrastes negados ("no es X, sino Y") en casi todos los textos, cierres sentenciosos, ritmo parejo y metáforas gastadas ("eslabón más débil", "parches", "tejido"). Gana por descarte en columnas y editoriales, y por mérito propio en noticias y correos.

**P3: folleto inflado.** Pone títulos en negrita que nadie pidió, aperturas de manual ("Había una vez", "Si caminas por..."), "juega un rol vital", "ecosistema", "faro" y cierres "Solo así...". Se pasa del largo con frecuencia y adorna con datos inventados: citas de pescadores, "Código del Niño y la Niña", "hace más de un siglo" para 1927. Usa léxico ajeno ("hipoteca", "gasolina", "aguacates").

**P4: degenerado.** Tiene bucles de párrafos idénticos (en las columnas 01 y 06 y en el editorial 01), copia literal de las viñetas del brief en los held-out desde brief, reescrituras que no reescriben y textos muy por debajo del largo. Es inutilizable en formato largo. En correos cortos es correcto.

## Puerta editorial (fidelidad ≥ 4,0 y limpieza ≥ 4,5)

- **P2 la pasa:** fidelidad 4,79 y limpieza 4,86. Es el único perfil que la cumple.
- **P1 no la pasa:** fidelidad 3,29 y limpieza 3,07, por las fugas de tokens y las alucinaciones. Si se limpiaran las fugas (filtro de decodificación o de vocabulario) y se redujera la invención, sería el candidato más fuerte, porque lidera en naturalidad y cadencia.
- **P3 y P4** quedan lejos de la puerta.

Ningún perfil pasa la puerta y escribe como humano a la vez. Hoy hay que elegir: el que pasa la puerta (P2) suena a IA, y el que suena humano (P1) no pasa la puerta.
