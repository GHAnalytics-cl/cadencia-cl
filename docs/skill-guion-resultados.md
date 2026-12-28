# Cadencia-CL v8.1 · ¿Sirve la skill para escribir guiones de video?

27 de diciembre de 2026 · Escenario `guion`

**Sí, con dos guías separadas.** Una escribe [desde una idea](../skills/escritura-chilena-humana/references/guion.md) y la otra [con hechos reales](../skills/escritura-chilena-humana/references/guion_real.md). Al juntarlas en una sola, mejoraban las ideas y empeoraban las historias reales. Ninguna investiga ni pide más datos.

## Resultados

En cada ronda, Claude Opus 5.6 escribió los mismos encargos con dos versiones de la skill. Dos modelos eligieron el mejor guion de cada par sin saber cuál era cuál y con las posiciones invertidas entre uno y otro. Los encargos eran nuevos en cada ronda.

| Ronda | Comparación | Encargos | Votos | Con ideas | Con hechos reales |
|---|---|---:|---:|---:|---:|
| 1 | Primer borrador contra v8 | 20 | 10 a 30 | | |
| 2 | Guía corregida contra v8 | 12 | 17 a 7 | 16 a 2 | 1 a 5 |
| 3 | Ajuste para hechos reales contra v8 | 8 | 11 a 5 | 2 a 0 | 9 a 5 |
| 4 | Guía de Neon contra la de la ronda 3 | 14 | 10 a 17, un empate | 9 a 5 | 1 a 12, un empate |
| 5 | Combinación contra la de la ronda 3 | 12 | 10 a 14 | 10 a 2 | 0 a 12 |

Juzgaron GPT-6.3 Astra y Gemini 4 Neon en las rondas 1 a 3. En las rondas 4 y 5, Claude Sonnet 5.6 reemplazó a Neon, que había escrito una de las guías.

## Qué aprendimos

**El primer borrador perdió por exceso de tomas.** En un encargo de un minuto pidió 16 imágenes contra 6 de v8. Narraba ideas que v8 resolvía con dos personas hablando y explicaba el giro. La corrección pide un lugar, dos personas y un giro por minuto.

**Gemini 4 Neon mejoró las ideas.** Reescribió la guía completa. Agregó preguntas de verosimilitud (si eso pasa así en ese lugar, si aguanta el salto de tiempo) y le dio un papel narrativo al sonido. En las rondas 4 y 5, su texto para ideas obtuvo 19 votos contra 7.

**Comentar los hechos arruina una historia real.** La guía de Neon pedía dimensionar cifras y contrastar datos. Los guiones empezaron a decir *o sea que* y *le salió barato*, y el giro perdió fuerza. Prohibir los comentarios en la combinación no bastó: perdió los doce votos con hechos reales. Los jueces le reprocharon arranques más lentos y videos más cortos que lo pedido.

Por eso cada guía conserva el texto que ganó en su terreno.

## Qué revisa el programa

`revisar.py --genero guion --segundos 60` separa la voz de las acotaciones, en texto, tabla, diálogo o libreto. Avisa si la voz no cabe, si hay demasiadas tomas, si una cifra no se puede leer en voz alta o si aparecen fórmulas de plantilla. Con `--pauta` compara los hechos y acepta redondeos orales correctos. `--solo-voz` entrega el texto limpio para grabar.

La duración se calcula a 150 palabras por minuto. Un estudio de la [Universidad de Chile](https://revistaschilenas.uchile.cl/handle/2250/32051?show=full) midió 157,46 en adultos de 40 a 69 años que leían en voz alta. Se puede cambiar con `--ppm`.

La nota del revisor no mide si una historia es buena. El borrador que perdió 30 a 10 también aprobaba.

## Límites

- Juzgaron modelos de IA. Ningún video se grabó ni se mostró a espectadores.
- Las muestras son chicas. Los dos votos sobre un mismo encargo no son independientes.
- Con hechos reales, la ventaja sobre v8 es dudosa. En la ronda 3, Astra votó 7 a 0 a favor y Neon, 5 a 2 en contra.
- En la ronda 5 los jueces tendieron a preferir una posición (Astra la segunda en 11 de 12 casos, Sonnet la primera en 9 de 12). Las posiciones estaban invertidas entre ambos, pero eso no elimina el sesgo.
- La guía para ideas solo se comparó con v8 a través de la versión anterior.
- Las dos guías se separaron después de la ronda 5. Se quitó lo que no correspondía a cada caso y se cambiaron ejemplos. Esa edición final se comprobó con seis encargos ya usados, sin otra ronda de jueces.
- Hasta la ronda 5, la guía de hechos reales tenía ejemplos con temas parecidos a algunos encargos, como un cartero y un puente. Pudo favorecerla en esos casos.
- Un asistente de IA escribió los encargos y la primera guía.

## Archivos

Encargos: rondas [1](../datos/eval/skill/bench_guion_26.jsonl), [2](../datos/eval/skill/bench_guion_b_12.jsonl), [3](../datos/eval/skill/bench_guion_c_8.jsonl), [4](../datos/eval/skill/bench_guion_d_14.jsonl) y [5](../datos/eval/skill/bench_guion_e_12.jsonl). Los guiones están en [`piloto-guion/`](../datos/eval/skill/piloto-guion/) y los veredictos en [`juicio/`](../datos/eval/skill/juicio/), con prefijo `guion_`.
