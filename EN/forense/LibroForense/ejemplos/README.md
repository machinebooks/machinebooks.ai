# Ejemplos de IA Forensic y la Máquina / AI Forensics and the Machine

Paquete educativo Forense R7, 12 de octubre de 2026. Código original y datos sintéticos. No contiene código de ninguna plataforma privada. Solo ejemplos: no manuscritos, adquisición real, atribución de personas ni aprobación judicial.

## Español

Requisito: Python 3.11 o posterior, biblioteca estándar; no hace falta instalar paquetes. Extrae el ZIP en una carpeta nueva. Abre PowerShell en la **raíz extraída, que contiene `LibroForense`**. No ejecutes los siguientes comandos desde la carpeta `ejemplos`.

```powershell
python --version
python -B LibroForense/ejemplos/test_ia_contracts.py
python -B LibroForense/ejemplos/caso-d44/resolver_d44.py
python -B LibroForense/ejemplos/caso-d44/probar_resolver_d44.py
python -B LibroForense/ejemplos/caso-d44/propuesta_ia_d44.py self-test
python -B LibroForense/ejemplos/caso-f12/variantes/comparar_versiones.py
python -B LibroForense/ejemplos/caso-c31/probar_negativos_c31.py
python -B LibroForense/ejemplos/caso-c31/variantes/probar_negativos_v02.py
python -B LibroForense/ejemplos/caso-c31/probar_recorrido_c31.py
python -B LibroForense/ejemplos/caso-c31/laguna_c31.py
$run = Join-Path $env:TEMP ('forense-r6-' + [guid]::NewGuid().ToString('N'))
python -B LibroForense/ejemplos/caso-ia/investigacion_ia.py self-test --workdir "$run/i13"
python -B LibroForense/ejemplos/caso-c31/recorrido_c31.py run --ai-mode fixture --language es --output "$run/c31-es"
```

`self-test`, `ask-local`, `mini_ia.py` sin variables y `--ai-mode fixture` son controles deterministas, **no inferencia IA**. F-12 compara versiones de una orden de pago; no incluye una ejecución de modelo. D-44 verifica solicitud/cola de job-59, sin afirmar descarga completada; C-31 conserva R1/V02 y separa 200 anónimo de 403 posterior; I-13 conserva citas, abstenciones y dos hipótesis rivales.

### Configurar un modelo de verdad

Necesitas un servidor compatible con `chat/completions`, ya instalado y autorizado. No se instala, inicia ni paga ningún proveedor desde este paquete. Usa únicamente estos datos ficticios. El ID del modelo debe ser el cargado en tu servidor, no un alias editorial antiguo.

```powershell
$env:FORENSIC_AI_MODELS_URL = 'http://127.0.0.1:1234/v1/models'
$headers = @{}
if ($env:FORENSIC_AI_KEY) { $headers.Authorization = 'Bearer ' + $env:FORENSIC_AI_KEY }
(Invoke-RestMethod -Uri $env:FORENSIC_AI_MODELS_URL -Headers $headers).data | Select-Object id
$env:FORENSIC_AI_ENDPOINT = 'http://127.0.0.1:1234/v1/chat/completions'
$env:FORENSIC_AI_MODEL = '<identificador-exacto-cargado>'
python -B LibroForense/ejemplos/caso-ia/investigacion_ia.py ask-model --workdir "$run/i13"
python -B LibroForense/ejemplos/caso-d44/propuesta_ia_d44.py propose-model --output "$run/d44-modelo"
python -B LibroForense/ejemplos/caso-c31/recorrido_c31.py run --ai-mode model --language es --output "$run/c31-modelo"
python -B LibroForense/ejemplos/caso-c31/pregunta_c31.py --output "$run/c31-pregunta"
```

Sustituye el marcador de modelo antes de ejecutar. Las URLs son un ejemplo de servidor local; cambia ambas según su configuración. La variable `FORENSIC_AI_MODELS_URL` solo la usa el preflight de PowerShell; no la leen los programas. Fuera de localhost usa HTTPS. Si el proveedor exige clave, inyéctala de un gestor de secretos mediante `FORENSIC_AI_KEY`, nunca en el código o historial. Algunos adaptadores requieren clave fuera de localhost. `FORENSIC_AI_REASONING_EFFORT` es opcional: configúralo solo si tu servidor documenta esa opción.

En los adaptadores completos D-44/I-13/C-31, un endpoint caído, JSON inválido, respuesta truncada o cita inexistente bloquean el programa; no se sustituyen silenciosamente por respuestas offline. El mini-programa `mini_ia.py` comprueba JSON y citas, pero no verifica `finish_reason`; usa el adaptador completo para comprobar que la generación haya terminado. La revisión R6 no ha repetido inferencia real: el servidor local no estaba disponible. Los ensayos históricos del libro se identifican por su fecha y no equivalen a una prueba nueva.

Los recibos modelo conservan procedencia del proveedor y hashes; no son firmas del proveedor ni prueba de integridad frente a quien pueda sustituir el recibo y las fuentes. Los validadores prueban estructura/citas acotadas, **no la verdad semántica ni inmunidad completa a inyección**. `approved: false` y revisión humana pendiente son intencionados. No hay herramienta de contención, cierre o envío del expediente a disposición del modelo.

Para repetir una ejecución, elige una carpeta nueva. Conserva fuentes y resultados originales. Las salidas esperadas están junto a cada caso. Los cambios de fixture requieren revisión de hipótesis y alcance, además de recalcular su manifiesto de laboratorio. Un hash coincidente identifica bytes locales; no autentica un caso real.

## English

