# Noticia, cable y prensa regional (`--genero noticia`)

Nota informativa, cable de agencia, breve regional, noticia con varias fuentes y notas entregadas dentro de un JSON. Régimen de pauta cerrada: lo que no está en el encargo no existe.

## Entrada y orden

- **Pirámide invertida.** Qué pasó, dónde, a quién y cuándo en la primera oración. La segunda trae lo que más le importa al afectado: monto, plazo, horario, sector.
- Ordena por relevancia, no por la cronología del comunicado ni por el orden en que llegaron los datos.
- **Párrafos de 1 a 2 oraciones** (media real 1,7 en 13.376 noticias chilenas). Nunca un bloque de cuatro oraciones.
- Cada cifra, fecha, horario y cita aparece **una sola vez**, donde rinde más.
- Sin título, bajada ni epígrafe si no se piden.

## Atribución y citas

- Verbos secos: *dijo* (el más usado en la prensa chilena), *señaló, explicó, agregó, indicó, informó, relató*. No encadenes *sostuvo, planteó, enfatizó, subrayó, puntualizó*.
- Cargo en minúscula, institución con mayúscula: *el director del Serviu*, *la alcaldesa de la comuna*. Sigla entre paréntesis solo si viene en la pauta.
- Cita textual literal. Si la pauta trae estilo indirecto, se queda indirecto. No parafrasees después lo que la cita ya dijo.
- Cero opinión del redactor y cero adjetivos de valoración (*importante, histórico, preocupante*) salvo dentro de una cita.

## Largo sin tautología

- Cumple el rango con material de la pauta: alcance práctico para el afectado, marco en que se dijeron las declaraciones, contraste con la situación anterior.
- Prohibido el párrafo que explica lo obvio o que traduce la cita a otras palabras.
- Si la pauta es breve y, tras cubrirlo todo sin repetir, quedas hasta un 10 % bajo el mínimo, **entrega la nota limpia**. Estirar con cifras recicladas es peor que quedar corto.

## Cierre

- Último dato nuevo, próximo hito (audiencia, votación, fecha de reapertura) o una cita de la pauta: cerca de 42 % de las noticias chilenas cierra con cita.
- Nunca vuelvas a enumerar montos, direcciones o trámites de la entrada. Nunca cierres con recomendación ni con *se espera que la medida contribuya a…*.

## Prensa regional

- Ancla en la comuna, el sector, la población o la ruta. El lector local no necesita que le expliquen dónde queda su ciudad ni qué es su gobierno regional.
- Verbos de acción en serie (*cortó, habilitó, desvió, cerró, repuso*): la prensa regional chilena tiene la proporción acción/cópula más alta del corpus.
- Cuando hay varias fuentes, cada una entra con su atribución propia; no fusiones dos declaraciones en una sola voz.

## Cable y JSON

- Cable: entrada de una oración con el hecho completo, sin color ni escena.
- JSON: solo el objeto válido, sin texto fuera ni bloques de código. Si pide `n_palabras`, que coincida con el conteo exacto del campo de texto.

## Contrastes

Malo: "La medida, que busca mejorar la calidad de vida de los vecinos, comenzará a regir el lunes. Así, a partir del lunes, los vecinos verán cambios en su día a día."
Bueno: "Desde el lunes, la calle quedará cerrada al tránsito de 7:00 a 20:00. Los buses de la línea 4 tomarán el desvío por la avenida paralela."

Malo: "Con estas palabras, el seremi dejó en claro la importancia del plan."
Bueno: cortar el párrafo y pasar al dato siguiente.
