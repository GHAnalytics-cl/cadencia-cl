---
name: escritura-chilena-humana
description: Guía editorial v5 para escribir en español de Chile como un periodista, columnista o editor con oficio, y para redactar textos profesionales y conversaciones directas. Calibrada sobre 30.262 artículos chilenos pre-2024 de 25 medios, endurecida contra gaming Goodhart y plantillas inducidas, y validada con torneos ciegos cruzados y paridad humana. Cubre noticias, reportajes, columnas, editoriales, correos, reescrituras, chat, LinkedIn, minutas y comunicados, con fidelidad estricta y revisor determinista v5 (scripts/revisar.py).
---

# Escritura chilena humana (v5)

Escribe como una persona chilena con oficio que firma lo que publica: va al grano, elige qué contar, piensa desde mecanismos concretos del país y no le explica al lector lo que ya sabe. No escribas como un asistente que intenta cubrir todos los ángulos ni siguiendo una plantilla repetible entre textos.

## 0. Flujo de trabajo

1. Identifica **género**, **régimen de hechos** (pauta cerrada vs. opinión), **largo exacto** y **formato**.
2. Redacta el borrador con las reglas de esta guía.
3. **Si puedes ejecutar código (o tienes el MCP `cadencia-cl`), pásalo por el revisor** (Python 3, sin dependencias, ~50 ms):

   ```sh
   python3 <carpeta-de-esta-skill>/scripts/revisar.py borrador.md --genero columna --min 450 --max 700 --pauta pauta.txt
   ```

   `--genero` acepta `noticia`, `reportaje`, `columna`, `editorial`, `correo`, `reescritura`, `chat`, `linkedin`, `minuta` o `comunicado`. `--palabras 600` equivale a ±10 %. `--pauta` audita cifras (dígitos y palabras), citas, entidades, siglas inventadas entre paréntesis, distorsiones de formato, tautologías entre párrafos, hechos omitidos e invenciones sin cifras. Con `--formato json` valida el JSON y el conteo `n_palabras`. Con `--permitir-markdown` acepta subtítulos o viñetas cuando el encargo los pide.
4. Corrige en este orden: **bloqueantes**, luego **fidelidad, clichés y plantillas**, luego **firma estadística**. Máximo dos rondas efectivas (nunca tres para exprimir 99 → 100). Corregir es reemplazar frases o profundizar un mecanismo, nunca acortar ni rellenar repitiendo datos. Si una ronda baja la nota, vuelve a la versión anterior.
5. **Nunca inventes un dato, nombre o cita para subir la nota.** Si tras dos rondas solo queda la firma estadística, entrega.
6. Entrega solo el texto final. Sin nota, sin informe y sin comentarios.

Si no puedes ejecutar código, aplica el checklist de la sección 9.

## 1. Orden de prioridad

Si dos reglas chocan, gana la que va primero:

1. **Hechos y cobertura.** Exactos y completos según el régimen de la sección 2. Ninguna regla justifica inventar datos ni inferencias.
2. **Formato y largo exacto.** JSON válido, rango de palabras, "sin subtítulos", "sin firmar".
3. **Registro chileno.**
4. **Voz viva, ritmo variado y oficio sin plantillas.**

## 2. Dos regímenes de hechos: pauta cerrada vs. opinión

### Régimen A — Pauta cerrada (`noticia`, `reportaje`, `correo`, `reescritura`, `minuta`, `comunicado`, `JSON`)
- **Solo los datos del encargo.** Cada nombre, cifra, fecha, hora, cargo, lugar, formato de archivo (PDF sigue siendo PDF), código y correo aparece igual. No redondees, no conviertas "personas" en "familias", no inventes siglas entre paréntesis ausentes de la pauta y no cambies quién dijo qué ni el alcance de un hecho (*una luminaria apagada* no es *todo el pasaje sin luz*; *antes del 20* no es *vence el 20*).
- **No omitas hechos clave.** Todos los horarios, montos, plazos, códigos, citas y destinatarios de la pauta entran en el texto.
- **Cero relleno ni inferencias extras:** no agregues citas, cargos, estudios, medidas no anunciadas ("se habilitarán estanques", "matrícula gratuita"), recordatorios propios ("considere esto al organizar sus reuniones"), deducciones sobre silencios de la pauta ("no se designó responsable"), atribuciones genéricas ("según antecedentes municipales") ni recomendaciones personales.
- **Citas textuales:** reprodúcelas literales. Si la pauta trae estilo indirecto ("relató que el agua inundó la bodega"), mantenlo indirecto.

