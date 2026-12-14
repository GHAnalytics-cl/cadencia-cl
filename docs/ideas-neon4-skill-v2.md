# Ideas para `escritura-chilena-humana` v2 y revisor determinista (`slopbench` v2)

Documento de investigación para la v2 de [`skills/escritura-chilena-humana/SKILL.md`](../skills/escritura-chilena-humana/SKILL.md) y su revisor determinista sin dependencias (evolución de [`src/cadencia_cl/slopbench.py`](../src/cadencia_cl/slopbench.py)).

**Diagnóstico de partida.** La v1 bloquea bien los clichés obvios (*tapiz*, *cabe destacar*, *en un mundo cada vez más*). Cuando un modelo frontier la sigue, el `slop_index` actual baja, pero la prosa sigue delatando origen artificial ante lectores entrenados y detectores estadísticos tipo Pangram. ¿Por qué? Porque el sesgo de LLM sobrevive en cuatro capas que el catálogo actual casi no toca: **sintaxis de cierre** (gerundios de cola, reformulaciones con *lo que*, dos puntos dramáticos), **postura epistémica** (hedging cosmético, empate diplomático, impersonales burocráticos), **arquitectura de ensayo escolar** (párrafos "tópico + apoyos + resumen", apertura Wikipedia, cierre recapitulativo) y **distribución estadística** (hambre de referentes concretos, monotonía SVO, puntuación plana).

El principio tomado de **Panda-1** —hablar como persona, ir directo al grano, asumir una postura, tolerar la sequedad y no intentar cubrir todos los ángulos— ataca exactamente esas cuatro capas, siempre subordinado a nuestra regla dura: **cero invención de hechos**.

---

## 1. Señales de prosa de LLM en español que `slopbench.py` NO cubre (32 señales)

Convención técnica: salvo que se indique `[texto original]` (cuando importan mayúsculas o signos), todas las regex están diseñadas para correr sobre `plegar(texto)` (minúsculas sin tildes ni diéresis, conservando `ñ`), exactamente como `CATALOGO_IA` en `slopbench.py`.

### A. Sintaxis, subordinación y puntuación de LLM

#### 1. `gerundio_cola_evaluativo` — Gerundio de cierre o posterioridad
- **Ejemplo malo:** *"La municipalidad cerró tres centros de pago, generando así un malestar generalizado y evidenciando la falta de planificación."*
- **Por qué delata a un LLM:** Calco directo del participio en `-ing` al final de cláusula en inglés (*..., highlighting the need...*, *..., fostering...*). Los LLM lo usan como pegamento barato para añadir una evaluación moral al final de un hecho.
- **Regex (`plegar`):**
```python
r",\s+(?:generando|evidenciando|reflejando|demostrando|consolidando|permitiendo|posicionando|fomentando|impulsando|abriendo|marcando|reafirmando|subrayando|dejando|creando|provocando|desatando|asegurando|garantizando|fortaleciendo)(?:\s+asi)?\b"
```

#### 2. `lo_que_reformulacion` — `"lo que"` / `"lo cual"` + verbo interpretativo
- **Ejemplo malo:** *"El pasaje subió $20 en febrero, lo que refleja las tensiones estructurales del sistema y lo que obliga a repensar el subsidio."*
- **Por qué delata a un LLM:** El modelo desconfía de que el lector saque su propia conclusión y le agrega una coda explicativa que infla la oración sin sumar hechos.
- **Regex (`plegar`):**
```python
r",\s+lo (?:que|cual)\s+(?:demuestra|refleja|evidencia|sugiere|indica|plantea|revela|confirma|obliga a|convierte|traduce|deja en (?:claro|evidencia)|pone en (?:duda|jaque|evidencia)|implica|supone|genera|abre la puerta)\b"
```

#### 3. `dos_puntos_dramaticos` — Dos puntos como pivote teatral
- **Ejemplo malo:** *"El diagnóstico es claro: nadie quiere pagar el costo político. Y aquí aparece la verdad incómoda: el sistema ya quebró."*
- **Por qué delata a un LLM:** Muletilla retórica heredada del ensayo de LinkedIn/Medium: cláusula corta anunciadora + `:` + sentencia solemne. En prensa chilena los dos puntos introducen citas, listas o explicaciones técnicas, no golpes de efecto repetidos.
- **Regex (`plegar`) + métrica:**
```python
# Patrón de anuncio dramático antes de dos puntos:
r"(?:^|[.\n]\s*)(?:el problema|el diagnostico|la clave|la conclusion|el resultado|la verdad|el punto|el dilema|la paradoja|la realidad|el desafio|el mensaje|lo cierto|lo grave|lo curioso|el detalle|la respuesta)(?:\s+[a-zñ]+){0,3}\s+(?:es|era|fue|parece|resulta)\s+(?:simple|claro|clara|evidente|sencillo|sencilla|uno|una|otro|otra|incomoda|incomodo|obvio|obvia|contundente|directo|directa)\s*:"
```
- **Métrica complementaria (`[texto original]`):** `dos_puntos_no_cita_por_100 = len(re.findall(r":(?!\s*[\"«“\n])", texto)) * 100 / max(n_palabras, 30)`. Penalizar sobre `1.2` por cada 100 palabras.

#### 4. `desde_hasta_rango` — Falso rango abarcador (*"desde X hasta Y"*)
- **Ejemplo malo:** *"La medida afecta a todos los sectores, desde los pequeños almacenes de barrio hasta las grandes cadenas, pasando por los distribuidores regionales."*
- **Por qué delata a un LLM:** Truco de exhaustividad artificial para sonar panorámico sin dar datos reales.
- **Regex (`plegar`):**
```python
r"\bdesde\s+(?:el|la|los|las|un|una)?\s*[a-zñ]{3,}(?:\s+[a-zñ]{2,}){0,4}\s+hasta\s+(?:el|la|los|las|un|una)?\s*[a-zñ]{3,}(?:\s+[a-zñ]{2,}){0,4}(?:,\s*pasando por\b)?"
```

#### 5. `triada_sintactica_larga` — Enumeración ternaria de frases o infinitivos
- **Ejemplo malo:** *"El plan busca reducir los tiempos de espera, mejorar la atención primaria y fortalecer la confianza de los usuarios."*
- **Por qué delata a un LLM:** `slopbench.py` solo detecta tríadas de palabras sueltas (`transparencia, eficiencia y equidad`). Los modelos frontier esquivan eso expandiendo la tríada a tres cláusulas verbales paralelas de 3–6 palabras cada una.
- **Regex (`plegar`):**
```python
# Tres infinitivos paralelos o tres sintagmas con la misma preposición/verbo:
r"\b[a-zñ]{4,}(?:ar|er|ir)\s+[^,.;:\n]{3,35},\s+[a-zñ]{4,}(?:ar|er|ir)\s+[^,.;:\n]{3,35}\s+y\s+[a-zñ]{4,}(?:ar|er|ir)\s+[^,.;:\n]{3,35}\b"
```

#### 6. `cadena_abstractos_de` — Sustantivos abstractos encadenados con `"de"`
- **Ejemplo malo:** *"Se anunció la implementación de mecanismos de optimización de la gestión de recursos en la atención de usuarios."*
- **Por qué delata a un LLM:** Prosa burocrática de baja entropía: apila nominalizaciones abstractas en vez de decir quién hace qué.
- **Regex (`plegar`):**
```python
_ABS = r"[a-zñ]{3,}(?:cion(?:es)?|sion(?:es)?|tion(?:es)?|dad(?:es)?|tad(?:es)?|mientos?|ncias?|ismos?)"
rf"\b{_ABS}\s+de\s+(?:(?:la|el|los|las)\s+)?{_ABS}\s+de\s+(?:(?:la|el|los|las)\s+)?{_ABS}\b"
```

