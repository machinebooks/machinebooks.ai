# Laboratorio original SOC AI Native / Original SOC AI Native lab

Python 3.10+ y biblioteca estándar. Código educativo original, datos completamente sintéticos, ninguna dependencia del núcleo privado de una plataforma. Publicado como material educativo complementario del libro.

## Ejecutar cinco casos

Desde la raíz `LibroSOC`, en PowerShell:

```powershell
python ejemplos/soc_native/soc_native.py init --db laboratorio.db
python ejemplos/soc_native/soc_native.py run --db laboratorio.db --case n1 --backend baseline --receipt recibo-n1.json
python ejemplos/soc_native/soc_native.py run --db laboratorio.db --case mail --backend baseline --receipt recibo-mail.json
python ejemplos/soc_native/soc_native.py run --db laboratorio.db --case endpoint --backend baseline --receipt recibo-endpoint.json
python ejemplos/soc_native/soc_native.py run --db laboratorio.db --case hunt --backend baseline --receipt recibo-hunt.json
python ejemplos/soc_native/soc_native.py run --db laboratorio.db --case l2 --backend baseline --receipt recibo-l2.json
python -m unittest discover -s ejemplos/soc_native -v
```

`baseline` es una secuencia fija de consultas y reglas: **no es IA**. Permite comprobar telemetría, broker y trazabilidad sin proveedor. Los dobles de modelo en tests tampoco constituyen evidencia de razonamiento IA. `init` rechaza sobrescribir una base existente.

| Caso | Evidencia principal | Resultado determinista inicial |
|---|---|---|
| n1 | T-001, I-001 | Preguntar por equipo y aprobación MFA; el aviso sigue sin confirmar |
| mail | I-001, M-001, C-001 | Investigar acceso y forwarding; el cambio inicial no autoriza la regla |
| endpoint | P-001, P-002, C-002, I-003 | Separar svc-deploy con mantenimiento de svc-backup sin explicación |
| hunt | I-003, I-004, V-002 | Encontrar uso de cuenta de servicio desde equipo inesperado sin recibir alerta; reconocer hueco de cobertura |
| l2 | I-001, M-001, C-001 | Preparar expediente para L2 y verificar autorización; ninguna contención ejecutada |

La base se genera y se calcula su hash antes de la primera llamada. Son siete tablas reales: `identity`, `mail`, `process`, `network`, `changes`, `tickets`, `coverage`. `aula-b` contiene datos distractores que el broker no entrega al ámbito `aula-a`. Todas las ventanas están entre `2026-09-15T00:00:00Z` y `2026-09-16T00:00:00Z`.

El modelo elige una herramienta y argumentos. El broker abre SQLite en solo lectura, valida tabla, sitio, ventana, entidad, límite y presupuesto, ejecuta SQL parametrizado y devuelve filas reales. Esas filas vuelven al modelo antes de la siguiente decisión. No acepta SQL del modelo ni resultados preparados después de su respuesta. El JSON de `details` almacena campos del evento, no sustituye la consulta SQL.

## Conectar un modelo

Configura un endpoint compatible con Chat Completions y salida JSON. URL completa, modelo explícito y clave opcional en variables de entorno:

```powershell
$env:SOC_LLM_URL = 'http://127.0.0.1:1234/v1/chat/completions'
$env:SOC_LLM_MODEL = 'nombre-del-modelo-cargado'
python ejemplos/soc_native/soc_native.py run --db laboratorio.db --case mail --backend llm --receipt recibo-mail-llm.json --budget 8
```

Si hace falta autenticación, establece `SOC_LLM_API_KEY` mediante tu mecanismo seguro; no la escribas en el libro, un script o un recibo. El endpoint por defecto es local; si eliges uno remoto, las conversaciones y los datos sintéticos del caso se transmiten a ese servicio. El adaptador exige `response_format=json_object`; un servidor que no lo soporte devolverá un error conservado, sin reemplazo silencioso por baseline.

Contrato de respuesta (un objeto por turno):

```json
{"action":"query","tool":"identity","entity":"employee-17","limit":20}
```

```json
{"action":"stop","disposition":"escalate","hypotheses":[{"text":"Hypothesis requiring verification","citations":["I-001"]}],"questions":["Which change authorized this sign-in?"]}
```

`disposition` admite `investigate`, `escalate`, `abstain`. No existen herramientas de cierre, bloqueo, envío de correo o contención. Un ID debe haberse recibido en la misma ejecución: las citas de la revisión anterior no bastan. **La validación comprueba que el ID existe y fue leído; no demuestra que el texto de la hipótesis esté semánticamente respaldado.** El recibo mantiene `semantic_support_verified=false`. El analista debe contrastar cada afirmación con las filas citadas.

## Segunda interacción N1 y revisión L2

Cada `run` imprime un `run_id`. Sustituye los identificadores de ejemplo por los reales:

```powershell
python ejemplos/soc_native/soc_native.py update --db laboratorio.db --run ID_N1 --event user-denies
python ejemplos/soc_native/soc_native.py run --db laboratorio.db --case n1 --backend baseline --parent ID_N1 --receipt recibo-n1-revisado.json
```

T-003 añade la respuesta sintética del empleado, que niega equipo y MFA. Baseline cambia las preguntas y escala; esa declaración todavía requiere verificación independiente. Para una comparación controlada N1/L2 usa una base nueva por recorrido: la revisión de dataset es global y cualquier ingreso invalida conservadoramente los expedientes anteriores.