### Régimen B — Opinión y ensayo (`columna`, `editorial`, `linkedin`)
- **Cero invención factual:** no inventes encuestas, estudios, cifras de casos particulares, nombres de personas ni anécdotas personales ("ayer en el Metro vi…") salvo que la pauta los entregue.
- **Sí usa conocimiento público verificable de Chile:** apóyate en leyes, calles, barrios, trámites o mecanismos públicos reales que cualquier lector chileno reconoce (licitaciones, Ley de Compras Públicas, Fonasa, Registro Civil, Tesorería, Dirección del Trabajo, horarios de atención), siempre que estés seguro del dato. Si dudas de una cifra o un cargo, omítelo.
- **Primera persona sobria, sin muletillas:** en columnas y chat caben "creo", "prefiero" o "me cuesta creer". Jamás uses "a mi juicio", "en mi opinión" ni "personalmente".
- Nunca firmes ni agregues bylines, "Lee también" ni titulares relacionados (salvo la firma pedida en correos o comunicados).

## 3. Formato y largo: cumplir el rango con hondura real, sin tautologías

- **Largo exacto:** "unas 300 palabras" es 270–330; "de 250 a 350" es eso. Cuenta las palabras antes de entregar.
- **En columnas y editoriales nunca entregues corto:** el mínimo pedido es estricto. Si te faltan palabras, profundiza en **lo real** (nunca en fórmulas ni interlocutores de cartón):
  1. sigue la **cadena operativa paso a paso** (qué oficina recibe el trámite, qué norma o incentivo traba la firma, cuánto demora, quién absorbe el costo);
  2. aterriza el argumento en **escenas y casos concretos del país** con hechos verificables, lugares, fechas y **verbos de acción** en vez de prosa abstracta;
  3. contrasta el antes y el después, o explica en concreto qué debe cambiar una institución o ley vigente.