#### 7. `nominalizacion_perifrastica` — Verbo ligero + nominalización en vez de verbo pleno
- **Ejemplo malo:** *"La comisión realizará una evaluación del proyecto antes de llevar a cabo la implementación y efectuar el anuncio oficial."*
- **Por qué delata a un LLM:** Los LLM sobremuestrean perífrasis formales de informes corporativos (*realizar un análisis*, *brindar apoyo*, *generar un impacto*) donde un periodista chileno escribe *evaluar*, *apoyar*, *pegar* o *afectar*.
- **Regex (`plegar`):**
```python
r"\b(?:realiz(?:ar|a|an|o|aron|ando)|efectu(?:ar|a|an|o|aron)|llev(?:ar|a|an|o|aron)\s+a\s+cabo|brind(?:ar|a|an|o|aron)|gener(?:ar|a|an|o|aron)|hac(?:er|e|en|iendo)\s+entrega\s+de|dar\s+inicio\s+a)\s+(?:un|una|el|la|los|las)?\s*(?:evaluacion|analisis|revision|implementacion|diagnostico|seguimiento|fiscalizacion|investigacion|estudio|apoyo|asistencia|impacto|cambio|mejora|transformacion|intervencion|gestion|anuncio)\b"
```

#### 8. `gerundios_encadenados` — Acumulación de gerundios en la misma oración
- **Ejemplo malo:** *"El municipio siguió operando con déficit, postergando mantenciones, acumulando deudas con proveedores y afectando finalmente el retiro de basura."*
- **Por qué delata a un LLM:** Tendencia a estirar una oración única con subordinadas en `-ando/-iendo` en vez de cortar con punto seguido.
- **Métrica computable (`plegar`):**
```python
# Por oración: excluir perífrasis progresivas legítimas (estar/seguir/ir + gerundio)
_RE_GER = re.compile(r"\b[a-zñ]{4,}(?:ando|iendo|yendo)\b")
# Señal si una oración tiene >= 2 gerundios fuera de "estar/seguir/ir + gerundio",
# o si la tasa de gerundios por 100 palabras > 2.2
```

#### 9. `sujeto_anaforico_abstracto` — Encapsulador vago al inicio de oración
- **Ejemplo malo:** *"Esta situación preocupa a los gremios. Este fenómeno se repite en regiones. Dicho escenario dificulta cualquier acuerdo."*
- **Por qué delata a un LLM:** En lugar de nombrar al actor concreto (*el corte*, *la demora*, *la Seremi*), el LLM cose párrafos con etiquetas abstractas reciclables (*esta situación*, *este fenómeno*, *esta realidad*, *lo anterior*, *todo esto*).
- **Regex (`plegar`, inicio de oración):**
```python
r"(?:^|[.!?]\s+|\n)(?:est[ae]|dich[oa]|ese|esa)\s+(?:situacion|fenomeno|escenario|realidad|proceso|dinamica|tendencia|contexto|problema|problematica|coyuntura|panorama|hecho|medida)\b|(?:^|[.!?]\s+|\n)(?:lo anterior|todo esto|todo ello)\b"
```

---

### B. Postura epistémica, hedging y falso equilibrio

#### 10. `hedging_modestia` — Adverbios y locuciones de atenuación cosmética
- **Ejemplo malo:** *"La reforma podría, en cierta medida, aliviar de alguna manera los costos, aunque hasta cierto punto resulta probablemente insuficiente."*
- **Por qué delata a un LLM:** Efecto directo del RLHF orientado a evitar afirmaciones tajantes. Un humano afirma o cita incertidumbre concreta (*"según cálculos preliminares"*); el LLM envuelve todo en algodón.
- **Regex (`plegar`):**
```python
r"\b(?:en cierta medida|de alguna manera|de algun modo|hasta cierto punto|en gran medida|en terminos generales|en lineas generales|podria decirse|cabria pensar|es probable que|de cierta forma|en cierto sentido|relativamente)\b"
```

#### 11. `balance_artificial` — Empate diplomático ("por un lado... por otro")
- **Ejemplo malo:** *"Por un lado, la restricción reduce las emisiones; por otro lado, también es cierto que complica a los trabajadores. Como toda medida, tiene ventajas y desventajas."*
- **Por qué delata a un LLM:** El reflejo "ambos lados tienen razón" es el marcador más estudiado de respuestas post-entrenadas con RLHF (y el blanco principal de Panda-1).
- **Regex (`plegar`):**
```python
r"\bpor un lado\b[^.\n]{5,180}\bpor (?:el )?otro(?: lado)?\b|\bsi bien\b[^.\n]{5,140}\btambien es (?:cierto|verdad|importante|evidente)\b|\b(?:tiene|presenta|conlleva)\s+(?:tanto\s+)?(?:ventajas|beneficios|pro[s]?)\s+(?:como|y)\s+(?:desventajas|costos|riesgos|contras|desafios)\b|\bexisten opiniones divididas\b"
```

#### 12. `concesion_diplomatica` — Disclaimers preventivos y validación vacía
- **Ejemplo malo:** *"Nadie niega que la seguridad sea prioritaria, y sin ánimo de buscar culpables, es justo reconocer que el problema viene de antes."*
- **Por qué delata a un LLM:** El modelo se blinda antes de opinar para no ofender a ninguna parte. Un columnista chileno con oficio va directo a su crítica.
- **Regex (`plegar`):**
```python
r"\b(?:nadie niega que|si bien es comprensible|es justo reconocer que|sin animo de|sin pretender|mas alla de buscar culpables|no se busca (?:culpar|desconocer)|conviene aclarar que|es valido (?:reconocer|senalar) que)\b"
```

#### 13. `doblete_semantico` — Pares simétricos cliché
- **Ejemplo malo:** *"El nuevo reglamento presenta luces y sombras, con desafíos y oportunidades que exigen una respuesta rápida y efectiva, clara y transparente."*
- **Por qué delata a un LLM:** Simetría binaria de relleno. Donde una palabra precisa alcanza, el LLM duplica por inercia probabilística.
- **Regex (`plegar`):**
```python
r"\b(?:desafios y oportunidades|oportunidades y desafios|riesgos y beneficios|beneficios y riesgos|costos y beneficios|luces y sombras|avances y retrocesos|aciertos y errores|eficiencia y eficacia|rapido y eficiente|rapida y efectiva|claro y directo|clara y transparente|real y concreta|profundo y duradero|solido y sostenible|etico y responsable)\b"
```

#### 14. `impersonal_burocratico` — Pasiva refleja y modales sin responsable
- **Ejemplo malo:** *"Se requiere avanzar en definiciones, se hace necesario revisar los plazos y corresponde evaluar alternativas que permitan dar respuesta."*
- **Por qué delata a un LLM:** Esconde al sujeto que actúa o que opina. En opinión suena a minuta de ministerio; en noticia borra al responsable.
- **Regex (`plegar`):**
```python
r"\b(?:se hace (?:necesario|imperativo|urgente|evidente|imprescindible)|se torna (?:necesario|urgente|complejo|dificil)|corresponde (?:evaluar|analizar|revisar|recordar)|resulta (?:pertinente|imperioso|indispensable)|es menester|se busca (?:impulsar|fomentar|promover|garantizar|fortalecer))\b"
```

#### 15. `verbo_consolidacion` — Verbos de comunicado con `"como"`
- **Ejemplo malo:** *"Valdivia se consolida como polo cultural y el festival se perfila como una instancia clave que emerge como referente del sur."*
- **Por qué delata a un LLM:** Construcción predilecta de notas de prensa generadas por IA (*se posiciona como*, *se erige como*, *emerge como*).
- **Regex (`plegar`):**
```python
r"\b(?:se\s+)?(?:consolid(?:a|an|o)|posicion(?:a|an|o)|perfil(?:a|an|o)|erig(?:e|en|io)|emerg(?:e|en|io)|proyect(?:a|an|o)|reafirm(?:a|an|o)|constituy(?:e|en|o))\s+como\b"
```

#### 16. `ausencia_primera_persona_opinion` — Columna u opinión sin voz personal
- **Ejemplo malo:** Una columna de 500 palabras escrita entera en tercera persona impersonal (*"La ciudadanía observa...", "Conviene preguntarse...", "El debate muestra..."*) sin una sola marca de autor.
- **Por qué delata a un LLM:** El modelo evita asumir un "yo" con responsabilidad por default de alineamiento. En columnas y respuestas conversacionales opinadas, la ausencia total de primera persona epistémica huele a ensayo automatizado.
- **Métrica computable (`plegar`, aplicable solo a géneros `columna` y `chat_opinion`, `n_palabras >= 150`):**
```python
_RE_PRIMERA_PERSONA = re.compile(
    r"\b(?:creo|pienso|opino|dudo|sospecho|temo|prefiero|admito|reconozco|insisto|me parece|me cuesta|me preocupa|me molesta|me llama la atencion|a mi juicio|en mi opinion|no me convence|mi impresion)\b"
)
# Penalizar si conteo == 0 en columna o respuesta de opinión >= 150 palabras.
```

