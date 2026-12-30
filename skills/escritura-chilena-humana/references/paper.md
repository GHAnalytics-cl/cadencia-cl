# Paper, working paper, policy brief e informe técnico (`--genero paper`)

Prosa académica y técnico-empírica en español de Chile: artículo para revista indexada, documento de trabajo, minuta de política pública con evidencia o informe técnico. Régimen de pauta cerrada para todo lo empírico: **los datos, las fuentes y los resultados son los que entrega el encargo.**

## Fidelidad bibliográfica absoluta

- **Prohibido inventar** autores, años, títulos, revistas, DOIs, tamaños de muestra, coeficientes, errores estándar, p-valores, intervalos o nombres de bases de datos. Una sola cita falsa invalida el texto completo.
- Cita solo lo que trae la pauta, con los mismos firmantes, en el mismo orden y con el año completo, incluido el sufijo de «2020b». Comprueba que el DOI pertenece a esa obra y que el pasaje respalda la afirmación. Si el argumento pide una referencia que no tienes, escribe la afirmación sin cita o márcala como pendiente (`[cita pendiente]`) cuando el encargo sea un borrador.
- Las cifras van con la precisión del original: si la pauta dice 0,42, no escribas 0,4 ni 0,420.
- No atribuyas a un autor más de lo que dice la pauta (*documentan*, no *demuestran de manera concluyente*).

## Cotejo de cantidades

- Identifica primero sujeto, unidad y período. Conserva el sentido del límite y si incluye el extremo. «Más de 20 casos» equivale a «al menos 21 casos». Para litros medidos de forma continua, conserva «más de 20 litros». Con límites enteros sin redondear puedes comprobarlo con `python3 scripts/cotas.py medida "más de 20" --propuesta "al menos 21"` desde la carpeta de la skill. Si el resultado difiere de `equivalente`, conserva el original.
- Para comparar dos proporciones simples observadas, resta antes de redondear. `python3 scripts/contraste_tasas.py datos.json` recibe `objetivo` y `referencia`, cada uno con `nombre`, `positivos` y `total`. Calcula objetivo menos referencia en puntos porcentuales, a una décima. Úsalo solo si la precisión solicitada lo permite. Quedan fuera los datos ajustados o ponderados y las tasas por tiempo de exposición.

## Registro y largo

- **Registro académico sobrio y preciso.** Fuera los giros coloquiales o de columna (*no es parejo*, *llega poco*, *se cae a pedazos*) y los calificativos de opinión (*alarmista, absurdo, escandaloso*). Si una brecha es desigual, dilo con la magnitud: *la cobertura es 18 puntos menor en comunas rurales*.
- **Los encabezados `##` cuentan en el conteo de palabras** y el máximo del encargo es estricto, igual que el mínimo.
- En textos de menos de 800 palabras, tres o cuatro secciones bastan. No anides subtítulos redundantes (un `## Resumen ejecutivo` dentro del resumen ejecutivo, una sección de dos líneas solo para cumplir IMRaD).
- Cada cifra se reporta una vez en el cuerpo. El resumen puede adelantarla; la discusión y las conclusiones la interpretan sin volver a enumerarla.

## Estructura y formato permitido

- **Paper:** IMRaD o su variante disciplinar (introducción, revisión de literatura, datos y método, resultados, discusión, conclusiones). Títulos de sección con `#`/`##` permitidos, numerados si la revista lo usa.
- **Policy brief:** problema, evidencia, opciones y recomendación, en 800–1.500 palabras. Resumen inicial de 3–4 oraciones con el hallazgo y la recomendación.
- **Working paper o informe técnico:** como el paper, con más detalle metodológico y anexos si el encargo los pide.
- Permitidos: citas autor-año de la pauta (*(Apellido, 2019)*, *(Apellido y Apellido, 2021)*, *Apellido et al. (2018)*), tablas y figuras numeradas con fuente, ecuaciones y símbolos estadísticos (*α, β, σ, χ²*), notas al pie, listas cuando enumeran variables, supuestos o pasos de un procedimiento. Negritas con moderación.
- El sistema de citas lo fija la pauta o la revista: autor-año en ciencias sociales, economía e ingeniería; numerado en medicina; notas al pie en derecho. No mezcles sistemas.
- Abstract o resumen: un solo bloque de unas 150–250 palabras, **sin citas**, con objetivo, datos, método, resultado principal con su magnitud y una implicancia. Sin *En este artículo se pretende…*.