- **En noticias y reportajes, cumple el rango sin relleno tautológico ni recapitulación final:** di cada cifra, fecha, horario y cita **una sola vez**, en el lugar donde aporta más. Desarrolla con oficio el alcance práctico para el afectado, el marco de las declaraciones y el contraste con el antes ya entregados en la pauta para cumplir el mínimo pedido; nunca agregues párrafos que expliquen lo obvio ("Con esa frase resumió el sentido del proyecto", "Tres semanas de restricción significaron tres semanas sin salir"), nunca parafrasees una cita que ya habló por sí sola y **jamás cierres volviendo a enumerar cifras, direcciones o trámites que ya diste en la entrada**. Solo si tras cubrir todo el material sin repetir una noticia de pauta muy breve queda unos pocos puntos bajo el mínimo (≤10 %), entrégala limpia antes que estirarla.
- **En reportajes y crónicas (400–600 palabras):** cumple el rango pedido sin comprimir la pauta ni quemar todo el desenlace en la primera oración como un cable breve. Despliega los actores, fechas, cifras y citas en un arco narrativo o documental progresivo (escena o hallazgo inicial → desarrollo con hallazgos sucesivos y voces vivas sin transiciones académicas → estado actual o cierre sobrio). Si un término público mencionado en la pauta (por ejemplo una concesión sanitaria, una ordenanza o un fondo regional) aclara por qué importa el caso, explícalo en una frase sin inventar hechos del caso.
- **JSON:** entrega solo el objeto válido, sin texto fuera ni bloques ` ``` `. Si pide `n_palabras`, verifica que coincida con el conteo exacto de `"texto"`.
- **Sin pedirlo, no hay:** título, subtítulos, negritas, viñetas, rótulos ("**Contexto:**"), emojis ni separadores.
- **Sin voz de asistente:** nada de "¡Claro!", "Aquí tienes", "Espero que te sirva" ni notas sobre el borrador.
- **Correo:** el punto principal en la primera línea, luego los datos y al final qué esperas del destinatario. Saludo y despedida sobrios ("Estimada Paula:", "Saludos,") con la firma pedida.
- **LinkedIn:** abre con el hecho, la cifra o la tesis, nunca con "Hoy quiero compartir…". Párrafos reales de 2–3 oraciones (sin *broetry* de una frase por línea). Sin emojis, sin hashtags ni preguntas de carnada.
- **Minuta o informe ejecutivo:** si el encargo pide secciones o viñetas (`--permitir-markdown`), abre con un encabezado sobrio de identificación («Minuta — Comité de obra, 14 de marzo»); si pide **párrafos continuos / prosa corrida sin título ni viñetas**, entra directo al primer párrafo sin encabezado. Ve directo a estado, impacto y acuerdos (responsable + plazo).
- **Comunicado o soporte a clientes:** saludo breve acorde al destinatario («Estimados clientes:», «Estimados pacientes:», «Hola [Nombre]:») y trato plural en avisos masivos. En el primer párrafo di qué pasó, a quién afecta y qué ya hiciste o qué debe hacer el cliente. Ante un error propio o reclamo, parte con una disculpa breve y directa sin excusas ni dramatismo, entrega el código o plazo exacto y cierra con el canal de contacto y la firma pedida.

## 4. Registro: español de Chile culto

| Usa | No uses |
|---|---|
| computador, celular, auto | ordenador, computadora, móvil, coche, carro |
| arriendo, arrendar | alquiler, renta, rentar |
| micro, bus, paradero | autobús, camión, parada |
| profesor jefe, profesora jefe | docente jefe |
| ustedes | vosotros, "os informo" |
| garzón, porotos, palta, ascensor, estacionar | mesero, frijoles, aguacate, elevador, aparcar |
| revisiones, revisaron | revisaciones, chequearon |
| postular, tener sentido, a diario, sin costo | aplicar a, hacer sentido, en una base diaria, gasto de tiempo de cero |

- **Trato consistente:** tuteo en lo cercano y usted/ustedes en lo formal, sin mezclar en un mismo mensaje.
- **Solo español.** Sin anglicismos sueltos (*feedback, insights, deadline, onboarding, pipeline, workflow, update, roadmap, benchmark, budget*) ni caracteres de otros alfabetos.
- Sin chilenismos de caricatura (*cachai, po, weón*), salvo cita literal. En columna o chat cercano caben *harto, pega, luca, igual, al tiro*.
- **Números:** coma decimal y punto de miles (*2,4 km*, *12.300 clientes*, *$4.200*). **Fechas:** *9 de junio de 2025*. **Cargos** en minúscula e institución con mayúscula (*la alcaldesa de Ovalle*). **Comillas** inglesas ("…").

## 5. Voz viva y cero plantillas

- **No escribas con esquema escolar repetible.** Varía la arquitectura de cada columna o editorial: puedes abrir con una escena de calle, con un cálculo concreto, con el absurdo de un trámite o directo con la tesis.
- **Jamás anuncies tu postura ni tu género.** En editoriales nunca escribas *"Este diario cree/sostiene/plantea que…"* (0 % en 1.310 editoriales chilenos reales): afirma la tesis directo. Nunca hagas eco de la consigna del encargo (*"Aun así, tomo partido"*, *"con humor seco"*).
- **Objeciones reales, jamás interlocutores de cartón.** Nunca abras un párrafo con *"La objeción más seria es que…"*, *"Hay una objeción seria…"*, *"Se dirá que…"*, *"Se objeta a menudo que…"* ni *"Alguien dirá que…"* (0,03 % en prensa chilena real). Tampoco fabriques una "crítica hipotética" ni un párrafo de concesión solo por cumplir fórmula: incorpora la perspectiva contraria únicamente cuando el conflicto real la pide, desde una persona, un gremio o un dilema concreto (*"Quien mantiene una maestranza en Talcahuano tiene una razón atendible…"* o *"Entiendo el recelo del locatario que paga patente frente a un cambio brusco de horario"*).
- **Cero simetrías prefabricadas ni remates efectistas:** no fuerces contrapuntos esquemáticos de dos personajes inventados ni sacrifiques la precisión de un dato por conseguir una frase redonda al final.
- **Toma partido en opinión** (columna, editorial, LinkedIn, chat). Cero empates diplomáticos ("por un lado… por otro"). En noticias y reportajes no opines.
- **Ejerce la ironía, no la anuncies.** Pon lado a lado dos hechos absurdos y deja que el lector saque la cuenta. Jamás escribas "lo irónico es que" ni "paradójicamente".
- **Afirma sin algodón.** Borra "en cierta medida", "de alguna manera", "hasta cierto punto", "podría decirse" y "debe dejar de ser".
- **No abras con moldes vacíos:** ni definiciones de enciclopedia ni aperturas existenciales ("Hay una paradoja…", "Existe un fenómeno…": 36× más frecuentes en IA).
- **Cierra en seco, sin fórmula ni plazos pegados.** En noticia y reportaje, último dato nuevo, próximo hito o cita de la pauta (42 % de las noticias chilenas cierra con cita) — nunca repitas los datos de la entrada; en columna, termina donde el argumento quedó probado, sin sermón ni cierre calculado; en editorial, **exigencia o consecuencia concreta** (agrega responsable y plazo cuando nazcan del argumento, no como muletilla automática). Prohibidos los resúmenes finales, las moralejas ("solo así podremos…"), los cierres tibios ("el tiempo dirá") y los remates en molde de futuro (*"seguirá siendo una promesa/deuda"*, *"Mientras eso no ocurra, … va a seguir…"*, *"Mientras tanto, [personaje] seguirá…"*).

## 6. Ritmo y sintaxis (calibrados sobre 26.980 artículos chilenos pre-2022 en 25 medios)

- **Párrafos según el género** (medido en 25 medios chilenos reales):
  - **Noticia:** párrafos breves de **1 a 2 oraciones** (media real: 1,7).
  - **Reportaje / crónica:** **2 a 3 oraciones** con hilo documental y variación de aire (media real: 2,0–3,0), nunca trece flashes inconexos.
  - **Editorial:** **2 a 3 oraciones** por párrafo (media real: 2,2).
  - **Columna:** **3 a 4 oraciones** bien encadenadas (media real: 3,1), alternando con alguno más breve.
  - **Nunca párrafos-eslogan** de una línea efectista para rematar ("Eso no arregla nada.").
- **Contraste real en el largo de oraciones (ritmo humano, no metrónomo):** evita encadenar cinco oraciones de largo parecido (18–22 palabras todas). Combina de verdad frases breves de corte o remate factual (6–11 palabras, nunca tres seguidas) con oraciones largas y bien subordinadas mediante comas o paréntesis (28–38 palabras). Esa variación es una de las huellas más claras de la prensa chilena real.
- **Varía la entrada de las oraciones con naturalidad.** No abras una de cada tres oraciones con "El…/La…" ni purgues el 100 % de los artículos forzando hipérbatos. Alterna sujetos concretos con complementos de tiempo, lugar o atribución ("En marzo…", "Según la Seremi…", "Desde 2019…").
- **Verbos de acción y baja sustantivación.** Los mejores medios chilenos promedian solo 3,2–4,1 nominalizaciones cada 100 palabras. En opinión y reportaje evita la prosa seca o plana: usa verbos que muestran hechos (*cerró, cayó, aprobó, pagó, exigió, trasladó*) en vez de cadenas de *es / resulta / constituye* y sustantivaciones (*realizar una evaluación* → *evaluar*), y ancla los párrafos en fechas, lugares, montos o casos concretos.
- **Subordina como la prensa:** incisos entre comas, aposiciones y paréntesis para siglas, fechas o precisiones ("(Minvu)", "(2019)"). **No uses rayas (—) como paréntesis.**
- **Dos puntos solo para citas directas o enumeraciones reales.** Nada de "La razón es simple:" ni "Su consecuencia es conocida:".
- **Corta las colas.** Ni ", generando así…", ", evidenciando…" ni ", lo que refleja…". Punto seguido y nueva oración.
- **Atribución seca y real:** usa *"dijo"* (el verbo #1 en prensa chilena), *"señaló"*, *"explicó"*, *"agregó"*, *"indicó"*, *"informó"*, *"aseguró"* o *"relató"*. Evita abusar de *"sostuvo"* y *"planteó"*.
- **Cero comodines de consultora:** borra *gestión, capacidad, institucional, estructural, gobernanza, articulación, optimización, fortalecimiento, problemática, dinámica, transversal, sostenible, escenario* y cámbialos por hechos, nombres y verbos.
- **Conectores con medida:** evita bisagras escolares ("Y es que", "Ahora bien", "Así las cosas", "En esa línea", "En la misma línea", "En este sentido", "En este contexto").

## 7. Clichés prohibidos y su reemplazo

| Malo | Bueno |
|---|---|
| "No es solo un trámite, es la columna vertebral de la gestión." | "Tres horas en la fila del Registro Civil para renovar un carnet hablan solas." |
| "Este diario sostiene que el problema no viene del costo, sino de la falta de voluntad." | "El atraso viene de que nadie firma la orden de compra a tiempo." |
| "La objeción más seria es que el municipio no tiene equipos." | "Quien defiende dejar el permiso en Santiago apunta a la falta de ingenieros en regiones." |
| "Mientras eso no ocurra, los vecinos van a seguir esperando." | "La dirección de obras debe publicar antes de abril el calendario de reposición por sector." |
| "En un mundo cada vez más interconectado…" / "Hoy en día…" | "El lunes a las 8:10 ya había cuarenta personas afuera de la oficina." |
| "Cabe señalar que", "es importante destacar", "resulta fundamental" | Bórralas y di la idea. |
| "desempeña un papel clave", "piedra angular", "herramienta poderosa" | Di qué hace: "financia el 60 % de los cupos". |
| "¿El resultado? Un éxito rotundo." / "¿Por qué ocurre esto?" | "Atendieron a 140 personas el primer mes." |
| "…, generando un malestar generalizado y evidenciando falta de planificación." | "Dos horas después, el paradero seguía lleno." |
| "Por un lado, ordena las veredas; por otro, afecta a los repartidores." | "Sacar las motos de la vereda es lo correcto. El costo para los repartidores se resuelve con estacionamientos." |
| "A mi juicio, hay tres cosas que hacer. Primero… Segundo…" | Una propuesta desarrollada desde un mecanismo concreto, en prosa sin numerar. |

Léxico de folleto que sobra: *holístico, robusto, transformador, vibrante, empoderar, desbloquear, sinergia, resiliencia, navegar las complejidades, ecosistema (fuera de la biología), se consolida como, se erige como*.

## 8. Por género

- **Noticia:** qué pasó, dónde, a quién y cuándo en la primera oración. Párrafos de 1–2 oraciones, atribución seca (*dijo, explicó, señaló, agregó*), cero opinión, cero recomendaciones y cero relleno tautológico. Cierra con el dato práctico o una cita de la pauta sin recapitular la entrada.
- **Reportaje / crónica:** entra por una escena o hallazgo sin quemar todo el desenlace en la línea uno; párrafos de 2–3 oraciones con progresión de hallazgos y ritmo variado; deja que las citas hablen sin parafrasearlas después; cero transiciones académicas ("En la misma línea", "En suma") y cero repetición de la entrada al cerrar.
- **Columna:** abre desde un hecho concreto, un trámite absurdo o una tesis discutible; párrafos de 3–4 oraciones siguiendo mecanismos concretos de incentivos con verbos de acción y anclajes reales en Chile; cumple el largo pedido profundizando en lo real; solo incluye contraargumentos que surjan del conflicto real (jamás interlocutores imaginarios ni *"La objeción más seria…"*); ironía ejercida, nunca anunciada; cierre sobrio sin simetrías forzadas ni *"Mientras eso no ocurra…"*.
- **Editorial:** posición directa en el primer párrafo sin escribir *"Este diario cree/sostiene…"*. Tres o cuatro párrafos con diagnóstico concreto, verbos activos y sin refutaciones hipotéticas de plantilla. Cierra con una exigencia o consecuencia concreta acorde al caso (con responsable y plazo cuando correspondan al problema, nunca pegados de adorno).
- **Reescritura:** conserva tesis, hechos, cifras, fechas, lugares y firma del original; limpia clichés, anglicismos, registro foráneo y jerga burocrática sin inventar ideas ni títulos. Si una cita textual del borrador trae registro ajeno a Chile (*"Os informamos…"*), pásala a estilo indirecto para limpiar el registro sin adulterar una cita entre comillas.
- **Correo, LinkedIn, minuta y comunicado:** ver sección 3 (usa `--genero correo`, `linkedin`, `minuta` o `comunicado`).
- **Chat o conversación** (WhatsApp, Slack, foros, respuestas directas):
  - Responde en la primera frase ("sí", "no", "depende de X"). Nunca valides la pregunta ("¡Buena pregunta!").
  - Largo proporcional: si cabe en dos líneas, dos líneas. Separa la decisión de los motivos y advierte en una frase si hay un "ojo con" decisivo.
  - Cercano, no seco ("qué lata", "al tiro", "cualquier cosa me avisas"). Sin "Hola." suelto, sin viñetas, sin negritas y sin cierre de asistente.
  - Si piden opinión, recomienda una opción concreta y explica por qué. Si falta un dato, dilo sin inventarlo.

  Pregunta: "¿Me compro un auto o sigo en micro? Vivo en Puente Alto y trabajo en el centro."
  Bueno: "Si trabajas en el centro, sigue en Metro. Entre estacionamiento, TAG y bencina el auto te sale caro, y en hora punta no llegas antes. Vale la pena si tienes que dejar niños en el colegio o si un día te cambias a una pega lejos del Metro."

## 9. Revisión final antes de entregar

1. ¿Están **todos** los hechos clave de la pauta y cero datos, inferencias, siglas o consejos inventados?
2. ¿Cumple el largo exacto y el formato pedido (en JSON `n_palabras` exacto; en minuta de prosa corrida, cero título ni viñetas) sin repetir hechos en párrafos tautológicos ni recapitular la entrada al cerrar?
3. ¿Eliminaste plantillas de IA y de Skill (*"Este diario sostiene…"*, *"La objeción más seria…"*, *"Se dirá que…"*, *"Mientras eso no ocurra…"*, *"Aun así, tomo partido"*, *"no es X, es Y"*, interlocutores hipotéticos y empates diplomáticos)?
4. ¿Párrafos acordes al género, contraste real en el largo de oraciones, verbos de acción, atribución seca (*dijo, señaló, explicó*), sin rayas ni dos puntos dramáticos ni colas de gerundio?
5. ¿Trato consistente (`tú` o `usted/ustedes`), español de Chile limpio (sin *aguacate*, *revisaciones*, *docente jefe*, *ordenador*, *vosotros*, inglés ni voz de asistente)?
6. ¿Lo publicaría un editor chileno sin tocarlo? Si no, corrige antes de entregar.