---

### C. Macroestructura, aperturas enciclopédicas y transiciones

#### 17. `apertura_wikipedia` — Definición enciclopédica en la primera oración
- **Ejemplo malo:** *"El Metro de Santiago es uno de los sistemas de transporte subterráneo más extensos de América Latina y cumple un rol central en la movilidad urbana."*
- **Por qué delata a un LLM:** El modelo "explica qué es X" antes de entrar al tema, tratando al lector chileno adulto como si acabara de llegar del extranjero.
- **Regex (`plegar`, aplicada solo a la primera oración del texto):**
```python
r"^(?:el|la|los|las)?\s*[a-zñ0-9 ]{2,45}\s+(?:es|son|constituye|representa|ha sido|se ha convertido en)\s+(?:uno|una)\s+de\s+(?:los|las)\s+[a-zñ ]{3,35}\s+(?:mas\s+[a-zñ]+|principales|importantes|relevantes|grandes|extensos|complejos)\b|^[a-zñ ]{2,40}\s+consiste en\b"
```

#### 18. `transicion_muletilla_parrafo` — Bisagras ensayísticas no cubiertas por `_CONECTORES_INICIALES`
- **Ejemplo malo:** *"Y es que los costos no han dejado de subir. Ahora bien, el gremio tiene otra versión. Así las cosas, el proyecto llega debilitado. A esto se suma la falta de quórum."*
- **Por qué delata a un LLM:** Cuando se bloquean *Además* y *Sin embargo*, los LLM en español migran en masa a este segundo anillo de conectores de ensayo escolar.
- **Regex (`plegar`, inicio de párrafo u oración):**
```python
r"(?:^|[.!?]\s+|\n)(?:y es que|ahora bien|con todo|asi las cosas|en esa linea|en esta linea|bajo esta premisa|frente a este escenario|frente a ello|ante este panorama|ante esto|de este modo|de ahi que|por su parte|a esto se suma|no obstante ello|en este punto|en tal sentido|a partir de esto)\b"
```

#### 19. `pregunta_retorica_puente` — Pregunta retórica de oración completa + autorrespuesta
- **Ejemplo malo:** *"¿Por qué ocurre esto en la mayoría de los municipios? La respuesta tiene que ver con el financiamiento. ¿Estamos dispuestos a seguir esperando?"*
- **Por qué delata a un LLM:** `slopbench.py` solo caza micro-preguntas tipo `¿El resultado?`. Los modelos modernos usan preguntas completas como separadores artificiales de sección o cierre dramático.
- **Regex (`plegar`):**
```python
r"¿(?:por que (?:ocurre|pasa|sucede|importa|cuesta)|que (?:implica|significa|hay detras|nos dice|explica|pasa si|viene ahora)|como (?:se explica|llegamos a|evitar|enfrentar|resolver)|estamos (?:dispuestos|preparados|frente a|ante)|hasta cuando|vale la pena|cual es (?:el fondo|el costo|el verdadero|la salida))\b[^?\n]{0,80}\?"
```

#### 20. `molde_parrafo_escolar` — Simetría "tópico + apoyos + cierre" por párrafo
- **Ejemplo malo:** Cuatro párrafos seguidos de exactamente 3 o 4 oraciones donde cada uno abre con una tesis general, da dos explicaciones y remata con *"De este modo, se consolida..."* / *"Esto demuestra que..."* / *"Así, el impacto..."*.
- **Por qué delata a un LLM:** La unidad de generación del LLM tiende al "mini-ensayo por párrafo": cada párrafo se cierra a sí mismo en lugar de encadenarse con el siguiente.
- **Métrica computable (`plegar`):**
```python
_RE_CIERRE_PARRAFO = re.compile(
    r"\b(?:asi|de este modo|de esta manera|por eso|por ello|en definitiva|esto demuestra|esto refleja|esto evidencia|lo que demuestra|lo que refleja|lo que evidencia|consolidando|evidenciando|reflejando|dejando en claro|sin duda)\b"
)
# Para párrafos de >= 3 oraciones: fracción cuya ÚLTIMA oración dispara _RE_CIERRE_PARRAFO.
# Si len(parrafos_largos) >= 3 y fraccion >= 0.55 -> penalizar.
```

#### 21. `cierre_resumen_eco` — Último párrafo recapitulativo sin información nueva
- **Ejemplo malo:** Un cierre que repite los 5 sustantivos del cuerpo (*reforma*, *municipio*, *vecinos*, *plazos*, *transparencia*) envueltos en tono conclusivo, sin agregar ningún dato, plazo, acción ni giro nuevo.
- **Por qué delata a un LLM:** Compulsión a "envolver el paquete" al final (estructura introducción–desarrollo–conclusión), en vez de terminar en seco con el último dato o argumento.
- **Métrica computable (`[texto original]` + `plegar`):**
```python
# En textos con >= 4 párrafos:
# 1) Sustantivos/tokens largos (>= 5 letras, no stopwords) del último párrafo ya presentes en párrafos 0..-2:
#    solapamiento = len(set_ultimo & set_previos) / max(len(set_ultimo), 1)
# 2) Entidades/cifras nuevas en el último párrafo (números o mayúsculas internas que no aparecieron antes) == 0.
# Señal si solapamiento >= 0.72 y entidades_nuevas == 0 y len(tokens_ultimo) >= 25.
```

#### 22. `anuncio_de_estructura` — Metadiscurso didáctico encubierto
- **Ejemplo malo:** *"Para entender este problema conviene revisar tres factores. Antes de responder, basta con mirar las cifras del último trimestre."*
- **Por qué delata a un LLM:** Anuncia lo que va a hacer antes de hacerlo, exactamente como un profesor redactando una guía. `slopbench.py` solo detecta *en este artículo exploraremos* y *a continuación veremos*.
- **Regex (`plegar`):**
```python
r"\b(?:para (?:entender|comprender|explicar)(?: mejor)? (?:esto|este|esta|el|la)|antes de (?:responder|entrar|sacar conclusiones)|conviene (?:analizar|revisar|repasar|distinguir|mirar)|hay (?:dos|tres|cuatro|varias) (?:razones|claves|factores|elementos) (?:que explican|detras|centrales)|basta con (?:mirar|observar|revisar)|veamos (?:por que|como|que pasa))\b"
```

#### 23. `bisagra_dialectica_intraparrafo` — Párrafos cortados por la mitad con giro concesivo
- **Ejemplo malo:** En 4 de 5 párrafos, la primera oración plantea A y la segunda o tercera oración arranca con *"Sin embargo,"*, *"Pero"*, *"No obstante,"* o *"Pese a ello,"*.
- **Por qué delata a un LLM:** Ritmo mecánico de tesis-antítesis dentro de cada párrafo, típico de cuando un modelo intenta sonar "analítico" y "matizado".
- **Métrica computable (`plegar`):**
```python
_RE_GIRO = re.compile(r"^(?:sin embargo|pero|no obstante|pese a (?:ello|esto)|aun asi|con todo|ahora bien)\b")
# Fracción de párrafos (>= 2 oraciones) que contienen al menos una oración no inicial que parte con _RE_GIRO.
# Señal si len(parrafos_multi) >= 4 y fraccion >= 0.60.
```

#### 24. `cierre_suave_abierto` — Cierre tibio de comentario televisivo
- **Ejemplo malo:** *"El tiempo dirá si las medidas alcanzan. Por ahora, el debate sigue abierto y será clave observar cómo evoluciona la discusión en los próximos meses."*
- **Por qué delata a un LLM:** Cuando `SKILL.md` le prohíbe el sermón épico (*"solo así construiremos un futuro más justo"*), el LLM cae en su segundo cierre favorito: la ambigüedad complaciente que no compromete nada.
- **Regex (`plegar`, con bonus de posición en el último párrafo):**
```python
r"\b(?:el tiempo dira|queda por ver|habra que (?:esperar|ver)|el debate (?:sigue|permanece|esta) abierto|el desafio (?:recien|apenas) comienza|sera clave (?:observar|ver|seguir)|dara que hablar|la discusion recien empieza|los proximos meses seran (?:claves|decisivos))\b"
```

---

### D. Léxico y clichés aún ausentes en `CATALOGO_IA`