```powershell
python ejemplos/soc_native/soc_native.py handoff --db laboratorio.db --run ID_L2
python ejemplos/soc_native/soc_native.py review --db laboratorio.db --run ID_L2 --revision 1 --decision acknowledge
python ejemplos/soc_native/soc_native.py update --db laboratorio.db --run ID_L2 --event maintenance-confirmed
python ejemplos/soc_native/soc_native.py run --db laboratorio.db --case l2 --backend baseline --parent ID_L2 --receipt recibo-l2-revisado.json
python ejemplos/soc_native/soc_native.py handoff --db laboratorio.db --run ID_NUEVO
python ejemplos/soc_native/soc_native.py review --db laboratorio.db --run ID_NUEVO --revision 2 --decision acknowledge
```

C-003 autoriza el dispositivo, la regla y la ventana exactos. La nueva revisión debilita la hipótesis anterior; no acredita por sí sola la autenticidad del cambio. `handoff` y `review` sobre el ID antiguo fallan. `acknowledge` solo registra recepción humana, nunca cierre. Un segundo ingreso del mismo evento se rechaza.

## Evidencia y límites

El recibo contiene mensajes enviados, respuestas del modelo, consultas SQL, parámetros, filas, IDs recibidos, hashes antes/después, presupuesto, estado, errores, uso de tokens si el proveedor lo declara y coste solo si viene declarado. No estima ahorro ni superioridad frente a reglas. Un run fallido sale con código 2 y conserva recibo. La base conserva ejecuciones, reconocimientos y handoffs; no es un almacén forense firmado ni un servicio multiusuario endurecido.

Los tests adversos verifican alcance multisitio, inyección SQL, instrucciones hostiles en un evento, citas inventadas, límites, persistencia del error y reconocimiento obsoleto. Un test con ID real y afirmación irrelevante ilustra expresamente el límite semántico. El sistema bloquea herramientas fuera del contrato aunque un modelo siga una instrucción hostil; no promete inmunidad del propio modelo frente a prompt injection.

## R7: verificación de afirmaciones y transporte

`verify_claims.py` compara afirmaciones atómicas con campos de evidencia realmente recibida. Ejecute `--receipt recibo-mail.json --claims ejemplos/soc_native/claims-mail.json --output positivas.json`: el control de correo devuelve 4/4, código 0. Con `claims-mail-negative.json` devuelve 0/5 y código 2 esperado. No certifica causalidad ni frases libres. Las pruebas reservan falsedad, campo ausente, otro sitio y diferencia de tipo `false`/`0`; incluyen mutación del dato y lista vacía.

El adaptador usa `response_format.type=json_schema` con un esquema explícito. Rechaza generación incompleta (`finish_reason` distinto de `stop`) y contenido vacío; no transforma `reasoning_content` en acción final. `elapsed_seconds` mide el recorrido hasta preparar el recibo, sin atribuir ahorro humano. Los dos tests HTTP abren un servidor efímero localhost y devuelven contenido programado; prueban transporte, no inferencia.

R7 adds typed atomic claim verification with 4/4 positive and 0/5 expected negative results for the fixed mail control. IDs absent from an AI receipt fail rather than importing baseline evidence. Explicit JSON schema generation still requires broker validation. Truncated or empty final content is rejected. Ephemeral localhost HTTP tests verify transport only, not model inference. Runtime is measured, never described as human time saved.

La suite R7 tiene 26 pruebas. `generacion/` conserva función generada y reparación real: pasan 4 positivos/5 negativos y, tras corregir, objeto no escalar, ruta vacía y lista vacía. Son herramientas educativas acotadas, no bibliotecas endurecidas de producción. `verify_claims.py` añade validación propia de esquema/ID.

`soc_assisted.py --db l2.db --previous l2-v1.json --receipt interpretacion-asistida.json` ejecuta cuatro consultas seleccionadas por el humano y pide una interpretación al modelo. Use la base de revisión 2 posterior a `maintenance-confirmed`, el recibo previo y `SOC_LLM_REASONING_EFFORT=none` para reproducir la configuración verificada. SQL predefinido, interpretación IA y revisión editorial por agentes se distinguen; la aprobación humana sigue pendiente. El capítulo E13 informa fallos reales de cinco investigadores autónomos, generación/reparación y el borrador asistido útil con correcciones. Ningún `awaiting_human` equivale a aprobación semántica.

R7 contains 26 tests and actual generated/repaired verifier code under `generacion/`. `soc_assisted.py` uses four human-selected SQL reads against revision 2 plus the previous receipt, then requests one model interpretation. Configure the actual model and `SOC_LLM_REASONING_EFFORT=none`. Five autonomous-investigator failures are retained and discussed; the useful assisted draft still requires explicit human corrections. This is not autonomous closure, production detection evidence, or measured human time saved.

## English quick start

The same commands and case names work in English. Python standard library only; original educational code and synthetic data. `baseline` and scripted test doubles are not AI. Set `SOC_LLM_URL` to the full Chat Completions URL, `SOC_LLM_MODEL` explicitly and an optional securely provided `SOC_LLM_API_KEY`, then replace `--backend baseline` with `--backend llm`.

The model chooses a tool, the read-only broker queries the pre-existing SQLite database, and the actual rows are fed back before the next turn. Fixed tenant/window/column scope and query budgets are enforced by code. Evidence citations establish received IDs, not semantic truth: human verification remains mandatory. `user-denies` revises N1; `maintenance-confirmed` adds C-003 and invalidates the prior L2 assessment. Run again with `--parent OLD_ID` and use the new run/revision for handoff and acknowledgment. No automated closure or containment is implemented. Keep this companion local until the book launches.