Requirements: Python 3.11 or later, standard library only. Extract into a new directory. Start PowerShell in the **extracted root containing `LibroForense`**, not in `ejemplos`. The commands above use that root. Tests and fixture modes are deterministic and never count as AI inference. F-12 compares payment-order versions; it has no model execution of its own.

```powershell
$run = Join-Path $env:TEMP ('forense-r6-' + [guid]::NewGuid().ToString('N'))
python -B LibroForense/ejemplos/test_ia_contracts.py
python -B LibroForense/ejemplos/caso-ia/investigacion_ia.py self-test --workdir "$run/i13"
python -B LibroForense/ejemplos/caso-d44/generar_informes.py --lang en --output "$run/d44-en"
python -B LibroForense/ejemplos/caso-c31/recorrido_c31.py run --ai-mode fixture --language en --output "$run/c31-en"
```

For real inference, run the model-list preflight above, then set `FORENSIC_AI_ENDPOINT` and the exact installed `FORENSIC_AI_MODEL`. Replace the placeholder before running. `FORENSIC_AI_MODELS_URL` belongs only to that PowerShell preflight; the Python programs do not read it. Use HTTPS outside localhost. Inject `FORENSIC_AI_KEY` from a secret manager if required; do not type secrets into source or shell history. Some adapters require a key outside localhost. Set optional `FORENSIC_AI_REASONING_EFFORT` only if supported by your server. The programs neither install nor start a server, nor authorize expenditure. Reuse the model commands above; use `--language en` for the C-31 report.

D-44 produces two discriminating questions, not a completion finding. I-13 checks exact quoted fields and preserves rival hypotheses. C-31 separates the synthetic anonymous 200 from the later 403 and preserves both delivery versions. Model responses remain drafts for human review. Schema/citation validation is not semantic truth or complete prompt-injection resistance. Hashes bind local bytes, not real-source authenticity; editable receipts are not provider signatures. No model tool can contain a host, close a case or send a case file.

In the complete D-44/I-13/C-31 adapters, unavailable services, invalid JSON, truncated responses and absent citations block processing rather than silently falling back to deterministic mode. The small `mini_ia.py` example checks JSON and citations but does not check `finish_reason`; use the complete adapter to verify that generation finished. R6 did not execute a new real-model run because the local service was unavailable. Historical book measurements remain dated historical evidence. Use new output directories for reruns; preserve originals and expected results.

## R7: construir herramientas / Building tools

R7 ejecutó dos inferencias reales con un modelo local ya instalado: conserva propuestas literales y fallos. La corrección del modelo pasó 7/10 comparaciones; una corrección editorial por agente separada pasó 10/10. La referencia editorial previa `toolkit.py` no se atribuye al modelo. Identidad de pesos y configuración en `modelo-editorial/model-identity.json`; el tiempo humano no se midió.

R7 ran two real inferences against an already installed local model, preserving literal proposals and failures. The model's correction passed 7/10 comparisons; a separate editorial agent correction passed 10/10. Preceding editorial reference `toolkit.py` is not attributed to the model. Weight identity and configuration are in `modelo-editorial/model-identity.json`; human time was not measured.

`caso-toolkit` añade tres trabajos ligados: parser de un log inventado con escapes y zona explícita, consulta SQLite parametrizada contra un filtro Python independiente, y cronología con empate explícito. `oracle.json` y `heldout-oracle.json` se prepararon antes de la inferencia; los seis registros reservados no forman parte de los prompts. `toolkit.py` es referencia editorial previa, no se atribuye al modelo. `benchmark-editorial.json` conserva siete muestras, resultado exacto y coste de construir la base separados. No mide tiempo humano.

`caso-toolkit` adds three connected tasks: parsing an invented log with escapes and an explicit timezone, a parameterized SQLite query versus an independent Python filter, and a timeline with an explicit tie. `oracle.json` and `heldout-oracle.json` were prepared before inference; the six held-out records are absent from the prompts. `toolkit.py` is a preceding editorial reference, not attributed to the model. `benchmark-editorial.json` preserves seven samples, exact results and database construction cost separately. Human time is not measured.

```powershell
$case = 'LibroForense/ejemplos/caso-toolkit'
$work = Join-Path $env:TEMP ('forense-tools-' + [guid]::NewGuid())
New-Item -ItemType Directory $work | Out-Null
python -B -m unittest discover -s "$case" -p test_toolkit.py -v
python -B "$case/toolkit.py" run --output "$work/result.json"
python -B "$case/toolkit.py" benchmark --output "$work/benchmark.json"
```

`ask_tool.py` envía una petición al modelo configurado y guarda la respuesta sin ejecutar el código generado. `check_candidate.py` **sí importa y ejecuta** el módulo indicado: usar solo tras revisión humana de la fuente, en un entorno aislado sin secretos ni evidencias originales. No es un sandbox. Las peticiones inicial/corregida y los resultados literales de la ejecución editorial se conservan en `caso-toolkit/modelo-editorial`; su aprobación sigue siendo falsa.

`ask_tool.py` sends a request to the configured model and saves the response without executing generated code. `check_candidate.py` **imports and executes** the specified module: use only after human source review, in an isolated environment without secrets or original evidence. It is not a sandbox. Initial/corrected requests and literal editorial responses are preserved in `caso-toolkit/modelo-editorial`; approval remains false.

## Licencia / License

MIT exclusivamente para el código y datos educativos originales de esta carpeta; véase `LICENSE`. No concede derechos sobre manuscritos, portadas, marcas ni plataformas privadas. Código complementario conservado localmente; su publicación pública espera al lanzamiento del libro.

MIT applies exclusively to original educational code and data in this directory; see `LICENSE`. It grants no rights to manuscripts, covers, trademarks or private platforms. Companion code remains local; public release awaits the book launch.