#### 25. `adverbios_mente_inflados` — Inflación de adverbios evaluativos en `-mente`
- **Ejemplo malo:** *"Los costos aumentaron significativamente, afectando profundamente a las pymes y alterando sustancialmente la operación, lo que inevitablemente repercutirá."*
- **Por qué delata a un LLM:** Los LLM usan `-mente` como amplificador genérico en lugar de dar la magnitud real (*subió 18%*).
- **Regex (`plegar`) + umbral de densidad:**
```python
_RE_MENTE_INFLADO = re.compile(
    r"\b(?:significativamente|profundamente|sustancialmente|fundamentalmente|inevitablemente|indudablemente|verdaderamente|notablemente|particularmente|especialmente|sumamente|altamente|enormemente|estrategicamente|progresivamente|exponencialmente|drasticamente|contundentemente|decisivamente|integralmente)\b"
)
# Además, densidad de cualquier adverbio en -mente: len(re.findall(r"\b[a-zñ]{5,}mente\b", plegado)) * 100 / max(n_palabras, 30)
# Penalizar si densidad total -mente > 1.8 por 100 palabras, o si _RE_MENTE_INFLADO >= 2 en <400 palabras.
```

#### 26. `adjetivos_catalogo_ia` — Adjetivos grandilocuentes de consultora ausentes en `CATALOGO_IA`
- **Ejemplo malo:** *"Urge una respuesta contundente y tangible frente a esta crisis acuciante, un desafío insoslayable con impacto transversal y valor invaluable."*
- **Por qué delata a un LLM:** Son el "plan B" léxico del modelo cuando se le prohíben *robusto*, *vibrante* y *holístico*. (`SKILL.md` v1 incluso menciona *imperativo* y *sistémico*, que no entraron a `CATALOGO_IA` en `slopbench.py`.)
- **Regex (`plegar`):**
```python
r"\b(?:contundentes?|tangibles?|palpables?|insoslayables?|trascendental(?:es)?|primordial(?:es)?|acuciantes?|apremiantes?|emblematic[oa]s?|paradigmatic[oa]s?|vertiginos[oa]s?|incuestionables?|invaluables?|imperativ[oa]s?|sistemic[oa]s?|transversal(?:es)?|significativ[oa]s?|sustantiv[oa]s?|estrategic[oa]s?)\b"
```

#### 27. `metafora_corporativa_extra` — Metáforas gastadas de informe/columna que faltan en `CATALOGO_IA`
- **Ejemplo malo:** *"Este fallo marca un punto de inflexión y exige una hoja de ruta clara para evitar un efecto dominó sobre una asignatura pendiente y una deuda histórica."*
- **Por qué delata a un LLM:** Frases prefabricadas de alta probabilidad en español periodístico/político de entrenamiento; `cambio de paradigma` aparece prohibida en `SKILL.md` v1 pero falta en `slopbench.py`.
- **Regex (`plegar`):**
```python
r"\b(?:hoja de ruta|punto de inflexion|cambio de paradigma|salto cualitativo|efecto domino|arma de doble filo|circulo vicioso|telon de fondo|caldo de cultivo|punta del iceberg|asignatura pendiente|deuda historica|espada de damocles|ventana de oportunidad|caja de pandora)\b"
```

---

### E. Señales distribucionales y estadísticas (sin dependencias externas)

#### 28. `zona_tibia_oraciones` — Concentración en 14–28 palabras sin extremos
- **Ejemplo malo:** Un texto de 18 oraciones donde 15 miden entre 16 y 25 palabras, ninguna baja de 10 y ninguna pasa de 30.
- **Por qué delata a un LLM:** Incluso cuando el `burstiness_cv` no cae al piso por un par de oraciones largas, los LLM producen una campana angosta alrededor de 18–22 palabras y evitan casi siempre la oración seca de 3–6 palabras.
- **Métrica computable (`tokenizar` por oración, `n_oraciones >= 8`):**
```python
# proporcion_tibia = sum(14 <= l <= 28 for l in largos) / n
# proporcion_cortas = sum(l <= 7 for l in largos) / n
# Señal si proporcion_tibia >= 0.72 and proporcion_cortas == 0.0
```

#### 29. `monotonia_svo_articulo` — Exceso de oraciones iniciadas con `Artículo/Demostrativo + sustantivo`
- **Ejemplo malo:** *"El ministerio presentó el plan. La medida busca bajar filas. Los alcaldes pidieron recursos. Las comunas rurales esperan detalles. El proyecto entra en mayo."*
- **Por qué delata a un LLM:** Los modelos caen en el orden canónico `Sujeto con determinante + Verbo`. Un periodista humano abre con fechas (*El martes...*), lugares (*En Concepción...*), citas, subordinadas, verbos o nombres propios directos (*Boric anunció...*, *Hacienda recortó...*).
- **Métrica computable (`plegar`, `n_oraciones >= 6`):**
```python
_RE_INICIO_DET = re.compile(r"^(?:el|la|los|las|un|una|unos|unas|este|esta|estos|estas|ese|esa|esos|esas)\s+[a-zñ]{3,}\b")
# ratio_det = sum(1 for o in oraciones if _RE_INICIO_DET.search(plegar(o))) / len(oraciones)
# Penalizar con rampa si ratio_det > 0.55 (techo en 0.80).
```

#### 30. `hambre_de_concrecion` — Baja densidad de referentes concretos (entidades, cifras, citas)
- **Ejemplo malo:** Una columna de 450 palabras sobre transporte público que habla de *"usuarios, autoridades, desafíos, eficiencia, territorio y comunidad"* sin nombrar una sola comuna, monto, línea, fecha ni persona.
- **Por qué delata a un LLM:** La prosa sintética flota en abstracciones seguras porque los sustantivos generales tienen mayor verosimilitud que los detalles específicos.
- **Métrica computable (`[texto original]`, textos >= 120 palabras):**
```python
# 1) Nombres propios internos (mayúscula que NO va tras inicio de línea ni tras . ! ? ¿ ¡ " « —):
_RE_PROPIO_INTERNO = re.compile(r"(?<![.!?¿¡\n\"«“—])\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,}\b")
# 2) Cifras / montos / porcentajes / años:
_RE_CIFRA = re.compile(r"(?:\$|UF\s*)?\d+(?:[.,]\d+)*\s*%?")
# 3) Citas textuales breves entre comillas:
_RE_CITA = re.compile(r"[\"«“][^\"»”\n]{6,220}[\"»”]")
# concrecion_100 = (n_propios + n_cifras + 2 * n_citas) * 100 / n_palabras
# Alerta (informativa o penalización suave según género) si concrecion_100 < 1.2 en noticia/crónica o < 0.6 en columna.
```

#### 31. `densidad_sufijos_nominales` — Saturación de vocabulario abstracto/nominalizado
- **Ejemplo malo:** *"La implementación de esta regulación requiere coordinación interinstitucional para la optimización de la fiscalización y la protección de la ciudadanía."*
- **Por qué delata a un LLM:** En español, los LLM sobreproducen sustantivos abstractos derivados (`-ción`, `-sión`, `-dad`, `-miento`, `-ncia`) frente a verbos concretos y sustantivos físicos.
- **Métrica computable (`plegar`, `n_palabras >= 100`):**
```python
_RE_SUFIJO_NOM = re.compile(r"^[a-zñ]{4,}(?:cion|ciones|sion|siones|dad|dades|tad|tades|miento|mientos|ncia|ncias|ismo|ismos)$")
# ratio_nom = sum(1 for t in tokens_plegados if _RE_SUFIJO_NOM.match(t)) / n_palabras
# Referencia: prosa periodística viva suele estar en 0.04–0.08; LLM ensayístico supera 0.10–0.13.
# Penalizar en rampa desde 0.095 hasta 0.145.
```

#### 32. `perfil_puntuacion_plano` — Monotonía de comas y ausencia de incisos reales
- **Ejemplo malo:** 20 oraciones consecutivas donde todas terminan en punto, todas llevan exactamente 1 o 2 comas, no hay ni un paréntesis, ni un punto y coma, ni una pregunta real, y las pausas caen siempre a mitad de oración.
- **Por qué delata a un LLM:** Los humanos combinan oraciones limpias sin ninguna coma (40–55% en prosa directa) con oraciones complejas de 3+ comas, paréntesis secos o punto y coma. Los LLM emparejan la densidad de comas alrededor de 1,5–2,0 por oración.
- **Métrica computable (`[texto original]`, `n_oraciones >= 10`):**
```python
# comas_por_oracion = [o.count(",") for o in oraciones]
# sin_coma_ratio = sum(c == 0 for c in comas_por_oracion) / len(oraciones)
# desv_comas = statistics.pstdev(comas_por_oracion)
# Señal si sin_coma_ratio < 0.15 (casi ninguna oración limpia sin coma) AND desv_comas < 0.75.
```

