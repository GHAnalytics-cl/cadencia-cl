# Detector H en la skill 8.3

H ofrece una segunda señal de procedencia para prosa en español. El revisor conserva la firma estadística anterior (`prob_humano`) y calcula la nota, los bloqueantes y el veredicto antes de consultar H. **No uses ninguna de las dos señales para atribuir autoría, sancionar personas o decidir qué versión está mejor escrita.** Una pieza humana puede activar H. La mayoría de continuaciones generadas del ensayo quedaron bajo su umbral.

## Instalación local

La skill y el paquete 0.8.3 pueden funcionar sin el motor. Para habilitarlo en un Mac con Apple Silicon se necesita una copia del repositorio y `uv`. El motor usa un entorno separado de Python 3.12. Una instalación por usuario sirve para todos sus agentes.

```sh
python3 scripts/detector_h/instalar.py --descargar
python3 scripts/instalar_skill.py --todos
```

El primer paso obtiene unos 999 MB de archivos de modelos y las [dependencias fijadas](../scripts/detector_h/requirements.txt). El segundo actualiza la skill en los agentes detectados. Si solo se usa el paquete Python, basta el primer paso y actualizar el paquete. Reinicia las sesiones que mantengan una copia anterior del revisor en memoria para que lean la nueva versión.

Si ya tienes los archivos y las dependencias en la caché de uv, sustituye el primer comando por `python3 scripts/detector_h/instalar.py --modelos modelos --offline`. Esta opción se probó con los archivos locales. Respeta estas dos rutas bajo el directorio indicado.

- `v9-gpt2-es/` contiene `config.json`, `tokenizer.json` y `model.safetensors` de [GPT-2 Spanish](https://huggingface.co/flax-community/gpt-2-spanish/tree/69e8e9b8b05e76535a40c8010f5804bde808fed0).
- `v9-e5/` contiene `tokenizer.json` y `model.onnx` de la [carpeta ONNX de multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small/tree/614241f622f53c4eeff9890bdc4f31cfecc418b3/onnx).

El [instalador](../scripts/detector_h/instalar.py) prueba el modelo con un ejemplo sintético y solo entonces cambia el enlace `~/.local/share/cadencia-cl/h-1`. La carpeta anterior queda disponible. El [motor](../scripts/detector_h/motor.py) verifica los archivos por SHA-256 antes de usarlos. Una actualización del código del motor requiere reinstalarlo junto con el revisor compatible. Para desactivarlo globalmente sin eliminar datos, mueve solo el enlace `h-1` a un nombre libre. Se puede restaurar moviéndolo de vuelta.

## Cómo leer el informe

```sh
python3 skills/escritura-chilena-humana/scripts/revisar.py borrador.md --genero paper --json
uv run cadencia-revisar borrador.md --genero noticia --html informe.html
```

La CLI y las herramientas MCP `revisar_texto` y `exportar_informe_html` consultan H por defecto. El objeto JSON del revisor se llama `detector_h`. El informe de Studio separa la señal del veredicto editorial. Para omitirla usa `--sin-h` o envía `"detector_h": false` a MCP. En la API Python, `revisar(texto, detector_h=True)` activa el motor explícitamente para evitar iniciar procesos en evaluaciones masivas existentes.

| Estado | Interpretación |
|---|---|
| `senal` | El margen superó estrictamente 2,9342750911906195. Es una señal experimental y el margen no es una probabilidad. |
| `sin_senal` | El margen no superó el umbral. Se desconoce la procedencia. |
| `abstencion` | No hay resultado de H. Consulta `motivo`. La firma histórica sigue visible. |

Se analizan las primeras 160 unidades separadas por espacios del texto que revisa la skill. Para guiones se usa la voz. El proceso recibe esa ventana por entrada estándar, sin pauta, evidencia ni capas adicionales. No guarda el borrador ni crea una caché de inferencias. Opera en CPU sin conectarse a oMLX ni a una API remota. El arranque local puede tardar varios segundos. Se admite una inferencia simultánea por instalación. Si el motor falta, está ocupado, se agota el plazo de 30 segundos, falla una comprobación o la ventana es insuficiente, el revisor continúa. El código de salida de la CLI depende de la revisión editorial.

## Evidencia y límites

H promedia tres márgenes normalizados y recortados a ±6. Usa el léxico, la representación del texto y sus cuatro tramos mediante E5, y la predicción local de GPT-2 en español. Las [proyecciones](../scripts/detector_h/proyecciones.json.gz) solo contienen coeficientes, escalas y claves léxicas con hash. Los modelos base y los textos de entrenamiento se distribuyen por separado de este repositorio.

Se ajustó con 1.373 obras de [HAP-ES](https://huggingface.co/datasets/browndw/human-ai-parallel-corpus-spanish/tree/dda7d89a16867569b0a852c54848109828195068) y continuaciones Qwen3-14B base e instruct. El corte se fijó por separado en 4.524 originales cubiertos. En dos particiones de prueba, las tres series de frontera sumaron 13.170 intentos sobre 4.390 obras. Las etiquetas proceden del depósito y no verifican por sí solas la versión exacta del generador.

| Serie | Detectados por H | Porcentaje de intentos |
|---|---:|---:|
| Haiku | 186 de 4.390 | 4,24 % |
| mini | 56 de 4.390 | 1,28 % |
| Luna | 351 de 4.390 | 8,00 % |
| Total | 593 de 13.170 | 4,50 % |

La comparación retrospectiva aplicó a la firma histórica sin pauta y con perfil de prensa la misma regla de calibración sobre los mismos textos. Detectó 25 de 13.170 intentos (0,19 %). Ambos instrumentos marcaron 1 de 4.385 originales cubiertos. Es una comparación del ensayo, no una tasa de producción. El límite superior unilateral exacto al 95 % fue 0,108 %, por encima del objetivo de 0,1 %. Dos series quedaron bajo la meta de detección del 5 %. Por eso H solo informa. El experimento no demuestra generalización a otros modelos, textos híbridos, artículos científicos completos o tareas de reescritura.

## Comprobaciones

`python3 -m pytest -q tests/test_detector_h.py` comprueba la integridad de los coeficientes y la separación entre la señal, las abstenciones y la decisión editorial sin cargar los modelos base. El instalador verifica por separado la inferencia real. En el Mac de referencia se reprodujeron los 24 márgenes seleccionados de las dos particiones, incluidos casos próximos al corte. Esto comprueba la concordancia con el laboratorio, sin aportar una muestra adicional de validación.