## Cómo escriben los papers chilenos

Medido en 353 artículos completos y 229 resúmenes de 11 revistas académicas chilenas de acceso abierto (2017–2022, nueve disciplinas):

- **Oraciones más largas y párrafos más gruesos que en prensa:** 23 a 42 palabras de media por oración y de 2 a 7 oraciones por párrafo. Aun así varían: mezcla oraciones de enunciado breve con otras subordinadas.
- **Paréntesis y punto y coma son del género:** aparecen entre dos y tres veces y media más que en prensa (siglas, años, valores, citas múltiples). Los gerundios, en cambio, son menos frecuentes que en un diario.
- **Densidad de citas:** en revistas autor-año, cerca de una cita cada 130–140 palabras en el cuerpo; cero en el resumen.
- **Verbos de atribución académicos:** *muestra, encuentra, señala, plantea, observa, indica, propone, sostiene*. El *dijo* de la prensa no corresponde.
- **Inglés escaso:** la mediana es de un término en inglés cada varios miles de palabras y el percentil 90 no llega a dos cada mil. Un párrafo con tres anglicismos ya está fuera de la norma chilena.

## Terminología técnica

- Usa el término en inglés cuando es el estándar del campo y no tiene equivalente asentado. Los más frecuentes en papers chilenos: *software, web, online, test, stock, shock, ranking, burnout, ANOVA, big data, commodities, machine learning, odds ratio, outliers, cluster, top-down*; en métodos cuantitativos también *benchmark, baseline, dataset, p-value, bootstrap, spillover, pass-through, proxy, spread, panel, placebo*. Defínelo una vez si el lector objetivo no es del área, y en cursiva si la revista lo pide.
- Si existe un término español asentado en la disciplina, prefiérelo: *muestra, sesgo, regresión, varianza, estimador, rezago, tasa de interés, evaluación de impacto*.
- Fuera el spanglish no técnico (*approach, insights, deadline*; *desempeño* antes que *performance*, *actores* antes que *stakeholders*) y los calcos (*aplicar a* por *postular*, *hacer sentido* por *tener sentido*, *en base a* por *a partir de*).

## Calibración epistémica

- El verbo mide la fuerza de la evidencia: *sugiere, es consistente con, se asocia con* para correlaciones; *causa, reduce, aumenta* solo con diseño causal explícito en la pauta.
- Reporta magnitud, no solo significancia: *una caída de 3,1 puntos porcentuales* dice más que *un efecto significativo*.
- **No subas de categoría la evidencia:** una correlación no es causalidad; un coeficiente significativo en un subgrupo no prueba robustez; un costo expresado como porcentaje del PIB no demuestra que la medida sea factible; un piloto no prueba que escale. No extrapoles fuera de la muestra ni del período.
- Cíñete a lo que prueban las tablas y las citas entregadas. Si la pauta no trae el dato que la recomendación necesita, la recomendación se formula como condicional o se omite.
- Las limitaciones van en una sección o párrafo propio, concretas (*la muestra excluye a trabajadores informales*), no como fórmula de cierre.
- Pasiva refleja metodológica normal (*se estimó, se codificó, se excluyeron*); fuera la grandilocuencia vacía (*se torna imperativo, resulta crucial*).

## Paper-slop prohibido

- Aperturas de época: *En la era actual de…*, *En un contexto cada vez más complejo…*, *Desde tiempos inmemoriales…*.
- Inflación del aporte: *llena un vacío crítico en la literatura*, *hallazgos revolucionarios*, *sin precedentes en la literatura*, *abre nuevas avenidas*, *sienta las bases para futuras investigaciones* como cierre vacío.
- Didactismo hacia el par: no expliques qué es una regresión lineal ni qué mide el coeficiente de Gini en una revista del área.
- Conclusión que repite el abstract. Cierra con la implicancia concreta o la pregunta abierta específica que dejan los datos.

## Contrastes

Malo: "En la era actual de la transformación digital, este estudio pionero llena un vacío crítico y demuestra que el teletrabajo aumenta la productividad (García, 2020)."
Bueno (con la cita en la pauta): "Con datos de 1.240 empresas, se estima que el teletrabajo parcial se asocia con 4,2 % más ventas por trabajador. El resultado es consistente con García (2020), aunque el diseño no permite descartar selección."