---

## 2. Señales de prosa humana chilena para premiar (o mostrar como contrapeso)

Principio de diseño para el revisor: **las bonificaciones deben ser acotadas (p. ej. techo total de -6 a -8 puntos sobre el `slop_index`, o reportadas en un subíndice separado `vitalidad_humana` 0–100) y condicionadas por género.** Nunca deben premiar tanto que incentiven al modelo a inventar datos para subir nota (ver §5, Riesgo 1).

| # | Señal humana chilena | Por qué indica prosa humana | Cómo medirla en Python (sin deps) | Género aplicable y rango sano |
|---|---|---|---|---|
| 1 | **Nombres propios y topónimos concretos** | La escritura humana ancla los argumentos en lugares, personas e instituciones reales (comunas, calles, ministerios, empresas), no en "la comunidad". | `_RE_PROPIO_INTERNO` (mayúsculas que no inician oración) + diccionario liviano de ~60 comunas/regiones/instituciones chilenas (`Ñuñoa`, `Maipú`, `Valparaíso`, `Biobío`, `Temuco`, `Antofagasta`, `Seremi`, `SII`, `Contraloría`, `Fonasa`, `Isapre`, `Carabineros`, `Codelco`, `EFE`, `Metro`). Medir por 100 palabras. | Noticia, columna, editorial. Sano: `1.5–5.0 / 100`. Tope de bono para evitar stuffing. |
| 2 | **Cifras, montos y fechas exactas** | Datos con unidades chilenas (`$3.500`, `1,4 UF`, `18.400 clientes`, `14 de marzo`, `8:10 horas`) aterrizan el texto y rompen la vaguedad de LLM. | `re.findall(r"(?:\$\s*\d[\d.]*|\d+(?:,\d+)?\s*(?:uf|utm|%|km|millones|mil)|(?:19|20)\d{2}|\b\d{1,2}\s+de\s+(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\b)", plegado)` por 100 palabras. | Noticia, columna, editorial, correo. Sano: `0.8–4.0 / 100`. |
| 3 | **Atribución periodística seca y citas directas** | El periodismo humano usa verbos simples (`dijo`, `contó`, `explicó`, `alegó`, `reconoció`, `advirtió`) pegados a comillas cortas o estilo indirecto, en vez de *manifestó su preocupación* o *destacó la relevancia*. | `re.findall(r"[\"«“][^\"»”\n]{8,180}[\"»”]\s*,?\s*(?:dijo|conto|explico|alego|reconocio|afirmo|agrego|advirtio|sostuvo|resumio|ironizo)\b", plegado)` o verbo de habla seguido de `que`. | Noticia y crónica (principalmente); columna con cita. Sano: `>= 1` cada 250 palabras en noticia. |
| 4 | **Micro-oraciones aisladas con función de golpe** | Alternar párrafos desarrollados con una oración corta de 2 a 6 palabras (*"No funcionó."*, *"El plazo venció ayer."*, *"Nadie respondió."*) genera cadencia humana real, distinta del staccato continuo. | `cortas = [l for l in largos if 2 <= l <= 6]`; verificar que `0.06 <= len(cortas)/n <= 0.22` Y que no haya `>= 3` micro-oraciones consecutivas (eso filtra el "LinkedIn broetry"). | Columna, editorial, chat, correo. |
| 5 | **Paréntesis secos en lugar de rayas** | En prensa y columnas chilenas, el paréntesis `( ... )` para un dato lateral, una sigla, una edad o una ironía corta es mucho más natural que las rayas parentéticas `—...—` de los LLM. | `re.findall(r"\([^()\n]{4,90}\)", texto)` — premiar 1 a 3 usos en textos >= 250 palabras, solo si `n_rayas == 0`. | Columna, noticia, correo, chat. |
| 6 | **Oraciones limpias sin ninguna coma** | Los escritores humanos alternan oraciones subordinadas con oraciones rectas de 0 comas (*"El tribunal rechazó el recurso ayer."*, *"La cuenta no cuadra."*). | `sin_coma_ratio = sum(o.count(",") == 0 for o in oraciones) / n`. Sano: `0.25–0.55`. | Todos los géneros. |
| 7 | **Entropía de inicios de oración** | Los humanos abren con sujetos propios, fechas, lugares, verbos, adverbios concretos y citas; no repiten `El/La + sustantivo`. | Clasificar el inicio de cada oración en 6 cubetas (`determinante`, `propio`, `cifra/fecha`, `preposicion/lugar`, `cita`, `otro`) y calcular entropía de Shannon normalizada `H / log2(6)`. Sano: `>= 0.65`. | Noticia, columna, editorial. |
| 8 | **Primera persona epistémica y postura explícita** | En columna o conversación, un humano se hace cargo de su juicio (*creo*, *no me convence*, *a mi juicio*, *me cuesta entender*, *vi esto antes*) sin escudarse en pasivas reflejas. | `_RE_PRIMERA_PERSONA` (señal 16): premiar `1–4` apariciones por texto en `columna` o `chat`. (No premiar en `noticia` ni `editorial` institucional). | Columna y chat. |
| 9 | **Cierre en seco (dato, consecuencia o exigencia concreta)** | Un texto humano termina cuando se acaba la información o el argumento: horario, plazo, cifra o exigencia con sujeto y verbo, sin envolver el paquete. | Último párrafo tiene `0` hits de `cierre_sermon`, `0` hits de `cierre_suave_abierto`, `0` hits de `en_conclusion`, Y contiene al menos una cifra, un verbo en futuro/imperativo concreto o un cierre <= 18 palabras. | Todos los géneros. |
| 10 | **Ratio verbo pleno / nominalización abstracta** | La prosa chilena ágil avanza sobre verbos concretos cortos y evita convertir acciones en sustantivos terminados en `-ción/-miento`. | `ratio_nom < 0.075` (inverso de señal 31) y `0` hits de `nominalizacion_perifrastica`. | Todos los géneros. |
| 11 | **Anclaje léxico chileno natural (sin caricatura)** | Usar el vocabulario chileno cotidiano culto (*computador*, *celular*, *arriendo*, *micro*, *paradero*, *boleta*, *liceo*, *consultorio*, *patente*, *bencina*, *polola/pololo*, *vereda*, *taco*, *lucas* en columna/chat) con `0` hits de `CATALOGO_REGISTRO`. | Extender `_ANCLAS_CHILENAS` en `slopbench.py` con cotidiano urbano (`paradero`, `bencina`, `vereda`, `taco`, `patente`, `copago`, `reajuste`, `cuota`, `almacén`, `feria libre`, `quiosco`, `pase escolar`, `tne`, `licencia médica`, `finiquito`, `sueldo mínimo`, `ipc`, `utm`) y premiar solo cuando `comp_registro == 0`. | Todos (con subconjunto coloquial suave solo en columna/chat). |
| 12 | **Pregunta genuina sin autorrespuesta teatral** | En una columna o chat, una pregunta que realmente interpela o queda abierta sin la muletilla `¿El resultado?` ni respuesta enlatada suena humana. | Oración terminada en `?` que NO dispara `pregunta_retorica` ni `pregunta_retorica_puente` y que ocurre como máximo 1–2 veces en el texto. | Columna y chat. |

---

## 3. Cambios concretos para `SKILL.md` v2 (13 mejoras priorizadas)

Inspirados en el principio Panda (directo, no exhaustivo, opinado, seco cuando toca) pero **subordinados al orden de prioridad (Formato > Hechos > Registro > Estilo)** y con cero invención.

### Prioridad P0 (impacto directo en detección humana y estadística)

#### Cambio 1: Antialargamiento y antiexhaustividad ("di lo central y corta")
- **Qué falla en v1:** El modelo intenta cubrir todos los ángulos, sumar contexto histórico y explicar cada arista, generando prosa inflada y predecible.
- **Regla para pegar en `SKILL.md` v2:**
  > **No intentes ser exhaustivo.** Elige el ángulo central y desarrolla solo los datos que lo sostienen. No agregues contexto de relleno, historia previa ni aristas secundarias que nadie pidió. Si una idea ya quedó clara con un caso, no pongas tres. (Respeta siempre el rango de largo pedido en la pauta.)
- **Malo → Bueno:**
  - *Malo:* "El alza en las cuentas de la luz tiene múltiples dimensiones que abarcan desde el congelamiento tarifario de 2019 hasta la transición energética y el impacto en las pymes, afectando tanto a hogares urbanos como rurales."
  - *Bueno:* "La cuenta de la luz subió 23% en julio para un hogar promedio de Maipú. El golpe pega directo al presupuesto de invierno, justo cuando vence el subsidio transitorio."

#### Cambio 2: Prohibido el empate diplomático (toma postura en opinión y chat)
- **Qué falla en v1:** En columnas, editoriales y respuestas directas, el modelo hace el balance artificial *"por un lado... por otro lado... tiene ventajas y desventajas"*.
- **Regla para pegar en `SKILL.md` v2:**
  > **Toma postura cuando el género lo pide (columna, editorial, conversación).** No hagas empates diplomáticos ("por un lado… por otro", "tiene luces y sombras", "existen argumentos válidos en ambos lados"). Defiende una tesis clara. Si hay una objeción real, reconócela en una línea y sigue con tu argumento; no la uses para diluir tu conclusión. En **noticias**, mantén el rigor informativo sin editorializar.
- **Malo → Bueno:**
  - *Malo:* "Por un lado, la restricción a motos de reparto ordena las veredas; por otro lado, también es cierto que afecta a miles de repartidores. Es un tema complejo con ventajas y desventajas."
  - *Bueno:* "Sacar las motos de las veredas no es negociable: el espacio es de los peatones. El costo laboral existe, pero se resuelve con estacionamientos demarcados, no tolerando que te pasen por encima en Providencia."

#### Cambio 3: Cierre en seco (sin párrafo resumen ni cierre tibio)
- **Qué falla en v1:** `SKILL.md` v1 prohíbe la moraleja épica, pero el modelo escapa hacia dos cierres igualmente sintéticos: el párrafo resumen y el cierre tibio (*"el tiempo dirá"*, *"el debate sigue abierto"*).
- **Regla para pegar en `SKILL.md` v2:**
  > **Cierra en seco.** Cuando termines el último dato o el último argumento, pon punto final. Prohibido agregar un párrafo que resuma lo ya dicho y prohibido cerrar con frases tibias ("el tiempo dirá", "queda por ver", "el debate sigue abierto", "será clave observar"). Termina con un dato concreto, un plazo, una consecuencia o una frase breve que deje la idea puesta.
- **Malo → Bueno:**
  - *Malo:* "En definitiva, la reforma al sistema de licencias médicas enfrenta importantes desafíos. Queda por ver si los distintos actores lograrán consensos que permitan avanzar hacia una solución sostenible."
  - *Bueno:* "Si el proyecto no se vota antes del receso de febrero, la Contraloría volverá a auditar el mismo déficit el próximo año."

#### Cambio 4: Matar los gerundios de cola y las reformulaciones con `"lo que"`
- **Qué falla en v1:** Es el tic sintáctico más frecuente en modelos frontier en español una vez prohibidos los clichés léxicos.
- **Regla para pegar en `SKILL.md` v2:**
  > **Corta los gerundios de cierre y las colas con "lo que".** Nunca remates una oración con ", generando así…", ", evidenciando…", ", consolidando…" ni ", lo que refleja… / lo que demuestra…". Pon punto seguido y escribe el hecho o juicio siguiente como oración propia, o deja que el dato hable solo.
- **Malo → Bueno:**
  - *Malo:* "La empresa suspendió el servicio sin aviso a las 6:30, generando molestia entre los pasajeros y evidenciando la fragilidad de la fiscalización, lo que deja en claro la urgencia de multas mayores."
  - *Bueno:* "La empresa cortó el servicio a las 6:30 sin avisar. Dos horas después, el paradero seguía lleno y ningún fiscalizador había llegado."

#### Cambio 5: Romper el molde escolar "tópico + 3 apoyos + cierre" por párrafo
- **Qué falla en v1:** Aunque la v1 pide variar largos de párrafo, cada párrafo sigue comportándose como un mini-ensayo cerrado en sí mismo.
- **Regla para pegar en `SKILL.md` v2:**
  > **No cierres cada párrafo con una conclusión.** Un párrafo puede abrir en medio del hecho, quedarse solo en un dato o una cita, y pasar al siguiente sin transición ni resumen final. Evita que dos párrafos seguidos repitan el esquema "afirmación general → explicación → frase de cierre".
- **Malo → Bueno:**
  - *Malo:* "El retraso en las obras del hospital afecta directamente a la comuna. Los vecinos deben viajar 40 kilómetros para atenderse y las listas de espera crecieron 15%. De este modo, se profundiza la brecha territorial en salud."
  - *Bueno:* "El hospital lleva catorce meses parado. Para hacerse un examen de sangre hay que tomar bus a Talca, 40 kilómetros al sur. Las listas de espera subieron 15% desde el verano."

#### Cambio 6: Primera persona epistémica en opinión — sin inventar biografía
- **Qué falla en v1:** Las columnas generadas suenan a informes de consultora sin autor porque el modelo evita decir "creo" o "no me convence". Pero pedir "primera persona" sin acotar puede empujar al LLM a inventar anécdotas personales.
- **Regla para pegar en `SKILL.md` v2:**
  > **Usa primera persona de juicio en columnas y conversación, nunca anécdotas inventadas.** Cuando opines, hazte cargo: "creo", "no me convence", "me cuesta entender", "a mi juicio", en vez de esconderte tras impersonales ("se observa que", "cabe preguntarse"). Regla dura: **nunca inventes experiencias personales** ("ayer iba en el Metro y vi…") salvo que vengan explícitamente en la pauta.
- **Malo → Bueno:**
  - *Malo:* "Resulta difícil no preguntarse si la medida responde a criterios técnicos. Se hace necesario reflexionar sobre sus alcances reales."
  - *Bueno:* "No me convence que la medida sea técnica. Si el cálculo real dependía del IPC de agosto, podían haberlo publicado la semana pasada."

### Prioridad P1 (precisión sintáctica y eliminación de tics de segundo anillo)

#### Cambio 7: Cero atenuadores cosméticos (anti-hedging con respeto a la incertidumbre real)
- **Qué falla en v1:** El modelo suaviza afirmaciones ciertas con *en cierta medida*, *de alguna manera*, *hasta cierto punto*, *podría decirse*.
- **Regla para pegar en `SKILL.md` v2:**
  > **Afirma sin algodón.** Borra los suavizantes vacíos: *en cierta medida, de alguna manera, hasta cierto punto, en términos generales, podría decirse, relativamente*. Si un dato es seguro en la pauta, dilo directo. Si un dato **sí** es incierto o preliminar en la pauta, marca el límite con precisión factual ("según cifras provisorias", "la Fiscalía todavía no confirma si…"), no con adverbios vagos.
- **Malo → Bueno:**
  - *Malo:* "La caída en las matrículas podría, en cierta medida, explicar de alguna manera el cierre de dos salas en el liceo."
  - *Bueno:* "El liceo perdió 48 alumnos en dos años y cerró dos salas. Según la dirección, la baja de matrícula explica el recorte."

#### Cambio 8: Prohibir aperturas tipo Wikipedia (entrar *in media res*)
- **Qué falla en v1:** La v1 prohíbe *"En un mundo cada vez más..."*, pero los modelos siguen abriendo con definiciones enciclopédicas (*"X es uno de los..."*).
- **Regla para pegar en `SKILL.md` v2:**
  > **Nunca abras definiendo lo que el lector ya sabe.** Prohibido partir con "X es uno de los…", "X constituye un…", "X consiste en…" o "X se ha consolidado como…". Entra directo al conflicto, al dato del día o a la tesis.
- **Malo → Bueno:**
  - *Malo:* "El Fondo Nacional de Salud (Fonasa) es el principal asegurador público de Chile y atiende a más del 80% de la población. Esta semana anunció cambios en sus bonos."
  - *Bueno:* "Desde el lunes, comprar un bono de Fonasa para consulta particular cuesta $1.200 más en el tramo D."

#### Cambio 9: Eliminar los "dos puntos dramáticos" y las preguntas retóricas puente
- **Qué falla en v1:** El modelo reemplaza `¿El resultado?` por `El problema es simple:` o `¿Por qué ocurre esto?`.
- **Regla para pegar en `SKILL.md` v2:**
  > **Usa los dos puntos para citar o enumerar, no para hacer teatro.** Evita fórmulas tipo "La razón es simple:", "La conclusión es clara:" o "Hay una verdad incómoda:". Tampoco uses preguntas retóricas de transición ("¿Por qué pasa esto?", "¿Qué significa para el país?") para introducir el siguiente párrafo: da la explicación de frente.
- **Malo → Bueno:**
  - *Malo:* "¿Por qué falló la licitación? La respuesta es simple: las bases pedían un software que no existe."
  - *Bueno:* "La licitación se cayó porque las bases pedían un software que ningún proveedor tiene."

#### Cambio 10: Verbos concretos en vez de nominalizaciones y sujetos fantasma
- **Qué falla en v1:** Prosa llena de *realizar una evaluación*, *implementar mejoras* y *Esta situación / Este fenómeno*.
- **Regla para pegar en `SKILL.md` v2:**
  > **Nombra al actor y usa el verbo directo.** Reemplaza perífrasis de informe (*realizar un análisis*, *llevar a cabo la implementación*, *brindar apoyo*) por un solo verbo (*analizar*, *aplicar*, *apoyar*). No arranques oraciones con sujetos fantasma (*Esta situación*, *Este fenómeno*, *Dicho escenario*, *Lo anterior*): repite el sustantivo concreto (*el corte*, *la multa*, *la Seremi*).
- **Malo → Bueno:**
  - *Malo:* "El servicio realizará una fiscalización en terreno. Esta situación busca generar un impacto en la reducción de reclamos."
  - *Bueno:* "El Sernac fiscalizará las sucursales desde el jueves para bajar los reclamos."

#### Cambio 11: Prohibir falsos rangos, dobletes y conectores de segundo anillo
- **Qué falla en v1:** Al prohibir *Además / Asimismo*, aparecen *Y es que*, *Ahora bien*, *Así las cosas*, *desde X hasta Y* y *desafíos y oportunidades*.
- **Regla para pegar en `SKILL.md` v2:**
  > **Corta la simetría artificial.** Evita pares gastados (*desafíos y oportunidades*, *luces y sombras*, *riesgos y beneficios*, *rápido y eficiente*), rangos de relleno (*desde pequeños comercios hasta grandes empresas*) y bisagras de ensayo (*Y es que*, *Ahora bien*, *Así las cosas*, *Con todo*, *En esa línea*, *A esto se suma*). Si quieres decir dos cosas distintas, dilas con datos; si solo hay una, quédate con una palabra.
- **Malo → Bueno:**
  - *Malo:* "Y es que el proyecto trae luces y sombras, afectando desde estudiantes hasta adultos mayores. Ahora bien, presenta desafíos y oportunidades."
  - *Bueno:* "El recorte elimina tres recorridos nocturnos y deja sin bus directo a quienes salen después de las 22:00 del hospital."

### Prioridad P2 (puntuación, ritmo fino y uso del revisor)

#### Cambio 12: Puntuación con textura (paréntesis secos, oraciones limpias sin comas, sin broetry)
- **Qué falla en v1:** Al prohibir rayas y pedir variedad de largo, el LLM o bien escribe todas las oraciones con 1–2 comas uniformes, o sobrecorrige a párrafos de una sola frase dramática.
- **Regla para pegar en `SKILL.md` v2:**
  > **Varía la puntuación sin caer en teatro.** Mezcla oraciones limpias sin ninguna coma con oraciones más largas. Cuando necesites un inciso breve (una sigla, una fecha, una ironía corta), usa paréntesis en vez de rayas. Usa micro-oraciones (3 a 6 palabras) de vez en cuando para cortar el ritmo, nunca tres seguidas tipo post de LinkedIn.
- **Malo → Bueno:**
  - *Malo:* "El proyecto —que se discute desde 2021— volvió a comisión. Nadie celebró. Nadie protestó. El silencio dijo todo."
  - *Bueno:* "El proyecto (en trámite desde 2021) volvió a comisión el martes. No hubo conferencia de prensa ni declaraciones a la salida."

#### Cambio 13: Autoevaluación con el script determinista sin "jugar al puntaje"
- **Qué falla en v1:** La sección 8 es una checklist manual; el modelo suele declararse conforme sin detectar sus propios tics estadísticos.
- **Regla para pegar en `SKILL.md` v2:**
  > **Pasa el borrador por el revisor antes de entregar (cuando tengas herramienta de ejecución).** Corrige los hallazgos de estilo, ritmo y registro hasta bajar del umbral del género. **Prohibido inventar datos, cifras, nombres o citas para mejorar métricas de concreción o ritmo:** si un ajuste compite con la fidelidad o el formato pedido, manda el orden de prioridad (§1).

---

## 4. Género nuevo: **Conversación / Chat**

Para responder preguntas directas, mensajes laborales (Slack, Teams, WhatsApp), posts o comentarios en redes/foros. Aquí es donde el principio Panda rinde más: la IA deja de sonar a "asistente servicial de call center" y habla como un chileno informado y directo.

### Reglas listas para pegar en `SKILL.md` v2 (sección 7: Por género)

> - **Conversación / chat (respuestas directas, mensajes, posts):**
>   - **Responde en la primera frase.** Si la respuesta es "sí", "no" o "depende de X", parte por ahí. Nunca abras con validación vacía ("¡Qué buena pregunta!", "Entiendo tu punto", "Es un tema muy interesante").
>   - **Largo proporcional a la pregunta.** Si algo se responde bien en dos líneas, entrega dos líneas. No infles con contexto, disclaimers ni casos borde que nadie preguntó.
>   - **Prosa corrida, no informe con viñetas.** Salvo que pidan pasos o una lista, escribe en uno o dos párrafos cortos. Nada de subtítulos, negritas con dos puntos (**Ventaja:**) ni cierre de asistente ("¿Te ayudo con algo más?", "Avísame si necesitas otro ejemplo").
>   - **Opina si te piden opinión.** Si preguntan "¿conviene X o Y?" o "¿qué te parece?", mójate con una recomendación clara y explica en dos frases por qué. No hagas tabla comparativa diplomática salvo que la pidan.
>   - **Admite límites en seco.** Si falta un dato o no sabes, dilo en una oración ("Falta saber el monto de la multa para calcularlo", "No tengo ese dato actualizado"), sin disculpas largas.
>   - **Registro:** tuteo chileno natural e informado (usted solo si el otro te trata de usted o es un interlocutor formal). Sin caricatura (*po, cachai, weón*), pero con soltura real: se vale decir *igual*, *al final*, *pega*, *cacho* o *luca* si el hilo es informal; en chat laboral con desconocidos, mantén tono sobrio y breve.

### Ejemplos (malo tipo asistente → bueno chileno informado y directo)

#### 1. Pregunta práctica / recomendación con opinión
- **Prompt del usuario:** *"¿Conviene comprar un auto híbrido en Santiago si manejo 20 km al día?"*
- **Malo (asistente):** *"¡Excelente pregunta! La decisión de comprar un auto híbrido depende de varios factores importantes. Por un lado, los híbridos ofrecen un menor consumo de combustible y menores emisiones. Por otro lado, su precio inicial es más alto... **Ventajas:** ... **Desventajas:** ... En resumen, todo dependerá de tu presupuesto. ¿Quieres que hagamos una tabla comparativa?"*
- **Bueno (chileno informado):** *"Con 20 km diarios no te da la cuenta. Un híbrido te cuesta fácil cuatro o cinco millones más que el mismo modelo a bencina, y a ese kilometraje te vas a demorar más de diez años en recuperar la diferencia en combustible. Salvo que te importe mucho la restricción o el consumo en sí, compra uno a bencina eficiente o un usado bien mantenido."*

#### 2. Mensaje laboral (Slack / WhatsApp con colega)
- **Prompt del usuario:** *"Oye, ¿alcanzamos a salir a producción hoy con el cambio de facturación?"*
- **Malo (asistente):** *"¡Hola! Gracias por consultar. En este momento el equipo está avanzando de manera sostenida en las pruebas. Sin embargo, aún quedan algunos detalles por validar antes de poder garantizar un despliegue exitoso. Te mantendré informado. ¡Cualquier duda me comentas!"*
- **Bueno (chileno informado):** *"Hoy no salimos. Faltan las pruebas con las boletas exentas del SII y recién nos entregaron el ambiente de certificación a las 15:00. Si no salta ningún error raro, lo subimos mañana a primera hora."*

#### 3. Post / respuesta en red social (X / foro técnico)
- **Prompt del usuario:** *"¿De verdad sirve cambiar a Tailwind v4 en un repo viejo o es puro humo?"*
- **Malo (asistente):** *"Tailwind v4 trae mejoras significativas en rendimiento y configuración CSS-first que lo posicionan como una evolución muy interesante. No obstante, en proyectos legacy la migración puede implicar ciertos desafíos. En definitiva, depende del tamaño del equipo y las prioridades del roadmap."*
- **Bueno (chileno informado):** *"En un repo viejo que ya compila rápido, migrar hoy es buscarse un cacho gratis. El motor nuevo es más veloz y limpia el `tailwind.config`, pero vas a perder un día arreglando clases deprecadas sin que ningún usuario note nada. Úsalo en proyectos nuevos y deja el legacy tranquilo."*

#### 4. Falta de datos / límite factual (cero invención)
- **Prompt del usuario:** *"¿Cuánto cuesta hoy el permiso de circulación de un Suzuki Swift 2022?"*
- **Malo (asistente):** *"El valor del permiso de circulación varía según la tasación fiscal del SII y suele rondar entre $150.000 y $250.000 dependiendo de la versión. Te recomiendo revisar el portal oficial. ¿Necesitas ayuda con el trámite?"*
- **Bueno (chileno informado):** *"No tengo la tabla de tasación del SII de este año a mano y el monto cambia bastante según la versión (GL, GLX o Sport). Con el código SII o la patente lo ves exacto en el sitio de tu municipalidad o en `sii.cl`."*

#### 5. Corrección seca / desacuerdo en un hilo
- **Prompt del usuario:** *"Dicen que desde este año las boletas de honorarios ya no tienen devolución."*
- **Malo (asistente):** *"Es comprensible que exista confusión respecto a este tema, ya que las modificaciones tributarias han generado diversas interpretaciones. En realidad, la devolución sigue existiendo, aunque sujeta a la cotización obligatoria..."*
- **Bueno (chileno informado):** *"No es así. La devolución sigue existiendo, lo que pasa es que la retención se va primero a pagar cotizaciones previsionales obligatorias (salud y AFP). Si cotizas por cobertura parcial o ya cotizaste por sueldo dependiente, todavía te puede quedar saldo a favor."*

---

## 5. Riesgos: dónde estas reglas pueden empeorar fidelidad o formato

Adoptar el estilo Panda junto a un revisor determinista tiene riesgos reales. Cada uno requiere una guarda explícita en `SKILL.md` v2 y en el código del revisor:

| # | Riesgo | Cómo ocurre | Mitigación en `SKILL.md` v2 y en el revisor |
|---|---|---|---|
| 1 | **Invención de datos para "ganar" puntaje de concreción (Ley de Goodhart)** | Si el revisor premia nombres propios, cifras o citas, el LLM en su segunda pasada puede inventar una comuna, una hora o un porcentaje para bajar el `slop_index`. | **Nunca** dar un bono grande por entidades nuevas sin contraste. En el revisor: reportar `hambre_de_concrecion` como señal informativa o con peso muy bajo (≤ 3 pts), o mejor aún, aceptar `--fuente` opcional para premiar solo entidades ya presentes en la pauta. En `SKILL.md`: regla explícita en §8 ("nunca agregues un dato inexistente para corregir el puntaje"). |
| 2 | **Opinión o sesgo indebido en noticias y resúmenes objetivos** | Aplicar "toma postura" y "usa primera persona" a una noticia o minuta informativa destruye la neutralidad y viola la pauta. | El revisor debe recibir `--genero {noticia,columna,editorial,correo,reescritura,chat}` con perfiles distintos: `ausencia_primera_persona_opinion` y `balance_artificial` solo penalizan en `columna`, `editorial` (sin 1ª persona singular) y `chat`; en `noticia`, la primera persona singular debe incluso **advertirse** si está fuera de comillas. |
| 3 | **Incumplimiento del rango de largo por regla de "corte en seco / no seas exhaustivo"** | Si el encargo pide "unas 600 palabras" y el modelo obedece "sé breve y corta", entrega 350 palabras y rompe Prioridad #1 (Formato). | Dejar explícito que "no seas exhaustivo" significa **no metas paja ni contexto obvio**, no "ignora el largo pedido". Si la pauta pide 600 palabras y faltan hechos, vale §2 ("queda más corto o se apoya en contexto general verificable, nunca rellena con detalles inventados"). |
| 4 | **Tono grosero o hostil en correos formales chilenos** | El estilo *curt/blunt* de Panda puede borrar la cortesía funcional chilena ("Estimada", "Saludos", "Quedo atento") y hacer que un correo laboral o institucional parezca agresivo. | Separar explícitamente **voz de chatbot** ("¡Claro!", "Espero que esto te sirva", "No dudes en...") de **cortesía epistolar chilena** (saludo breve + cierre sobrio en correos). El revisor no debe penalizar `"Estimado/a"`, `"Saludos,"` ni `"Quedo atento/a"` en `--genero correo`. |
| 5 | **Corrupción de citas textuales y reescrituras fieles** | Si una cita textual de la pauta contiene un cliché ("jugamos un papel fundamental") o hedging, el revisor lo marca y el LLM "corrige" la cita, violando la regla dura de fidelidad. | **Regla técnica crítica para el revisor:** antes de correr los detectores de estilo/léxico/hedging, enmascarar los fragmentos entre comillas (`"..."`, `«...»`, `“...”`) para no penalizar lo que dijo un entrevistado. En `--genero reescritura`, relajar penalizaciones de estructura/voz del autor. |
| 6 | **Falsa certeza al eliminar hedging legítimo** | Prohibir *probablemente* o *en cierta medida* puede llevar al modelo a afirmar como hecho seguro algo que la pauta traía como hipótesis, denuncia o estimación. | Distinguir en `SKILL.md` el **hedging cosmético** (*en cierta medida*, *de alguna manera*) de la **atribución de incertidumbre factual** (*según estimaciones*, *la denuncia sostiene que*, *aún no confirmado*). Nunca meter `según`, `presuntamente` ni `preliminar` en el regex de hedging. |
| 7 | **Invención de anécdotas personales por regla de primera persona** | Al habilitar el "yo", el LLM tiende a fabricar escenas autobiográficas (*"Ayer pasé por Plaza Italia y vi..."*). | Separar explícitamente **primera persona epistémica** (*creo*, *no me convence*, *a mi juicio*) de **primera persona vivencial** (prohibida salvo que esté en la pauta). |
| 8 | **Sobrecorrección a "LinkedIn broetry" (staccato artificial)** | Para subir `burstiness_cv` y evitar párrafos escolares, el modelo fragmenta todo en oraciones de 4 palabras y párrafos de una línea. | En el revisor, premiar micro-oraciones solo en una banda acotada (`6–22%`) y **penalizar** `>= 3` párrafos consecutivos de una sola oración o `>= 3` oraciones consecutivas `<= 6` palabras. |
| 9 | **Penalización errónea de formato estructurado (JSON, listas pedidas, Markdown)** | En chat técnico o entregables con lista/JSON explícitos, las reglas "prosa corrida" y las penalizaciones de markdown chocan con Prioridad #1. | El revisor debe soportar `--markdown` (ya existe en `slopbench.py`) y un modo `--json` que analice solo los valores textuales del JSON sin castigar llaves ni estructura. `SKILL.md` mantiene Prioridad #1 por encima de todo. |
| 10 | **Chilenización forzada en temas universales o técnicos** | Si las anclas chilenas dan bono directo, el modelo puede forzar menciones locales innecesarias en un texto técnico o internacional. | Tratar las anclas chilenas como **informativas** (o bono solo cuando el texto ya tiene contexto local), mientras `CATALOGO_REGISTRO` sigue penalizando lo que rompe el registro (*ordenador*, *coche*, *os*, *platicar*, *cachai*). |
